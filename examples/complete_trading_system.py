"""
Example: Complete Trading System with Entry Triggers

급등+거래량 신호 -> 피보나치 계산 -> 레벨 도달 감지 -> 반등 확인 -> Entry Trigger
"""
import time
from datetime import datetime
from src.data.candle_fetcher import CandleFetcher
from src.strategy.strategies.pump_volume_strategy import (
    PumpVolumeStrategy,
    PumpVolumeMonitor
)
from src.analysis.fibonacci_calculator import FibonacciCalculator
from src.strategy.trigger_detector import TriggerDetector, format_trigger_event
from src.storage.database import Database
from src.logging.json_logger import setup_json_logger, get_logger


logger = get_logger(__name__)


def generate_run_id(ticker: str, signal_time: datetime) -> str:
    """신호별 고유 run_id 생성"""
    time_str = signal_time.strftime("%Y%m%d_%H%M%S")
    ticker_short = ticker.replace("KRW-", "")
    return f"signal_{time_str}_{ticker_short}"


class TradingSystemManager:
    """통합 트레이딩 시스템 매니저"""
    
    def __init__(self, ticker: str, config: dict, db: Database):
        self.ticker = ticker
        self.config = config
        self.db = db
        
        # 컴포넌트 초기화
        self.fetcher = CandleFetcher(ticker)
        self.strategy = PumpVolumeStrategy(config['strategy'])
        self.monitor = PumpVolumeMonitor(self.strategy, ticker)
        self.fib_calculator = FibonacciCalculator(
            lookback_period=config.get('fib_lookback', 20)
        )
        
        # 활성 트리거 디텍터들
        self.active_detectors = {}  # run_id -> TriggerDetector
        
        logger.info(
            "trading_system_initialized",
            extra={"ticker": ticker, "config": config}
        )
    
    def process_pump_signal(self, signal_data, df):
        """급등+거래량 신호 처리"""
        print("\n" + "="*80)
        print("🚨 PUMP + VOLUME SIGNAL DETECTED! 🚨")
        print("="*80)
        print(f"Ticker:       {self.ticker}")
        print(f"Time:         {signal_data.signal_time}")
        print(f"Pump Rate:    {signal_data.pump_rate * 100:+.2f}%")
        print(f"Price:        ₩{signal_data.price_ago:,.0f} → ₩{signal_data.price_now:,.0f}")
        print(f"Volume:       {signal_data.volume_ratio:.2f}x peak")
        print()
        
        # run_id 생성
        run_id = generate_run_id(self.ticker, signal_data.signal_time)
        
        # 중복 체크
        existing_fib = self.db.get_fibonacci_by_run_id(run_id)
        if existing_fib:
            print("⚠️  Signal already processed (duplicate prevented)")
            print()
            return
        
        # 피보나치 레벨 계산
        print("📊 Calculating Fibonacci levels...")
        fib_levels = self.fib_calculator.calculate_from_signal(
            df=df,
            signal_time=signal_data.signal_time
        )
        
        if fib_levels is None:
            print("❌ Failed to calculate Fibonacci levels")
            print()
            return
        
        # 화면 출력
        print()
        print(self.fib_calculator.format_levels_for_display(fib_levels))
        print()
        
        # DB에 저장
        print("💾 Saving Fibonacci levels to database...")
        fib_record = self.db.add_fibonacci_level(
            run_id=run_id,
            ticker=self.ticker,
            signal_time=signal_data.signal_time,
            swing_low=fib_levels.swing_points.swing_low,
            swing_high=fib_levels.swing_points.swing_high,
            swing_range=fib_levels.swing_points.swing_range,
            fib_0=fib_levels.fib_0,
            fib_382=fib_levels.fib_382,
            fib_500=fib_levels.fib_500,
            fib_618=fib_levels.fib_618,
            fib_100=fib_levels.fib_100,
            lookback_period=self.fib_calculator.lookback_period
        )
        
        if fib_record:
            print(f"✅ Saved (ID: {fib_record.id})")
        else:
            print("⚠️  Already exists")
        
        # 트리거 디텍터 생성 및 활성화
        print(f"\n🎯 Activating entry trigger detector for run_id: {run_id}")
        detector = TriggerDetector(
            run_id=run_id,
            ticker=self.ticker,
            fib_levels=fib_levels,
            db=self.db,
            tolerance=self.config.get('trigger_tolerance', 0.01)
        )
        
        self.active_detectors[run_id] = detector
        
        print(f"   Monitoring levels: 38.2%, 50%, 61.8%")
        print(f"   Waiting for price retracement and bounce confirmation...")
        print("="*80)
        print()
    
    def check_active_triggers(self, df):
        """활성 트리거 디텍터들 확인"""
        if not self.active_detectors:
            return
        
        for run_id, detector in list(self.active_detectors.items()):
            # 트리거 체크
            events = detector.process_candle_stream(df, current_idx=0)
            
            for event in events:
                # Entry trigger 발생!
                print()
                print(format_trigger_event(event))
                print()
                
                logger.info(
                    "dry_run_entry_trigger",
                    extra={
                        "action": "DRY_RUN_ENTRY",
                        **event.to_dict()
                    }
                )
            
            # 모든 레벨이 트리거되었으면 디텍터 비활성화
            untriggered = detector.get_untriggered_levels()
            if len(untriggered) == 0:
                print(f"✅ All levels triggered for {run_id} - deactivating detector")
                del self.active_detectors[run_id]
    
    def show_active_detectors_status(self):
        """활성 디텍터 상태 출력"""
        if not self.active_detectors:
            return
        
        print("\n📍 Active Entry Trigger Detectors:")
        for run_id, detector in self.active_detectors.items():
            untriggered = detector.get_untriggered_levels()
            print(f"  {run_id}: Waiting for {', '.join(untriggered)}%")


def monitor_full_system():
    """전체 시스템 통합 모니터링"""
    
    print("\n=== Complete Trading System with Entry Triggers ===\n")
    
    ticker = "KRW-BTC"
    
    config = {
        'strategy': {
            'n_minutes': 5,
            'pump_threshold': 0.02,
            'volume_lookback': 60,
            'order_amount': 10000
        },
        'fib_lookback': 20,
        'trigger_tolerance': 0.01  # 1% tolerance for level touch
    }
    
    db = Database("data/trading.db")
    
    print(f"Monitoring: {ticker}")
    print(f"Strategy: Pump {config['strategy']['pump_threshold']*100}% in {config['strategy']['n_minutes']} min")
    print(f"Fibonacci lookback: {config['fib_lookback']} candles")
    print(f"Trigger tolerance: {config['trigger_tolerance']*100}%")
    print()
    
    # 시스템 매니저 초기화
    system = TradingSystemManager(ticker, config, db)
    
    # 초기 데이터 로드
    print("Loading initial data...")
    required_candles = 200
    df = system.fetcher.fetch_candles(count=required_candles)
    
    if df is None:
        print("Failed to fetch data")
        return
    
    print(f"Loaded {len(df)} candles")
    print(f"Latest: {df.index[0]}")
    print()
    
    # 초기 신호 체크
    print("Checking for initial signals...")
    signal_data = system.monitor.check_signal(df)
    
    if signal_data:
        system.process_pump_signal(signal_data, df)
    else:
        print("No initial signal")
        print()
    
    # 기존 활성 신호 복구 (프로그램 재시작 대응)
    print("Loading existing active signals...")
    recent_fibs = db.get_fibonacci_levels(ticker=ticker, limit=5)
    
    for fib_record in recent_fibs:
        # 트리거되지 않은 레벨이 있는지 확인
        triggers = db.get_entry_triggers(run_id=fib_record.run_id, is_triggered=False)
        
        if triggers:
            print(f"  Restoring detector for {fib_record.run_id}")
            
            # FibonacciLevels 재구성
            from src.analysis.fibonacci_calculator import FibonacciLevels, SwingPoints
            
            swing_points = SwingPoints(
                swing_low=fib_record.swing_low,
                swing_low_time=fib_record.signal_time,
                swing_high=fib_record.swing_high,
                swing_high_time=fib_record.signal_time,
                swing_range=fib_record.swing_range
            )
            
            fib_levels = FibonacciLevels(
                swing_points=swing_points,
                fib_0=fib_record.fib_0,
                fib_236=0,  # Not stored
                fib_382=fib_record.fib_382,
                fib_500=fib_record.fib_500,
                fib_618=fib_record.fib_618,
                fib_786=0,  # Not stored
                fib_100=fib_record.fib_100
            )
            
            # 디텍터 생성
            detector = TriggerDetector(
                run_id=fib_record.run_id,
                ticker=ticker,
                fib_levels=fib_levels,
                db=db,
                tolerance=config['trigger_tolerance']
            )
            
            system.active_detectors[fib_record.run_id] = detector
    
    print(f"Restored {len(system.active_detectors)} active detectors")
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
            df = system.fetcher.update_candles(count=20)
            
            if df is None:
                print("  Failed to update data")
                continue
            
            # 현재 상태
            latest = df.iloc[0]
            print(f"  Close: ₩{latest['close']:,.0f}, Volume: {latest['volume']:.2f}")
            
            # 1. 새로운 급등+거래량 신호 체크
            signal_data = system.monitor.check_signal(df)
            
            if signal_data:
                system.process_pump_signal(signal_data, df)
            
            # 2. 활성 트리거 디텍터들 체크
            system.check_active_triggers(df)
            
            # 3. 활성 디텍터 상태 출력
            system.show_active_detectors_status()
            
            print()
    
    except KeyboardInterrupt:
        print("\n\nStopped by user")
        show_final_summary(db, ticker)


def show_final_summary(db: Database, ticker: str):
    """최종 요약"""
    print("\n" + "="*80)
    print("FINAL SUMMARY")
    print("="*80 + "\n")
    
    # 피보나치 레벨
    fibs = db.get_fibonacci_levels(ticker=ticker, limit=10)
    print(f"Total Fibonacci signals: {len(fibs)}")
    
    # 트리거 현황
    all_triggers = db.get_entry_triggers(ticker=ticker)
    triggered = [t for t in all_triggers if t.is_triggered]
    
    print(f"Total entry triggers: {len(triggered)} / {len(all_triggers)}")
    
    if triggered:
        print("\nRecent Entry Triggers:")
        for i, trigger in enumerate(triggered[-5:], 1):
            print(f"\n{i}. {trigger.run_id} - {trigger.fib_level}%")
            print(f"   Touch:   {trigger.touch_time}")
            print(f"   Trigger: {trigger.trigger_time}")
            print(f"   Bounce:  ₩{trigger.bounce_candle_open:,.0f} → ₩{trigger.bounce_candle_close:,.0f}")


if __name__ == "__main__":
    setup_json_logger()
    monitor_full_system()

