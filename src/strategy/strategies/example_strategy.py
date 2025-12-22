"""Example moving average crossover strategy"""
from typing import Dict, Any
import pandas as pd
from ..base_strategy import BaseStrategy, Signal, SignalType


class MovingAverageCrossStrategy(BaseStrategy):
    """Simple moving average crossover strategy"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.short_window = config.get('short_window', 5)
        self.long_window = config.get('long_window', 20)
    
    def generate_signal(
        self, 
        ticker: str, 
        current_price: float,
        historical_data: pd.DataFrame,
        **kwargs
    ) -> Signal:
        """Generate signal based on MA crossover"""
        
        if len(historical_data) < self.long_window:
            return Signal(SignalType.HOLD, ticker, current_price, reason="Insufficient data")
        
        # Calculate moving averages
        df = historical_data.copy()
        df['ma_short'] = df['close'].rolling(window=self.short_window).mean()
        df['ma_long'] = df['close'].rolling(window=self.long_window).mean()
        
        # Get latest values
        latest = df.iloc[-1]
        previous = df.iloc[-2]
        
        ma_short_current = latest['ma_short']
        ma_long_current = latest['ma_long']
        ma_short_previous = previous['ma_short']
        ma_long_previous = previous['ma_long']
        
        # Check for crossover
        if pd.isna(ma_short_current) or pd.isna(ma_long_current):
            return Signal(SignalType.HOLD, ticker, current_price, reason="MA not ready")
        
        # Bullish crossover (short MA crosses above long MA)
        if ma_short_previous <= ma_long_previous and ma_short_current > ma_long_current:
            amount = self.config.get('order_amount', 10000)
            return Signal(
                SignalType.BUY, 
                ticker, 
                current_price,
                amount=amount,
                reason="Bullish MA crossover"
            )
        
        # Bearish crossover (short MA crosses below long MA)
        if ma_short_previous >= ma_long_previous and ma_short_current < ma_long_current:
            return Signal(
                SignalType.SELL, 
                ticker, 
                current_price,
                reason="Bearish MA crossover"
            )
        
        return Signal(SignalType.HOLD, ticker, current_price, reason="No crossover")

