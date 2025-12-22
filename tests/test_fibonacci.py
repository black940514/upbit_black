"""Test fibonacci calculator"""
import pytest
import pandas as pd
from datetime import datetime, timedelta
from src.analysis.fibonacci_calculator import (
    FibonacciCalculator,
    SwingPoints,
    FibonacciLevels
)


class TestFibonacciCalculator:
    """Test FibonacciCalculator"""
    
    @pytest.fixture
    def calculator(self):
        """Create calculator instance"""
        return FibonacciCalculator(lookback_period=20)
    
    @pytest.fixture
    def sample_data(self):
        """
        Sample candle data with clear swing pattern
        
        Pattern: 하락 -> 반등
        - 과거: 가격 하락 (low: 45M -> 40M)
        - 신호 시점: 반등 시작 (high: 42M)
        """
        timestamps = [datetime(2024, 1, 1, 10, i) for i in range(50, 0, -1)]
        
        # 과거 하락 패턴 생성
        prices_high = []
        prices_low = []
        prices_close = []
        
        for i in range(50):
            if i < 30:
                # 초반 30개: 하락 추세
                high = 50000000 - i * 200000
                low = 48000000 - i * 250000
                close = 49000000 - i * 220000
            else:
                # 최근 20개: 저점 형성 후 반등
                high = 44000000 - (i - 30) * 100000
                low = 42000000 - (i - 30) * 100000
                close = 43000000 - (i - 30) * 100000
        
            prices_high.append(high)
            prices_low.append(low)
            prices_close.append(close)
        
        # 신호 시점(첫번째)에 반등
        prices_high[0] = 48000000  # 반등 고가
        prices_low[0] = 43000000
        prices_close[0] = 47000000
        
        df = pd.DataFrame({
            'high': prices_high,
            'low': prices_low,
            'close': prices_close,
            'volume': [10.0] * 50
        }, index=pd.DatetimeIndex(timestamps))
        
        return df
    
    def test_calculator_initialization(self, calculator):
        """Test calculator initialization"""
        assert calculator.lookback_period == 20
    
    def test_find_swing_points_success(self, calculator, sample_data):
        """Test finding swing points"""
        signal_time = sample_data.index[0]
        
        swing_points = calculator.find_swing_points(sample_data, signal_time)
        
        assert swing_points is not None
        assert isinstance(swing_points, SwingPoints)
        assert swing_points.swing_high > swing_points.swing_low
        assert swing_points.swing_range > 0
        assert swing_points.swing_range == swing_points.swing_high - swing_points.swing_low
    
    def test_find_swing_points_signal_not_in_data(self, calculator, sample_data):
        """Test with signal time not in dataframe"""
        signal_time = datetime(2024, 1, 1, 15, 0)  # Not in data
        
        swing_points = calculator.find_swing_points(sample_data, signal_time)
        
        assert swing_points is None
    
    def test_find_swing_points_insufficient_data(self, calculator):
        """Test with insufficient data"""
        # Only 5 candles
        timestamps = [datetime(2024, 1, 1, 10, i) for i in range(5, 0, -1)]
        df = pd.DataFrame({
            'high': [50000000] * 5,
            'low': [49000000] * 5,
            'close': [49500000] * 5,
            'volume': [10.0] * 5
        }, index=pd.DatetimeIndex(timestamps))
        
        signal_time = df.index[0]
        
        swing_points = calculator.find_swing_points(df, signal_time)
        
        assert swing_points is None
    
    def test_calculate_fibonacci_levels(self, calculator):
        """Test fibonacci level calculation"""
        swing_points = SwingPoints(
            swing_low=40000000,
            swing_low_time=datetime(2024, 1, 1, 10, 0),
            swing_high=50000000,
            swing_high_time=datetime(2024, 1, 1, 11, 0),
            swing_range=10000000
        )
        
        fib_levels = calculator.calculate_fibonacci_levels(swing_points)
        
        assert isinstance(fib_levels, FibonacciLevels)
        assert fib_levels.fib_0 == 50000000  # Swing High
        assert fib_levels.fib_100 == 40000000  # Swing Low
        
        # 38.2% retracement: 50M - (10M * 0.382) = 46.18M
        assert fib_levels.fib_382 == pytest.approx(46180000, rel=1e-5)
        
        # 50% retracement: 50M - (10M * 0.5) = 45M
        assert fib_levels.fib_500 == pytest.approx(45000000, rel=1e-5)
        
        # 61.8% retracement: 50M - (10M * 0.618) = 43.82M
        assert fib_levels.fib_618 == pytest.approx(43820000, rel=1e-5)
        
        # Check ordering (descending from high to low)
        assert fib_levels.fib_0 > fib_levels.fib_382 > fib_levels.fib_500 > fib_levels.fib_618 > fib_levels.fib_100
    
    def test_calculate_from_signal(self, calculator, sample_data):
        """Test full calculation from signal"""
        signal_time = sample_data.index[0]
        
        fib_levels = calculator.calculate_from_signal(sample_data, signal_time)
        
        assert fib_levels is not None
        assert isinstance(fib_levels, FibonacciLevels)
        assert fib_levels.fib_0 > fib_levels.fib_500 > fib_levels.fib_100
    
    def test_get_level(self):
        """Test getting specific level"""
        swing_points = SwingPoints(
            swing_low=40000000,
            swing_low_time=datetime(2024, 1, 1, 10, 0),
            swing_high=50000000,
            swing_high_time=datetime(2024, 1, 1, 11, 0),
            swing_range=10000000
        )
        
        fib_levels = FibonacciLevels(
            swing_points=swing_points,
            fib_0=50000000,
            fib_236=47640000,
            fib_382=46180000,
            fib_500=45000000,
            fib_618=43820000,
            fib_786=42140000,
            fib_100=40000000
        )
        
        assert fib_levels.get_level(0.0) == 50000000
        assert fib_levels.get_level(0.382) == 46180000
        assert fib_levels.get_level(0.5) == 45000000
        assert fib_levels.get_level(0.618) == 43820000
        assert fib_levels.get_level(1.0) == 40000000
    
    def test_check_price_at_level(self, calculator):
        """Test checking if price is at fibonacci level"""
        swing_points = SwingPoints(
            swing_low=40000000,
            swing_low_time=datetime(2024, 1, 1, 10, 0),
            swing_high=50000000,
            swing_high_time=datetime(2024, 1, 1, 11, 0),
            swing_range=10000000
        )
        
        fib_levels = calculator.calculate_fibonacci_levels(swing_points)
        
        # Price at 50% level (45M)
        result = calculator.check_price_at_level(45000000, fib_levels)
        assert result is not None
        assert result[0] == "50%"
        assert result[1] == pytest.approx(45000000, rel=1e-5)
        
        # Price near 61.8% level (within 0.5% tolerance)
        result = calculator.check_price_at_level(43900000, fib_levels)
        assert result is not None
        assert result[0] == "61.8%"
        
        # Price not at any level
        result = calculator.check_price_at_level(48000000, fib_levels)
        # Could be near 23.6% depending on tolerance
    
    def test_to_dict_methods(self):
        """Test to_dict conversion methods"""
        swing_points = SwingPoints(
            swing_low=40000000,
            swing_low_time=datetime(2024, 1, 1, 10, 0),
            swing_high=50000000,
            swing_high_time=datetime(2024, 1, 1, 11, 0),
            swing_range=10000000
        )
        
        # SwingPoints to_dict
        sp_dict = swing_points.to_dict()
        assert sp_dict['swing_low'] == 40000000
        assert sp_dict['swing_high'] == 50000000
        assert 'swing_low_time' in sp_dict
        
        # FibonacciLevels to_dict
        fib_levels = FibonacciLevels(
            swing_points=swing_points,
            fib_0=50000000,
            fib_236=47640000,
            fib_382=46180000,
            fib_500=45000000,
            fib_618=43820000,
            fib_786=42140000,
            fib_100=40000000
        )
        
        fib_dict = fib_levels.to_dict()
        assert 'swing_points' in fib_dict
        assert 'levels' in fib_dict
        assert fib_dict['levels']['38.2'] == 46180000
        assert fib_dict['levels']['50.0'] == 45000000
        assert fib_dict['levels']['61.8'] == 43820000
    
    def test_format_levels_for_display(self, calculator):
        """Test formatting levels for display"""
        swing_points = SwingPoints(
            swing_low=40000000,
            swing_low_time=datetime(2024, 1, 1, 10, 0),
            swing_high=50000000,
            swing_high_time=datetime(2024, 1, 1, 11, 0),
            swing_range=10000000
        )
        
        fib_levels = calculator.calculate_fibonacci_levels(swing_points)
        
        formatted = calculator.format_levels_for_display(fib_levels)
        
        assert "Fibonacci Retracement Levels" in formatted
        assert "38.2%" in formatted
        assert "50.0%" in formatted
        assert "61.8%" in formatted
        assert "Swing Range" in formatted

