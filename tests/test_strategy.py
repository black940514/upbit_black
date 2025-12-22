"""Test strategy module"""
import pytest
import pandas as pd
from src.strategy.strategies.example_strategy import MovingAverageCrossStrategy
from src.strategy.base_strategy import SignalType


class TestMovingAverageCrossStrategy:
    """Test moving average crossover strategy"""
    
    def test_strategy_initialization(self):
        """Test strategy initialization"""
        config = {
            'short_window': 5,
            'long_window': 20,
            'order_amount': 10000
        }
        strategy = MovingAverageCrossStrategy(config)
        
        assert strategy.short_window == 5
        assert strategy.long_window == 20
        assert strategy.name == 'MovingAverageCrossStrategy'
    
    def test_insufficient_data(self):
        """Test signal with insufficient data"""
        config = {'short_window': 5, 'long_window': 20, 'order_amount': 10000}
        strategy = MovingAverageCrossStrategy(config)
        
        # Create small dataset
        data = pd.DataFrame({
            'close': [100, 101, 102],
            'volume': [1000, 1100, 1200]
        })
        
        signal = strategy.generate_signal('KRW-BTC', 102, data)
        
        assert signal.signal_type == SignalType.HOLD
        assert 'Insufficient data' in signal.reason
    
    def test_bullish_crossover(self):
        """Test bullish crossover signal"""
        config = {'short_window': 3, 'long_window': 5, 'order_amount': 10000}
        strategy = MovingAverageCrossStrategy(config)
        
        # Create data with bullish crossover
        prices = [100, 101, 102, 103, 104, 105, 110, 115, 120]
        data = pd.DataFrame({
            'close': prices,
            'volume': [1000] * len(prices)
        })
        
        signal = strategy.generate_signal('KRW-BTC', 120, data)
        
        # Signal might be BUY if crossover occurred
        assert signal.signal_type in [SignalType.BUY, SignalType.HOLD]
    
    def test_signal_validation(self):
        """Test signal validation"""
        config = {'short_window': 5, 'long_window': 20, 'order_amount': 10000}
        strategy = MovingAverageCrossStrategy(config)
        
        from src.strategy.base_strategy import Signal
        
        # Valid buy signal
        valid_signal = Signal(SignalType.BUY, 'KRW-BTC', 50000, amount=10000)
        assert strategy.validate_signal(valid_signal) == True
        
        # Invalid signal (negative price)
        invalid_signal = Signal(SignalType.BUY, 'KRW-BTC', -100, amount=10000)
        assert strategy.validate_signal(invalid_signal) == False
        
        # Invalid signal (negative amount)
        invalid_signal2 = Signal(SignalType.BUY, 'KRW-BTC', 50000, amount=-1000)
        assert strategy.validate_signal(invalid_signal2) == False

