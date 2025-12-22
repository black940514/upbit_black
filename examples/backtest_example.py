"""
Example: Backtest with Strategy

실거래 전략을 백테스트로 실행하는 예제
"""
from datetime import datetime, timedelta
import pandas as pd
from src.backtest import (
    BacktestRunner,
    BacktestConfig,
    BacktestDataLoader,
    quick_backtest
)
from src.data.event_bus import EventBus, CandleEvent
from src.strategy.strategies.pump_volume_strategy import PumpVolumeStrategy
from src.logging.json_logger import setup_json_logger
from collections import deque


def example_simple_ma_strategy():
    """간단한 이동평균 전략 백테스트"""
    
    print("\n" + "="*80)
    print("Example 1: Simple Moving Average Strategy")
    print("="*80 + "\n")
    
    # 샘플 데이터 생성 (실제로는 CSV나 API에서 로드)
    print("📥 Loading data...")
    
    start_time = datetime(2025, 1, 1, 9, 0)
    data = []
    
    for i in range(500):
        candle_time = start_time + timedelta(minutes=i)
        # 단순 uptrend 데이터
        base_price = 50000000
        price = base_price + (i * 5000) + ((-1)**i * 20000)  # 약간의 변동성
        
        data.append({
            'candle_date_time_kst': candle_time,
            'ticker': 'KRW-BTC',
            'opening_price': price,
            'high_price': price + 10000,
            'low_price': price - 10000,
            'trade_price': price + 5000,
            'candle_acc_trade_volume': 1.0 + (i % 10) * 0.1,
            'candle_acc_trade_price': price * 1.0
        })
    
    df = pd.DataFrame(data)
    
    print(f"   Loaded {len(df)} candles")
    print(f"   Period: {df.iloc[0]['candle_date_time_kst']} ~ {df.iloc[-1]['candle_date_time_kst']}")
    print()
    
    # 백테스트 설정
    config = BacktestConfig(
        initial_balance=1000000,
        maker_fee=0.0005,
        taker_fee=0.0005,
        slippage=0.001
    )
    
    # 전략 설정 함수
    def strategy_setup(event_bus: EventBus, order_executor):
        """이동평균 크로스 전략"""
        candles = deque(maxlen=20)
        position = {'has_position': False}
        
        def on_candle(event: CandleEvent):
            candles.append(event.close)
            
            if len(candles) < 20:
                return
            
            # 단기/장기 이동평균
            recent = list(candles)
            ma_short = sum(recent[-5:]) / 5
            ma_long = sum(recent[-20:]) / 20
            
            current_price = event.close
            
            # 골든 크로스 (매수)
            if ma_short > ma_long and not position['has_position']:
                result = order_executor.buy(
                    ticker=event.ticker,
                    amount=100000,
                    price=current_price,
                    reason=f"Golden Cross (MA5={ma_short:,.0f} > MA20={ma_long:,.0f})"
                )
                
                if result['success']:
                    position['has_position'] = True
                    print(f"   🟢 BUY @ ₩{current_price:,.0f} (MA Cross)")
            
            # 데드 크로스 (매도)
            elif ma_short < ma_long and position['has_position']:
                result = order_executor.sell(
                    ticker=event.ticker,
                    price=current_price,
                    reason=f"Dead Cross (MA5={ma_short:,.0f} < MA20={ma_long:,.0f})"
                )
                
                if result['success']:
                    position['has_position'] = False
                    pnl = result.get('pnl', 0)
                    print(f"   🔴 SELL @ ₩{current_price:,.0f} (P/L: ₩{pnl:,.0f})")
        
        event_bus.subscribe('candle', on_candle)
    
    # 백테스트 실행
    runner = BacktestRunner(df, strategy_setup, config)
    results = runner.run()
    
    # 결과 저장
    runner.save_results(results)


def example_pump_volume_backtest():
    """급등+거래량 전략 백테스트"""
    
    print("\n" + "="*80)
    print("Example 2: Pump + Volume Strategy Backtest")
    print("="*80 + "\n")
    
    # API에서 실제 데이터 로드
    print("📥 Loading real data from API...")
    
    try:
        df = BacktestDataLoader.load_from_api(
            ticker='KRW-BTC',
            count=200
        )
        
        print(f"   Loaded {len(df)} candles")
        print(f"   Period: {df.iloc[0]['candle_date_time_kst']} ~ {df.iloc[-1]['candle_date_time_kst']}")
        print()
        
    except Exception as e:
        print(f"❌ Failed to load data: {e}")
        return
    
    # 백테스트 설정
    config = BacktestConfig(
        initial_balance=1000000,
        maker_fee=0.0005,
        taker_fee=0.0005,
        slippage=0.001
    )
    
    # 전략 설정
    def strategy_setup(event_bus: EventBus, order_executor):
        """급등+거래량 전략"""
        strategy_config = {
            'n_minutes': 5,
            'pump_threshold': 0.03,
            'volume_lookback': 20
        }
        
        strategy = PumpVolumeStrategy(strategy_config)
        candles_buffer = []
        position = {'has_position': False}
        
        def on_candle(event: CandleEvent):
            # 버퍼에 추가
            candle_series = event.to_series()
            candles_buffer.append(candle_series)
            
            if len(candles_buffer) < 30:
                return
            
            # DataFrame 생성
            df_candles = pd.DataFrame(candles_buffer[-30:])
            
            # 신호 계산
            signal = strategy.calculate(df_candles)
            
            current_price = event.close
            
            # 매수 신호
            if signal and not position['has_position']:
                result = order_executor.buy(
                    ticker=event.ticker,
                    amount=100000,
                    price=current_price,
                    reason=f"Pump signal (pump={signal.pump:.2%}, vol={signal.volume_ratio:.1f}x)"
                )
                
                if result['success']:
                    position['has_position'] = True
                    position['entry_price'] = current_price
                    print(f"   🚀 BUY @ ₩{current_price:,.0f} (Pump: {signal.pump:.2%})")
            
            # 간단한 익절/손절
            elif position['has_position']:
                entry = position['entry_price']
                pnl_pct = (current_price - entry) / entry
                
                # +5% 익절 또는 -3% 손절
                if pnl_pct >= 0.05 or pnl_pct <= -0.03:
                    result = order_executor.sell(
                        ticker=event.ticker,
                        price=current_price,
                        reason=f"Take profit/Stop loss ({pnl_pct:+.2%})"
                    )
                    
                    if result['success']:
                        position['has_position'] = False
                        pnl = result.get('pnl', 0)
                        print(f"   💰 SELL @ ₩{current_price:,.0f} (P/L: ₩{pnl:,.0f})")
        
        event_bus.subscribe('candle', on_candle)
    
    # 백테스트 실행
    runner = BacktestRunner(df, strategy_setup, config)
    results = runner.run()
    
    # 결과 저장
    runner.save_results(results)


def example_csv_backtest():
    """CSV 파일로 백테스트"""
    
    print("\n" + "="*80)
    print("Example 3: Backtest from CSV")
    print("="*80 + "\n")
    
    # 먼저 샘플 CSV 생성
    print("📝 Creating sample CSV...")
    
    start_time = datetime(2025, 1, 1, 9, 0)
    data = []
    
    for i in range(300):
        candle_time = start_time + timedelta(minutes=i)
        price = 50000000 + (i * 10000)
        
        data.append({
            'candle_date_time_kst': candle_time,
            'opening_price': price,
            'high_price': price + 20000,
            'low_price': price - 20000,
            'trade_price': price + 10000,
            'candle_acc_trade_volume': 1.0,
            'candle_acc_trade_price': price * 1.0
        })
    
    df = pd.DataFrame(data)
    
    # CSV 저장
    csv_file = 'sample_candles.csv'
    BacktestDataLoader.save_to_csv(df, csv_file)
    
    print(f"   Saved to: {csv_file}")
    print()
    
    # CSV에서 로드
    print("📥 Loading from CSV...")
    loaded_df = BacktestDataLoader.load_from_csv(csv_file, ticker='KRW-BTC')
    
    print(f"   Loaded {len(loaded_df)} candles")
    print()
    
    # 간단한 전략으로 백테스트
    config = BacktestConfig(initial_balance=1000000)
    
    def simple_strategy(event_bus: EventBus, order_executor):
        """매 10개 캔들마다 매수/매도"""
        counter = {'count': 0, 'has_position': False}
        
        def on_candle(event: CandleEvent):
            counter['count'] += 1
            
            # 10개마다 매수
            if counter['count'] % 10 == 0 and not counter['has_position']:
                order_executor.buy(
                    ticker=event.ticker,
                    amount=100000,
                    price=event.close,
                    reason='Test buy'
                )
                counter['has_position'] = True
            
            # 5개 후 매도
            elif counter['count'] % 10 == 5 and counter['has_position']:
                order_executor.sell(
                    ticker=event.ticker,
                    price=event.close,
                    reason='Test sell'
                )
                counter['has_position'] = False
        
        event_bus.subscribe('candle', on_candle)
    
    # 백테스트 실행
    results = quick_backtest(loaded_df, simple_strategy, config, save_results=True)


def example_parameter_optimization():
    """파라미터 최적화 예제"""
    
    print("\n" + "="*80)
    print("Example 4: Parameter Optimization")
    print("="*80 + "\n")
    
    # 데이터 준비
    start_time = datetime(2025, 1, 1, 9, 0)
    data = []
    
    for i in range(200):
        candle_time = start_time + timedelta(minutes=i)
        price = 50000000 + (i * 10000)
        
        data.append({
            'candle_date_time_kst': candle_time,
            'ticker': 'KRW-BTC',
            'opening_price': price,
            'high_price': price + 20000,
            'low_price': price - 20000,
            'trade_price': price + 10000,
            'candle_acc_trade_volume': 1.0,
            'candle_acc_trade_price': price * 1.0
        })
    
    df = pd.DataFrame(data)
    
    # 파라미터 그리드
    ma_periods = [5, 10, 15, 20]
    
    best_result = None
    best_params = None
    
    for ma_period in ma_periods:
        print(f"\n🔍 Testing MA period: {ma_period}")
        
        def strategy(event_bus: EventBus, order_executor):
            candles = deque(maxlen=ma_period * 2)
            position = {'has_position': False}
            
            def on_candle(event: CandleEvent):
                candles.append(event.close)
                
                if len(candles) < ma_period:
                    return
                
                recent = list(candles)
                ma = sum(recent[-ma_period:]) / ma_period
                current = event.close
                
                if current > ma * 1.01 and not position['has_position']:
                    result = order_executor.buy(
                        ticker=event.ticker,
                        amount=100000,
                        price=current,
                        reason=f'Above MA{ma_period}'
                    )
                    if result['success']:
                        position['has_position'] = True
                
                elif current < ma * 0.99 and position['has_position']:
                    order_executor.sell(
                        ticker=event.ticker,
                        price=current,
                        reason=f'Below MA{ma_period}'
                    )
                    position['has_position'] = False
            
            event_bus.subscribe('candle', on_candle)
        
        # 백테스트 실행 (진행률 숨김)
        runner = BacktestRunner(df, strategy, BacktestConfig(initial_balance=1000000))
        results = runner.run(show_progress=False)
        
        total_pnl = results['metrics'].total_pnl
        print(f"   Result: ₩{total_pnl:,.0f}")
        
        if best_result is None or total_pnl > best_result:
            best_result = total_pnl
            best_params = ma_period
    
    print(f"\n🏆 Best Parameters:")
    print(f"   MA Period: {best_params}")
    print(f"   P/L: ₩{best_result:,.0f}")


if __name__ == "__main__":
    setup_json_logger()
    
    print("\n" + "="*80)
    print("BACKTEST EXAMPLES")
    print("="*80)
    
    print("\nSelect example:")
    print("1. Simple Moving Average Strategy")
    print("2. Pump + Volume Strategy (Real API data)")
    print("3. Backtest from CSV")
    print("4. Parameter Optimization")
    print()
    
    choice = input("Enter choice (1-4): ").strip()
    
    if choice == '1':
        example_simple_ma_strategy()
    elif choice == '2':
        example_pump_volume_backtest()
    elif choice == '3':
        example_csv_backtest()
    elif choice == '4':
        example_parameter_optimization()
    else:
        print("Invalid choice")

