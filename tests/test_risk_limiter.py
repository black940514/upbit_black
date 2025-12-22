"""Test risk limiter"""
import pytest
from unittest.mock import Mock, patch
from datetime import date
from src.risk.risk_limiter import RiskLimiter, RiskLimitStatus
from src.order.upbit_private_api import UpbitPrivateAPI
from src.storage.database import Database


class TestRiskLimiter:
    """Test RiskLimiter"""
    
    @pytest.fixture
    def db(self, tmp_path):
        """Create temporary database"""
        db_path = tmp_path / "test_risk.db"
        return Database(str(db_path))
    
    @pytest.fixture
    def api(self):
        """Create API client"""
        return UpbitPrivateAPI(dry_run=True)
    
    @pytest.fixture
    def config(self):
        """Risk limiter config"""
        return {
            'daily_loss_limit': {
                'enabled': True,
                'limit_krw': 100000,
                'limit_pct': 0.05,
                'use_pct': False,  # Use KRW for testing
                'cancel_unfilled_on_breach': True
            },
            'consecutive_loss': {
                'enabled': True,
                'max_consecutive': 3,
                'stop_strategy_on_breach': True
            },
            'position_limits': {
                'max_positions': 3,
                'max_ticker_weight': 0.3,
                'max_total_exposure': 0.7
            },
            'account_balance_krw': 1000000
        }
    
    @pytest.fixture
    def limiter(self, db, api, config):
        """Create risk limiter"""
        return RiskLimiter(db, api, config)
    
    def test_initialization(self, limiter):
        """Test limiter initialization"""
        assert limiter.daily_loss_config['enabled'] == True
        assert limiter.consecutive_loss_config['enabled'] == True
        assert limiter.position_limits['max_positions'] == 3
    
    def test_can_open_position_ok(self, limiter):
        """Test can open position - OK case"""
        status = limiter.check_can_open_position('KRW-BTC', 100000)
        
        assert status.can_open_new_position == True
        assert len(status.reasons) == 0
    
    def test_max_positions_limit(self, limiter, db):
        """Test max positions limit"""
        # Create 3 positions (at limit)
        for i in range(3):
            db.update_position_with_swing(
                ticker=f'KRW-COIN{i}',
                amount=0.001,
                avg_buy_price=1000000,
                current_price=1000000
            )
        
        # Try to open 4th position
        status = limiter.check_can_open_position('KRW-BTC', 100000)
        
        assert status.can_open_new_position == False
        assert any('Max positions' in r for r in status.reasons)
    
    def test_ticker_weight_limit(self, limiter):
        """Test ticker weight limit"""
        # Try to open position with 40% weight (exceeds 30% limit)
        status = limiter.check_can_open_position('KRW-BTC', 400000)
        
        assert status.can_open_new_position == False
        assert any('weight' in r for r in status.reasons)
    
    def test_total_exposure_limit(self, limiter, db):
        """Test total exposure limit"""
        # Create positions with 60% exposure
        db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.006,
            avg_buy_price=100000000,  # 600k total
            current_price=100000000
        )
        
        # Try to add 20% more (would exceed 70% limit)
        status = limiter.check_can_open_position('KRW-ETH', 200000)
        
        assert status.can_open_new_position == False
        assert any('exposure' in r for r in status.reasons)
    
    def test_update_daily_pnl_win(self, limiter, db):
        """Test daily PnL update - win"""
        limiter.update_daily_pnl('KRW-BTC', 10000, is_win=True)
        
        today = date.today().isoformat()
        pnl = db.get_or_create_daily_pnl(today, None)
        
        assert pnl.realized_pnl == 10000
        assert pnl.num_wins == 1
        assert pnl.consecutive_losses == 0
    
    def test_update_daily_pnl_loss(self, limiter, db):
        """Test daily PnL update - loss"""
        limiter.update_daily_pnl('KRW-BTC', -5000, is_win=False)
        
        today = date.today().isoformat()
        pnl = db.get_or_create_daily_pnl(today, None)
        
        assert pnl.realized_pnl == -5000
        assert pnl.num_losses == 1
        assert pnl.consecutive_losses == 1
    
    def test_daily_loss_limit_reached(self, limiter, db):
        """Test daily loss limit reached"""
        # Simulate losses reaching limit
        limiter.update_daily_pnl('KRW-BTC', -60000, is_win=False)
        limiter.update_daily_pnl('KRW-ETH', -50000, is_win=False)
        
        # Check if limit reached
        assert limiter._check_daily_loss_limit() == True
        
        # Should not be able to open new position
        status = limiter.check_can_open_position('KRW-XRP', 10000)
        assert status.can_open_new_position == False
    
    def test_consecutive_loss_limit(self, limiter, db):
        """Test consecutive loss limit"""
        # 3 consecutive losses
        limiter.update_daily_pnl('KRW-BTC', -10000, is_win=False)
        limiter.update_daily_pnl('KRW-BTC', -10000, is_win=False)
        limiter.update_daily_pnl('KRW-BTC', -10000, is_win=False)
        
        # Check if limit reached
        assert limiter._check_consecutive_loss() == True
        
        # Should not be able to open new position
        status = limiter.check_can_open_position('KRW-ETH', 10000)
        assert status.can_open_new_position == False
    
    def test_consecutive_loss_reset_on_win(self, limiter, db):
        """Test consecutive loss resets on win"""
        # 2 losses
        limiter.update_daily_pnl('KRW-BTC', -10000, is_win=False)
        limiter.update_daily_pnl('KRW-BTC', -10000, is_win=False)
        
        today = date.today().isoformat()
        pnl = db.get_or_create_daily_pnl(today, None)
        assert pnl.consecutive_losses == 2
        
        # 1 win
        limiter.update_daily_pnl('KRW-BTC', 15000, is_win=True)
        
        pnl = db.get_or_create_daily_pnl(today, None)
        assert pnl.consecutive_losses == 0
    
    def test_risk_summary(self, limiter, db):
        """Test risk summary generation"""
        # Add some trades
        limiter.update_daily_pnl('KRW-BTC', 10000, is_win=True)
        limiter.update_daily_pnl('KRW-ETH', -5000, is_win=False)
        
        # Create position
        db.update_position_with_swing(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=50000000
        )
        
        summary = limiter.get_risk_summary()
        
        assert 'daily_pnl' in summary
        assert 'consecutive_losses' in summary
        assert 'positions' in summary
        assert 'exposure' in summary
        assert 'trades_today' in summary
        
        assert summary['daily_pnl']['total_pnl'] == 5000
        assert summary['positions']['current'] == 1
        assert summary['trades_today']['total'] == 2
    
    def test_risk_event_logging(self, limiter, db):
        """Test risk event logging"""
        limiter._log_risk_event(
            event_type='test_event',
            severity='warning',
            ticker='KRW-BTC',
            current_value=100,
            limit_value=50,
            message='Test event'
        )
        
        events = db.get_risk_events(event_type='test_event')
        
        assert len(events) >= 1
        assert events[0].event_type == 'test_event'
        assert events[0].severity == 'warning'

