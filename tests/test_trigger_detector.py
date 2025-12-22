"""Test entry trigger detector"""
import pytest
import pandas as pd
from datetime import datetime, timedelta
from src.strategy.trigger_detector import TriggerDetector, LevelTouch, EntryTriggerEvent
from src.analysis.fibonacci_calculator import FibonacciLevels, SwingPoints
from src.storage.database import Database


class TestTriggerDetector:
    """Test TriggerDetector"""
    
    @pytest.fixture
    def db(self, tmp_path):
        """Create temporary database"""
        db_path = tmp_path / "test_trigger.db"
        return Database(str(db_path))
    
    @pytest.fixture
    def fib_levels(self):
        """Create sample fibonacci levels"""
        swing_points = SwingPoints(
            swing_low=40000000,
            swing_low_time=datetime(2024, 1, 1, 10, 0),
            swing_high=50000000,
            swing_high_time=datetime(2024, 1, 1, 11, 0),
            swing_range=10000000
        )
        
        return FibonacciLevels(
            swing_points=swing_points,
            fib_0=50000000,
            fib_236=47640000,
            fib_382=46180000,  # 38.2%
            fib_500=45000000,  # 50%
            fib_618=43820000,  # 61.8%
            fib_786=42140000,
            fib_100=40000000
        )
    
    @pytest.fixture
    def detector(self, db, fib_levels):
        """Create trigger detector"""
        return TriggerDetector(
            run_id="test_run_001",
            ticker="KRW-BTC",
            fib_levels=fib_levels,
            db=db,
            tolerance=0.01
        )
    
    def test_detector_initialization(self, detector, db):
        """Test detector initialization"""
        assert detector.run_id == "test_run_001"
        assert detector.ticker == "KRW-BTC"
        assert len(detector.monitored_levels) == 3
        
        # Check DB initialization
        triggers = db.get_entry_triggers(run_id="test_run_001")
        assert len(triggers) == 3
        assert all(t.is_triggered == 0 for t in triggers)
    
    def test_check_level_touch_success(self, detector):
        """Test level touch detection (success case)"""
        # Candle touches 50% level (45M)
        candle = pd.Series({
            'open': 45500000,
            'high': 45500000,
            'low': 44800000,  # Touches 45M level
            'close': 45200000
        }, name=datetime(2024, 1, 1, 12, 0))
        
        touched = detector.check_level_touch(candle)
        
        assert len(touched) > 0
        # Should touch 500 level
        level_names = [t.level_name for t in touched]
        assert '500' in level_names
    
    def test_check_level_touch_no_touch(self, detector):
        """Test level touch detection (no touch)"""
        # Candle far from any level
        candle = pd.Series({
            'open': 48000000,
            'high': 48500000,
            'low': 47500000,
            'close': 48000000
        }, name=datetime(2024, 1, 1, 12, 0))
        
        touched = detector.check_level_touch(candle)
        
        assert len(touched) == 0
    
    def test_check_bounce_confirmation_bullish(self, detector):
        """Test bounce confirmation (bullish candle)"""
        # Simulate level touch first
        touch_candle = pd.Series({
            'open': 45500000,
            'high': 45500000,
            'low': 44800000,
            'close': 45200000
        }, name=datetime(2024, 1, 1, 12, 0))
        
        detector.check_level_touch(touch_candle)
        
        # Next candle is bullish
        bounce_candle = pd.Series({
            'open': 45200000,
            'high': 45800000,
            'low': 45100000,
            'close': 45700000  # Close > Open (bullish)
        }, name=datetime(2024, 1, 1, 12, 1))
        
        events = detector.check_bounce_confirmation(bounce_candle)
        
        assert len(events) > 0
        event = events[0]
        assert event.bounce_candle_close > event.bounce_candle_open
        assert event.bounce_percentage > 0
    
    def test_check_bounce_confirmation_bearish(self, detector):
        """Test bounce confirmation (bearish candle - no trigger)"""
        # Simulate level touch
        touch_candle = pd.Series({
            'open': 45500000,
            'high': 45500000,
            'low': 44800000,
            'close': 45200000
        }, name=datetime(2024, 1, 1, 12, 0))
        
        detector.check_level_touch(touch_candle)
        
        # Next candle is bearish
        bounce_candle = pd.Series({
            'open': 45200000,
            'high': 45300000,
            'low': 44800000,
            'close': 44900000  # Close < Open (bearish)
        }, name=datetime(2024, 1, 1, 12, 1))
        
        events = detector.check_bounce_confirmation(bounce_candle)
        
        # No trigger because bearish
        assert len(events) == 0
    
    def test_trigger_only_once(self, detector, db):
        """Test that each level triggers only once"""
        # First touch and bounce
        touch_candle = pd.Series({
            'open': 45500000,
            'high': 45500000,
            'low': 44800000,
            'close': 45200000
        }, name=datetime(2024, 1, 1, 12, 0))
        
        detector.check_level_touch(touch_candle)
        
        bounce_candle = pd.Series({
            'open': 45200000,
            'high': 45800000,
            'low': 45100000,
            'close': 45700000
        }, name=datetime(2024, 1, 1, 12, 1))
        
        events1 = detector.check_bounce_confirmation(bounce_candle)
        assert len(events1) > 0
        
        # Try to trigger again
        touch_candle2 = pd.Series({
            'open': 45500000,
            'high': 45500000,
            'low': 44800000,
            'close': 45200000
        }, name=datetime(2024, 1, 1, 12, 5))
        
        touched2 = detector.check_level_touch(touch_candle2)
        
        # Should not touch again (already triggered)
        assert len(touched2) == 0
        
        bounce_candle2 = pd.Series({
            'open': 45200000,
            'high': 45800000,
            'low': 45100000,
            'close': 45700000
        }, name=datetime(2024, 1, 1, 12, 6))
        
        events2 = detector.check_bounce_confirmation(bounce_candle2)
        
        # No new triggers
        assert len(events2) == 0
    
    def test_persistence_across_restarts(self, db, fib_levels):
        """Test trigger state persists across detector restarts"""
        # First detector instance
        detector1 = TriggerDetector(
            run_id="test_persist",
            ticker="KRW-BTC",
            fib_levels=fib_levels,
            db=db
        )
        
        # Touch and trigger
        touch_candle = pd.Series({
            'open': 45500000,
            'high': 45500000,
            'low': 44800000,
            'close': 45200000
        }, name=datetime(2024, 1, 1, 12, 0))
        
        detector1.check_level_touch(touch_candle)
        
        bounce_candle = pd.Series({
            'open': 45200000,
            'high': 45800000,
            'low': 45100000,
            'close': 45700000
        }, name=datetime(2024, 1, 1, 12, 1))
        
        events1 = detector1.check_bounce_confirmation(bounce_candle)
        assert len(events1) > 0
        
        # Create new detector instance (simulating restart)
        detector2 = TriggerDetector(
            run_id="test_persist",
            ticker="KRW-BTC",
            fib_levels=fib_levels,
            db=db
        )
        
        # Try to touch again
        touch_candle2 = pd.Series({
            'open': 45500000,
            'high': 45500000,
            'low': 44800000,
            'close': 45200000
        }, name=datetime(2024, 1, 1, 12, 5))
        
        touched2 = detector2.check_level_touch(touch_candle2)
        
        # Should not trigger (state persisted in DB)
        assert len(touched2) == 0
    
    def test_get_trigger_status(self, detector):
        """Test getting trigger status"""
        status = detector.get_trigger_status()
        
        assert '382' in status
        assert '500' in status
        assert '618' in status
        
        # Initially all not triggered
        assert all(not s['is_triggered'] for s in status.values())
        assert all(not s['is_touched'] for s in status.values())
    
    def test_get_untriggered_levels(self, detector):
        """Test getting untriggered levels"""
        untriggered = detector.get_untriggered_levels()
        
        assert len(untriggered) == 3
        assert '382' in untriggered
        assert '500' in untriggered
        assert '618' in untriggered
    
    def test_multiple_levels_in_sequence(self, detector):
        """Test triggering multiple levels in sequence"""
        # Touch 50% level
        touch1 = pd.Series({
            'open': 45500000,
            'high': 45500000,
            'low': 44800000,
            'close': 45200000
        }, name=datetime(2024, 1, 1, 12, 0))
        
        detector.check_level_touch(touch1)
        
        # Bounce
        bounce1 = pd.Series({
            'open': 45200000,
            'high': 45800000,
            'low': 45100000,
            'close': 45700000
        }, name=datetime(2024, 1, 1, 12, 1))
        
        events1 = detector.check_bounce_confirmation(bounce1)
        assert len(events1) > 0
        
        # Touch 61.8% level (deeper retracement)
        touch2 = pd.Series({
            'open': 44000000,
            'high': 44000000,
            'low': 43500000,
            'close': 43800000
        }, name=datetime(2024, 1, 1, 12, 10))
        
        detector.check_level_touch(touch2)
        
        # Bounce
        bounce2 = pd.Series({
            'open': 43800000,
            'high': 44500000,
            'low': 43700000,
            'close': 44300000
        }, name=datetime(2024, 1, 1, 12, 11))
        
        events2 = detector.check_bounce_confirmation(bounce2)
        assert len(events2) > 0
        
        # Check both levels are triggered
        untriggered = detector.get_untriggered_levels()
        assert len(untriggered) == 1  # Only 38.2% left

