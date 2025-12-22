"""
Safe Order Executor with Multiple Safety Mechanisms

Entry trigger 발생시 안전장치가 포함된 주문 실행
"""
import os
import time
from typing import Dict, Any, Optional
from datetime import datetime, timedelta
from pathlib import Path
from ..storage.database import Database
from ..order.upbit_private_api import UpbitPrivateAPI
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class SafetyCheckFailed(Exception):
    """Safety check failed exception"""
    pass


class SafeOrderExecutor:
    """
    안전장치가 포함된 주문 실행기
    
    안전장치:
    1. 중복 주문 방지 (레벨별 1회)
    2. 최소주문금액 체크
    3. 잔고 체크
    4. 주문금액 상한 (전략 1회 최대)
    5. 미체결 타임아웃 취소
    6. Kill switch 파일
    7. 예외 발생시 안전모드
    """
    
    KILL_SWITCH_FILE = "KILL_SWITCH"
    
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
            config: 주문 설정
                {
                    'level_weights': {'382': 0.3, '500': 0.4, '618': 0.3},
                    'min_order_amount': 5000,
                    'max_total_amount': 100000,
                    'unfilled_timeout_minutes': 10,
                    'order_type': 'market'  # or 'limit'
                }
        """
        self.api = api
        self.db = db
        self.config = config
        
        # 설정 로드
        self.level_weights = config.get('level_weights', {
            '382': 0.3,
            '500': 0.4,
            '618': 0.3
        })
        self.min_order_amount = config.get('min_order_amount', 5000)
        self.max_total_amount = config.get('max_total_amount', 100000)
        self.unfilled_timeout = timedelta(minutes=config.get('unfilled_timeout_minutes', 10))
        self.order_type = config.get('order_type', 'market')
        
        logger.info(
            "safe_order_executor_initialized",
            extra={
                "level_weights": self.level_weights,
                "min_order_amount": self.min_order_amount,
                "max_total_amount": self.max_total_amount,
                "order_type": self.order_type
            }
        )
    
    def _check_kill_switch(self) -> None:
        """Kill switch 파일 확인"""
        kill_switch_path = Path(self.KILL_SWITCH_FILE)
        
        if kill_switch_path.exists():
            reason = f"Kill switch file exists: {kill_switch_path}"
            logger.error("kill_switch_activated", extra={"reason": reason})
            
            # Safe mode 활성화
            self.db.set_safety_state('kill_switch', 'active', reason)
            
            raise SafetyCheckFailed(reason)
    
    def _check_safe_mode(self) -> None:
        """Safe mode 활성화 여부 확인"""
        if self.db.is_safe_mode_active():
            reason = "Safe mode is active"
            logger.error("safe_mode_active", extra={"reason": reason})
            raise SafetyCheckFailed(reason)
    
    def _check_duplicate_order(self, run_id: str, fib_level: str) -> None:
        """중복 주문 방지"""
        if self.db.has_order_for_level(run_id, fib_level):
            reason = f"Order already exists for {run_id} level {fib_level}"
            logger.warning("duplicate_order_prevented", extra={"reason": reason})
            raise SafetyCheckFailed(reason)
    
    def _check_balance(self, required_amount: float) -> None:
        """잔고 체크"""
        # Get KRW balance
        accounts = self.api.get_account_info()
        
        if not accounts or self.api.dry_run:
            # Dry-run mode or error
            logger.info("balance_check_skipped", extra={"dry_run": self.api.dry_run})
            return
        
        krw_balance = 0.0
        for acc in accounts:
            if acc.get('currency') == 'KRW':
                krw_balance = float(acc.get('balance', 0))
                break
        
        if krw_balance < required_amount:
            reason = f"Insufficient balance: {krw_balance} < {required_amount}"
            logger.error("insufficient_balance", extra={
                "balance": krw_balance,
                "required": required_amount
            })
            raise SafetyCheckFailed(reason)
    
    def _check_min_order_amount(self, amount: float) -> None:
        """최소주문금액 체크"""
        if amount < self.min_order_amount:
            reason = f"Order amount below minimum: {amount} < {self.min_order_amount}"
            logger.warning("min_order_amount_failed", extra={"amount": amount})
            raise SafetyCheckFailed(reason)
    
    def _check_total_amount_limit(self, run_id: str, new_amount: float) -> None:
        """전략 1회 최대 주문금액 체크"""
        # Get existing orders for this run_id
        existing_orders = self.db.get_entry_orders(run_id=run_id)
        
        total_amount = sum(
            order.amount for order in existing_orders
            if order.state in ['submitted', 'filled']
        )
        
        total_amount += new_amount
        
        if total_amount > self.max_total_amount:
            reason = f"Total amount exceeds limit: {total_amount} > {self.max_total_amount}"
            logger.error("total_amount_limit_exceeded", extra={
                "total": total_amount,
                "limit": self.max_total_amount
            })
            raise SafetyCheckFailed(reason)
    
    def execute_entry_order(
        self,
        run_id: str,
        ticker: str,
        fib_level: str,
        level_price: float
    ) -> Optional[Dict[str, Any]]:
        """
        Entry trigger 발생시 주문 실행
        
        Args:
            run_id: FibonacciLevel의 run_id
            ticker: 종목 코드
            fib_level: 피보나치 레벨 ('382', '500', '618')
            level_price: 레벨 가격
        
        Returns:
            주문 결과 또는 None
        """
        try:
            # 1. Kill switch 확인
            self._check_kill_switch()
            
            # 2. Safe mode 확인
            self._check_safe_mode()
            
            # 3. 중복 주문 방지
            self._check_duplicate_order(run_id, fib_level)
            
            # 4. 주문 금액 계산
            weight = self.level_weights.get(fib_level, 0)
            if weight == 0:
                logger.warning("zero_weight_for_level", extra={"level": fib_level})
                return None
            
            order_amount = self.max_total_amount * weight
            
            # 5. 최소주문금액 체크
            self._check_min_order_amount(order_amount)
            
            # 6. 총 주문금액 상한 체크
            self._check_total_amount_limit(run_id, order_amount)
            
            # 7. 잔고 체크
            self._check_balance(order_amount)
            
            # 8. DB에 주문 레코드 생성
            order_record = self.db.create_entry_order(
                run_id=run_id,
                ticker=ticker,
                fib_level=fib_level,
                order_type=self.order_type,
                side='bid',
                price=level_price if self.order_type == 'limit' else None,
                volume=None,  # Will be calculated by exchange
                amount=order_amount
            )
            
            logger.info(
                "order_record_created",
                extra={
                    "order_id": order_record.id,
                    "run_id": run_id,
                    "level": fib_level,
                    "amount": order_amount
                }
            )
            
            # 9. API 주문 실행
            if self.order_type == 'market':
                result = self.api.create_market_buy_order(
                    market=ticker,
                    price=order_amount
                )
            else:  # limit
                # Calculate volume from amount and price
                volume = order_amount / level_price
                result = self.api.create_limit_buy_order(
                    market=ticker,
                    price=level_price,
                    volume=volume
                )
            
            if not result:
                raise Exception("API returned None")
            
            # Check for error in result
            if result.get('error'):
                error_msg = result.get('message', 'Unknown error')
                self.db.update_order_failed(order_record.id, error_msg)
                raise Exception(error_msg)
            
            # 10. 주문 성공 - DB 업데이트
            order_uuid = result.get('uuid')
            
            if order_uuid:
                self.db.update_order_submitted(
                    order_id=order_record.id,
                    order_uuid=order_uuid,
                    submitted_at=datetime.utcnow()
                )
            
            logger.info(
                "entry_order_executed",
                extra={
                    "order_id": order_record.id,
                    "order_uuid": order_uuid,
                    "ticker": ticker,
                    "level": fib_level,
                    "amount": order_amount,
                    "type": self.order_type
                }
            )
            
            return {
                "success": True,
                "order_id": order_record.id,
                "order_uuid": order_uuid,
                "amount": order_amount,
                "level": fib_level
            }
            
        except SafetyCheckFailed as e:
            logger.warning("safety_check_failed", extra={"reason": str(e)})
            return {
                "success": False,
                "reason": str(e),
                "safety_check_failed": True
            }
            
        except Exception as e:
            logger.error(
                "order_execution_failed",
                extra={"error": str(e), "run_id": run_id, "level": fib_level},
                exc_info=True
            )
            
            # Activate safe mode on exception
            self.db.set_safety_state(
                'safe_mode',
                'active',
                f"Exception during order execution: {str(e)}"
            )
            
            return {
                "success": False,
                "reason": str(e),
                "safe_mode_activated": True
            }
    
    def check_and_cancel_unfilled_orders(self) -> int:
        """
        미체결 타임아웃 주문 취소
        
        Returns:
            취소된 주문 수
        """
        cancelled_count = 0
        
        # Get submitted but not filled orders
        submitted_orders = self.db.get_entry_orders(state='submitted')
        
        for order in submitted_orders:
            # Check timeout
            if order.submitted_at and datetime.utcnow() - order.submitted_at > self.unfilled_timeout:
                # Cancel order
                logger.info(
                    "cancelling_unfilled_order",
                    extra={
                        "order_uuid": order.order_uuid,
                        "submitted_at": order.submitted_at.isoformat(),
                        "timeout": self.unfilled_timeout.total_seconds() / 60
                    }
                )
                
                try:
                    result = self.api.cancel_order(order.order_uuid)
                    
                    if result and not result.get('error'):
                        self.db.update_order_cancelled(
                            order.order_uuid,
                            f"Timeout after {self.unfilled_timeout.total_seconds() / 60} minutes"
                        )
                        cancelled_count += 1
                    
                except Exception as e:
                    logger.error(
                        "cancel_order_failed",
                        extra={"order_uuid": order.order_uuid, "error": str(e)}
                    )
        
        return cancelled_count
    
    def update_order_status(self, order_uuid: str) -> bool:
        """
        주문 상태 업데이트
        
        Args:
            order_uuid: 주문 UUID
        
        Returns:
            True if order is filled, False otherwise
        """
        try:
            result = self.api.get_order(order_uuid)
            
            if not result or result.get('error'):
                return False
            
            state = result.get('state')
            filled_volume = float(result.get('executed_volume', 0))
            avg_price = float(result.get('avg_price', 0)) if filled_volume > 0 else 0
            
            self.db.update_order_filled(
                order_uuid=order_uuid,
                filled_volume=filled_volume,
                avg_price=avg_price,
                upbit_state=state
            )
            
            return state == 'done'
            
        except Exception as e:
            logger.error(
                "update_order_status_failed",
                extra={"order_uuid": order_uuid, "error": str(e)}
            )
            return False
    
    def deactivate_safe_mode(self) -> None:
        """Safe mode 비활성화"""
        self.db.set_safety_state('safe_mode', 'inactive', None)
        logger.info("safe_mode_deactivated")
    
    def remove_kill_switch(self) -> None:
        """Kill switch 파일 제거"""
        kill_switch_path = Path(self.KILL_SWITCH_FILE)
        
        if kill_switch_path.exists():
            kill_switch_path.unlink()
            self.db.set_safety_state('kill_switch', 'inactive', None)
            logger.info("kill_switch_removed")


def format_order_result(result: Dict[str, Any]) -> str:
    """주문 결과를 보기 좋게 포맷"""
    if not result.get('success'):
        lines = [
            "="*80,
            "❌ ORDER FAILED",
            "="*80,
            f"Reason: {result.get('reason', 'Unknown')}",
        ]
        
        if result.get('safety_check_failed'):
            lines.append("Type: Safety Check Failed")
        elif result.get('safe_mode_activated'):
            lines.append("⚠️  SAFE MODE ACTIVATED - No new orders will be placed")
        
        lines.append("="*80)
    else:
        lines = [
            "="*80,
            "✅ ORDER EXECUTED",
            "="*80,
            f"Order ID:    {result.get('order_id')}",
            f"Order UUID:  {result.get('order_uuid')}",
            f"Level:       {result.get('level')}%",
            f"Amount:      ₩{result.get('amount', 0):,.0f}",
            "="*80
        ]
    
    return "\n".join(lines)

