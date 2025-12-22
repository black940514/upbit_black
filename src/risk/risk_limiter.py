"""
Risk Limiter

계좌/종목 단위 리스크 제한 관리
"""
from typing import Dict, Any, List, Optional
from datetime import datetime, date
from dataclasses import dataclass
import json
from ..storage.database import Database
from ..order.upbit_private_api import UpbitPrivateAPI
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


@dataclass
class RiskLimitStatus:
    """리스크 제한 상태"""
    can_open_new_position: bool
    can_increase_position: bool
    reasons: List[str]
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "can_open_new_position": self.can_open_new_position,
            "can_increase_position": self.can_increase_position,
            "reasons": self.reasons
        }


class RiskLimiter:
    """
    리스크 제한 관리자
    
    기능:
    1. 일일 손실 제한 (도달시 신규 주문 중지 + 미체결 취소)
    2. 연속 손실 N회시 전략 중지
    3. 최대 동시 보유 종목 수 제한
    4. 종목당 최대 비중 제한
    5. 총 노출 제한
    6. 리스크 이벤트 로그/알림
    """
    
    def __init__(
        self,
        db: Database,
        api: UpbitPrivateAPI,
        config: Dict[str, Any]
    ):
        """
        Args:
            db: Database 인스턴스
            api: UpbitPrivateAPI 인스턴스
            config: 리스크 제한 설정
                {
                    'daily_loss_limit': {
                        'enabled': True,
                        'limit_krw': 100000,  # ₩100,000 일일 최대 손실
                        'limit_pct': 0.05,  # 또는 계좌의 5%
                        'use_pct': True,  # True면 pct 사용
                        'cancel_unfilled_on_breach': True
                    },
                    'consecutive_loss': {
                        'enabled': True,
                        'max_consecutive': 3,  # 3회 연속 손실시 중지
                        'stop_strategy_on_breach': True
                    },
                    'position_limits': {
                        'max_positions': 5,  # 최대 5개 종목 동시 보유
                        'max_ticker_weight': 0.3,  # 종목당 최대 30%
                        'max_total_exposure': 0.8  # 총 노출 최대 80%
                    },
                    'account_balance_krw': 1000000  # 계좌 잔고 (동적 조회 가능)
                }
        """
        self.db = db
        self.api = api
        self.config = config
        
        self.daily_loss_config = config.get('daily_loss_limit', {})
        self.consecutive_loss_config = config.get('consecutive_loss', {})
        self.position_limits = config.get('position_limits', {})
        self.account_balance = config.get('account_balance_krw', 1000000)
        
        logger.info(
            "risk_limiter_initialized",
            extra={
                "daily_loss_enabled": self.daily_loss_config.get('enabled', True),
                "consecutive_loss_enabled": self.consecutive_loss_config.get('enabled', True),
                "max_positions": self.position_limits.get('max_positions', 5)
            }
        )
    
    def check_can_open_position(self, ticker: str, order_amount: float) -> RiskLimitStatus:
        """
        신규 포지션 개설 가능 여부 확인
        
        Args:
            ticker: 종목
            order_amount: 주문 금액 (KRW)
            
        Returns:
            RiskLimitStatus
        """
        reasons = []
        
        # 1. 일일 손실 제한 확인
        if self.daily_loss_config.get('enabled', True):
            if self._check_daily_loss_limit():
                reasons.append("Daily loss limit reached")
        
        # 2. 연속 손실 확인
        if self.consecutive_loss_config.get('enabled', True):
            if self._check_consecutive_loss():
                reasons.append("Consecutive loss limit reached")
        
        # 3. 최대 포지션 수 확인
        max_positions = self.position_limits.get('max_positions', 5)
        current_positions = len(self.db.get_active_positions())
        
        # 이미 보유중인 종목인지 확인
        existing_position = self.db.get_position(ticker)
        is_new_ticker = not (existing_position and existing_position.is_active)
        
        if is_new_ticker and current_positions >= max_positions:
            reasons.append(f"Max positions ({max_positions}) reached")
            
            self._log_risk_event(
                event_type='max_positions_limit',
                severity='warning',
                ticker=ticker,
                current_value=current_positions,
                limit_value=max_positions,
                message=f"Cannot open new position: {current_positions}/{max_positions} positions"
            )
        
        # 4. 종목당 최대 비중 확인
        max_ticker_weight = self.position_limits.get('max_ticker_weight', 0.3)
        ticker_weight = order_amount / self.account_balance
        
        if ticker_weight > max_ticker_weight:
            reasons.append(f"Ticker weight {ticker_weight:.1%} exceeds {max_ticker_weight:.1%}")
            
            self._log_risk_event(
                event_type='ticker_weight_limit',
                severity='warning',
                ticker=ticker,
                current_value=ticker_weight,
                limit_value=max_ticker_weight,
                message=f"Order amount ₩{order_amount:,.0f} exceeds ticker weight limit"
            )
        
        # 5. 총 노출 확인
        max_exposure = self.position_limits.get('max_total_exposure', 0.8)
        current_exposure = self._calculate_current_exposure()
        new_exposure = (current_exposure * self.account_balance + order_amount) / self.account_balance
        
        if new_exposure > max_exposure:
            reasons.append(f"Total exposure {new_exposure:.1%} exceeds {max_exposure:.1%}")
            
            self._log_risk_event(
                event_type='total_exposure_limit',
                severity='warning',
                ticker=ticker,
                current_value=new_exposure,
                limit_value=max_exposure,
                message=f"New exposure {new_exposure:.1%} exceeds limit"
            )
        
        can_open = len(reasons) == 0
        
        if not can_open:
            logger.warning(
                "cannot_open_position",
                extra={
                    "ticker": ticker,
                    "order_amount": order_amount,
                    "reasons": reasons
                }
            )
        
        return RiskLimitStatus(
            can_open_new_position=can_open,
            can_increase_position=can_open,
            reasons=reasons
        )
    
    def update_daily_pnl(
        self,
        ticker: str,
        realized_pnl: float,
        is_win: bool
    ):
        """
        일일 손익 업데이트
        
        Args:
            ticker: 종목
            realized_pnl: 실현 손익
            is_win: 승리 여부
        """
        today = date.today().isoformat()
        
        # 종목별 PnL 업데이트
        ticker_pnl = self.db.get_or_create_daily_pnl(today, ticker)
        
        ticker_pnl.realized_pnl += realized_pnl
        ticker_pnl.total_pnl = ticker_pnl.realized_pnl + ticker_pnl.unrealized_pnl
        ticker_pnl.num_trades += 1
        
        if is_win:
            ticker_pnl.num_wins += 1
            ticker_pnl.consecutive_losses = 0
        else:
            ticker_pnl.num_losses += 1
            ticker_pnl.consecutive_losses += 1
        
        self.db.update_daily_pnl(ticker_pnl)
        
        # 계좌 전체 PnL 업데이트
        account_pnl = self.db.get_or_create_daily_pnl(today, None)
        
        account_pnl.realized_pnl += realized_pnl
        account_pnl.total_pnl = account_pnl.realized_pnl + account_pnl.unrealized_pnl
        account_pnl.num_trades += 1
        
        if is_win:
            account_pnl.num_wins += 1
            account_pnl.consecutive_losses = 0
        else:
            account_pnl.num_losses += 1
            account_pnl.consecutive_losses += 1
        
        self.db.update_daily_pnl(account_pnl)
        
        logger.info(
            "daily_pnl_updated",
            extra={
                "ticker": ticker,
                "realized_pnl": realized_pnl,
                "is_win": is_win,
                "account_total_pnl": account_pnl.total_pnl,
                "consecutive_losses": account_pnl.consecutive_losses
            }
        )
        
        # 리스크 제한 확인
        self._check_risk_limits_after_trade(ticker, account_pnl)
    
    def _check_daily_loss_limit(self) -> bool:
        """일일 손실 제한 도달 확인"""
        if not self.daily_loss_config.get('enabled', True):
            return False
        
        today = date.today().isoformat()
        account_pnl = self.db.get_or_create_daily_pnl(today, None)
        
        # 이미 제한에 도달했으면 True
        if account_pnl.daily_loss_limit_hit:
            return True
        
        # 손실 제한 계산
        if self.daily_loss_config.get('use_pct', True):
            limit = -self.account_balance * self.daily_loss_config.get('limit_pct', 0.05)
        else:
            limit = -self.daily_loss_config.get('limit_krw', 100000)
        
        # 제한 도달 확인
        if account_pnl.total_pnl <= limit:
            return True
        
        return False
    
    def _check_consecutive_loss(self) -> bool:
        """연속 손실 제한 도달 확인"""
        if not self.consecutive_loss_config.get('enabled', True):
            return False
        
        today = date.today().isoformat()
        account_pnl = self.db.get_or_create_daily_pnl(today, None)
        
        max_consecutive = self.consecutive_loss_config.get('max_consecutive', 3)
        
        if account_pnl.consecutive_losses >= max_consecutive:
            return True
        
        return False
    
    def _check_risk_limits_after_trade(self, ticker: str, account_pnl):
        """거래 후 리스크 제한 확인"""
        today = date.today().isoformat()
        
        # 1. 일일 손실 제한 확인
        if self.daily_loss_config.get('enabled', True):
            if self.daily_loss_config.get('use_pct', True):
                limit = -self.account_balance * self.daily_loss_config.get('limit_pct', 0.05)
            else:
                limit = -self.daily_loss_config.get('limit_krw', 100000)
            
            if account_pnl.total_pnl <= limit and not account_pnl.daily_loss_limit_hit:
                # 일일 손실 제한 도달!
                logger.critical(
                    "daily_loss_limit_reached",
                    extra={
                        "total_pnl": account_pnl.total_pnl,
                        "limit": limit,
                        "date": today
                    }
                )
                
                # 제한 도달 표시
                account_pnl.daily_loss_limit_hit = 1
                self.db.update_daily_pnl(account_pnl)
                
                # 안전모드 활성화
                self.db.set_safety_state(
                    'safe_mode',
                    'active',
                    f"Daily loss limit reached: ₩{account_pnl.total_pnl:,.0f} / ₩{limit:,.0f}"
                )
                
                # 미체결 주문 취소
                if self.daily_loss_config.get('cancel_unfilled_on_breach', True):
                    self._cancel_all_unfilled_orders("Daily loss limit reached")
                
                # 리스크 이벤트 로그
                self._log_risk_event(
                    event_type='daily_loss_limit',
                    severity='critical',
                    ticker=None,
                    current_value=account_pnl.total_pnl,
                    limit_value=limit,
                    message=f"Daily loss limit reached: ₩{account_pnl.total_pnl:,.0f}",
                    actions_taken=json.dumps({
                        "safe_mode_activated": True,
                        "unfilled_orders_cancelled": self.daily_loss_config.get('cancel_unfilled_on_breach', True)
                    })
                )
                
                print("\n" + "="*80)
                print("🚨 CRITICAL: DAILY LOSS LIMIT REACHED")
                print("="*80)
                print(f"Date:         {today}")
                print(f"Total P/L:    ₩{account_pnl.total_pnl:,.0f}")
                print(f"Limit:        ₩{limit:,.0f}")
                print(f"")
                print(f"🛡️  Safe mode activated")
                print(f"❌  No new orders will be placed")
                if self.daily_loss_config.get('cancel_unfilled_on_breach', True):
                    print(f"🚫  All unfilled orders cancelled")
                print("="*80 + "\n")
        
        # 2. 연속 손실 제한 확인
        if self.consecutive_loss_config.get('enabled', True):
            max_consecutive = self.consecutive_loss_config.get('max_consecutive', 3)
            
            if account_pnl.consecutive_losses >= max_consecutive:
                logger.critical(
                    "consecutive_loss_limit_reached",
                    extra={
                        "consecutive_losses": account_pnl.consecutive_losses,
                        "max_consecutive": max_consecutive
                    }
                )
                
                # 전략 중지
                if self.consecutive_loss_config.get('stop_strategy_on_breach', True):
                    self.db.set_safety_state(
                        'strategy_stopped',
                        'active',
                        f"Consecutive loss limit: {account_pnl.consecutive_losses} losses"
                    )
                
                # 리스크 이벤트 로그
                self._log_risk_event(
                    event_type='consecutive_loss_limit',
                    severity='critical',
                    ticker=ticker,
                    current_value=account_pnl.consecutive_losses,
                    limit_value=max_consecutive,
                    message=f"{account_pnl.consecutive_losses} consecutive losses",
                    actions_taken=json.dumps({
                        "strategy_stopped": True
                    })
                )
                
                print("\n" + "="*80)
                print("🚨 CRITICAL: CONSECUTIVE LOSS LIMIT REACHED")
                print("="*80)
                print(f"Consecutive Losses: {account_pnl.consecutive_losses}")
                print(f"Limit:              {max_consecutive}")
                print(f"")
                print(f"⏸️  Strategy stopped")
                print("="*80 + "\n")
    
    def _calculate_current_exposure(self) -> float:
        """현재 총 노출 계산 (비율)"""
        positions = self.db.get_active_positions()
        
        total_value = sum(
            pos.amount * pos.current_price 
            for pos in positions 
            if pos.current_price > 0
        )
        
        return total_value / self.account_balance if self.account_balance > 0 else 0
    
    def _cancel_all_unfilled_orders(self, reason: str):
        """모든 미체결 주문 취소"""
        # Entry orders
        unfilled_entry = self.db.get_entry_orders(state='submitted')
        
        for order in unfilled_entry:
            if order.order_uuid:
                logger.info(
                    "cancelling_unfilled_order",
                    extra={
                        "order_uuid": order.order_uuid,
                        "reason": reason
                    }
                )
                
                result = self.api.cancel_order(order.order_uuid)
                
                if result and not result.get('error'):
                    self.db.update_order_cancelled(order.id, reason)
        
        # Exit orders
        unfilled_exit = self.db.get_unfilled_exit_orders()
        
        for order in unfilled_exit:
            if order.order_uuid:
                logger.info(
                    "cancelling_unfilled_exit_order",
                    extra={
                        "order_uuid": order.order_uuid,
                        "reason": reason
                    }
                )
                
                result = self.api.cancel_order(order.order_uuid)
                
                if result and not result.get('error'):
                    self.db.update_exit_order_cancelled(order.order_uuid, reason)
    
    def _log_risk_event(
        self,
        event_type: str,
        severity: str,
        ticker: Optional[str],
        current_value: float,
        limit_value: float,
        message: str,
        actions_taken: Optional[str] = None
    ):
        """리스크 이벤트 로그"""
        self.db.add_risk_event(
            event_type=event_type,
            severity=severity,
            ticker=ticker,
            current_value=current_value,
            limit_value=limit_value,
            message=message,
            actions_taken=actions_taken
        )
        
        logger.warning(
            f"risk_event_{event_type}",
            extra={
                "severity": severity,
                "ticker": ticker,
                "current_value": current_value,
                "limit_value": limit_value,
                "message": message
            }
        )
    
    def get_risk_summary(self) -> Dict[str, Any]:
        """리스크 상태 요약"""
        today = date.today().isoformat()
        account_pnl = self.db.get_or_create_daily_pnl(today, None)
        
        # 일일 손실 제한
        if self.daily_loss_config.get('use_pct', True):
            daily_loss_limit = -self.account_balance * self.daily_loss_config.get('limit_pct', 0.05)
        else:
            daily_loss_limit = -self.daily_loss_config.get('limit_krw', 100000)
        
        daily_loss_used_pct = (account_pnl.total_pnl / daily_loss_limit) if daily_loss_limit != 0 else 0
        
        # 포지션 제한
        active_positions = self.db.get_active_positions()
        max_positions = self.position_limits.get('max_positions', 5)
        
        # 총 노출
        current_exposure = self._calculate_current_exposure()
        max_exposure = self.position_limits.get('max_total_exposure', 0.8)
        
        return {
            "date": today,
            "daily_pnl": {
                "total_pnl": account_pnl.total_pnl,
                "limit": daily_loss_limit,
                "used_pct": daily_loss_used_pct,
                "limit_reached": account_pnl.daily_loss_limit_hit == 1
            },
            "consecutive_losses": {
                "current": account_pnl.consecutive_losses,
                "limit": self.consecutive_loss_config.get('max_consecutive', 3),
                "limit_reached": account_pnl.consecutive_losses >= self.consecutive_loss_config.get('max_consecutive', 3)
            },
            "positions": {
                "current": len(active_positions),
                "max": max_positions,
                "tickers": [pos.ticker for pos in active_positions]
            },
            "exposure": {
                "current_pct": current_exposure,
                "max_pct": max_exposure,
                "used_pct": current_exposure / max_exposure if max_exposure > 0 else 0
            },
            "trades_today": {
                "total": account_pnl.num_trades,
                "wins": account_pnl.num_wins,
                "losses": account_pnl.num_losses,
                "win_rate": account_pnl.num_wins / account_pnl.num_trades if account_pnl.num_trades > 0 else 0
            }
        }


def format_risk_summary(summary: Dict[str, Any]) -> str:
    """리스크 요약을 포맷팅"""
    lines = [
        "\n" + "="*80,
        "RISK MANAGEMENT SUMMARY",
        "="*80,
        f"Date: {summary['date']}",
        ""
    ]
    
    # Daily P/L
    daily = summary['daily_pnl']
    lines.append("📊 Daily P/L:")
    lines.append(f"   Total P/L:     ₩{daily['total_pnl']:,.0f}")
    lines.append(f"   Limit:         ₩{daily['limit']:,.0f}")
    lines.append(f"   Used:          {daily['used_pct']:.1%}")
    
    if daily['limit_reached']:
        lines.append(f"   Status:        🚨 LIMIT REACHED")
    else:
        lines.append(f"   Status:        ✅ OK")
    
    # Consecutive Losses
    consecutive = summary['consecutive_losses']
    lines.append("\n🎲 Consecutive Losses:")
    lines.append(f"   Current:       {consecutive['current']}")
    lines.append(f"   Limit:         {consecutive['limit']}")
    
    if consecutive['limit_reached']:
        lines.append(f"   Status:        🚨 LIMIT REACHED")
    else:
        lines.append(f"   Status:        ✅ OK")
    
    # Positions
    positions = summary['positions']
    lines.append("\n💼 Positions:")
    lines.append(f"   Current:       {positions['current']}")
    lines.append(f"   Max:           {positions['max']}")
    
    if positions['tickers']:
        lines.append(f"   Tickers:       {', '.join(positions['tickers'])}")
    
    if positions['current'] >= positions['max']:
        lines.append(f"   Status:        ⚠️  AT LIMIT")
    else:
        lines.append(f"   Status:        ✅ OK")
    
    # Exposure
    exposure = summary['exposure']
    lines.append("\n📈 Exposure:")
    lines.append(f"   Current:       {exposure['current_pct']:.1%}")
    lines.append(f"   Max:           {exposure['max_pct']:.1%}")
    lines.append(f"   Used:          {exposure['used_pct']:.1%}")
    
    if exposure['current_pct'] >= exposure['max_pct']:
        lines.append(f"   Status:        ⚠️  AT LIMIT")
    else:
        lines.append(f"   Status:        ✅ OK")
    
    # Trades
    trades = summary['trades_today']
    lines.append("\n📝 Trades Today:")
    lines.append(f"   Total:         {trades['total']}")
    lines.append(f"   Wins:          {trades['wins']}")
    lines.append(f"   Losses:        {trades['losses']}")
    lines.append(f"   Win Rate:      {trades['win_rate']:.1%}")
    
    lines.append("\n" + "="*80)
    
    return "\n".join(lines)

