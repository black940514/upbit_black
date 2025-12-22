"""
Example: Pump & Volume Breakout Strategy with Real-time Monitoring

N분 급등 + 거래량 전고점 돌파 신호 감지 예제
"""
import time
from datetime import datetime
from src.data.candle_fetcher import CandleFetcher
from src.strategy.strategies.pump_volume_strategy import (
    PumpVolumeStrategy,
    PumpVolumeMonitor
)
from src.logging.json_logger import setup_json_logger


def print_separator():
    """구분선 출력"""
    print("=" * 80)


def print_signal_info(signal_data, ticker):
    """신호 정보 출력"""
    print_separator()
    print(f"🚨 PUMP + VOLUME SIGNAL DETECTED! 🚨")
    print_separator()
    print(f"Ticker:       {ticker}")
    print(f"Time:         {signal_data.signal_time}")
    print(f"Pump Rate:    {signal_data.pump_rate * 100:+.2f}%")
    print(f"Price Now:    ₩{signal_data.price_now:,.0f}")
    print(f"Price Ago:    ₩{signal_data.price_ago:,.0f}")
    print(f"Volume Now:   {signal_data.volume_now:.2f}")
    print(f"Volume Peak:  {signal_data.volume_peak:.2f}")
    print(f"Volume Ratio: {signal_data.volume_ratio:.2f}x")
    print_separator()
    print()


def monitor_single_ticker():
    """단일 종목 모니터링 예제"""
    print("\n=== Pump & Volume Strategy - Single Ticker Monitor ===\n")
    
    # 설정
    ticker = "KRW-BTC"
    
    # 전략 설정
    strategy_config = {
        'n_minutes': 5,           # 5분 급등
        'pump_threshold': 0.02,   # 2% 이상 급등
        'volume_lookback': 60,    # 60분 거래량 비교
        'order_amount': 10000     # 10,000원 (드라이런)
    }
    
    print(f"Monitoring: {ticker}")
    print(f"Config:")
    print(f"  - N minutes: {strategy_config['n_minutes']}")
    print(f"  - Pump threshold: {strategy_config['pump_threshold'] * 100}%")
    print(f"  - Volume lookback: {strategy_config['volume_lookback']} candles")
    print()
    
    # 초기화
    fetcher = CandleFetcher(ticker)
    strategy = PumpVolumeStrategy(strategy_config)
    monitor = PumpVolumeMonitor(strategy, ticker)
    
    # 초기 데이터 로드
    print("Loading initial data...")
    df = fetcher.fetch_candles(count=100)
    
    if df is None:
        print("Failed to fetch initial data")
        return
    
    print(f"Loaded {len(df)} candles")
    print(f"Latest: {df.index[0]}")
    print()
    
    # 초기 신호 체크
    signal_data = monitor.check_signal(df)
    if signal_data:
        print_signal_info(signal_data, ticker)
    else:
        print("No initial signal")
        print()
    
    # 실시간 모니터링
    print("Starting real-time monitoring...")
    print("Checking every 60 seconds. Press Ctrl+C to stop.")
    print()
    
    iteration = 0
    
    try:
        while True:
            time.sleep(60)  # 1분 대기
            
            iteration += 1
            print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Iteration #{iteration}")
            
            # 데이터 갱신
            df = fetcher.update_candles(count=20)
            
            if df is None:
                print("  Failed to update data")
                continue
            
            # 현재 상태 출력
            latest = df.iloc[0]
            print(f"  Latest: {df.index[0]}")
            print(f"  Close: ₩{latest['close']:,.0f}, Volume: {latest['volume']:.2f}")
            
            # 신호 체크
            signal_data = monitor.check_signal(df)
            
            if signal_data:
                print_signal_info(signal_data, ticker)
                
                # 드라이런 주문 로그 (실제 주문하지 않음)
                print("📝 DRY RUN ORDER LOG:")
                print(f"  Action: BUY")
                print(f"  Amount: ₩{strategy_config['order_amount']:,}")
                print(f"  Price: ₩{signal_data.price_now:,.0f}")
                print(f"  ** This is DRY RUN - No actual order placed **")
                print()
            else:
                # 신호 상세 정보 (디버깅용)
                details = strategy.get_signal_details(df)
                sd = details['signal_data']
                
                print(f"  No signal (Pump: {sd['pump_rate']*100:+.2f}%, " +
                      f"Vol Ratio: {sd['volume_ratio']:.2f}x)")
            
            print()
    
    except KeyboardInterrupt:
        print("\n\nMonitoring stopped by user")
        
        # 히스토리 출력
        history = monitor.get_signal_history()
        print(f"\nTotal signals detected: {len(history)}")
        
        if history:
            print("\nSignal History:")
            for i, sig in enumerate(history, 1):
                print(f"  {i}. {sig['signal_time']} - " +
                      f"Pump: {sig['pump_rate']*100:.2f}%, " +
                      f"Vol: {sig['volume_ratio']:.2f}x")


def monitor_multiple_tickers():
    """다중 종목 모니터링 예제"""
    print("\n=== Pump & Volume Strategy - Multiple Tickers Monitor ===\n")
    
    # 모니터링할 종목들
    tickers = ["KRW-BTC", "KRW-ETH", "KRW-XRP"]
    
    # 전략 설정
    strategy_config = {
        'n_minutes': 3,           # 3분 급등
        'pump_threshold': 0.03,   # 3% 이상 급등
        'volume_lookback': 30,    # 30분 거래량 비교
        'order_amount': 10000
    }
    
    print(f"Monitoring: {', '.join(tickers)}")
    print(f"Pump threshold: {strategy_config['pump_threshold'] * 100}%")
    print(f"N minutes: {strategy_config['n_minutes']}")
    print()
    
    # 각 종목별 fetcher, monitor 생성
    monitors = {}
    fetchers = {}
    
    for ticker in tickers:
        fetchers[ticker] = CandleFetcher(ticker)
        strategy = PumpVolumeStrategy(strategy_config)
        monitors[ticker] = PumpVolumeMonitor(strategy, ticker)
        
        # 초기 데이터 로드
        print(f"Loading {ticker}...")
        df = fetchers[ticker].fetch_candles(count=50)
        if df is not None:
            print(f"  ✓ Loaded {len(df)} candles")
    
    print("\nStarting monitoring (60 sec interval)...")
    print()
    
    try:
        iteration = 0
        while True:
            time.sleep(60)
            iteration += 1
            
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Iteration #{iteration}")
            
            for ticker in tickers:
                # 데이터 갱신
                df = fetchers[ticker].update_candles(count=10)
                
                if df is None:
                    continue
                
                # 신호 체크
                signal_data = monitors[ticker].check_signal(df)
                
                if signal_data:
                    print(f"  🚨 {ticker}: SIGNAL! Pump {signal_data.pump_rate*100:+.2f}%, " +
                          f"Vol {signal_data.volume_ratio:.2f}x")
                else:
                    latest_price = df['close'].iloc[0]
                    print(f"  ✓ {ticker}: ₩{latest_price:,.0f}")
            
            print()
    
    except KeyboardInterrupt:
        print("\n\nStopped")
        
        # 각 종목별 히스토리
        for ticker in tickers:
            history = monitors[ticker].get_signal_history()
            print(f"{ticker}: {len(history)} signals")


def backtest_on_data():
    """과거 데이터로 백테스트"""
    print("\n=== Pump & Volume Strategy - Backtest ===\n")
    
    ticker = "KRW-BTC"
    
    strategy_config = {
        'n_minutes': 5,
        'pump_threshold': 0.02,
        'volume_lookback': 60,
        'order_amount': 10000
    }
    
    print(f"Backtesting on {ticker}")
    print()
    
    # 데이터 가져오기
    fetcher = CandleFetcher(ticker)
    df = fetcher.fetch_candles(count=200)
    
    if df is None:
        print("Failed to fetch data")
        return
    
    print(f"Data period: {df.index[-1]} to {df.index[0]}")
    print(f"Total candles: {len(df)}")
    print()
    
    # 전략 초기화
    strategy = PumpVolumeStrategy(strategy_config)
    
    # 각 시점에서 신호 체크
    signals_found = []
    
    print("Scanning for signals...")
    
    for i in range(len(df) - strategy.min_data_required):
        # i번째 캔들을 "현재"로 가정하고 분석
        window = df.iloc[i:i+strategy.min_data_required+10]
        
        signal_data = strategy.analyze_signal(window)
        
        if signal_data.is_signal:
            signals_found.append(signal_data)
    
    print(f"\nSignals found: {len(signals_found)}")
    print()
    
    if signals_found:
        print("Signal Details:")
        for i, sig in enumerate(signals_found, 1):
            print(f"{i}. {sig.signal_time}")
            print(f"   Pump: {sig.pump_rate*100:+.2f}% ({sig.price_ago:,.0f} → {sig.price_now:,.0f})")
            print(f"   Volume: {sig.volume_ratio:.2f}x ({sig.volume_peak:.2f} → {sig.volume_now:.2f})")
            print()


if __name__ == "__main__":
    # Setup logging
    setup_json_logger()
    
    # 원하는 예제 선택
    print("\nSelect example:")
    print("1. Single ticker monitoring")
    print("2. Multiple tickers monitoring")
    print("3. Backtest on historical data")
    print()
    
    choice = input("Enter choice (1-3): ").strip()
    
    if choice == "1":
        monitor_single_ticker()
    elif choice == "2":
        monitor_multiple_tickers()
    elif choice == "3":
        backtest_on_data()
    else:
        print("Invalid choice. Running single ticker monitoring...")
        monitor_single_ticker()

