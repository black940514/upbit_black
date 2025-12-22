"""Test fibonacci level database operations"""
import pytest
from datetime import datetime
from src.storage.database import Database
from src.storage.models import FibonacciLevel


class TestFibonacciDatabase:
    """Test fibonacci level database operations"""
    
    @pytest.fixture
    def db(self, tmp_path):
        """Create temporary database"""
        db_path = tmp_path / "test_fib.db"
        return Database(str(db_path))
    
    def test_add_fibonacci_level(self, db):
        """Test adding fibonacci level"""
        fib = db.add_fibonacci_level(
            run_id="signal_20240101_100000_BTC",
            ticker="KRW-BTC",
            signal_time=datetime(2024, 1, 1, 10, 0, 0),
            swing_low=40000000,
            swing_high=50000000,
            swing_range=10000000,
            fib_0=50000000,
            fib_382=46180000,
            fib_500=45000000,
            fib_618=43820000,
            fib_100=40000000,
            lookback_period=20
        )
        
        assert fib is not None
        assert fib.run_id == "signal_20240101_100000_BTC"
        assert fib.ticker == "KRW-BTC"
        assert fib.swing_low == 40000000
        assert fib.swing_high == 50000000
        assert fib.fib_382 == 46180000
    
    def test_add_fibonacci_level_duplicate(self, db):
        """Test duplicate prevention"""
        run_id = "signal_20240101_100000_BTC"
        
        # First insert
        fib1 = db.add_fibonacci_level(
            run_id=run_id,
            ticker="KRW-BTC",
            signal_time=datetime(2024, 1, 1, 10, 0, 0),
            swing_low=40000000,
            swing_high=50000000,
            swing_range=10000000,
            fib_0=50000000,
            fib_382=46180000,
            fib_500=45000000,
            fib_618=43820000,
            fib_100=40000000,
            lookback_period=20
        )
        
        assert fib1 is not None
        
        # Try to insert again with same run_id
        fib2 = db.add_fibonacci_level(
            run_id=run_id,  # Same run_id
            ticker="KRW-BTC",
            signal_time=datetime(2024, 1, 1, 10, 0, 0),
            swing_low=41000000,  # Different values
            swing_high=51000000,
            swing_range=10000000,
            fib_0=51000000,
            fib_382=47000000,
            fib_500=46000000,
            fib_618=45000000,
            fib_100=41000000,
            lookback_period=20
        )
        
        # Should return None (duplicate)
        assert fib2 is None
    
    def test_get_fibonacci_levels(self, db):
        """Test retrieving fibonacci levels"""
        # Add multiple records
        db.add_fibonacci_level(
            run_id="signal_1",
            ticker="KRW-BTC",
            signal_time=datetime(2024, 1, 1, 10, 0, 0),
            swing_low=40000000,
            swing_high=50000000,
            swing_range=10000000,
            fib_0=50000000,
            fib_382=46180000,
            fib_500=45000000,
            fib_618=43820000,
            fib_100=40000000,
            lookback_period=20
        )
        
        db.add_fibonacci_level(
            run_id="signal_2",
            ticker="KRW-ETH",
            signal_time=datetime(2024, 1, 1, 11, 0, 0),
            swing_low=3000000,
            swing_high=3500000,
            swing_range=500000,
            fib_0=3500000,
            fib_382=3309000,
            fib_500=3250000,
            fib_618=3191000,
            fib_100=3000000,
            lookback_period=20
        )
        
        # Get all
        all_fibs = db.get_fibonacci_levels()
        assert len(all_fibs) == 2
        
        # Get by ticker
        btc_fibs = db.get_fibonacci_levels(ticker="KRW-BTC")
        assert len(btc_fibs) == 1
        assert btc_fibs[0].ticker == "KRW-BTC"
        
        # Get by run_id
        signal_fibs = db.get_fibonacci_levels(run_id="signal_1")
        assert len(signal_fibs) == 1
        assert signal_fibs[0].run_id == "signal_1"
    
    def test_get_fibonacci_by_run_id(self, db):
        """Test getting single fibonacci by run_id"""
        run_id = "signal_20240101_100000_BTC"
        
        db.add_fibonacci_level(
            run_id=run_id,
            ticker="KRW-BTC",
            signal_time=datetime(2024, 1, 1, 10, 0, 0),
            swing_low=40000000,
            swing_high=50000000,
            swing_range=10000000,
            fib_0=50000000,
            fib_382=46180000,
            fib_500=45000000,
            fib_618=43820000,
            fib_100=40000000,
            lookback_period=20
        )
        
        # Get by run_id
        fib = db.get_fibonacci_by_run_id(run_id)
        
        assert fib is not None
        assert fib.run_id == run_id
        assert fib.swing_low == 40000000
        
        # Non-existent run_id
        fib_none = db.get_fibonacci_by_run_id("non_existent")
        assert fib_none is None

