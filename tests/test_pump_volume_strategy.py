"""Test pump & volume breakout strategy"""
import pytest
import pandas as pd
from datetime import datetime, timedelta
from src.strategy.strategies.pump_volume_strategy import (
    PumpVolumeStrategy,
    PumpVolumeMonitor,
    PumpVolumeSignalData
)
from src.strategy.base_strategy import SignalType


class TestPumpVolumeStrategy:
    """Test PumpVolumeStrategy"""
    
    @pytest.fixture
    def strategy(self):
        """Create strategy instance"""
        config = {
            'n_minutes': 5,
            'pump_threshold': 0.02,  # 2%
            'volume_lookback': 10,
            'order_amount': 10000
        }
        return PumpVolumeStrategy(config)
    
    @pytest.fixture
    def sample_data_no_signal(self):
        """Sample data without signal"""
        # 가격은 안정적, 거래량도 평범
        timestamps = [datetime(2024, 1, 1, 10, i) for i in range(20, 0, -1)]
        
        df = pd.DataFrame({
            'close': [50000000 + i * 10000 for i in range(20)],
            'volume': [10.0 + i * 0.1 for i in range(20)]
        }, index=pd.DatetimeIndex(timestamps))
        
        return df
    
    @pytest.fixture
    def sample_data_pump_signal(self):
        """Sample data with pump (no volume breakout)"""
        timestamps = [datetime(2024, 1, 1, 10, i) for i in range(20, 0, -1)]
        
        # 가격은 5분간 3% 상승, 거래량은 평범
        prices = [48000000] * 15  # 15분 전까지 평평
        prices += [48500000, 49000000, 49500000, 50000000, 51500000]  # 최근 5분 급등
        
        df = pd.DataFrame({
            'close': prices,
            'volume': [10.0] * 20  # 거래량 변화 없음
        }, index=pd.DatetimeIndex(timestamps))
        
        return df
    
    @pytest.fixture
    def sample_data_volume_signal(self):
        """Sample data with volume breakout (no pump)"""
        timestamps = [datetime(2024, 1, 1, 10, i) for i in range(20, 0, -1)]
        
        # 가격은 평범, 거래량만 폭증
        volumes = [10.0] * 19
        volumes += [50.0]  # 현재 거래량 급증
        
        df = pd.DataFrame({
            'close': [50000000 + i * 1000 for i in range(20)],  # 미미한 변화
            'volume': volumes
        }, index=pd.DatetimeIndex(timestamps))
        
        return df
    
    @pytest.fixture
    def sample_data_full_signal(self):
        """Sample data with both pump and volume breakout"""
        timestamps = [datetime(2024, 1, 1, 10, i) for i in range(20, 0, -1)]
        
        # 가격 급등 + 거래량 전고점 돌파
        prices = [48000000] * 15
        prices += [48500000, 49000000, 49500000, 50000000, 51500000]  # 5분간 7.3% 상승
        
        volumes = [10.0] * 19
        volumes += [50.0]  # 거래량 5배 급증
        
        df = pd.DataFrame({
            'close': prices,
            'volume': volumes
        }, index=pd.DatetimeIndex(timestamps))
        
        return df
    
    def test_strategy_initialization(self, strategy):
        """Test strategy initialization"""
        assert strategy.n_minutes == 5
        assert strategy.pump_threshold == 0.02
        assert strategy.volume_lookback == 10
        assert strategy.order_amount == 10000
    
    def test_calculate_pump_rate(self, strategy, sample_data_pump_signal):
        """Test pump rate calculation"""
        df = sample_data_pump_signal
        
        pump_rate, price_now, price_ago = strategy.calculate_pump_rate(df, 5)
        
        assert pump_rate is not None
        assert price_now == 51500000
        assert price_ago == 48500000
        assert pump_rate == pytest.approx((51500000 - 48500000) / 48500000, rel=1e-5)
    
    def test_calculate_pump_rate_insufficient_data(self, strategy):
        """Test pump rate with insufficient data"""
        df = pd.DataFrame({
            'close': [50000000, 49000000],
            'volume': [10.0, 9.0]
        })
        
        pump_rate, _, _ = strategy.calculate_pump_rate(df, 5)
        
        assert pump_rate is None
    
    def test_check_volume_breakout_true(self, strategy, sample_data_volume_signal):
        """Test volume breakout detection (true case)"""
        df = sample_data_volume_signal
        
        is_breakout, vol_now, vol_peak = strategy.check_volume_breakout(df, 10)
        
        assert is_breakout == True
        assert vol_now == 50.0
        assert vol_peak == 10.0
    
    def test_check_volume_breakout_false(self, strategy, sample_data_no_signal):
        """Test volume breakout detection (false case)"""
        df = sample_data_no_signal
        
        is_breakout, vol_now, vol_peak = strategy.check_volume_breakout(df, 10)
        
        assert is_breakout == False
        # vol_now should be less than or equal to vol_peak
        assert vol_now <= vol_peak
    
    def test_analyze_signal_no_signal(self, strategy, sample_data_no_signal):
        """Test signal analysis with no signal"""
        df = sample_data_no_signal
        
        signal_data = strategy.analyze_signal(df)
        
        assert isinstance(signal_data, PumpVolumeSignalData)
        assert signal_data.is_signal == False
    
    def test_analyze_signal_pump_only(self, strategy, sample_data_pump_signal):
        """Test signal analysis with pump only (no volume)"""
        df = sample_data_pump_signal
        
        signal_data = strategy.analyze_signal(df)
        
        assert signal_data.is_signal == False  # Need both conditions
        assert signal_data.pump_rate > strategy.pump_threshold
    
    def test_analyze_signal_volume_only(self, strategy, sample_data_volume_signal):
        """Test signal analysis with volume only (no pump)"""
        df = sample_data_volume_signal
        
        signal_data = strategy.analyze_signal(df)
        
        assert signal_data.is_signal == False  # Need both conditions
        assert signal_data.volume_now > signal_data.volume_peak
    
    def test_analyze_signal_full_signal(self, strategy, sample_data_full_signal):
        """Test signal analysis with both conditions met"""
        df = sample_data_full_signal
        
        signal_data = strategy.analyze_signal(df)
        
        assert signal_data.is_signal == True
        assert signal_data.pump_rate >= strategy.pump_threshold
        assert signal_data.volume_now > signal_data.volume_peak
        assert signal_data.volume_ratio > 1.0
    
    def test_generate_signal_buy(self, strategy, sample_data_full_signal):
        """Test signal generation (BUY case)"""
        df = sample_data_full_signal
        
        signal = strategy.generate_signal(
            ticker="KRW-BTC",
            current_price=51500000,
            historical_data=df
        )
        
        assert signal.signal_type == SignalType.BUY
        assert signal.ticker == "KRW-BTC"
        assert signal.price == 51500000
        assert signal.amount == 10000
        assert "Pump+Volume" in signal.reason
    
    def test_generate_signal_hold(self, strategy, sample_data_no_signal):
        """Test signal generation (HOLD case)"""
        df = sample_data_no_signal
        
        signal = strategy.generate_signal(
            ticker="KRW-BTC",
            current_price=50000000,
            historical_data=df
        )
        
        assert signal.signal_type == SignalType.HOLD
        assert signal.ticker == "KRW-BTC"
    
    def test_get_signal_details(self, strategy, sample_data_full_signal):
        """Test getting signal details"""
        df = sample_data_full_signal
        
        details = strategy.get_signal_details(df)
        
        assert 'signal_data' in details
        assert 'config' in details
        assert details['config']['n_minutes'] == 5
        assert details['config']['pump_threshold'] == 0.02


class TestPumpVolumeMonitor:
    """Test PumpVolumeMonitor"""
    
    @pytest.fixture
    def strategy(self):
        """Create strategy instance"""
        config = {
            'n_minutes': 5,
            'pump_threshold': 0.02,
            'volume_lookback': 10,
            'order_amount': 10000
        }
        return PumpVolumeStrategy(config)
    
    @pytest.fixture
    def monitor(self, strategy):
        """Create monitor instance"""
        return PumpVolumeMonitor(strategy, "KRW-BTC")
    
    @pytest.fixture
    def sample_data_signal(self):
        """Sample data with signal"""
        timestamps = [datetime(2024, 1, 1, 10, i) for i in range(20, 0, -1)]
        
        prices = [48000000] * 15
        prices += [48500000, 49000000, 49500000, 50000000, 51500000]
        
        volumes = [10.0] * 19
        volumes += [50.0]
        
        df = pd.DataFrame({
            'close': prices,
            'volume': volumes
        }, index=pd.DatetimeIndex(timestamps))
        
        return df
    
    def test_monitor_initialization(self, monitor):
        """Test monitor initialization"""
        assert monitor.ticker == "KRW-BTC"
        assert len(monitor.signal_history) == 0
    
    def test_check_signal_detected(self, monitor, sample_data_signal):
        """Test signal detection"""
        df = sample_data_signal
        
        signal_data = monitor.check_signal(df)
        
        assert signal_data is not None
        assert signal_data.is_signal == True
        assert len(monitor.signal_history) == 1
    
    def test_check_signal_no_signal(self, monitor):
        """Test no signal case"""
        # Flat data
        timestamps = [datetime(2024, 1, 1, 10, i) for i in range(20, 0, -1)]
        df = pd.DataFrame({
            'close': [50000000] * 20,
            'volume': [10.0] * 20
        }, index=pd.DatetimeIndex(timestamps))
        
        signal_data = monitor.check_signal(df)
        
        assert signal_data is None
        assert len(monitor.signal_history) == 0
    
    def test_signal_history(self, monitor, sample_data_signal):
        """Test signal history tracking"""
        df = sample_data_signal
        
        # Check signal twice
        monitor.check_signal(df)
        monitor.check_signal(df)
        
        history = monitor.get_signal_history()
        
        assert len(history) == 2
        assert all(isinstance(h, dict) for h in history)
    
    def test_clear_history(self, monitor, sample_data_signal):
        """Test history clearing"""
        df = sample_data_signal
        
        monitor.check_signal(df)
        assert len(monitor.signal_history) == 1
        
        monitor.clear_history()
        assert len(monitor.signal_history) == 0
    
    def test_signal_data_to_dict(self):
        """Test PumpVolumeSignalData to_dict method"""
        signal_data = PumpVolumeSignalData(
            signal_time=datetime(2024, 1, 1, 10, 0),
            pump_rate=0.05,
            volume_now=50.0,
            volume_peak=10.0,
            volume_ratio=5.0,
            price_now=51500000,
            price_ago=49000000,
            is_signal=True
        )
        
        data_dict = signal_data.to_dict()
        
        assert data_dict['pump_rate'] == 0.05
        assert data_dict['volume_now'] == 50.0
        assert data_dict['volume_peak'] == 10.0
        assert data_dict['volume_ratio'] == 5.0
        assert data_dict['is_signal'] == True
        assert 'signal_time' in data_dict

