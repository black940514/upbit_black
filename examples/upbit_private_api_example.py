"""
Example: Upbit Private API Usage

업비트 개인 API 사용 예제
"""
from src.order.upbit_private_api import UpbitPrivateAPI
from src.logging.json_logger import setup_json_logger


def example_dry_run_mode():
    """Dry-run 모드 예제"""
    
    print("\n" + "="*80)
    print("Example 1: Dry-Run Mode")
    print("="*80 + "\n")
    
    # Dry-run 모드로 초기화 (실제 API 호출하지 않음)
    api = UpbitPrivateAPI(
        access_key="your_access_key",
        secret_key="your_secret_key",
        dry_run=True
    )
    
    print("1. 지정가 매수 주문 (Dry-run)")
    result = api.create_limit_buy_order(
        market='KRW-BTC',
        price=50000000,  # 5천만원
        volume=0.001     # 0.001 BTC
    )
    print(f"Result: {result}\n")
    
    print("2. 시장가 매수 주문 (Dry-run)")
    result = api.create_market_buy_order(
        market='KRW-ETH',
        price=100000  # 10만원어치
    )
    print(f"Result: {result}\n")
    
    print("3. 지정가 매도 주문 (Dry-run)")
    result = api.create_limit_sell_order(
        market='KRW-BTC',
        price=51000000,
        volume=0.001
    )
    print(f"Result: {result}\n")
    
    print("4. 시장가 매도 주문 (Dry-run)")
    result = api.create_market_sell_order(
        market='KRW-BTC',
        volume=0.001
    )
    print(f"Result: {result}\n")


def example_order_management():
    """주문 관리 예제 (조회/취소)"""
    
    print("\n" + "="*80)
    print("Example 2: Order Management (Dry-run)")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    
    print("1. 미체결 주문 목록 조회")
    orders = api.get_open_orders(market='KRW-BTC')
    print(f"Open orders: {orders}\n")
    
    print("2. 체결 완료 주문 목록 조회")
    orders = api.get_closed_orders(market='KRW-BTC', limit=10)
    print(f"Closed orders: {orders}\n")
    
    print("3. 개별 주문 조회")
    order = api.get_order(uuid='test-uuid-123')
    print(f"Order: {order}\n")
    
    print("4. 주문 취소")
    result = api.cancel_order(uuid='test-uuid-123')
    print(f"Cancel result: {result}\n")


def example_live_mode():
    """실거래 모드 예제 (주의!)"""
    
    print("\n" + "="*80)
    print("Example 3: Live Mode (Commented out for safety)")
    print("="*80 + "\n")
    
    print("⚠️  WARNING: This example uses LIVE mode!")
    print("⚠️  Uncomment the code below to use real API calls.")
    print("⚠️  Make sure you have set UPBIT_ACCESS_KEY and UPBIT_SECRET_KEY.")
    print()
    
    # UNCOMMENT BELOW TO USE LIVE MODE (주의: 실제 주문 발생!)
    """
    # 환경변수에서 API 키 로드
    api = UpbitPrivateAPI(dry_run=False)
    
    # 계좌 정보 조회
    print("1. 계좌 정보 조회")
    accounts = api.get_account_info()
    
    if accounts:
        print("Your accounts:")
        for acc in accounts:
            currency = acc.get('currency')
            balance = acc.get('balance')
            locked = acc.get('locked')
            print(f"  {currency}: {balance} (locked: {locked})")
    
    # 미체결 주문 조회
    print("\n2. 미체결 주문 조회")
    open_orders = api.get_open_orders()
    
    if open_orders:
        print(f"Open orders: {len(open_orders)}")
        for order in open_orders[:5]:  # 최대 5개
            print(f"  {order.get('uuid')}: {order.get('market')} {order.get('side')} {order.get('volume')}")
    else:
        print("No open orders")
    
    # 소액 시장가 매수 (예시)
    print("\n3. 시장가 매수 (10,000원)")
    confirm = input("Execute real order? (yes/no): ")
    
    if confirm.lower() == 'yes':
        result = api.create_market_buy_order(
            market='KRW-BTC',
            price=10000  # 1만원
        )
        print(f"Order result: {result}")
    else:
        print("Order cancelled by user")
    """


def example_mode_switching():
    """모드 전환 예제"""
    
    print("\n" + "="*80)
    print("Example 4: Mode Switching")
    print("="*80 + "\n")
    
    # Dry-run으로 시작
    api = UpbitPrivateAPI(dry_run=True)
    
    print("1. Dry-run 모드에서 주문")
    result = api.create_market_buy_order('KRW-BTC', 10000)
    print(f"Dry-run result: {result}\n")
    
    # Live 모드로 전환 (주의!)
    print("2. Live 모드로 전환 (실제로는 실행하지 않음)")
    # api.set_dry_run(False)  # 주의: 실제 API 호출됨
    print("Mode switching commented out for safety\n")
    
    # 다시 Dry-run으로 전환
    print("3. Dry-run 모드로 복귀")
    api.set_dry_run(True)
    result = api.create_market_buy_order('KRW-ETH', 10000)
    print(f"Dry-run result: {result}\n")


def example_error_handling():
    """에러 처리 예제"""
    
    print("\n" + "="*80)
    print("Example 5: Error Handling")
    print("="*80 + "\n")
    
    # API 키 없이 초기화
    api = UpbitPrivateAPI(
        access_key=None,
        secret_key=None,
        dry_run=True
    )
    
    print("API initialized without keys (check logs for warning)")
    
    # Dry-run 모드에서는 여전히 작동
    result = api.create_market_buy_order('KRW-BTC', 10000)
    print(f"Result: {result}\n")


if __name__ == "__main__":
    # Setup logging
    setup_json_logger()
    
    print("\n🚀 Upbit Private API Examples")
    print("="*80)
    
    # Run examples
    example_dry_run_mode()
    example_order_management()
    example_live_mode()
    example_mode_switching()
    example_error_handling()
    
    print("\n" + "="*80)
    print("✅ Examples completed!")
    print("="*80 + "\n")
    
    print("💡 Tips:")
    print("  - Always test with dry_run=True first")
    print("  - Set UPBIT_ACCESS_KEY and UPBIT_SECRET_KEY in .env file")
    print("  - Start with small amounts when using live mode")
    print("  - Check API rate limits (max ~10 requests/sec)")
    print()

