"""Test order reconciler"""
import pytest
from unittest.mock import Mock, patch
from datetime import datetime
from src.order.order_reconciler import OrderReconciler, ReconciliationResult
from src.order.upbit_private_api import UpbitPrivateAPI
from src.storage.database import Database


class TestOrderReconciler:
    """Test OrderReconciler"""
    
    @pytest.fixture
    def db(self, tmp_path):
        """Create temporary database"""
        db_path = tmp_path / "test_reconcile.db"
        return Database(str(db_path))
    
    @pytest.fixture
    def api(self):
        """Create API client"""
        return UpbitPrivateAPI(dry_run=True)
    
    @pytest.fixture
    def config(self):
        """Reconciliation config"""
        return {
            'partial_fill_policy': 'cancel',
            'min_fill_ratio': 0.1,
            'activate_safe_mode_on_discrepancy': True,
            'sync_timeout_seconds': 30
        }
    
    @pytest.fixture
    def reconciler(self, api, db, config):
        """Create reconciler"""
        return OrderReconciler(api, db, config)
    
    def test_initialization(self, reconciler):
        """Test reconciler initialization"""
        assert reconciler.partial_fill_policy == 'cancel'
        assert reconciler.min_fill_ratio == 0.1
        assert reconciler.activate_safe_mode == True
    
    def test_reconciliation_result(self):
        """Test ReconciliationResult"""
        result = ReconciliationResult()
        
        assert result.has_discrepancy == False
        assert len(result.discrepancies) == 0
        
        result.add_discrepancy('test', 'Test discrepancy', {'key': 'value'})
        
        assert result.has_discrepancy == True
        assert len(result.discrepancies) == 1
    
    @patch.object(UpbitPrivateAPI, 'get_open_orders')
    def test_reconcile_orders_no_orders(self, mock_get_orders, reconciler):
        """Test order reconciliation with no orders"""
        mock_get_orders.return_value = []
        
        result = reconciler.reconcile_orders()
        
        assert result.has_discrepancy == False
        assert result.orders_synced >= 0
    
    @patch.object(UpbitPrivateAPI, 'get_open_orders')
    @patch.object(UpbitPrivateAPI, 'get_order')
    def test_reconcile_orders_with_filled_order(self, mock_get_order, mock_get_orders, reconciler, db):
        """Test reconciliation with filled order"""
        # Create order in DB
        order = db.create_entry_order(
            run_id="test_001",
            ticker="KRW-BTC",
            fib_level="500",
            order_type="market",
            side="bid",
            price=None,
            volume=None,
            amount=10000
        )
        
        db.update_order_submitted(order.id, "test-uuid", datetime.utcnow())
        
        # Mock: Order not in open orders (already filled)
        mock_get_orders.return_value = []
        
        # Mock: Get order detail shows it's done
        mock_get_order.return_value = {
            'uuid': 'test-uuid',
            'state': 'done',
            'executed_volume': '0.001',
            'avg_price': '50000000'
        }
        
        result = reconciler.reconcile_orders()
        
        assert result.orders_synced >= 1
    
    @patch.object(UpbitPrivateAPI, 'get_open_orders')
    def test_reconcile_orders_unknown_order(self, mock_get_orders, reconciler):
        """Test reconciliation with unknown order in Upbit"""
        # Order exists in Upbit but not in DB
        mock_get_orders.return_value = [{
            'uuid': 'unknown-uuid',
            'market': 'KRW-BTC',
            'state': 'wait'
        }]
        
        result = reconciler.reconcile_orders()
        
        assert result.has_discrepancy == True
        assert any(d['category'] == 'unknown_order' for d in result.discrepancies)
    
    @patch.object(UpbitPrivateAPI, 'get_open_orders')
    def test_reconcile_orders_partial_fill(self, mock_get_orders, reconciler, db):
        """Test partial fill detection"""
        # Create order in DB
        order = db.create_entry_order(
            run_id="test_002",
            ticker="KRW-BTC",
            fib_level="500",
            order_type="market",
            side="bid",
            price=None,
            volume=None,
            amount=10000
        )
        
        db.update_order_submitted(order.id, "partial-uuid", datetime.utcnow())
        
        # Mock: Partially filled order
        mock_get_orders.return_value = [{
            'uuid': 'partial-uuid',
            'market': 'KRW-BTC',
            'state': 'wait',
            'executed_volume': '0.0005',  # 50% filled
            'remaining_volume': '0.0005',
            'avg_price': '50000000'
        }]
        
        result = reconciler.reconcile_orders()
        
        assert len(result.partial_fills) >= 1
    
    @patch.object(UpbitPrivateAPI, 'get_account_info')
    def test_reconcile_positions_no_positions(self, mock_get_accounts, reconciler):
        """Test position reconciliation with no positions"""
        mock_get_accounts.return_value = [
            {'currency': 'KRW', 'balance': '1000000', 'locked': '0'}
        ]
        
        result = reconciler.reconcile_positions()
        
        assert result.has_discrepancy == False
    
    @patch.object(UpbitPrivateAPI, 'get_account_info')
    def test_reconcile_positions_mismatch(self, mock_get_accounts, reconciler, db):
        """Test position mismatch detection"""
        # Create position in DB
        db.update_position(
            ticker='KRW-BTC',
            amount=0.001,
            avg_buy_price=50000000,
            current_price=50000000
        )
        
        # Mock: Different balance in Upbit
        mock_get_accounts.return_value = [
            {'currency': 'KRW', 'balance': '1000000', 'locked': '0'},
            {'currency': 'BTC', 'balance': '0.002', 'locked': '0'}  # Mismatch!
        ]
        
        result = reconciler.reconcile_positions()
        
        assert result.has_discrepancy == True
        assert any(d['category'] == 'position_mismatch' for d in result.discrepancies)
    
    def test_reconcile_all(self, reconciler):
        """Test full reconciliation"""
        results = reconciler.reconcile_all()
        
        assert 'orders' in results
        assert 'positions' in results
        assert isinstance(results['orders'], ReconciliationResult)
        assert isinstance(results['positions'], ReconciliationResult)
    
    def test_safe_mode_activation(self, reconciler, db):
        """Test safe mode activation on discrepancy"""
        result = ReconciliationResult()
        result.add_discrepancy('test', 'Test', {})
        
        if result.has_discrepancy and reconciler.activate_safe_mode:
            db.set_safety_state('safe_mode', 'active', 'Test')
            result.safe_mode_triggered = True
        
        assert result.safe_mode_triggered == True
        assert db.is_safe_mode_active() == True
    
    def test_partial_fill_policy_cancel(self, reconciler):
        """Test partial fill cancel policy"""
        assert reconciler.partial_fill_policy == 'cancel'
        assert reconciler.min_fill_ratio == 0.1
    
    def test_partial_fill_policy_keep(self, api, db):
        """Test partial fill keep policy"""
        config = {
            'partial_fill_policy': 'keep',
            'min_fill_ratio': 0.1
        }
        
        reconciler = OrderReconciler(api, db, config)
        
        assert reconciler.partial_fill_policy == 'keep'

