"""
Performance Analyzer

백테스트 성과 분석
"""
import pandas as pd
import numpy as np
from typing import List, Dict, Any, Optional
from datetime import datetime
from dataclasses import dataclass
from .backtest_engine import BacktestState, Trade, BacktestConfig
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


@dataclass
class PerformanceMetrics:
    """성과 지표"""
    # 손익
    total_pnl: float
    total_pnl_pct: float
    
    # 거래 통계
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    
    # 손익 통계
    avg_win: float
    avg_loss: float
    largest_win: float
    largest_loss: float
    profit_factor: float  # 총 이익 / 총 손실
    
    # 리스크 지표
    max_drawdown: float
    max_drawdown_pct: float
    sharpe_ratio: Optional[float] = None
    
    # 시간 지표
    avg_trade_duration: Optional[float] = None  # 시간 (초)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'total_pnl': self.total_pnl,
            'total_pnl_pct': self.total_pnl_pct,
            'total_trades': self.total_trades,
            'winning_trades': self.winning_trades,
            'losing_trades': self.losing_trades,
            'win_rate': self.win_rate,
            'avg_win': self.avg_win,
            'avg_loss': self.avg_loss,
            'largest_win': self.largest_win,
            'largest_loss': self.largest_loss,
            'profit_factor': self.profit_factor,
            'max_drawdown': self.max_drawdown,
            'max_drawdown_pct': self.max_drawdown_pct,
            'sharpe_ratio': self.sharpe_ratio,
            'avg_trade_duration': self.avg_trade_duration
        }


class PerformanceAnalyzer:
    """성과 분석기"""
    
    def __init__(self, state: BacktestState, config: BacktestConfig):
        self.state = state
        self.config = config
        
        logger.info("performance_analyzer_initialized")
    
    def analyze(self) -> PerformanceMetrics:
        """성과 분석"""
        trades = self.state.trades
        
        if not trades:
            logger.warning("no_trades_to_analyze")
            return self._empty_metrics()
        
        # 기본 통계
        total_trades = len(trades)
        winning_trades = sum(1 for t in trades if t.pnl > 0)
        losing_trades = sum(1 for t in trades if t.pnl < 0)
        
        win_rate = winning_trades / total_trades if total_trades > 0 else 0
        
        # 손익 통계
        wins = [t.pnl for t in trades if t.pnl > 0]
        losses = [t.pnl for t in trades if t.pnl < 0]
        
        avg_win = np.mean(wins) if wins else 0
        avg_loss = np.mean(losses) if losses else 0
        largest_win = max(wins) if wins else 0
        largest_loss = min(losses) if losses else 0
        
        total_win = sum(wins) if wins else 0
        total_loss = abs(sum(losses)) if losses else 0
        
        profit_factor = total_win / total_loss if total_loss > 0 else float('inf')
        
        # 총 손익
        total_pnl = sum(t.pnl for t in trades)
        total_pnl_pct = (self.state.equity_curve[-1] - self.config.initial_balance) / self.config.initial_balance
        
        # MDD 계산
        max_dd, max_dd_pct = self._calculate_max_drawdown()
        
        # Sharpe Ratio
        sharpe = self._calculate_sharpe_ratio()
        
        # 평균 거래 기간
        avg_duration = self._calculate_avg_trade_duration()
        
        metrics = PerformanceMetrics(
            total_pnl=total_pnl,
            total_pnl_pct=total_pnl_pct,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            largest_win=largest_win,
            largest_loss=largest_loss,
            profit_factor=profit_factor,
            max_drawdown=max_dd,
            max_drawdown_pct=max_dd_pct,
            sharpe_ratio=sharpe,
            avg_trade_duration=avg_duration
        )
        
        logger.info(
            "performance_analyzed",
            extra=metrics.to_dict()
        )
        
        return metrics
    
    def _calculate_max_drawdown(self) -> tuple:
        """MDD 계산"""
        equity_curve = self.state.equity_curve
        
        if not equity_curve:
            return 0.0, 0.0
        
        peak = equity_curve[0]
        max_dd = 0.0
        max_dd_pct = 0.0
        
        for value in equity_curve:
            if value > peak:
                peak = value
            
            dd = peak - value
            dd_pct = dd / peak if peak > 0 else 0
            
            if dd > max_dd:
                max_dd = dd
                max_dd_pct = dd_pct
        
        return max_dd, max_dd_pct
    
    def _calculate_sharpe_ratio(self) -> Optional[float]:
        """Sharpe Ratio 계산"""
        equity_curve = self.state.equity_curve
        
        if len(equity_curve) < 2:
            return None
        
        # 일일 수익률 계산
        returns = []
        for i in range(1, len(equity_curve)):
            ret = (equity_curve[i] - equity_curve[i-1]) / equity_curve[i-1]
            returns.append(ret)
        
        if not returns:
            return None
        
        mean_return = np.mean(returns)
        std_return = np.std(returns)
        
        if std_return == 0:
            return None
        
        # 연율화 (252 거래일 가정)
        sharpe = (mean_return / std_return) * np.sqrt(252)
        
        return sharpe
    
    def _calculate_avg_trade_duration(self) -> Optional[float]:
        """평균 거래 기간 계산 (초)"""
        trades = self.state.trades
        
        durations = []
        for trade in trades:
            if trade.exit_time:
                duration = (trade.exit_time - trade.entry_time).total_seconds()
                durations.append(duration)
        
        if not durations:
            return None
        
        return np.mean(durations)
    
    def _empty_metrics(self) -> PerformanceMetrics:
        """빈 메트릭스"""
        return PerformanceMetrics(
            total_pnl=0.0,
            total_pnl_pct=0.0,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0.0,
            avg_win=0.0,
            avg_loss=0.0,
            largest_win=0.0,
            largest_loss=0.0,
            profit_factor=0.0,
            max_drawdown=0.0,
            max_drawdown_pct=0.0
        )
    
    def generate_trade_list(self) -> pd.DataFrame:
        """거래 리스트 생성"""
        trades = self.state.trades
        
        if not trades:
            return pd.DataFrame()
        
        trade_dicts = [t.to_dict() for t in trades]
        df = pd.DataFrame(trade_dicts)
        
        return df
    
    def generate_equity_curve(self) -> pd.DataFrame:
        """자산 곡선 생성"""
        if not self.state.equity_curve:
            return pd.DataFrame()
        
        df = pd.DataFrame({
            'time': self.state.equity_times,
            'equity': self.state.equity_curve
        })
        
        # 수익률 계산
        df['pnl'] = df['equity'] - self.config.initial_balance
        df['pnl_pct'] = (df['equity'] - self.config.initial_balance) / self.config.initial_balance
        
        # Drawdown 계산
        df['peak'] = df['equity'].cummax()
        df['drawdown'] = df['peak'] - df['equity']
        df['drawdown_pct'] = df['drawdown'] / df['peak']
        
        return df


def format_performance_report(
    metrics: PerformanceMetrics,
    config: BacktestConfig,
    trade_df: pd.DataFrame,
    equity_df: pd.DataFrame
) -> str:
    """성과 리포트 포맷팅"""
    lines = [
        "\n" + "="*80,
        "BACKTEST PERFORMANCE REPORT",
        "="*80,
        ""
    ]
    
    # 설정
    lines.append("⚙️  Configuration:")
    lines.append(f"   Initial Balance:  ₩{config.initial_balance:,.0f}")
    lines.append(f"   Maker Fee:        {config.maker_fee*100:.3f}%")
    lines.append(f"   Taker Fee:        {config.taker_fee*100:.3f}%")
    lines.append(f"   Slippage:         {config.slippage*100:.3f}%")
    
    # 총 손익
    lines.append("\n💰 Total P/L:")
    lines.append(f"   Total P/L:        ₩{metrics.total_pnl:,.0f}")
    lines.append(f"   Return:           {metrics.total_pnl_pct:+.2%}")
    
    # 거래 통계
    lines.append("\n📊 Trade Statistics:")
    lines.append(f"   Total Trades:     {metrics.total_trades}")
    lines.append(f"   Winning Trades:   {metrics.winning_trades}")
    lines.append(f"   Losing Trades:    {metrics.losing_trades}")
    lines.append(f"   Win Rate:         {metrics.win_rate:.2%}")
    
    # 손익 통계
    lines.append("\n💵 P/L Statistics:")
    lines.append(f"   Average Win:      ₩{metrics.avg_win:,.0f}")
    lines.append(f"   Average Loss:     ₩{metrics.avg_loss:,.0f}")
    lines.append(f"   Largest Win:      ₩{metrics.largest_win:,.0f}")
    lines.append(f"   Largest Loss:     ₩{metrics.largest_loss:,.0f}")
    lines.append(f"   Profit Factor:    {metrics.profit_factor:.2f}")
    
    # 리스크 지표
    lines.append("\n📉 Risk Metrics:")
    lines.append(f"   Max Drawdown:     ₩{metrics.max_drawdown:,.0f}")
    lines.append(f"   Max DD %:         {metrics.max_drawdown_pct:.2%}")
    
    if metrics.sharpe_ratio:
        lines.append(f"   Sharpe Ratio:     {metrics.sharpe_ratio:.2f}")
    
    if metrics.avg_trade_duration:
        hours = metrics.avg_trade_duration / 3600
        lines.append(f"   Avg Duration:     {hours:.1f} hours")
    
    # Top 5 Wins/Losses
    if not trade_df.empty:
        lines.append("\n🏆 Top 5 Wins:")
        top_wins = trade_df.nlargest(5, 'pnl')
        for idx, row in top_wins.iterrows():
            lines.append(f"   {row['entry_time']}: ₩{row['pnl']:,.0f} ({row['pnl_pct']:+.2%})")
        
        lines.append("\n💀 Top 5 Losses:")
        top_losses = trade_df.nsmallest(5, 'pnl')
        for idx, row in top_losses.iterrows():
            lines.append(f"   {row['entry_time']}: ₩{row['pnl']:,.0f} ({row['pnl_pct']:+.2%})")
    
    # 자산 곡선 요약
    if not equity_df.empty:
        lines.append("\n📈 Equity Curve:")
        lines.append(f"   Start:            ₩{equity_df.iloc[0]['equity']:,.0f}")
        lines.append(f"   End:              ₩{equity_df.iloc[-1]['equity']:,.0f}")
        lines.append(f"   Peak:             ₩{equity_df['equity'].max():,.0f}")
        lines.append(f"   Trough:           ₩{equity_df['equity'].min():,.0f}")
    
    lines.append("\n" + "="*80)
    
    return "\n".join(lines)

