"""
Example: Fibonacci Retracement with Pump+Volume Strategy

급등+거래량 신호 발생시 피보나치 레벨을 계산하고 DB에 저장하는 예제
"""
import time
from datetime import datetime
from src.data.candle_fetcher import CandleFetcher
from src.strategy.strategies.pump_volume_strategy import (
    PumpVolumeStrategy,
    PumpVolumeMonitor
)
from src.analysis.fibonacci_calculator import FibonacciCalculator
from src.storage.database import Database
from src.logging.json_logger import setup_json_logger, get_logger


logger = get_logger(__name__)


def generate_run_id(ticker: str, signal_time: datetime) -> str:
    """
    신호별 고유 run_id 생성
    
    Format: signal_{YYYYMMDD}_{HHMMSS}_{TICKER}
    """
    time_str = signal_time.strftime("%Y%m%d_%H%M%S")
    ticker_short = ticker.replace("KRW-", "")
    return f"signal_{time_str}_{ticker_short}"


def monitor_with_fibonacci():
    """피보나치 레벨 계산을 포함한 모니터링"""
    
    print("\n=== Pump+Volume Strategy with Fibonacci Levels ===\n")
    
    # 설정
    ticker = "KRW-BTC"
    
    strategy_config = {
        'n_minutes': 5,
        'pump_threshold': 0.02,
        'volume_lookback': 60,
        'order_amount': 10000
    }
    
    fib_lookback = 20  # Swing Low를 찾을 기간
    
    print(f"Monitoring: {ticker}")
    print(f"Strategy: Pump {strategy_config['pump_threshold']*100}% in {strategy_config['n_minutes']} min")
    print(f"Fibonacci lookback: {fib_lookback} candles")
    print()
    
    # 초기화
    fetcher = CandleFetcher(ticker)
    strategy = PumpVolumeStrategy(strategy_config)
    monitor = PumpVolumeMonitor(strategy, ticker)
    fib_calculator = FibonacciCalculator(lookback_period=fib_lookback)
    db = Database("data/trading.db")
    
    # 초기 데이터 로드 (충분한 양)
    print("Loading initial data...")
    required_candles = max(
        strategy_config['volume_lookback'],
        strategy_config['n_minutes'],
        fib_lookback
    ) + 50
    
    df = fetcher.fetch_candles(count=min(required_candles, 200))
    
    if df is None:
        print("Failed to fetch initial data")
        return
    
    print(f"Loaded {len(df)} candles")
    print(f"Latest: {df.index[0]}")
    print()
    
    # 초기 신호 체크
    print("Checking for signals in initial data...")
    signal_data = monitor.check_signal(df)
    
    if signal_data:
        process_signal_with_fibonacci(
            signal_data=signal_data,
            ticker=ticker,
            df=df,
            fib_calculator=fib_calculator,
            db=db
        )
    else:
        print("No initial signal")
    
    print()
    print("="*80)
    print("Starting real-time monitoring (60 sec interval)")
    print("Press Ctrl+C to stop")
    print("="*80)
    print()
    
    iteration = 0
    
    try:
        while True:
            time.sleep(60)
            
            iteration += 1
            timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            print(f"[{timestamp}] Iteration #{iteration}")
            
            # 데이터 갱신
            df = fetcher.update_candles(count=20)
            
            if df is None:
                print("  Failed to update data")
                continue
            
            # 현재 상태
            latest = df.iloc[0]
            print(f"  Close: ₩{latest['close']:,.0f}, Volume: {latest['volume']:.2f}")
            
            # 신호 체크
            signal_data = monitor.check_signal(df)
            
            if signal_data:
                print()
                process_signal_with_fibonacci(
                    signal_data=signal_data,
                    ticker=ticker,
                    df=df,
                    fib_calculator=fib_calculator,
                    db=db
                )
            else:
                details = strategy.get_signal_details(df)
                sd = details['signal_data']
                print(f"  No signal (Pump: {sd['pump_rate']*100:+.2f}%, " +
                      f"Vol: {sd['volume_ratio']:.2f}x)")
            
            print()
    
    except KeyboardInterrupt:
        print("\n\nStopped by user")
        show_summary(db, ticker)


def process_signal_with_fibonacci(
    signal_data,
    ticker: str,
    df,
    fib_calculator: FibonacciCalculator,
    db: Database
):
    """신호 발생시 피보나치 레벨 계산 및 저장"""
    
    print("="*80)
    print("🚨 PUMP + VOLUME SIGNAL DETECTED! 🚨")
    print("="*80)
    print(f"Ticker:       {ticker}")
    print(f"Time:         {signal_data.signal_time}")
    print(f"Pump Rate:    {signal_data.pump_rate * 100:+.2f}%")
    print(f"Price:        ₩{signal_data.price_ago:,.0f} → ₩{signal_data.price_now:,.0f}")
    print(f"Volume:       {signal_data.volume_ratio:.2f}x peak")
    print()
    
    # run_id 생성
    run_id = generate_run_id(ticker, signal_data.signal_time)
    print(f"Run ID: {run_id}")
    print()
    
    # 중복 체크
    existing = db.get_fibonacci_by_run_id(run_id)
    if existing:
        print("⚠️  Fibonacci levels already calculated for this signal (duplicate prevented)")
        print()
        return
    
    # 피보나치 레벨 계산
    print("Calculating Fibonacci levels...")
    fib_levels = fib_calculator.calculate_from_signal(
        df=df,
        signal_time=signal_data.signal_time
    )
    
    if fib_levels is None:
        print("❌ Failed to calculate Fibonacci levels (insufficient data)")
        print()
        return
    
    # 화면 출력
    print()
    print(fib_calculator.format_levels_for_display(fib_levels))
    print()
    
    # DB에 저장
    print("Saving to database...")
    fib_record = db.add_fibonacci_level(
        run_id=run_id,
        ticker=ticker,
        signal_time=signal_data.signal_time,
        swing_low=fib_levels.swing_points.swing_low,
        swing_high=fib_levels.swing_points.swing_high,
        swing_range=fib_levels.swing_points.swing_range,
        fib_0=fib_levels.fib_0,
        fib_382=fib_levels.fib_382,
        fib_500=fib_levels.fib_500,
        fib_618=fib_levels.fib_618,
        fib_100=fib_levels.fib_100,
        lookback_period=fib_calculator.lookback_period
    )
    
    if fib_record:
        print(f"✅ Saved to database (ID: {fib_record.id})")
    else:
        print("⚠️  Already exists in database (duplicate prevented)")
    
    print()
    print("📝 DRY RUN - No actual order placed")
    print("="*80)
    print()
    
    # 로그 기록
    logger.info(
        "fibonacci_levels_calculated",
        extra={
            "run_id": run_id,
            "ticker": ticker,
            "signal_time": signal_data.signal_time.isoformat(),
            "swing_low": fib_levels.swing_points.swing_low,
            "swing_high": fib_levels.swing_points.swing_high,
            "fib_382": fib_levels.fib_382,
            "fib_500": fib_levels.fib_500,
            "fib_618": fib_levels.fib_618
        }
    )


def show_summary(db: Database, ticker: str):
    """요약 정보 출력"""
    print("\n" + "="*80)
    print("SUMMARY")
    print("="*80 + "\n")
    
    # 피보나치 레벨 히스토리
    fib_records = db.get_fibonacci_levels(ticker=ticker, limit=10)
    
    print(f"Total Fibonacci levels calculated: {len(fib_records)}")
    
    if fib_records:
        print("\nRecent Fibonacci Levels:")
        for i, fib in enumerate(fib_records, 1):
            print(f"\n{i}. {fib.run_id}")
            print(f"   Time: {fib.signal_time}")
            print(f"   Swing: ₩{fib.swing_low:,.0f} - ₩{fib.swing_high:,.0f}")
            print(f"   38.2%: ₩{fib.fib_382:,.0f}")
            print(f"   50.0%: ₩{fib.fib_500:,.0f}")
            print(f"   61.8%: ₩{fib.fib_618:,.0f}")


def view_saved_fibonacci_levels():
    """저장된 피보나치 레벨 조회"""
    print("\n=== Saved Fibonacci Levels ===\n")
    
    db = Database("data/trading.db")
    
    # 모든 레벨 조회
    all_fibs = db.get_fibonacci_levels(limit=20)
    
    if not all_fibs:
        print("No fibonacci levels found in database")
        return
    
    print(f"Total records: {len(all_fibs)}\n")
    
    for i, fib in enumerate(all_fibs, 1):
        print(f"{i}. {fib.run_id}")
        print(f"   Ticker: {fib.ticker}")
        print(f"   Time: {fib.signal_time}")
        print(f"   Swing Low:  ₩{fib.swing_low:,.0f} @ {fib.swing_points.swing_low_time if hasattr(fib, 'swing_points') else 'N/A'}")
        print(f"   Swing High: ₩{fib.swing_high:,.0f}")
        print(f"   Range: ₩{fib.swing_range:,.0f}")
        print(f"   Fibonacci Levels:")
        print(f"     0%   (High): ₩{fib.fib_0:,.0f}")
        print(f"     38.2%:      ₩{fib.fib_382:,.0f}")
        print(f"     50.0%:      ₩{fib.fib_500:,.0f}")
        print(f"     61.8%:      ₩{fib.fib_618:,.0f}")
        print(f"     100% (Low): ₩{fib.fib_100:,.0f}")
        print(f"   Lookback: {fib.lookback_period} candles")
        print()


if __name__ == "__main__":
    setup_json_logger()
    
    print("\nSelect option:")
    print("1. Monitor with Fibonacci calculation")
    print("2. View saved Fibonacci levels")
    print()
    
    choice = input("Enter choice (1-2): ").strip()
    
    if choice == "1":
        monitor_with_fibonacci()
    elif choice == "2":
        view_saved_fibonacci_levels()
    else:
        print("Invalid choice")

