"""Test risk management"""
import pytest
from src.risk.risk_manager import RiskManager
from src.strategy.base_strategy import Signal, SignalType


class TestRiskManager:
    """Test risk manager"""
    
    def test_initialization(self):
        """Test risk manager initialization"""
        config = {
            'max_position_size': 1000000,
            'max_daily_loss': 100000,
            'min_order_amount': 5000
        }
        manager = RiskManager(config)
        
        assert manager.max_position_size == 1000000
        assert manager.max_daily_loss == 100000
        assert manager.min_order_amount == 5000
    
    def test_hold_signal_validation(self):
        """Test hold signal always passes"""
        config = {'max_position_size': 1000000}
        manager = RiskManager(config)
        
        signal = Signal(SignalType.HOLD, 'KRW-BTC', 50000000)
        is_valid, reason = manager.validate_signal(signal, 100000, {})
        
        assert is_valid == True
        assert reason is None
    
    def test_insufficient_balance(self):
        """Test insufficient balance check"""
        config = {'min_order_amount': 5000}
        manager = RiskManager(config)
        
        signal = Signal(SignalType.BUY, 'KRW-BTC', 50000000, amount=100000)
        is_valid, reason = manager.validate_signal(signal, 50000, {})
        
        assert is_valid == False
        assert 'Insufficient balance' in reason
    
    def test_minimum_order_amount(self):
        """Test minimum order amount check"""
        config = {'min_order_amount': 5000}
        manager = RiskManager(config)
        
        signal = Signal(SignalType.BUY, 'KRW-BTC', 50000000, amount=1000)
        is_valid, reason = manager.validate_signal(signal, 100000, {})
        
        assert is_valid == False
        assert 'below minimum' in reason
    
    def test_position_size_limit(self):
        """Test position size limit"""
        config = {'max_position_size': 100000, 'min_order_amount': 5000}
        manager = RiskManager(config)
        
        current_positions = {'BTC': 80000}
        signal = Signal(SignalType.BUY, 'KRW-ETH', 3000000, amount=30000)
        is_valid, reason = manager.validate_signal(signal, 50000, current_positions)
        
        assert is_valid == False
        assert 'Position size limit' in reason
    
    def test_daily_loss_limit(self):
        """Test daily loss limit"""
        config = {'max_daily_loss': 50000, 'min_order_amount': 5000}
        manager = RiskManager(config)
        manager.daily_loss = 60000
        
        signal = Signal(SignalType.BUY, 'KRW-BTC', 50000000, amount=10000)
        is_valid, reason = manager.validate_signal(signal, 100000, {})
        
        assert is_valid == False
        assert 'Daily loss limit' in reason
    
    def test_sell_without_position(self):
        """Test selling without position"""
        config = {'min_order_amount': 5000}
        manager = RiskManager(config)
        
        signal = Signal(SignalType.SELL, 'KRW-BTC', 50000000)
        is_valid, reason = manager.validate_signal(signal, 100000, {})
        
        assert is_valid == False
        assert 'No position to sell' in reason
    
    def test_valid_buy_signal(self):
        """Test valid buy signal"""
        config = {
            'max_position_size': 1000000,
            'max_daily_loss': 100000,
            'min_order_amount': 5000
        }
        manager = RiskManager(config)
        
        signal = Signal(SignalType.BUY, 'KRW-BTC', 50000000, amount=10000)
        is_valid, reason = manager.validate_signal(signal, 500000, {})
        
        assert is_valid == True
        assert reason is None
    
    def test_daily_loss_update(self):
        """Test daily loss update"""
        config = {'max_daily_loss': 100000}
        manager = RiskManager(config)
        
        manager.update_daily_loss(30000)
        assert manager.daily_loss == 30000
        
        manager.update_daily_loss(20000)
        assert manager.daily_loss == 50000
    
    def test_daily_metrics_reset(self):
        """Test daily metrics reset"""
        config = {'max_daily_loss': 100000}
        manager = RiskManager(config)
        
        manager.daily_loss = 50000
        manager.reset_daily_metrics()
        
        assert manager.daily_loss == 0.0

