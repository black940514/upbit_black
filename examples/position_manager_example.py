"""
Example: Position Manager - Auto Stop Loss / Take Profit / Trailing

포지션 자동 청산 관리
"""
from src.risk.position_manager import PositionManager, format_exit_signal
from src.order.upbit_private_api import UpbitPrivateAPI
from src.storage.database import Database
from src.data.upbit_client import UpbitClient
from src.logging.json_logger import setup_json_logger
import time
from datetime import datetime


def example_position_manager_dry_run():
    """Dry-run 모드에서 Position Manager 예제"""
    
    print("\n" + "="*80)
    print("Example 1: Position Manager in Dry-Run Mode")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'stop_loss': {
            'enabled': True,
            'swing_low_enabled': True,  # SwingLow 이탈 확인
            'fixed_pct': 0.03,  # -3% 고정 손절
            'use_min': True  # SwingLow와 고정 중 최소값 사용
        },
        'take_profit': {
            'enabled': True,
            'target_pct': 0.05,  # +5% 목표 익절
            'fib_extension_enabled': True,  # 피보나치 확장 사용
            'fib_levels': [1.272, 1.618]  # 1.272, 1.618 레벨
        },
        'trailing_stop': {
            'enabled': True,
            'trail_pct': 0.02,  # 최고가 대비 -2% 트레일링
            'activation_pct': 0.03  # +3% 이상 수익시 활성화
        },
        'exit_retry': {
            'max_retries': 3,
            'retry_delay_seconds': 10
        },
        'unfilled_timeout_minutes': 5
    }
    
    manager = PositionManager(api, db, config)
    
    print("✅ Position Manager initialized")
    print(f"   Stop Loss:     {'Enabled' if config['stop_loss']['enabled'] else 'Disabled'}")
    print(f"   Take Profit:   {'Enabled' if config['take_profit']['enabled'] else 'Disabled'}")
    print(f"   Trailing Stop: {'Enabled' if config['trailing_stop']['enabled'] else 'Disabled'}")
    print()
    
    # 테스트 포지션 생성
    print("Creating test position...")
    position = db.update_position_with_swing(
        ticker='KRW-BTC',
        amount=0.001,
        avg_buy_price=50000000,
        current_price=50000000,
        swing_low=47000000,  # SwingLow: 47M
        swing_high=52000000   # SwingHigh: 52M
    )
    
    print(f"   Position ID: {position.id}")
    print(f"   Entry: ₩{position.avg_buy_price:,.0f}")
    print(f"   SwingLow: ₩{position.swing_low:,.0f}")
    print(f"   SwingHigh: ₩{position.swing_high:,.0f}")
    print()
    
    # 시나리오 테스트
    scenarios = [
        {
            "name": "Normal Price (No signal)",
            "price": 50500000,  # +1%
            "expected": None
        },
        {
            "name": "Stop Loss - Fixed -3%",
            "price": 48400000,  # -3.2%
            "expected": "stop_loss"
        },
        {
            "name": "Stop Loss - SwingLow Breach",
            "price": 46500000,  # Below SwingLow
            "expected": "stop_loss"
        },
        {
            "name": "Take Profit - Target +5%",
            "price": 52600000,  # +5.2%
            "expected": "take_profit"
        }
    ]
    
    for scenario in scenarios:
        print(f"📊 Scenario: {scenario['name']}")
        print(f"   Current Price: ₩{scenario['price']:,.0f}")
        
        signal = manager.check_exit_signal(position, scenario['price'])
        
        if signal:
            print(f"   ✅ Signal: {signal.signal_type}")
            print(f"   Reason: {signal.reason}")
            print(f"   P/L: {signal.profit_loss_pct:+.2%}")
        else:
            print(f"   ❌ No signal")
        
        print()


def example_trailing_stop():
    """트레일링 스톱 예제"""
    
    print("\n" + "="*80)
    print("Example 2: Trailing Stop")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'stop_loss': {'enabled': False},
        'take_profit': {'enabled': False},
        'trailing_stop': {
            'enabled': True,
            'trail_pct': 0.02,  # -2% trailing
            'activation_pct': 0.03  # Activate at +3% profit
        }
    }
    
    manager = PositionManager(api, db, config)
    
    # Create position
    position = db.update_position_with_swing(
        ticker='KRW-ETH',
        amount=0.01,
        avg_buy_price=3000000,
        current_price=3000000,
        swing_low=2900000,
        swing_high=3100000
    )
    
    print(f"Position Entry: ₩{position.avg_buy_price:,.0f}")
    print()
    
    # Simulate price movement
    price_sequence = [
        3000000,  # Entry
        3050000,  # +1.67% (not activated yet)
        3100000,  # +3.33% (trailing activated)
        3150000,  # +5% (new peak)
        3200000,  # +6.67% (new peak)
        3130000,  # -2.19% from peak (trigger!)
    ]
    
    for i, price in enumerate(price_sequence, 1):
        print(f"Step {i}: Price = ₩{price:,.0f}")
        
        # Update peak
        if not position.peak_price or price > position.peak_price:
            db.update_position_peak(position.id, price)
            position.peak_price = price
            print(f"   📈 New peak: ₩{price:,.0f}")
        
        # Check signal
        signal = manager.check_exit_signal(position, price)
        
        if signal:
            print(f"   🚨 {signal.signal_type.upper()}")
            print(f"   Reason: {signal.reason}")
            print(f"   Exit at: ₩{price:,.0f}")
            print(f"   Profit: {signal.profit_loss_pct:+.2%}")
            break
        else:
            profit = (price - position.avg_buy_price) / position.avg_buy_price
            print(f"   Profit: {profit:+.2%}")
            
            if profit >= config['trailing_stop']['activation_pct']:
                trail_from = position.peak_price * (1 - config['trailing_stop']['trail_pct'])
                print(f"   🎯 Trailing active - Stop at: ₩{trail_from:,.0f}")
        
        print()


def example_fib_extension_take_profit():
    """피보나치 확장 익절 예제"""
    
    print("\n" + "="*80)
    print("Example 3: Fibonacci Extension Take Profit")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'stop_loss': {'enabled': False},
        'take_profit': {
            'enabled': True,
            'target_pct': 0.10,  # +10% target (higher than fib)
            'fib_extension_enabled': True,
            'fib_levels': [1.272, 1.618]
        },
        'trailing_stop': {'enabled': False}
    }
    
    manager = PositionManager(api, db, config)
    
    # Position with swing points
    swing_low = 45000000
    swing_high = 50000000
    entry_price = 48000000
    
    position = db.update_position_with_swing(
        ticker='KRW-BTC',
        amount=0.001,
        avg_buy_price=entry_price,
        current_price=entry_price,
        swing_low=swing_low,
        swing_high=swing_high
    )
    
    # Calculate fib extensions
    swing_range = swing_high - swing_low
    fib_1272 = swing_high + (swing_range * 0.272)
    fib_1618 = swing_high + (swing_range * 0.618)
    
    print(f"Entry Price:  ₩{entry_price:,.0f}")
    print(f"SwingLow:     ₩{swing_low:,.0f}")
    print(f"SwingHigh:    ₩{swing_high:,.0f}")
    print(f"Swing Range:  ₩{swing_range:,.0f}")
    print()
    print(f"Fib 1.272:    ₩{fib_1272:,.0f} (+{(fib_1272-entry_price)/entry_price*100:.1f}%)")
    print(f"Fib 1.618:    ₩{fib_1618:,.0f} (+{(fib_1618-entry_price)/entry_price*100:.1f}%)")
    print(f"Target +10%:  ₩{entry_price*1.1:,.0f}")
    print()
    
    # Test prices
    test_prices = [
        50000000,  # +4.17%
        51000000,  # +6.25%
        51400000,  # At fib 1.272 (+7.08%)
        53000000,  # Between fib levels
        53100000,  # At fib 1.618 (+10.63%)
    ]
    
    for price in test_prices:
        profit = (price - entry_price) / entry_price
        print(f"Price: ₩{price:,.0f} ({profit:+.2%})")
        
        signal = manager.check_exit_signal(position, price)
        
        if signal:
            print(f"   ✅ Take Profit triggered!")
            print(f"   Reason: {signal.reason}")
            break
        else:
            print(f"   ❌ No signal yet")
        
        print()


def example_full_position_monitoring():
    """전체 포지션 모니터링 예제"""
    
    print("\n" + "="*80)
    print("Example 4: Full Position Monitoring")
    print("="*80 + "\n")
    
    api = UpbitPrivateAPI(dry_run=True)
    db = Database("data/trading.db")
    
    config = {
        'stop_loss': {
            'enabled': True,
            'swing_low_enabled': True,
            'fixed_pct': 0.05,
            'use_min': True
        },
        'take_profit': {
            'enabled': True,
            'target_pct': 0.10,
            'fib_extension_enabled': False
        },
        'trailing_stop': {
            'enabled': True,
            'trail_pct': 0.03,
            'activation_pct': 0.05
        }
    }
    
    manager = PositionManager(api, db, config)
    
    # Create multiple positions
    positions = [
        {
            'ticker': 'KRW-BTC',
            'amount': 0.001,
            'avg_buy_price': 50000000,
            'swing_low': 48000000
        },
        {
            'ticker': 'KRW-ETH',
            'amount': 0.01,
            'avg_buy_price': 3000000,
            'swing_low': 2900000
        },
        {
            'ticker': 'KRW-XRP',
            'amount': 100,
            'avg_buy_price': 700,
            'swing_low': 650
        }
    ]
    
    for pos_data in positions:
        db.update_position_with_swing(
            ticker=pos_data['ticker'],
            amount=pos_data['amount'],
            avg_buy_price=pos_data['avg_buy_price'],
            current_price=pos_data['avg_buy_price'],
            swing_low=pos_data['swing_low']
        )
    
    print("Created 3 positions")
    print()
    
    # Simulate current prices
    current_prices = {
        'KRW-BTC': 47500000,  # -5% (stop loss)
        'KRW-ETH': 3300000,   # +10% (take profit)
        'KRW-XRP': 735,       # +5% (trailing activation)
    }
    
    print("Monitoring positions...")
    signals = manager.monitor_positions(current_prices)
    
    print(f"\n📊 Found {len(signals)} exit signals:")
    print()
    
    for signal in signals:
        print(format_exit_signal(signal))
        
        # Execute exit (dry-run)
        result = manager.execute_exit(signal)
        
        if result['success']:
            print(f"   ✅ Exit order placed")
        else:
            print(f"   ❌ Failed: {result.get('error')}")
        
        print()


if __name__ == "__main__":
    setup_json_logger()
    
    print("\n" + "="*80)
    print("POSITION MANAGER EXAMPLES")
    print("="*80)
    
    # Run examples
    example_position_manager_dry_run()
    
    input("\nPress Enter to continue...")
    example_trailing_stop()
    
    input("\nPress Enter to continue...")
    example_fib_extension_take_profit()
    
    input("\nPress Enter to continue...")
    example_full_position_monitoring()
    
    print("\n" + "="*80)
    print("✅ Examples completed!")
    print("="*80 + "\n")

