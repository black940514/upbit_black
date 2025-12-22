"""
Order and Position Reconciler

프로그램 시작시 업비트 실제 상태와 DB 상태를 동기화
"""
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
from ..order.upbit_private_api import UpbitPrivateAPI
from ..storage.database import Database
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class ReconciliationResult:
    """Reconciliation 결과"""
    
    def __init__(self):
        self.has_discrepancy = False
        self.discrepancies = []
        self.orders_synced = 0
        self.positions_synced = 0
        self.partial_fills = []
        self.safe_mode_triggered = False
        
    def add_discrepancy(self, category: str, description: str, details: Dict[str, Any]):
        """불일치 추가"""
        self.has_discrepancy = True
        self.discrepancies.append({
            "category": category,
            "description": description,
            "details": details,
            "timestamp": datetime.utcnow().isoformat()
        })
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "has_discrepancy": self.has_discrepancy,
            "discrepancies": self.discrepancies,
            "orders_synced": self.orders_synced,
            "positions_synced": self.positions_synced,
            "partial_fills": self.partial_fills,
            "safe_mode_triggered": self.safe_mode_triggered
        }


class OrderReconciler:
    """
    주문/포지션 동기화 및 Reconciliation
    
    기능:
    1. 업비트 미체결 주문 조회 및 DB와 비교
    2. 업비트 보유 수량 조회 및 DB와 비교
    3. 불일치 감지 및 안전모드 활성화
    4. 부분체결 처리
    5. 잔량 취소/유지 정책 적용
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
            config: 동기화 설정
                {
                    'partial_fill_policy': 'cancel' or 'keep',
                    'min_fill_ratio': 0.1,  # 최소 체결 비율 (10%)
                    'activate_safe_mode_on_discrepancy': True,
                    'sync_timeout_seconds': 30
                }
        """
        self.api = api
        self.db = db
        self.config = config
        
        self.partial_fill_policy = config.get('partial_fill_policy', 'cancel')
        self.min_fill_ratio = config.get('min_fill_ratio', 0.1)
        self.activate_safe_mode = config.get('activate_safe_mode_on_discrepancy', True)
        self.sync_timeout = config.get('sync_timeout_seconds', 30)
        
        logger.info(
            "order_reconciler_initialized",
            extra={
                "partial_fill_policy": self.partial_fill_policy,
                "min_fill_ratio": self.min_fill_ratio
            }
        )
    
    def reconcile_orders(self) -> ReconciliationResult:
        """
        주문 상태 동기화
        
        Returns:
            ReconciliationResult 객체
        """
        result = ReconciliationResult()
        
        logger.info("starting_order_reconciliation")
        
        try:
            # 1. 업비트에서 미체결 주문 조회
            upbit_orders = self._fetch_upbit_open_orders()
            
            if upbit_orders is None:
                logger.warning("failed_to_fetch_upbit_orders")
                result.add_discrepancy(
                    "api_error",
                    "Failed to fetch orders from Upbit API",
                    {"api_response": None}
                )
                return result
            
            # 2. DB에서 submitted 상태 주문 조회
            db_orders = self.db.get_entry_orders(state='submitted')
            
            # 3. 주문 매칭 및 동기화
            upbit_order_map = {order.get('uuid'): order for order in upbit_orders}
            db_order_map = {order.order_uuid: order for order in db_orders if order.order_uuid}
            
            # 3.1. DB에는 있지만 업비트에는 없는 주문 (이미 체결/취소됨)
            for uuid, db_order in db_order_map.items():
                if uuid not in upbit_order_map:
                    # 업비트에서 주문 상세 조회
                    order_detail = self.api.get_order(uuid)
                    
                    if order_detail and not order_detail.get('error'):
                        state = order_detail.get('state')
                        executed_volume = float(order_detail.get('executed_volume', 0))
                        avg_price = float(order_detail.get('avg_price', 0)) if executed_volume > 0 else 0
                        
                        # DB 업데이트
                        if state == 'done':
                            self.db.update_order_filled(uuid, executed_volume, avg_price, state)
                            result.orders_synced += 1
                        elif state == 'cancel':
                            self.db.update_order_cancelled(uuid, "Cancelled (reconciliation)")
                            result.orders_synced += 1
                        
                        logger.info(
                            "order_synced",
                            extra={"uuid": uuid, "state": state}
                        )
                    else:
                        # 주문 정보를 가져올 수 없음 - 불일치
                        result.add_discrepancy(
                            "missing_order",
                            "Order in DB but not found in Upbit",
                            {"order_uuid": uuid, "db_state": db_order.state}
                        )
            
            # 3.2. 업비트에는 있지만 DB에는 없는 주문
            for uuid, upbit_order in upbit_order_map.items():
                if uuid not in db_order_map:
                    result.add_discrepancy(
                        "unknown_order",
                        "Order in Upbit but not in DB",
                        {
                            "order_uuid": uuid,
                            "market": upbit_order.get('market'),
                            "state": upbit_order.get('state')
                        }
                    )
            
            # 3.3. 양쪽에 모두 있는 주문 - 부분체결 체크
            for uuid in set(upbit_order_map.keys()) & set(db_order_map.keys()):
                upbit_order = upbit_order_map[uuid]
                db_order = db_order_map[uuid]
                
                executed_volume = float(upbit_order.get('executed_volume', 0))
                remaining_volume = float(upbit_order.get('remaining_volume', 0))
                total_volume = executed_volume + remaining_volume
                
                if executed_volume > 0 and remaining_volume > 0:
                    # 부분체결 상태
                    fill_ratio = executed_volume / total_volume if total_volume > 0 else 0
                    
                    partial_fill_info = {
                        "order_uuid": uuid,
                        "executed_volume": executed_volume,
                        "remaining_volume": remaining_volume,
                        "fill_ratio": fill_ratio,
                        "market": upbit_order.get('market')
                    }
                    
                    result.partial_fills.append(partial_fill_info)
                    
                    logger.info(
                        "partial_fill_detected",
                        extra=partial_fill_info
                    )
                    
                    # 부분체결 정책 적용
                    if self.partial_fill_policy == 'cancel':
                        if fill_ratio < self.min_fill_ratio:
                            # 최소 체결 비율 미달 - 취소
                            logger.info(
                                "cancelling_partial_fill",
                                extra={"uuid": uuid, "fill_ratio": fill_ratio}
                            )
                            
                            cancel_result = self.api.cancel_order(uuid)
                            
                            if cancel_result and not cancel_result.get('error'):
                                self.db.update_order_cancelled(
                                    uuid,
                                    f"Partial fill cancelled (ratio: {fill_ratio:.2%})"
                                )
                    
                    # DB 업데이트
                    avg_price = float(upbit_order.get('avg_price', 0))
                    self.db.update_order_filled(uuid, executed_volume, avg_price, 'wait')
                    result.orders_synced += 1
            
            # 4. 불일치가 있으면 안전모드 활성화
            if result.has_discrepancy and self.activate_safe_mode:
                self.db.set_safety_state(
                    'safe_mode',
                    'active',
                    f"Order reconciliation found {len(result.discrepancies)} discrepancies"
                )
                result.safe_mode_triggered = True
                
                logger.warning(
                    "safe_mode_activated_by_reconciliation",
                    extra={"discrepancies": len(result.discrepancies)}
                )
            
            logger.info(
                "order_reconciliation_complete",
                extra={
                    "synced": result.orders_synced,
                    "discrepancies": len(result.discrepancies),
                    "partial_fills": len(result.partial_fills)
                }
            )
            
        except Exception as e:
            logger.error(
                "order_reconciliation_error",
                extra={"error": str(e)},
                exc_info=True
            )
            
            result.add_discrepancy(
                "reconciliation_error",
                f"Exception during reconciliation: {str(e)}",
                {}
            )
            
            if self.activate_safe_mode:
                self.db.set_safety_state(
                    'safe_mode',
                    'active',
                    f"Error during reconciliation: {str(e)}"
                )
                result.safe_mode_triggered = True
        
        return result
    
    def reconcile_positions(self) -> ReconciliationResult:
        """
        포지션 상태 동기화
        
        Returns:
            ReconciliationResult 객체
        """
        result = ReconciliationResult()
        
        logger.info("starting_position_reconciliation")
        
        try:
            # 1. 업비트에서 잔고 조회
            upbit_accounts = self._fetch_upbit_accounts()
            
            if upbit_accounts is None:
                logger.warning("failed_to_fetch_upbit_accounts")
                result.add_discrepancy(
                    "api_error",
                    "Failed to fetch accounts from Upbit API",
                    {"api_response": None}
                )
                return result
            
            # 2. DB에서 포지션 조회
            db_positions = self.db.get_positions()
            
            # 3. 업비트 잔고를 딕셔너리로 변환
            upbit_balance_map = {}
            for account in upbit_accounts:
                currency = account.get('currency')
                balance = float(account.get('balance', 0))
                locked = float(account.get('locked', 0))
                
                if currency != 'KRW' and (balance > 0 or locked > 0):
                    upbit_balance_map[currency] = {
                        'balance': balance,
                        'locked': locked,
                        'total': balance + locked
                    }
            
            # 4. DB 포지션을 딕셔너리로 변환
            db_position_map = {}
            for pos in db_positions:
                # ticker에서 currency 추출 (KRW-BTC -> BTC)
                currency = pos.ticker.split('-')[1] if '-' in pos.ticker else pos.ticker
                db_position_map[currency] = {
                    'amount': pos.amount,
                    'ticker': pos.ticker
                }
            
            # 5. 비교 및 동기화
            all_currencies = set(upbit_balance_map.keys()) | set(db_position_map.keys())
            
            for currency in all_currencies:
                upbit_balance = upbit_balance_map.get(currency, {}).get('total', 0)
                db_amount = db_position_map.get(currency, {}).get('amount', 0)
                
                # 차이 허용 오차 (소수점 오차 고려)
                tolerance = 1e-8
                
                if abs(upbit_balance - db_amount) > tolerance:
                    # 불일치 발견
                    result.add_discrepancy(
                        "position_mismatch",
                        f"Position mismatch for {currency}",
                        {
                            "currency": currency,
                            "upbit_balance": upbit_balance,
                            "db_amount": db_amount,
                            "difference": upbit_balance - db_amount
                        }
                    )
                    
                    # DB 업데이트 (업비트 잔고가 정확한 값)
                    ticker = f"KRW-{currency}"
                    
                    if upbit_balance > 0:
                        # 현재가 조회 필요
                        from ..data.upbit_client import UpbitClient
                        client = UpbitClient()
                        current_price = client.get_current_price(ticker)
                        
                        if current_price:
                            self.db.update_position(
                                ticker=ticker,
                                amount=upbit_balance,
                                avg_buy_price=0,  # 알 수 없음
                                current_price=current_price
                            )
                            result.positions_synced += 1
                    elif db_amount > 0:
                        # 업비트에는 없는데 DB에는 있음 - 0으로 업데이트
                        self.db.update_position(
                            ticker=ticker,
                            amount=0,
                            avg_buy_price=0,
                            current_price=0
                        )
                        result.positions_synced += 1
            
            # 6. 불일치가 있으면 안전모드 활성화
            if result.has_discrepancy and self.activate_safe_mode:
                self.db.set_safety_state(
                    'safe_mode',
                    'active',
                    f"Position reconciliation found {len(result.discrepancies)} discrepancies"
                )
                result.safe_mode_triggered = True
                
                logger.warning(
                    "safe_mode_activated_by_position_reconciliation",
                    extra={"discrepancies": len(result.discrepancies)}
                )
            
            logger.info(
                "position_reconciliation_complete",
                extra={
                    "synced": result.positions_synced,
                    "discrepancies": len(result.discrepancies)
                }
            )
            
        except Exception as e:
            logger.error(
                "position_reconciliation_error",
                extra={"error": str(e)},
                exc_info=True
            )
            
            result.add_discrepancy(
                "reconciliation_error",
                f"Exception during reconciliation: {str(e)}",
                {}
            )
        
        return result
    
    def reconcile_all(self) -> Dict[str, ReconciliationResult]:
        """
        주문 및 포지션 모두 동기화
        
        Returns:
            {'orders': result1, 'positions': result2}
        """
        logger.info("starting_full_reconciliation")
        
        print("\n" + "="*80)
        print("🔄 RECONCILIATION: Syncing with Upbit")
        print("="*80)
        
        # 주문 동기화
        print("\n📋 Reconciling orders...")
        order_result = self.reconcile_orders()
        
        print(f"   Orders synced: {order_result.orders_synced}")
        print(f"   Discrepancies: {len(order_result.discrepancies)}")
        print(f"   Partial fills: {len(order_result.partial_fills)}")
        
        # 포지션 동기화
        print("\n💼 Reconciling positions...")
        position_result = self.reconcile_positions()
        
        print(f"   Positions synced: {position_result.positions_synced}")
        print(f"   Discrepancies: {len(position_result.discrepancies)}")
        
        # 결과 요약
        total_discrepancies = len(order_result.discrepancies) + len(position_result.discrepancies)
        
        print("\n" + "-"*80)
        if total_discrepancies == 0:
            print("✅ All synchronized - No discrepancies found")
        else:
            print(f"⚠️  Found {total_discrepancies} discrepancies")
            
            # 불일치 상세
            for disc in order_result.discrepancies + position_result.discrepancies:
                print(f"   - {disc['category']}: {disc['description']}")
        
        if order_result.safe_mode_triggered or position_result.safe_mode_triggered:
            print("\n🛡️  SAFE MODE ACTIVATED - No new orders will be placed")
            print("   Review discrepancies and deactivate safe mode manually")
        
        print("="*80 + "\n")
        
        return {
            'orders': order_result,
            'positions': position_result
        }
    
    def _fetch_upbit_open_orders(self) -> Optional[List[Dict[str, Any]]]:
        """업비트에서 미체결 주문 조회"""
        try:
            if self.api.dry_run:
                logger.info("skipping_upbit_fetch_in_dry_run")
                return []
            
            orders = self.api.get_open_orders(state='wait')
            return orders if orders else []
            
        except Exception as e:
            logger.error("fetch_upbit_orders_failed", extra={"error": str(e)})
            return None
    
    def _fetch_upbit_accounts(self) -> Optional[List[Dict[str, Any]]]:
        """업비트에서 계좌 정보 조회"""
        try:
            if self.api.dry_run:
                logger.info("skipping_upbit_accounts_fetch_in_dry_run")
                return []
            
            accounts = self.api.get_account_info()
            return accounts if accounts else []
            
        except Exception as e:
            logger.error("fetch_upbit_accounts_failed", extra={"error": str(e)})
            return None


def format_reconciliation_report(results: Dict[str, ReconciliationResult]) -> str:
    """Reconciliation 결과를 보고서 형식으로 포맷"""
    lines = [
        "\n" + "="*80,
        "RECONCILIATION REPORT",
        "="*80,
        ""
    ]
    
    order_result = results['orders']
    position_result = results['positions']
    
    # Orders
    lines.append("📋 ORDERS:")
    lines.append(f"   Synced: {order_result.orders_synced}")
    lines.append(f"   Discrepancies: {len(order_result.discrepancies)}")
    lines.append(f"   Partial Fills: {len(order_result.partial_fills)}")
    
    if order_result.partial_fills:
        lines.append("\n   Partial Fills Detail:")
        for pf in order_result.partial_fills:
            lines.append(f"      {pf['market']}: {pf['fill_ratio']:.1%} filled")
    
    # Positions
    lines.append("\n💼 POSITIONS:")
    lines.append(f"   Synced: {position_result.positions_synced}")
    lines.append(f"   Discrepancies: {len(position_result.discrepancies)}")
    
    # Discrepancies
    all_disc = order_result.discrepancies + position_result.discrepancies
    
    if all_disc:
        lines.append("\n⚠️  DISCREPANCIES:")
        for i, disc in enumerate(all_disc, 1):
            lines.append(f"   {i}. [{disc['category']}] {disc['description']}")
            if disc['details']:
                for key, value in disc['details'].items():
                    lines.append(f"      {key}: {value}")
    
    # Safe Mode
    if order_result.safe_mode_triggered or position_result.safe_mode_triggered:
        lines.append("\n🛡️  SAFE MODE: ACTIVE")
        lines.append("   Action required: Review and resolve discrepancies")
    else:
        lines.append("\n✅ Status: OK")
    
    lines.append("\n" + "="*80)
    
    return "\n".join(lines)

