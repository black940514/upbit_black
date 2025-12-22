"""Test safe order executor"""
import pytest
from datetime import datetime, timedelta
from unittest.mock import Mock, patch
from src.order.safe_order_executor import SafeOrderExecutor, SafetyCheckFailed
from src.order.upbit_private_api import UpbitPrivateAPI
from src.storage.database import Database


class TestSafeOrderExecutor:
    """Test SafeOrderExecutor"""
    
    @pytest.fixture
    def db(self, tmp_path):
        """Create temporary database"""
        db_path = tmp_path / "test_order.db"
        return Database(str(db_path))
    
    @pytest.fixture
    def api(self):
        """Create API client in dry-run mode"""
        return UpbitPrivateAPI(dry_run=True)
    
    @pytest.fixture
    def config(self):
        """Order configuration"""
        return {
            'level_weights': {'382': 0.3, '500': 0.4, '618': 0.3},
            'min_order_amount': 5000,
            'max_total_amount': 100000,
            'unfilled_timeout_minutes': 10,
            'order_type': 'market'
        }
    
    @pytest.fixture
    def executor(self, api, db, config):
        """Create executor"""
        return SafeOrderExecutor(api, db, config)
    
    def test_initialization(self, executor):
        """Test executor initialization"""
        assert executor.min_order_amount == 5000
        assert executor.max_total_amount == 100000
        assert executor.level_weights['500'] == 0.4
    
    def test_check_min_order_amount_pass(self, executor):
        """Test minimum order amount check (pass)"""
        # Should not raise
        executor._check_min_order_amount(10000)
    
    def test_check_min_order_amount_fail(self, executor):
        """Test minimum order amount check (fail)"""
        with pytest.raises(SafetyCheckFailed):
            executor._check_min_order_amount(3000)
    
    def test_check_duplicate_order(self, executor, db):
        """Test duplicate order prevention"""
        run_id = "test_run_001"
        
        # Create an order
        db.create_entry_order(
            run_id=run_id,
            ticker="KRW-BTC",
            fib_level="500",
            order_type="market",
            side="bid",
            price=None,
            volume=None,
            amount=40000
        )
        
        # Should raise on duplicate
        with pytest.raises(SafetyCheckFailed):
            executor._check_duplicate_order(run_id, "500")
    
    def test_execute_entry_order_success(self, executor, db):
        """Test successful order execution"""
        result = executor.execute_entry_order(
            run_id="test_run_001",
            ticker="KRW-BTC",
            fib_level="500",
            level_price=45000000
        )
        
        assert result is not None
        assert result['success'] == True
        assert 'order_id' in result
        
        # Check DB
        orders = db.get_entry_orders(run_id="test_run_001")
        assert len(orders) == 1
        assert orders[0].fib_level == "500"
    
    def test_execute_entry_order_duplicate_prevented(self, executor, db):
        """Test duplicate order prevention"""
        run_id = "test_run_002"
        
        # First order
        result1 = executor.execute_entry_order(
            run_id=run_id,
            ticker="KRW-BTC",
            fib_level="500",
            level_price=45000000
        )
        
        assert result1['success'] == True
        
        # Second order (duplicate)
        result2 = executor.execute_entry_order(
            run_id=run_id,
            ticker="KRW-BTC",
            fib_level="500",
            level_price=45000000
        )
        
        assert result2['success'] == False
        assert result2.get('safety_check_failed') == True
    
    def test_check_total_amount_limit(self, executor, db):
        """Test total amount limit check"""
        run_id = "test_run_003"
        
        # Create orders up to limit
        db.create_entry_order(
            run_id=run_id,
            ticker="KRW-BTC",
            fib_level="382",
            order_type="market",
            side="bid",
            price=None,
            volume=None,
            amount=70000
        )
        
        # Update to submitted
        orders = db.get_entry_orders(run_id=run_id)
        db.update_order_submitted(
            orders[0].id,
            "test-uuid",
            datetime.utcnow()
        )
        
        # Should fail (70000 + 40000 > 100000)
        with pytest.raises(SafetyCheckFailed):
            executor._check_total_amount_limit(run_id, 40000)
    
    def test_kill_switch_check(self, executor, tmp_path):
        """Test kill switch file check"""
        import os
        from pathlib import Path
        
        # Create kill switch file
        kill_file = Path(executor.KILL_SWITCH_FILE)
        kill_file.touch()
        
        try:
            with pytest.raises(SafetyCheckFailed):
                executor._check_kill_switch()
        finally:
            # Cleanup
            if kill_file.exists():
                kill_file.unlink()
    
    def test_safe_mode_check(self, executor, db):
        """Test safe mode check"""
        # Activate safe mode
        db.set_safety_state('safe_mode', 'active', 'Test reason')
        
        with pytest.raises(SafetyCheckFailed):
            executor._check_safe_mode()
        
        # Deactivate
        executor.deactivate_safe_mode()
        
        # Should not raise
        executor._check_safe_mode()
    
    def test_level_weights(self, executor):
        """Test level weight calculation"""
        # 500 level has 40% weight
        amount = executor.max_total_amount * executor.level_weights['500']
        assert amount == 40000
        
        # 382 level has 30% weight
        amount = executor.max_total_amount * executor.level_weights['382']
        assert amount == 30000
    
    def test_order_amount_below_minimum(self, executor):
        """Test order amount below minimum"""
        # Modify config to make weight very small
        executor.level_weights['500'] = 0.01  # 1% of 100000 = 1000 (below 5000)
        
        result = executor.execute_entry_order(
            run_id="test_run_004",
            ticker="KRW-BTC",
            fib_level="500",
            level_price=45000000
        )
        
        assert result['success'] == False
        assert 'minimum' in result['reason'].lower()

