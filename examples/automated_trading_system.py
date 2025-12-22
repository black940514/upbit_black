"""
Complete Trading System with Safe Order Execution

급등신호 -> 피보나치 -> 트리거 -> 안전한 주문 실행
"""
import time
from datetime import datetime
from pathlib import Path
from src.data.candle_fetcher import CandleFetcher
from src.strategy.strategies.pump_volume_strategy import (
    PumpVolumeStrategy,
    PumpVolumeMonitor
)
from src.analysis.fibonacci_calculator import FibonacciCalculator, FibonacciLevels, SwingPoints
from src.strategy.trigger_detector import TriggerDetector, format_trigger_event
from src.order.upbit_private_api import UpbitPrivateAPI
from src.order.safe_order_executor import SafeOrderExecutor, format_order_result
from src.order.order_reconciler import OrderReconciler, format_reconciliation_report
from src.storage.database import Database
from src.logging.json_logger import setup_json_logger, get_logger


logger = get_logger(__name__)


def generate_run_id(ticker: str, signal_time: datetime) -> str:
    """신호별 고유 run_id 생성"""
    time_str = signal_time.strftime("%Y%m%d_%H%M%S")
    ticker_short = ticker.replace("KRW-", "")
    return f"signal_{time_str}_{ticker_short}"


class FullAutomatedTradingSystem:
    """완전 자동화된 트레이딩 시스템"""
    
    def __init__(self, ticker: str, config: dict):
        self.ticker = ticker
        self.config = config
        
        # Database
        self.db = Database(config.get('database_path', 'data/trading.db'))
        
        # Market data
        self.fetcher = CandleFetcher(ticker)
        
        # Strategy
        self.strategy = PumpVolumeStrategy(config['strategy'])
        self.monitor = PumpVolumeMonitor(self.strategy, ticker)
        
        # Fibonacci
        self.fib_calculator = FibonacciCalculator(
            lookback_period=config.get('fib_lookback', 20)
        )
        
        # API and Order Executor
        self.api = UpbitPrivateAPI(dry_run=config.get('dry_run', True))
        self.order_executor = SafeOrderExecutor(
            api=self.api,
            db=self.db,
            config=config['order']
        )
        
        # Reconciler
        self.reconciler = OrderReconciler(
            api=self.api,
            db=self.db,
            config=config.get('reconciliation', {})
        )
        
        # Active detectors
        self.active_detectors = {}  # run_id -> TriggerDetector
        
        logger.info(
            "full_automated_system_initialized",
            extra={
                "ticker": ticker,
                "dry_run": config.get('dry_run', True)
            }
        )
        
        print("\n" + "="*80)
        print("🤖 Full Automated Trading System Initialized")
        print("="*80)
        print(f"Ticker:     {ticker}")
        print(f"Mode:       {'DRY RUN' if config.get('dry_run', True) else 'LIVE'}")
        print(f"Strategy:   Pump {config['strategy']['pump_threshold']*100}% + Volume")
        print(f"Max Amount: ₩{config['order']['max_total_amount']:,}")
        print("="*80 + "\n")
    
    def process_pump_signal(self, signal_data, df):
        """급등+거래량 신호 처리"""
        print("\n" + "="*80)
        print("🚨 PUMP + VOLUME SIGNAL")
        print("="*80)
        print(f"Time:   {signal_data.signal_time}")
        print(f"Pump:   {signal_data.pump_rate * 100:+.2f}%")
        print(f"Volume: {signal_data.volume_ratio:.2f}x")
        print()
        
        run_id = generate_run_id(self.ticker, signal_data.signal_time)
        
        # 중복 체크
        if self.db.get_fibonacci_by_run_id(run_id):
            print("⚠️  Signal already processed")
            print()
            return
        
        # 피보나치 레벨 계산
        print("📊 Calculating Fibonacci levels...")
        fib_levels = self.fib_calculator.calculate_from_signal(df, signal_data.signal_time)
        
        if fib_levels is None:
            print("❌ Failed to calculate Fibonacci levels")
            print()
            return
        
        print()
        print(self.fib_calculator.format_levels_for_display(fib_levels))
        print()
        
        # DB에 저장
        self.db.add_fibonacci_level(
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
        
        # 트리거 디텍터 활성화
        print(f"🎯 Activating entry trigger detector")
        detector = TriggerDetector(
            run_id=run_id,
            ticker=self.ticker,
            fib_levels=fib_levels,
            db=self.db,
            tolerance=self.config.get('trigger_tolerance', 0.01)
        )
        
        self.active_detectors[run_id] = detector
        print(f"   Monitoring: 38.2%, 50%, 61.8%")
        print("="*80 + "\n")
    
    def process_entry_trigger(self, event):
        """Entry trigger 발생시 주문 실행"""
        print()
        print(format_trigger_event(event))
        print()
        
        # 레벨 가격
        level_price = event.level_value
        
        # 주문 실행
        print("💰 Executing entry order...")
        print()
        
        result = self.order_executor.execute_entry_order(
            run_id=event.run_id,
            ticker=event.ticker,
            fib_level=event.level_name,
            level_price=level_price
        )
        
        print(format_order_result(result))
        print()
    
    def check_triggers(self, df):
        """활성 트리거 확인 및 주문 실행"""
        if not self.active_detectors:
            return
        
        for run_id, detector in list(self.active_detectors.items()):
            events = detector.process_candle_stream(df, current_idx=0)
            
            for event in events:
                self.process_entry_trigger(event)
            
            # 모든 레벨 트리거 완료시 디텍터 제거
            untriggered = detector.get_untriggered_levels()
            if len(untriggered) == 0:
                print(f"✅ All levels triggered for {run_id}")
                del self.active_detectors[run_id]
    
    def check_unfilled_orders(self):
        """미체결 주문 확인 및 취소"""
        cancelled = self.order_executor.check_and_cancel_unfilled_orders()
        
        if cancelled > 0:
            print(f"⚠️  Cancelled {cancelled} unfilled orders (timeout)")
    
    def restore_active_detectors(self):
        """재시작 후 활성 디텍터 복구"""
        print("🔄 Restoring active detectors...")
        
        recent_fibs = self.db.get_fibonacci_levels(ticker=self.ticker, limit=5)
        
        for fib_record in recent_fibs:
            triggers = self.db.get_entry_triggers(run_id=fib_record.run_id, is_triggered=False)
            
            if triggers:
                print(f"   {fib_record.run_id}")
                
                # FibonacciLevels 재구성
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
                    fib_236=0,
                    fib_382=fib_record.fib_382,
                    fib_500=fib_record.fib_500,
                    fib_618=fib_record.fib_618,
                    fib_786=0,
                    fib_100=fib_record.fib_100
                )
                
                detector = TriggerDetector(
                    run_id=fib_record.run_id,
                    ticker=self.ticker,
                    fib_levels=fib_levels,
                    db=self.db,
                    tolerance=self.config.get('trigger_tolerance', 0.01)
                )
                
                self.active_detectors[fib_record.run_id] = detector
        
        print(f"   Restored {len(self.active_detectors)} detectors")
        print()
    
    def run(self):
        """메인 실행 루프"""
        # ===== 1. Reconciliation 실행 =====
        print("🔄 Starting reconciliation...")
        results = self.reconciler.reconcile_all()
        
        # 안전모드 체크
        if self.db.is_safe_mode_active():
            print("\n❌ SYSTEM START BLOCKED")
            print("   Safe mode is active due to reconciliation discrepancies")
            print("   Please review and resolve:")
            print(format_reconciliation_report(results))
            print("\n   To continue:")
            print("   1. Review discrepancies")
            print("   2. Fix manually if needed")
            print("   3. Deactivate safe mode")
            return
        
        # ===== 2. 초기 데이터 로드 =====
        print("📈 Loading market data...")
        df = self.fetcher.fetch_candles(count=200)
        
        if df is None:
            print("❌ Failed to load data")
            return
        
        print(f"   Loaded {len(df)} candles")
        print()
        
        # ===== 3. 기존 활성 디텍터 복구 =====
        self.restore_active_detectors()
        
        print("="*80)
        print("🚀 Starting automated trading (60 sec interval)")
        print("="*80 + "\n")
        
        iteration = 0
        
        try:
            while True:
                time.sleep(60)
                
                iteration += 1
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Iteration #{iteration}")
                
                # 데이터 갱신
                df = self.fetcher.update_candles(count=20)
                
                if df is None:
                    print("  Failed to update data")
                    continue
                
                latest = df.iloc[0]
                print(f"  Close: ₩{latest['close']:,.0f}")
                
                # 1. 새 급등 신호 체크
                signal_data = self.monitor.check_signal(df)
                if signal_data:
                    self.process_pump_signal(signal_data, df)
                
                # 2. 활성 트리거 체크 및 주문 실행
                self.check_triggers(df)
                
                # 3. 미체결 주문 확인
                self.check_unfilled_orders()
                
                # 4. 활성 디텍터 상태
                if self.active_detectors:
                    print(f"  📍 {len(self.active_detectors)} active detectors")
                
                print()
                
        except KeyboardInterrupt:
            print("\n\n⏹️  Stopped by user")
        except Exception as e:
            print(f"\n\n❌ System error: {e}")
            logger.error("system_error", extra={"error": str(e)}, exc_info=True)


def main():
    """메인 실행"""
    setup_json_logger()
    
    # 설정
    config = {
        'dry_run': True,  # ⚠️ False로 변경시 실거래!
        'database_path': 'data/trading.db',
        
        'strategy': {
            'n_minutes': 5,
            'pump_threshold': 0.02,
            'volume_lookback': 60,
            'order_amount': 10000
        },
        
        'fib_lookback': 20,
        'trigger_tolerance': 0.01,
        
        'order': {
            'level_weights': {
                '382': 0.3,  # 38.2% 레벨에 30%
                '500': 0.4,  # 50% 레벨에 40%
                '618': 0.3   # 61.8% 레벨에 30%
            },
            'min_order_amount': 5000,
            'max_total_amount': 100000,  # 전략당 최대 10만원
            'unfilled_timeout_minutes': 10,
            'order_type': 'market'  # 'market' or 'limit'
        },
        
        'reconciliation': {
            'partial_fill_policy': 'cancel',  # 'cancel' or 'keep'
            'min_fill_ratio': 0.1,  # 10% 미만 체결시 취소
            'activate_safe_mode_on_discrepancy': True,
            'sync_timeout_seconds': 30
        }
    }
    
    # 시스템 생성 및 실행
    system = FullAutomatedTradingSystem('KRW-BTC', config)
    system.run()


if __name__ == "__main__":
    main()

