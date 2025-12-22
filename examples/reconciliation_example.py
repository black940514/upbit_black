"""
Example: Order and Position Reconciliation

프로그램 시작시 업비트 상태와 DB 동기화
"""
from src.order.upbit_private_api import UpbitPrivateAPI
from src.order.order_reconciler import OrderReconciler, format_reconciliation_report
from src.storage.database import Database
from src.logging.json_logger import setup_json_logger


def example_reconciliation_dry_run():
    """Dry-run 모드에서 Reconciliation 예제"""
    
    print("\n" + "="*80)
    print("Example 1: Reconciliation in Dry-Run Mode")
    print("="*80 + "\n")
    
    # Dry-run 모드 (실제 API 호출하지 않음)
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'partial_fill_policy': 'cancel',  # or 'keep'
        'min_fill_ratio': 0.1,  # 10% 이하 체결시 취소
        'activate_safe_mode_on_discrepancy': True,
        'sync_timeout_seconds': 30
    }
    
    reconciler = OrderReconciler(api, db, config)
    
    # 동기화 실행
    results = reconciler.reconcile_all()
    
    # 결과 출력
    print(format_reconciliation_report(results))


def example_reconciliation_live():
    """실거래 모드에서 Reconciliation 예제"""
    
    print("\n" + "="*80)
    print("Example 2: Reconciliation in Live Mode")
    print("="*80 + "\n")
    
    print("⚠️  This example uses LIVE mode (commented out for safety)")
    print()
    
    # UNCOMMENT to use live mode
    """
    # 환경변수에서 API 키 로드
    api = UpbitPrivateAPI(dry_run=False)
    db = Database("data/trading.db")
    
    config = {
        'partial_fill_policy': 'keep',  # 부분체결 주문 유지
        'min_fill_ratio': 0.2,  # 20% 이하는 취소
        'activate_safe_mode_on_discrepancy': True,
        'sync_timeout_seconds': 30
    }
    
    reconciler = OrderReconciler(api, db, config)
    
    # 동기화 실행
    print("Starting reconciliation...")
    results = reconciler.reconcile_all()
    
    # 결과 확인
    order_result = results['orders']
    position_result = results['positions']
    
    print(f"\nOrders synced: {order_result.orders_synced}")
    print(f"Positions synced: {position_result.positions_synced}")
    
    # 불일치가 있는 경우
    if order_result.has_discrepancy or position_result.has_discrepancy:
        print("\n⚠️  Discrepancies found!")
        print(format_reconciliation_report(results))
        
        # Safe mode 확인
        if db.is_safe_mode_active():
            print("\n🛡️  Safe mode is now active")
            print("   Review the discrepancies and fix manually")
            print("   Then deactivate safe mode:")
            print("   >>> reconciler.order_executor.deactivate_safe_mode()")
    else:
        print("\n✅ All synchronized successfully")
    """


def example_startup_reconciliation():
    """프로그램 시작시 Reconciliation 실행"""
    
    print("\n" + "="*80)
    print("Example 3: Startup Reconciliation Flow")
    print("="*80 + "\n")
    
    # 1. 시스템 초기화
    print("1️⃣  Initializing system...")
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'partial_fill_policy': 'cancel',
        'min_fill_ratio': 0.1,
        'activate_safe_mode_on_discrepancy': True
    }
    
    reconciler = OrderReconciler(api, db, config)
    print("   ✓ System initialized")
    
    # 2. Reconciliation 실행
    print("\n2️⃣  Running reconciliation...")
    results = reconciler.reconcile_all()
    
    # 3. 결과 확인
    print("\n3️⃣  Checking results...")
    
    total_synced = results['orders'].orders_synced + results['positions'].positions_synced
    total_discrepancies = (
        len(results['orders'].discrepancies) + 
        len(results['positions'].discrepancies)
    )
    
    print(f"   Synchronized: {total_synced} items")
    print(f"   Discrepancies: {total_discrepancies}")
    
    # 4. 안전모드 확인
    if db.is_safe_mode_active():
        print("\n4️⃣  ⚠️  SAFE MODE ACTIVE")
        print("   System will NOT place new orders")
        print("   Action required:")
        print("   - Review discrepancies")
        print("   - Resolve manually")
        print("   - Deactivate safe mode")
        
        # 시스템 시작 차단
        return False
    else:
        print("\n4️⃣  ✅ Ready to start")
        print("   System is ready for trading")
        
        # 시스템 시작 가능
        return True


def example_partial_fill_handling():
    """부분체결 처리 예제"""
    
    print("\n" + "="*80)
    print("Example 4: Partial Fill Handling")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    # Case 1: Cancel policy (부분체결 취소)
    print("Case 1: Cancel Policy")
    print("-" * 40)
    
    config_cancel = {
        'partial_fill_policy': 'cancel',
        'min_fill_ratio': 0.3,  # 30% 미만은 취소
        'activate_safe_mode_on_discrepancy': False
    }
    
    reconciler_cancel = OrderReconciler(api, db, config_cancel)
    
    print(f"Policy: {reconciler_cancel.partial_fill_policy}")
    print(f"Min fill ratio: {reconciler_cancel.min_fill_ratio * 100}%")
    print("Behavior: Orders < 30% filled will be cancelled")
    print()
    
    # Case 2: Keep policy (부분체결 유지)
    print("Case 2: Keep Policy")
    print("-" * 40)
    
    config_keep = {
        'partial_fill_policy': 'keep',
        'min_fill_ratio': 0.1,
        'activate_safe_mode_on_discrepancy': False
    }
    
    reconciler_keep = OrderReconciler(api, db, config_keep)
    
    print(f"Policy: {reconciler_keep.partial_fill_policy}")
    print("Behavior: Partial fill orders will be kept")
    print()


def example_discrepancy_scenarios():
    """불일치 시나리오 예제"""
    
    print("\n" + "="*80)
    print("Example 5: Discrepancy Scenarios")
    print("="*80 + "\n")
    
    scenarios = [
        {
            "title": "Unknown Order in Upbit",
            "description": "주문이 업비트에는 있지만 DB에는 없음",
            "action": "Safe mode 활성화, 수동 확인 필요"
        },
        {
            "title": "Missing Order in Upbit",
            "description": "주문이 DB에는 있지만 업비트에는 없음 (이미 체결/취소)",
            "action": "업비트에서 주문 상세 조회 후 DB 자동 업데이트"
        },
        {
            "title": "Position Mismatch",
            "description": "보유 수량이 업비트와 DB에서 불일치",
            "action": "업비트 잔고로 DB 업데이트, Safe mode 활성화"
        },
        {
            "title": "Partial Fill",
            "description": "주문이 부분체결 상태",
            "action": "설정된 정책(cancel/keep)에 따라 처리"
        }
    ]
    
    for i, scenario in enumerate(scenarios, 1):
        print(f"{i}. {scenario['title']}")
        print(f"   Description: {scenario['description']}")
        print(f"   Action: {scenario['action']}")
        print()


if __name__ == "__main__":
    setup_json_logger()
    
    print("\n" + "="*80)
    print("ORDER & POSITION RECONCILIATION EXAMPLES")
    print("="*80)
    
    # Run examples
    example_reconciliation_dry_run()
    
    input("\nPress Enter to continue...")
    example_reconciliation_live()
    
    input("\nPress Enter to continue...")
    result = example_startup_reconciliation()
    
    if result:
        print("\n✅ System can start trading")
    else:
        print("\n❌ System start blocked by safe mode")
    
    input("\nPress Enter to continue...")
    example_partial_fill_handling()
    
    input("\nPress Enter to continue...")
    example_discrepancy_scenarios()
    
    print("\n" + "="*80)
    print("✅ Examples completed!")
    print("="*80 + "\n")

