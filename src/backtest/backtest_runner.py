"""
Backtest Runner

전략을 백테스트 엔진에 연결하여 실행
"""
from typing import Callable, Optional, Dict, Any
import pandas as pd
from .backtest_engine import BacktestEngine, BacktestConfig
from .performance_analyzer import PerformanceAnalyzer, format_performance_report
from .data_loader import BacktestDataLoader
from ..data.event_bus import EventBus, CandleEvent
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class BacktestRunner:
    """
    백테스트 실행기
    
    실거래 전략을 백테스트 환경에서 실행
    """
    
    def __init__(
        self,
        data: pd.DataFrame,
        strategy_setup: Callable[[EventBus, Any], None],
        config: Optional[BacktestConfig] = None
    ):
        """
        Args:
            data: 캔들 데이터
            strategy_setup: 전략 설정 함수
                def strategy_setup(event_bus: EventBus, order_executor):
                    # 전략 초기화 및 이벤트 구독
                    pass
            config: 백테스트 설정
        """
        self.data = data
        self.strategy_setup = strategy_setup
        self.config = config or BacktestConfig()
        
        # 백테스트 엔진
        self.engine = BacktestEngine(
            data=data,
            config=self.config
        )
        
        # 전략 설정
        self.strategy_setup(
            self.engine.event_bus,
            self.engine.get_order_executor()
        )
        
        logger.info("backtest_runner_initialized")
    
    def run(self, show_progress: bool = True) -> Dict[str, Any]:
        """
        백테스트 실행
        
        Args:
            show_progress: 진행률 표시 여부
            
        Returns:
            백테스트 결과
        """
        logger.info("backtest_run_started")
        
        # 진행률 콜백
        def on_progress(current, total):
            if show_progress:
                pct = (current / total) * 100
                print(f"\rProgress: {pct:.1f}% ({current}/{total})", end='', flush=True)
        
        # 백테스트 실행
        self.engine.run(on_progress=on_progress if show_progress else None)
        
        if show_progress:
            print()  # 줄바꿈
        
        # 성과 분석
        analyzer = PerformanceAnalyzer(
            state=self.engine.get_state(),
            config=self.config
        )
        
        metrics = analyzer.analyze()
        trade_df = analyzer.generate_trade_list()
        equity_df = analyzer.generate_equity_curve()
        
        # 리포트 생성
        report = format_performance_report(
            metrics=metrics,
            config=self.config,
            trade_df=trade_df,
            equity_df=equity_df
        )
        
        print(report)
        
        logger.info("backtest_run_completed")
        
        return {
            'metrics': metrics,
            'trades': trade_df,
            'equity_curve': equity_df,
            'report': report
        }
    
    def save_results(self, results: Dict[str, Any], output_dir: str = 'backtest_results'):
        """
        결과 저장
        
        Args:
            results: 백테스트 결과
            output_dir: 출력 디렉토리
        """
        import os
        from datetime import datetime
        
        # 디렉토리 생성
        os.makedirs(output_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # 거래 리스트 저장
        trades_file = os.path.join(output_dir, f'trades_{timestamp}.csv')
        results['trades'].to_csv(trades_file, index=False)
        
        # 자산 곡선 저장
        equity_file = os.path.join(output_dir, f'equity_{timestamp}.csv')
        results['equity_curve'].to_csv(equity_file, index=False)
        
        # 리포트 저장
        report_file = os.path.join(output_dir, f'report_{timestamp}.txt')
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write(results['report'])
        
        # 메트릭스 저장
        metrics_file = os.path.join(output_dir, f'metrics_{timestamp}.txt')
        with open(metrics_file, 'w', encoding='utf-8') as f:
            import json
            json.dump(results['metrics'].to_dict(), f, indent=2)
        
        logger.info(
            "backtest_results_saved",
            extra={
                "output_dir": output_dir,
                "trades_file": trades_file,
                "equity_file": equity_file,
                "report_file": report_file
            }
        )
        
        print(f"\n✅ Results saved to: {output_dir}")
        print(f"   - Trades: {trades_file}")
        print(f"   - Equity: {equity_file}")
        print(f"   - Report: {report_file}")


def quick_backtest(
    data: pd.DataFrame,
    strategy_setup: Callable,
    config: Optional[BacktestConfig] = None,
    save_results: bool = False
) -> Dict[str, Any]:
    """
    빠른 백테스트 실행
    
    Args:
        data: 캔들 데이터
        strategy_setup: 전략 설정 함수
        config: 백테스트 설정
        save_results: 결과 저장 여부
        
    Returns:
        백테스트 결과
    """
    runner = BacktestRunner(data, strategy_setup, config)
    results = runner.run()
    
    if save_results:
        runner.save_results(results)
    
    return results

