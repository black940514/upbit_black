"""Test order execution"""
import pytest
from src.order.order_executor import DryRunExecutor, LiveExecutor
from src.order.order_manager import OrderManager
from src.strategy.base_strategy import Signal, SignalType


class TestDryRunExecutor:
    """Test dry-run executor"""
    
    def test_buy_order_simulation(self):
        """Test buy order simulation"""
        executor = DryRunExecutor()
        signal = Signal(SignalType.BUY, 'KRW-BTC', 50000000, amount=10000, reason="Test")
        
        result = executor.execute(signal)
        
        assert result['mode'] == 'dry_run'
        assert result['status'] == 'simulated'
        assert result['signal']['ticker'] == 'KRW-BTC'
        assert len(executor.orders) == 1
    
    def test_sell_order_simulation(self):
        """Test sell order simulation"""
        executor = DryRunExecutor()
        signal = Signal(SignalType.SELL, 'KRW-BTC', 51000000, reason="Test sell")
        
        result = executor.execute(signal)
        
        assert result['mode'] == 'dry_run'
        assert result['status'] == 'simulated'
        assert len(executor.orders) == 1
    
    def test_hold_signal(self):
        """Test hold signal"""
        executor = DryRunExecutor()
        signal = Signal(SignalType.HOLD, 'KRW-BTC', 50000000)
        
        result = executor.execute(signal)
        
        assert result['status'] == 'hold'
        assert len(executor.orders) == 0


class TestOrderManager:
    """Test order manager"""
    
    def test_dry_run_mode(self):
        """Test order manager in dry-run mode"""
        manager = OrderManager(is_dry_run=True)
        
        assert manager.is_dry_run == True
        assert isinstance(manager.executor, DryRunExecutor)
    
    def test_signal_execution(self):
        """Test signal execution through manager"""
        manager = OrderManager(is_dry_run=True)
        signal = Signal(SignalType.BUY, 'KRW-BTC', 50000000, amount=10000)
        
        result = manager.execute_signal(signal)
        
        assert result['mode'] == 'dry_run'
        assert result['status'] == 'simulated'
    
    def test_order_history(self):
        """Test order history retrieval"""
        manager = OrderManager(is_dry_run=True)
        
        signal1 = Signal(SignalType.BUY, 'KRW-BTC', 50000000, amount=10000)
        signal2 = Signal(SignalType.SELL, 'KRW-ETH', 3000000)
        
        manager.execute_signal(signal1)
        manager.execute_signal(signal2)
        
        history = manager.get_order_history()
        assert len(history) == 2

