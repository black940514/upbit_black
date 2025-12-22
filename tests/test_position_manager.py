"""Test position manager"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
from src.risk.position_manager import PositionManager, ExitSignal
from src.order.upbit_private_api import UpbitPrivateAPI
from src.storage.database import Database
from src.storage.models import Position


class TestPositionManager:
    """Test PositionManager"""
    
    @pytest.fixture
    def db(self, tmp_path):
        """Create temporary database"""
        db_path = tmp_path / "test_position.db"
        return Database(str(db_path))
    
    @pytest.fixture
    def api(self):
        """Create API client"""
        return UpbitPrivateAPI(dry_run=True)
    
    @pytest.fixture
    def config(self):
        """Position manager config"""
        return {
            'stop_loss': {
                'enabled': True,
                'swing_low_enabled': True,
                'fixed_pct': 0.03,
                'use_min': True
            },
            'take_profit': {
                'enabled': True,
                'target_pct': 0.05,
                'fib_extension_enabled': True,
                'fib_levels': [1.272, 1.618]
            },
            'trailing_stop': {
                'enabled': True,
                'trail_pct': 0.02,
                'activation_pct': 0.03
            },
            'exit_retry': {
                'max_retries': 3,
                'retry_delay_seconds': 10
            },
            'unfilled_timeout_minutes': 5
        }
    
    @pytest.fixture
    def manager(self, api, db, config):
        """Create position manager"""
        return PositionManager(api, db, config)
    
    def test_initialization(self, manager):
        """Test manager initialization"""
        assert manager.stop_loss_config['enabled'] == True
        assert manager.take_profit_config['enabled'] == True
        assert manager.trailing_config['enabled'] == True
    
    def test_stop_loss_fixed_pct(self, manager, db):
        """Test fixed percentage stop loss"""
        # Create position
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=48000000,  # -4% (below -3% stop)
            swing_low=47000000,
            swing_high=52000000
        )
        
        # Check exit signal
        signal = manager.check_exit_signal(position, 48000000)
        
        assert signal is not None
        assert signal.signal_type == 'stop_loss'
        assert signal.should_exit == True
        assert signal.profit_loss_pct < -0.03
    
    def test_stop_loss_swing_low_breach(self, manager, db):
        """Test swing low breach stop loss"""
        # Create position
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=46000000,  # Below swing low
            swing_low=47000000,
            swing_high=52000000
        )
        
        # Check exit signal
        signal = manager.check_exit_signal(position, 46000000)
        
        assert signal is not None
        assert signal.signal_type == 'stop_loss'
        assert signal.should_exit == True
    
    def test_take_profit_target(self, manager, db):
        """Test take profit by target percentage"""
        # Create position
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=53000000,  # +6% (above +5% target)
            swing_low=47000000,
            swing_high=52000000
        )
        
        # Check exit signal
        signal = manager.check_exit_signal(position, 53000000)
        
        assert signal is not None
        assert signal.signal_type == 'take_profit'
        assert signal.should_exit == True
        assert signal.profit_loss_pct >= 0.05
    
    def test_take_profit_fib_extension(self, manager, db):
        """Test take profit by fib extension"""
        # Create position
        swing_low = 45000000
        swing_high = 50000000
        fib_1272 = swing_high + (swing_high - swing_low) * 0.272  # 51.36M
        
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=48000000,
            current_price=51500000,  # Above fib 1.272
            swing_low=swing_low,
            swing_high=swing_high
        )
        
        # Check exit signal
        signal = manager.check_exit_signal(position, 51500000)
        
        assert signal is not None
        assert signal.signal_type == 'take_profit'
    
    def test_trailing_stop_activation(self, manager, db):
        """Test trailing stop activation"""
        # Create position with profit
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=51500000,  # +3% (at activation threshold)
            swing_low=47000000,
            swing_high=52000000
        )
        
        # Set peak price
        position.peak_price = 53000000  # Peak at 53M
        
        # Current price dropped 2% from peak
        current_price = 51940000  # -2% from peak
        
        signal = manager.check_exit_signal(position, current_price)
        
        assert signal is not None
        assert signal.signal_type == 'trailing_stop'
        assert signal.should_exit == True
    
    def test_trailing_stop_not_activated(self, manager, db):
        """Test trailing stop not activated below threshold"""
        # Create position with small profit
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=51000000,  # +2% (below activation threshold)
            swing_low=47000000,
            swing_high=52000000
        )
        
        position.peak_price = 51000000
        
        # Check exit signal
        signal = manager.check_exit_signal(position, 50500000)
        
        # Should not trigger trailing stop (not activated yet)
        if signal:
            assert signal.signal_type != 'trailing_stop'
    
    def test_no_exit_signal(self, manager, db):
        """Test no exit signal when conditions not met"""
        # Create position with normal price
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=50500000,  # +1% (no trigger)
            swing_low=47000000,
            swing_high=52000000
        )
        
        signal = manager.check_exit_signal(position, 50500000)
        
        assert signal is None
    
    def test_duplicate_exit_order_prevention(self, manager, db):
        """Test duplicate exit order prevention"""
        # Create position
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=48000000,
            swing_low=47000000,
            swing_high=52000000
        )
        
        # Add exit order
        db.add_exit_order(
            position_id=position.id,
            ticker='KRW-BTC',
            signal_type='stop_loss',
            order_uuid='test-uuid',
            amount=0.001,
            exit_price=48000000,
            reason='Test'
        )
        
        # Check signal (should be None due to existing exit order)
        signal = manager.check_exit_signal(position, 48000000)
        
        assert signal is None
    
    def test_fib_extension_calculation(self, manager):
        """Test fibonacci extension calculation"""
        swing_low = 45000000
        swing_high = 50000000
        
        fib_1272 = manager._calculate_fib_extension(swing_low, swing_high, 1.272)
        fib_1618 = manager._calculate_fib_extension(swing_low, swing_high, 1.618)
        
        # fib_1272 = 50M + (5M * 0.272) = 51.36M
        assert fib_1272 == pytest.approx(51360000, rel=1e-3)
        
        # fib_1618 = 50M + (5M * 0.618) = 53.09M
        assert fib_1618 == pytest.approx(53090000, rel=1e-3)
    
    def test_monitor_positions(self, manager, db):
        """Test monitoring multiple positions"""
        # Create positions
        db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=48000000,  # Stop loss
            swing_low=47000000,
            swing_high=52000000
        )
        
        db.update_position_with_swing(
            ticker='KRW-ETH',
            amount=0.01,
            avg_buy_price=3000000,
            current_price=3150000,  # Take profit
            swing_low=2900000,
            swing_high=3100000
        )
        
        # Monitor
        current_prices = {
            'KRW-BTC': 48000000,
            'KRW-ETH': 3150000
        }
        
        signals = manager.monitor_positions(current_prices)
        
        assert len(signals) == 2
        assert any(s.signal_type == 'stop_loss' for s in signals)
        assert any(s.signal_type == 'take_profit' for s in signals)
    
    @patch.object(UpbitPrivateAPI, 'create_market_sell')
    def test_execute_exit_dry_run(self, mock_sell, manager, db):
        """Test exit execution in dry-run"""
        # Create position
        position = db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=48000000,
            swing_low=47000000,
            swing_high=52000000
        )
        
        # Create signal
        signal = ExitSignal(
            position_id=position.id,
            ticker='KRW-BTC',
            signal_type='stop_loss',
            reason='Test stop loss',
            current_price=48000000,
            exit_price=48000000,
            profit_loss_pct=-0.04,
            should_exit=True
        )
        
        # Mock response
        mock_sell.return_value = {
            'uuid': 'test-order-uuid',
            'market': 'KRW-BTC'
        }
        
        # Execute
        result = manager.execute_exit(signal)
        
        assert result['success'] == True
        assert db.has_exit_order(position.id) == True

