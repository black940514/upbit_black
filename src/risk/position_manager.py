"""
Position Manager

포지션 자동 손절/익절/트레일링 관리
"""
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
import pandas as pd
from ..order.upbit_private_api import UpbitPrivateAPI
from ..storage.database import Database
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


@dataclass
class ExitSignal:
    """청산 신호"""
    position_id: int
    ticker: str
    signal_type: str  # 'stop_loss', 'take_profit', 'trailing_stop'
    reason: str
    current_price: float
    exit_price: float
    profit_loss_pct: float
    should_exit: bool
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "position_id": self.position_id,
            "ticker": self.ticker,
            "signal_type": self.signal_type,
            "reason": self.reason,
            "current_price": self.current_price,
            "exit_price": self.exit_price,
            "profit_loss_pct": self.profit_loss_pct,
            "should_exit": self.should_exit
        }


class PositionManager:
    """
    포지션 자동 관리
    
    기능:
    1. 손절: SwingLow 이탈 또는 -X%
    2. 익절: 목표가(+Y%) 또는 피보 확장(1.272/1.618)
    3. 트레일링: 최고가 기준 -T%
    4. 청산 중복 방지
    5. 주문 실패 시 재시도
    6. 미체결 관리
    """
    
    def __init__(
        self,
        api: UpbitPrivateAPI,
        db: Database,
        config: Dict[str, Any]
    ):
        """
        Args:
            api: UpbitPrivateAPI 인스턴스
            db: Database 인스턴스
            config: 포지션 관리 설정
                {
                    'stop_loss': {
                        'enabled': True,
                        'swing_low_enabled': True,
                        'fixed_pct': 0.03,  # -3%
                        'use_min': True  # swing_low와 fixed 중 최소값 사용
                    },
                    'take_profit': {
                        'enabled': True,
                        'target_pct': 0.05,  # +5%
                        'fib_extension_enabled': True,
                        'fib_levels': [1.272, 1.618]
                    },
                    'trailing_stop': {
                        'enabled': True,
                        'trail_pct': 0.02,  # 최고가 대비 -2%
                        'activation_pct': 0.03  # +3% 이상 수익시 활성화
                    },
                    'exit_retry': {
                        'max_retries': 3,
                        'retry_delay_seconds': 10
                    },
                    'unfilled_timeout_minutes': 5
                }
        """
        self.api = api
        self.db = db
        self.config = config
        
        self.stop_loss_config = config.get('stop_loss', {})
        self.take_profit_config = config.get('take_profit', {})
        self.trailing_config = config.get('trailing_stop', {})
        self.retry_config = config.get('exit_retry', {})
        
        logger.info(
            "position_manager_initialized",
            extra={
                "stop_loss_enabled": self.stop_loss_config.get('enabled', True),
                "take_profit_enabled": self.take_profit_config.get('enabled', True),
                "trailing_enabled": self.trailing_config.get('enabled', True)
            }
        )
    
    def monitor_positions(self, current_prices: Dict[str, float]) -> List[ExitSignal]:
        """
        활성 포지션 모니터링
        
        Args:
            current_prices: {ticker: price}
            
        Returns:
            청산 신호 리스트
        """
        signals = []
        
        # 활성 포지션 조회
        positions = self.db.get_active_positions()
        
        for position in positions:
            ticker = position.ticker
            current_price = current_prices.get(ticker)
            
            if current_price is None:
                logger.warning(
                    "price_not_available",
                    extra={"ticker": ticker, "position_id": position.id}
                )
                continue
            
            # 포지션 상태 업데이트
            self._update_position_state(position, current_price)
            
            # 청산 신호 확인
            signal = self.check_exit_signal(position, current_price)
            
            if signal and signal.should_exit:
                signals.append(signal)
                
                logger.info(
                    "exit_signal_generated",
                    extra=signal.to_dict()
                )
        
        return signals
    
    def check_exit_signal(
        self,
        position,
        current_price: float
    ) -> Optional[ExitSignal]:
        """
        청산 신호 확인
        
        Args:
            position: Position 객체
            current_price: 현재가
            
        Returns:
            ExitSignal or None
        """
        # 이미 청산 주문이 발행되었는지 확인
        if self.db.has_exit_order(position.id):
            return None
        
        ticker = position.ticker
        entry_price = position.avg_buy_price
        profit_loss_pct = (current_price - entry_price) / entry_price
        
        # 1. 손절 확인
        if self.stop_loss_config.get('enabled', True):
            stop_loss_signal = self._check_stop_loss(
                position, current_price, profit_loss_pct
            )
            if stop_loss_signal:
                return stop_loss_signal
        
        # 2. 익절 확인
        if self.take_profit_config.get('enabled', True):
            take_profit_signal = self._check_take_profit(
                position, current_price, profit_loss_pct
            )
            if take_profit_signal:
                return take_profit_signal
        
        # 3. 트레일링 스톱 확인
        if self.trailing_config.get('enabled', True):
            trailing_signal = self._check_trailing_stop(
                position, current_price, profit_loss_pct
            )
            if trailing_signal:
                return trailing_signal
        
        return None
    
    def _check_stop_loss(
        self,
        position,
        current_price: float,
        profit_loss_pct: float
    ) -> Optional[ExitSignal]:
        """손절 확인"""
        stop_prices = []
        reasons = []
        
        # SwingLow 이탈 확인
        if self.stop_loss_config.get('swing_low_enabled', True):
            if position.swing_low and position.swing_low > 0:
                if current_price <= position.swing_low:
                    stop_prices.append(position.swing_low)
                    reasons.append(f"SwingLow breach (₩{position.swing_low:,.0f})")
        
        # 고정 손절 비율 확인
        fixed_pct = self.stop_loss_config.get('fixed_pct', 0.03)
        if profit_loss_pct <= -fixed_pct:
            fixed_stop = position.avg_buy_price * (1 - fixed_pct)
            stop_prices.append(fixed_stop)
            reasons.append(f"Fixed stop -{fixed_pct*100:.1f}%")
        
        if not stop_prices:
            return None
        
        # use_min이면 최소값 사용
        if self.stop_loss_config.get('use_min', True):
            stop_price = min(stop_prices)
        else:
            stop_price = stop_prices[0]
        
        return ExitSignal(
            position_id=position.id,
            ticker=position.ticker,
            signal_type='stop_loss',
            reason=', '.join(reasons),
            current_price=current_price,
            exit_price=stop_price,
            profit_loss_pct=profit_loss_pct,
            should_exit=True
        )
    
    def _check_take_profit(
        self,
        position,
        current_price: float,
        profit_loss_pct: float
    ) -> Optional[ExitSignal]:
        """익절 확인"""
        take_profit_prices = []
        reasons = []
        
        # 목표 수익률 확인
        target_pct = self.take_profit_config.get('target_pct', 0.05)
        if profit_loss_pct >= target_pct:
            target_price = position.avg_buy_price * (1 + target_pct)
            take_profit_prices.append(target_price)
            reasons.append(f"Target +{target_pct*100:.1f}%")
        
        # 피보나치 확장 확인
        if self.take_profit_config.get('fib_extension_enabled', True):
            if position.swing_low and position.swing_high:
                fib_levels = self.take_profit_config.get('fib_levels', [1.272, 1.618])
                
                for level in fib_levels:
                    fib_price = self._calculate_fib_extension(
                        position.swing_low,
                        position.swing_high,
                        level
                    )
                    
                    if current_price >= fib_price:
                        take_profit_prices.append(fib_price)
                        reasons.append(f"Fib {level} (₩{fib_price:,.0f})")
        
        if not take_profit_prices:
            return None
        
        # 첫 번째 익절 레벨 사용
        take_profit_price = take_profit_prices[0]
        
        return ExitSignal(
            position_id=position.id,
            ticker=position.ticker,
            signal_type='take_profit',
            reason=', '.join(reasons),
            current_price=current_price,
            exit_price=take_profit_price,
            profit_loss_pct=profit_loss_pct,
            should_exit=True
        )
    
    def _check_trailing_stop(
        self,
        position,
        current_price: float,
        profit_loss_pct: float
    ) -> Optional[ExitSignal]:
        """트레일링 스톱 확인"""
        # 활성화 조건 확인
        activation_pct = self.trailing_config.get('activation_pct', 0.03)
        if profit_loss_pct < activation_pct:
            return None
        
        # 최고가 대비 하락률 확인
        if not position.peak_price or position.peak_price <= 0:
            return None
        
        trail_pct = self.trailing_config.get('trail_pct', 0.02)
        drawdown_from_peak = (position.peak_price - current_price) / position.peak_price
        
        if drawdown_from_peak >= trail_pct:
            trailing_stop_price = position.peak_price * (1 - trail_pct)
            
            return ExitSignal(
                position_id=position.id,
                ticker=position.ticker,
                signal_type='trailing_stop',
                reason=f"Peak ₩{position.peak_price:,.0f} → -{drawdown_from_peak*100:.1f}%",
                current_price=current_price,
                exit_price=trailing_stop_price,
                profit_loss_pct=profit_loss_pct,
                should_exit=True
            )
        
        return None
    
    def execute_exit(self, signal: ExitSignal) -> Dict[str, Any]:
        """
        청산 실행
        
        Args:
            signal: ExitSignal
            
        Returns:
            실행 결과
        """
        position = self.db.get_position_by_id(signal.position_id)
        
        if not position:
            logger.error("position_not_found", extra={"position_id": signal.position_id})
            return {"success": False, "error": "Position not found"}
        
        # 중복 청산 방지
        if self.db.has_exit_order(position.id):
            logger.warning("exit_order_already_exists", extra={"position_id": position.id})
            return {"success": False, "error": "Exit order already exists"}
        
        logger.info(
            "executing_exit",
            extra={
                "position_id": position.id,
                "ticker": position.ticker,
                "signal_type": signal.signal_type,
                "reason": signal.reason
            }
        )
        
        print(f"\n{'='*80}")
        print(f"🚨 EXIT SIGNAL: {signal.signal_type.upper()}")
        print(f"{'='*80}")
        print(f"Ticker:      {signal.ticker}")
        print(f"Reason:      {signal.reason}")
        print(f"Entry:       ₩{position.avg_buy_price:,.0f}")
        print(f"Current:     ₩{signal.current_price:,.0f}")
        print(f"P/L:         {signal.profit_loss_pct:+.2%}")
        print(f"Amount:      {position.amount}")
        print(f"{'='*80}\n")
        
        # 재시도 로직
        max_retries = self.retry_config.get('max_retries', 3)
        retry_delay = self.retry_config.get('retry_delay_seconds', 10)
        
        for attempt in range(max_retries):
            if attempt > 0:
                logger.info("retrying_exit", extra={"attempt": attempt + 1})
                print(f"⏳ Retry #{attempt + 1}...")
                import time
                time.sleep(retry_delay)
            
            result = self._place_exit_order(position, signal)
            
            if result['success']:
                # DB에 청산 주문 기록
                self.db.add_exit_order(
                    position_id=position.id,
                    ticker=position.ticker,
                    signal_type=signal.signal_type,
                    order_uuid=result.get('order_uuid'),
                    amount=position.amount,
                    exit_price=signal.current_price,
                    reason=signal.reason
                )
                
                logger.info(
                    "exit_order_placed",
                    extra={
                        "position_id": position.id,
                        "order_uuid": result.get('order_uuid')
                    }
                )
                
                print(f"✅ Exit order placed: {result.get('order_uuid', 'DRY_RUN')}\n")
                
                return result
        
        # 재시도 실패
        logger.error("exit_order_failed_after_retries", extra={"position_id": position.id})
        
        # 안전모드 활성화
        self.db.set_safety_state(
            'safe_mode',
            'active',
            f"Failed to place exit order for position {position.id} after {max_retries} retries"
        )
        
        print(f"❌ Exit order failed after {max_retries} retries")
        print(f"🛡️  Safe mode activated\n")
        
        return {"success": False, "error": "Max retries exceeded"}
    
    def _place_exit_order(
        self,
        position,
        signal: ExitSignal
    ) -> Dict[str, Any]:
        """청산 주문 발행"""
        ticker = position.ticker
        amount = position.amount
        
        try:
            # 시장가 매도
            result = self.api.create_market_sell(ticker, amount)
            
            if result and not result.get('error'):
                return {
                    "success": True,
                    "order_uuid": result.get('uuid'),
                    "ticker": ticker,
                    "amount": amount,
                    "type": "market_sell"
                }
            else:
                error_msg = result.get('error', {}).get('message', 'Unknown error') if result else 'No response'
                logger.error("exit_order_failed", extra={"error": error_msg})
                return {"success": False, "error": error_msg}
                
        except Exception as e:
            logger.error("exit_order_exception", extra={"error": str(e)}, exc_info=True)
            return {"success": False, "error": str(e)}
    
    def check_unfilled_exits(self):
        """미체결 청산 주문 확인 및 처리"""
        unfilled_orders = self.db.get_unfilled_exit_orders()
        
        if not unfilled_orders:
            return
        
        timeout_minutes = self.config.get('unfilled_timeout_minutes', 5)
        now = datetime.utcnow()
        
        for order in unfilled_orders:
            if not order.order_uuid:
                continue
            
            # 타임아웃 확인
            age = now - order.issued_at
            if age < timedelta(minutes=timeout_minutes):
                continue
            
            # 주문 상태 조회
            order_info = self.api.get_order(order.order_uuid)
            
            if not order_info or order_info.get('error'):
                logger.warning(
                    "failed_to_fetch_exit_order_status",
                    extra={"order_uuid": order.order_uuid}
                )
                continue
            
            state = order_info.get('state')
            
            if state == 'done':
                # 체결 완료
                executed_volume = float(order_info.get('executed_volume', 0))
                avg_price = float(order_info.get('avg_price', 0))
                
                self.db.update_exit_order_filled(
                    order.order_uuid,
                    executed_volume,
                    avg_price
                )
                
                # 포지션 종료
                self.db.close_position(order.position_id)
                
                logger.info(
                    "exit_order_filled",
                    extra={
                        "order_uuid": order.order_uuid,
                        "position_id": order.position_id
                    }
                )
                
            elif state in ['wait', 'watch']:
                # 아직 미체결 - 취소하고 재발행
                logger.info(
                    "cancelling_unfilled_exit",
                    extra={
                        "order_uuid": order.order_uuid,
                        "age_minutes": age.total_seconds() / 60
                    }
                )
                
                cancel_result = self.api.cancel_order(order.order_uuid)
                
                if cancel_result and not cancel_result.get('error'):
                    self.db.update_exit_order_cancelled(
                        order.order_uuid,
                        "Timeout - unfilled"
                    )
                    
                    # 재발행
                    position = self.db.get_position_by_id(order.position_id)
                    if position:
                        # 현재가 조회 필요
                        from ..data.upbit_client import UpbitClient
                        client = UpbitClient()
                        current_price = client.get_current_price(position.ticker)
                        
                        if current_price:
                            signal = ExitSignal(
                                position_id=position.id,
                                ticker=position.ticker,
                                signal_type=order.signal_type,
                                reason="Retry after timeout",
                                current_price=current_price,
                                exit_price=current_price,
                                profit_loss_pct=0,
                                should_exit=True
                            )
                            
                            self.execute_exit(signal)
    
    def _update_position_state(self, position, current_price: float):
        """포지션 상태 업데이트 (최고가 등)"""
        updated = False
        
        # 최고가 업데이트
        if not position.peak_price or current_price > position.peak_price:
            self.db.update_position_peak(position.id, current_price)
            updated = True
        
        # 현재가 업데이트
        if position.current_price != current_price:
            self.db.update_position_current_price(position.id, current_price)
            updated = True
        
        if updated:
            logger.debug(
                "position_state_updated",
                extra={
                    "position_id": position.id,
                    "current_price": current_price,
                    "peak_price": position.peak_price
                }
            )
    
    def _calculate_fib_extension(
        self,
        swing_low: float,
        swing_high: float,
        level: float
    ) -> float:
        """
        피보나치 확장 계산
        
        Args:
            swing_low: 스윙 로우
            swing_high: 스윙 하이
            level: 확장 레벨 (1.272, 1.618 등)
            
        Returns:
            확장 가격
        """
        swing_range = swing_high - swing_low
        extension_price = swing_high + (swing_range * (level - 1.0))
        return extension_price


def format_exit_signal(signal: ExitSignal) -> str:
    """청산 신호를 문자열로 포맷"""
    lines = [
        f"\n{'='*80}",
        f"🚨 EXIT SIGNAL: {signal.signal_type.upper()}",
        f"{'='*80}",
        f"Ticker:      {signal.ticker}",
        f"Reason:      {signal.reason}",
        f"Current:     ₩{signal.current_price:,.0f}",
        f"Exit Price:  ₩{signal.exit_price:,.0f}",
        f"P/L:         {signal.profit_loss_pct:+.2%}",
        f"Should Exit: {'✅ YES' if signal.should_exit else '❌ NO'}",
        f"{'='*80}\n"
    ]
    return "\n".join(lines)

