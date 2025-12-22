"""
Complete Automated Trading System with Position Management

급등신호 -> 피보나치 -> 트리거 -> 주문 -> 포지션 관리
"""
import time
from datetime import datetime
from pathlib import Path
from src.data.candle_fetcher import CandleFetcher
from src.strategy.strategies.pump_volume_strategy import (
    PumpVolumeStrategy,
    PumpVolumeMonitor
)
from src.analysis.fibonacci_calculator import FibonacciCalculator
from src.strategy.trigger_detector import TriggerDetector
from src.order.upbit_private_api import UpbitPrivateAPI
from src.order.safe_order_executor import SafeOrderExecutor
from src.order.order_reconciler import OrderReconciler, format_reconciliation_report
from src.risk.position_manager import PositionManager
from src.storage.database import Database
from src.logging.json_logger import setup_json_logger, get_logger


logger = get_logger(__name__)


class FullTradingSystem:
    """
    완전한 자동매매 시스템
    
    Flow:
    1. Reconciliation (시작시)
    2. 급등 신호 감지
    3. 피보나치 레벨 계산
    4. 진입 트리거 감지
    5. 안전한 분할 매수
    6. 포지션 모니터링 및 자동 청산
    """
    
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
        
        # API
        self.api = UpbitPrivateAPI(dry_run=config.get('dry_run', True))
        
        # Order Executor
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
        
        # Position Manager (NEW!)
        self.position_manager = PositionManager(
            api=self.api,
            db=self.db,
            config=config['position_management']
        )
        
        # Active detectors
        self.active_detectors = {}  # run_id -> TriggerDetector
        
        logger.info(
            "full_trading_system_initialized",
            extra={
                "ticker": ticker,
                "dry_run": config.get('dry_run', True)
            }
        )
        
        print("\n" + "="*80)
        print("🤖 Full Automated Trading System with Position Management")
        print("="*80)
        print(f"Ticker:         {ticker}")
        print(f"Mode:           {'DRY RUN' if config.get('dry_run', True) else 'LIVE'}")
        print(f"Strategy:       Pump {config['strategy']['pump_threshold']*100}% + Volume")
        print(f"Max Amount:     ₩{config['order']['max_total_amount']:,}")
        print(f"Stop Loss:      {'Enabled' if config['position_management']['stop_loss']['enabled'] else 'Disabled'}")
        print(f"Take Profit:    {'Enabled' if config['position_management']['take_profit']['enabled'] else 'Disabled'}")
        print(f"Trailing Stop:  {'Enabled' if config['position_management']['trailing_stop']['enabled'] else 'Disabled'}")
        print("="*80 + "\n")
    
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
                
                # 4. 포지션 모니터링 및 자동 청산 (NEW!)
                self.monitor_and_exit_positions(latest['close'])
                
                # 5. 활성 디텍터 상태
                if self.active_detectors:
                    print(f"  📍 {len(self.active_detectors)} active detectors")
                
                # 6. 활성 포지션 요약
                active_positions = self.db.get_active_positions()
                if active_positions:
                    print(f"  💼 {len(active_positions)} active positions")
                
                print()
                
        except KeyboardInterrupt:
            print("\n\n⏹️  Stopped by user")
        except Exception as e:
            print(f"\n\n❌ System error: {e}")
            logger.error("system_error", extra={"error": str(e)}, exc_info=True)
    
    def process_pump_signal(self, signal_data, df):
        """급등 신호 처리"""
        print(f"\n🚀 PUMP SIGNAL: {signal_data.ticker}")
        print(f"   Pump:   {signal_data.pump:+.2%}")
        print(f"   Volume: {signal_data.volume_ratio:.1f}x peak")
        
        # 피보나치 레벨 계산
        run_id = f"{self.ticker}_{signal_data.signal_time.strftime('%Y%m%d%H%M%S')}"
        
        fib_levels = self.fib_calculator.calculate(
            candles=df,
            signal_time=signal_data.signal_time
        )
        
        if fib_levels:
            # DB 저장
            saved = self.fib_calculator.save_to_db(
                db=self.db,
                run_id=run_id,
                ticker=self.ticker,
                signal_time=signal_data.signal_time,
                fib_levels=fib_levels
            )
            
            if saved:
                print(f"   ✅ Fibonacci levels saved (run_id: {run_id})")
                
                # 트리거 디텍터 생성
                detector = TriggerDetector(
                    db=self.db,
                    run_id=run_id,
                    ticker=self.ticker,
                    fib_levels=fib_levels
                )
                
                self.active_detectors[run_id] = detector
    
    def check_triggers(self, df):
        """활성 트리거 체크"""
        for run_id, detector in list(self.active_detectors.items()):
            trigger_event = detector.check_triggers(df)
            
            if trigger_event:
                print(f"\n🎯 ENTRY TRIGGER: {trigger_event.fib_level}")
                
                # 주문 실행
                order_result = self.order_executor.execute_split_buy(
                    run_id=run_id,
                    ticker=self.ticker,
                    fib_level=trigger_event.fib_level,
                    current_price=trigger_event.current_price
                )
                
                # 포지션 생성 (주문 체결 가정)
                if order_result['order_placed']:
                    self.create_position_from_order(
                        run_id=run_id,
                        order_result=order_result,
                        fib_levels=detector.fib_levels
                    )
    
    def create_position_from_order(self, run_id: str, order_result: dict, fib_levels):
        """주문으로부터 포지션 생성"""
        # 실제로는 체결 확인 후 생성해야 하지만, 여기서는 간소화
        order = order_result.get('order')
        
        if order and order_result.get('order_placed'):
            # 포지션에 swing levels 설정
            self.db.update_position_with_swing(
                ticker=self.ticker,
                amount=order.volume if order.volume else 0,
                avg_buy_price=order.price if order.price else 0,
                current_price=order.price if order.price else 0,
                swing_low=fib_levels.swing_points.swing_low,
                swing_high=fib_levels.swing_points.swing_high
            )
            
            logger.info(
                "position_created_from_order",
                extra={
                    "run_id": run_id,
                    "ticker": self.ticker,
                    "swing_low": fib_levels.swing_points.swing_low,
                    "swing_high": fib_levels.swing_points.swing_high
                }
            )
    
    def monitor_and_exit_positions(self, current_price: float):
        """포지션 모니터링 및 자동 청산"""
        # 현재가 딕셔너리
        current_prices = {self.ticker: current_price}
        
        # 청산 신호 확인
        exit_signals = self.position_manager.monitor_positions(current_prices)
        
        if exit_signals:
            print(f"\n  🚨 {len(exit_signals)} exit signal(s) detected")
            
            for signal in exit_signals:
                print(f"     {signal.signal_type}: {signal.ticker}")
                
                # 청산 실행
                result = self.position_manager.execute_exit(signal)
                
                if result['success']:
                    print(f"     ✅ Exit order placed")
                else:
                    print(f"     ❌ Failed: {result.get('error')}")
        
        # 미체결 청산 주문 확인
        self.position_manager.check_unfilled_exits()
    
    def check_unfilled_orders(self):
        """미체결 주문 확인"""
        self.order_executor.check_unfilled_orders()
    
    def restore_active_detectors(self):
        """활성 디텍터 복구"""
        # DB에서 미완료 run_id 조회
        recent_fibs = self.db.get_fibonacci_levels(ticker=self.ticker, limit=10)
        
        for fib_record in recent_fibs:
            # 모든 레벨이 트리거되지 않았으면 활성화
            triggers = self.db.get_entry_triggers(run_id=fib_record.run_id)
            
            if any(not t.is_triggered for t in triggers):
                # FibonacciLevels 재구성
                from src.analysis.fibonacci_calculator import FibonacciLevels, SwingPoints
                
                fib_levels = FibonacciLevels(
                    swing_points=SwingPoints(
                        swing_low=fib_record.swing_low,
                        swing_high=fib_record.swing_high,
                        swing_range=fib_record.swing_range
                    ),
                    levels={
                        'fib_0': fib_record.fib_0,
                        'fib_382': fib_record.fib_382,
                        'fib_500': fib_record.fib_500,
                        'fib_618': fib_record.fib_618,
                        'fib_100': fib_record.fib_100
                    }
                )
                
                detector = TriggerDetector(
                    db=self.db,
                    run_id=fib_record.run_id,
                    ticker=self.ticker,
                    fib_levels=fib_levels
                )
                
                self.active_detectors[fib_record.run_id] = detector
        
        if self.active_detectors:
            print(f"📍 Restored {len(self.active_detectors)} active detectors")


def example_full_system():
    """완전한 시스템 예제"""
    
    config = {
        'dry_run': True,
        'database_path': 'data/trading.db',
        'fib_lookback': 20,
        
        'strategy': {
            'n_minutes': 5,
            'pump_threshold': 0.03,
            'volume_lookback': 20
        },
        
        'order': {
            'level_weights': {
                '382': 0.3,
                '500': 0.4,
                '618': 0.3
            },
            'min_order_amount': 5000,
            'max_total_amount': 100000,
            'unfilled_timeout_minutes': 10,
            'order_type': 'market'
        },
        
        'reconciliation': {
            'partial_fill_policy': 'cancel',
            'min_fill_ratio': 0.1,
            'activate_safe_mode_on_discrepancy': True,
            'sync_timeout_seconds': 30
        },
        
        # Position Management (NEW!)
        'position_management': {
            'stop_loss': {
                'enabled': True,
                'swing_low_enabled': True,
                'fixed_pct': 0.03,  # -3%
                'use_min': True
            },
            'take_profit': {
                'enabled': True,
                'target_pct': 0.05,  # +5%
                'fib_extension_enabled': True,
                'fib_levels': [1.272, 1.618]
            },
            'trailing_stop': {
                'enabled': True,
                'trail_pct': 0.02,  # -2% from peak
                'activation_pct': 0.03  # Activate at +3%
            },
            'exit_retry': {
                'max_retries': 3,
                'retry_delay_seconds': 10
            },
            'unfilled_timeout_minutes': 5
        }
    }
    
    # Create system
    system = FullTradingSystem('KRW-BTC', config)
    
    # Run (infinite loop until Ctrl+C)
    system.run()


if __name__ == "__main__":
    setup_json_logger()
    
    print("\n" + "="*80)
    print("FULL AUTOMATED TRADING SYSTEM")
    print("="*80 + "\n")
    
    example_full_system()

