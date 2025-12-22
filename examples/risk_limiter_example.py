"""
Example: Risk Limiter

계좌/종목 단위 리스크 제한 관리
"""
from src.risk.risk_limiter import RiskLimiter, format_risk_summary
from src.order.upbit_private_api import UpbitPrivateAPI
from src.storage.database import Database
from src.logging.json_logger import setup_json_logger


def example_risk_limiter_basic():
    """기본 리스크 제한 예제"""
    
    print("\n" + "="*80)
    print("Example 1: Basic Risk Limiter")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'daily_loss_limit': {
            'enabled': True,
            'limit_krw': 100000,  # ₩100,000 일일 최대 손실
            'limit_pct': 0.05,
            'use_pct': False,  # Use KRW limit
            'cancel_unfilled_on_breach': True
        },
        'consecutive_loss': {
            'enabled': True,
            'max_consecutive': 3,
            'stop_strategy_on_breach': True
        },
        'position_limits': {
            'max_positions': 5,
            'max_ticker_weight': 0.3,
            'max_total_exposure': 0.8
        },
        'account_balance_krw': 1000000
    }
    
    limiter = RiskLimiter(db, api, config)
    
    print("✅ Risk Limiter initialized")
    print(f"   Daily Loss Limit:    ₩{config['daily_loss_limit']['limit_krw']:,}")
    print(f"   Max Consecutive:     {config['consecutive_loss']['max_consecutive']}")
    print(f"   Max Positions:       {config['position_limits']['max_positions']}")
    print(f"   Max Ticker Weight:   {config['position_limits']['max_ticker_weight']:.0%}")
    print(f"   Max Total Exposure:  {config['position_limits']['max_total_exposure']:.0%}")
    print()
    
    # Check if can open position
    print("Checking if can open position...")
    status = limiter.check_can_open_position('KRW-BTC', 200000)
    
    if status.can_open_new_position:
        print("   ✅ Can open position")
    else:
        print("   ❌ Cannot open position")
        for reason in status.reasons:
            print(f"      - {reason}")
    print()


def example_daily_loss_limit():
    """일일 손실 제한 예제"""
    
    print("\n" + "="*80)
    print("Example 2: Daily Loss Limit")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'daily_loss_limit': {
            'enabled': True,
            'limit_krw': 50000,  # ₩50,000 limit
            'use_pct': False,
            'cancel_unfilled_on_breach': True
        },
        'consecutive_loss': {'enabled': False},
        'position_limits': {
            'max_positions': 10,
            'max_ticker_weight': 1.0,
            'max_total_exposure': 1.0
        },
        'account_balance_krw': 1000000
    }
    
    limiter = RiskLimiter(db, api, config)
    
    print(f"Daily Loss Limit: ₩{config['daily_loss_limit']['limit_krw']:,}")
    print()
    
    # Simulate trades
    trades = [
        ('KRW-BTC', -15000, False, "Trade 1: -₩15,000"),
        ('KRW-ETH', -20000, False, "Trade 2: -₩20,000"),
        ('KRW-XRP', -18000, False, "Trade 3: -₩18,000 (BREACH!)"),
    ]
    
    for ticker, pnl, is_win, description in trades:
        print(f"📝 {description}")
        limiter.update_daily_pnl(ticker, pnl, is_win)
        
        # Get summary
        summary = limiter.get_risk_summary()
        total_pnl = summary['daily_pnl']['total_pnl']
        limit = summary['daily_pnl']['limit']
        
        print(f"   Total P/L: ₩{total_pnl:,.0f} / ₩{limit:,.0f}")
        
        if summary['daily_pnl']['limit_reached']:
            print(f"   🚨 DAILY LOSS LIMIT REACHED!")
            print(f"   🛡️  Safe mode activated")
            print(f"   ❌ No new orders allowed")
            break
        
        print()


def example_consecutive_loss():
    """연속 손실 제한 예제"""
    
    print("\n" + "="*80)
    print("Example 3: Consecutive Loss Limit")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'daily_loss_limit': {'enabled': False},
        'consecutive_loss': {
            'enabled': True,
            'max_consecutive': 3,
            'stop_strategy_on_breach': True
        },
        'position_limits': {
            'max_positions': 10,
            'max_ticker_weight': 1.0,
            'max_total_exposure': 1.0
        },
        'account_balance_krw': 1000000
    }
    
    limiter = RiskLimiter(db, api, config)
    
    print(f"Max Consecutive Losses: {config['consecutive_loss']['max_consecutive']}")
    print()
    
    # Simulate trades
    trades = [
        ('KRW-BTC', -10000, False, "Loss 1"),
        ('KRW-ETH', -8000, False, "Loss 2"),
        ('KRW-XRP', 15000, True, "Win (resets counter)"),
        ('KRW-BTC', -12000, False, "Loss 1 (after reset)"),
        ('KRW-ETH', -9000, False, "Loss 2"),
        ('KRW-XRP', -11000, False, "Loss 3 (BREACH!)"),
    ]
    
    for ticker, pnl, is_win, description in trades:
        print(f"📝 {description}: {'+' if is_win else ''}{pnl:,}")
        limiter.update_daily_pnl(ticker, pnl, is_win)
        
        summary = limiter.get_risk_summary()
        consecutive = summary['consecutive_losses']['current']
        limit = summary['consecutive_losses']['limit']
        
        print(f"   Consecutive Losses: {consecutive} / {limit}")
        
        if summary['consecutive_losses']['limit_reached']:
            print(f"   🚨 CONSECUTIVE LOSS LIMIT REACHED!")
            print(f"   ⏸️  Strategy stopped")
            break
        
        print()


def example_position_limits():
    """포지션 제한 예제"""
    
    print("\n" + "="*80)
    print("Example 4: Position Limits")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'daily_loss_limit': {'enabled': False},
        'consecutive_loss': {'enabled': False},
        'position_limits': {
            'max_positions': 3,
            'max_ticker_weight': 0.2,  # 20% per ticker
            'max_total_exposure': 0.6  # 60% total
        },
        'account_balance_krw': 1000000
    }
    
    limiter = RiskLimiter(db, api, config)
    
    print(f"Max Positions:      {config['position_limits']['max_positions']}")
    print(f"Max Ticker Weight:  {config['position_limits']['max_ticker_weight']:.0%}")
    print(f"Max Total Exposure: {config['position_limits']['max_total_exposure']:.0%}")
    print()
    
    # Try to open positions
    test_orders = [
        ('KRW-BTC', 150000, "150k (15%) - OK"),
        ('KRW-ETH', 200000, "200k (20%) - OK"),
        ('KRW-XRP', 180000, "180k (18%) - OK"),
        ('KRW-ADA', 100000, "100k (10%) - BLOCKED (max positions)"),
        ('KRW-BTC', 250000, "250k (25%) - BLOCKED (ticker weight)"),
    ]
    
    for ticker, amount, description in test_orders:
        print(f"📝 Try {ticker}: {description}")
        
        status = limiter.check_can_open_position(ticker, amount)
        
        if status.can_open_new_position:
            print(f"   ✅ Allowed")
            
            # Actually create position for testing
            db.update_position_with_swing(
                ticker=ticker,
                amount=amount / 50000000,  # Assume 50M price
                avg_buy_price=50000000,
                current_price=50000000
            )
        else:
            print(f"   ❌ Blocked")
            for reason in status.reasons:
                print(f"      - {reason}")
        
        print()


def example_risk_summary():
    """리스크 요약 예제"""
    
    print("\n" + "="*80)
    print("Example 5: Risk Summary")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'daily_loss_limit': {
            'enabled': True,
            'limit_krw': 100000,
            'use_pct': False
        },
        'consecutive_loss': {
            'enabled': True,
            'max_consecutive': 3
        },
        'position_limits': {
            'max_positions': 5,
            'max_ticker_weight': 0.3,
            'max_total_exposure': 0.8
        },
        'account_balance_krw': 1000000
    }
    
    limiter = RiskLimiter(db, api, config)
    
    # Simulate some activity
    limiter.update_daily_pnl('KRW-BTC', 15000, is_win=True)
    limiter.update_daily_pnl('KRW-ETH', -8000, is_win=False)
    limiter.update_daily_pnl('KRW-XRP', 12000, is_win=True)
    limiter.update_daily_pnl('KRW-ADA', -5000, is_win=False)
    
    # Create positions
    db.update_position_with_swing(
        ticker='KRW-BTC',
        amount=0.003,
        avg_buy_price=50000000,
        current_price=51000000
    )
    
    db.update_position_with_swing(
        ticker='KRW-ETH',
        amount=0.05,
        avg_buy_price=3000000,
        current_price=2950000
    )
    
    # Get summary
    summary = limiter.get_risk_summary()
    
    print(format_risk_summary(summary))


def example_risk_events():
    """리스크 이벤트 로그 예제"""
    
    print("\n" + "="*80)
    print("Example 6: Risk Events")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'daily_loss_limit': {
            'enabled': True,
            'limit_krw': 30000,  # Low limit for testing
            'use_pct': False,
            'cancel_unfilled_on_breach': True
        },
        'consecutive_loss': {'enabled': False},
        'position_limits': {
            'max_positions': 2,
            'max_ticker_weight': 0.3,
            'max_total_exposure': 0.8
        },
        'account_balance_krw': 1000000
    }
    
    limiter = RiskLimiter(db, api, config)
    
    print("Simulating trades to trigger risk events...")
    print()
    
    # Trigger daily loss limit
    limiter.update_daily_pnl('KRW-BTC', -20000, is_win=False)
    limiter.update_daily_pnl('KRW-ETH', -15000, is_win=False)
    
    # Get risk events
    events = db.get_risk_events(severity='critical', limit=10)
    
    print(f"📋 Risk Events ({len(events)} critical events):")
    print()
    
    for event in events:
        print(f"🚨 {event.event_type.upper()}")
        print(f"   Time:    {event.created_at.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"   Ticker:  {event.ticker or 'Account'}")
        print(f"   Message: {event.message}")
        print(f"   Current: {event.current_value:,.0f}")
        print(f"   Limit:   {event.limit_value:,.0f}")
        
        if event.actions_taken:
            import json
            actions = json.loads(event.actions_taken)
            print(f"   Actions: {actions}")
        
        print()


if __name__ == "__main__":
    setup_json_logger()
    
    print("\n" + "="*80)
    print("RISK LIMITER EXAMPLES")
    print("="*80)
    
    # Run examples
    example_risk_limiter_basic()
    
    input("\nPress Enter to continue...")
    example_daily_loss_limit()
    
    input("\nPress Enter to continue...")
    example_consecutive_loss()
    
    input("\nPress Enter to continue...")
    example_position_limits()
    
    input("\nPress Enter to continue...")
    example_risk_summary()
    
    input("\nPress Enter to continue...")
    example_risk_events()
    
    print("\n" + "="*80)
    print("✅ Examples completed!")
    print("="*80 + "\n")

