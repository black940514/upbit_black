"""Test Upbit Private API"""
import pytest
from unittest.mock import Mock, patch, MagicMock
from src.order.upbit_private_api import UpbitPrivateAPI


class TestUpbitPrivateAPI:
    """Test Upbit Private API Client"""
    
    @pytest.fixture
    def api_dry_run(self):
        """Create API client in dry-run mode"""
        return UpbitPrivateAPI(
            access_key="test_access_key",
            secret_key="test_secret_key",
            dry_run=True
        )
    
    @pytest.fixture
    def api_live(self):
        """Create API client in live mode"""
        return UpbitPrivateAPI(
            access_key="test_access_key",
            secret_key="test_secret_key",
            dry_run=False,
            max_retries=2,
            initial_delay=0.1
        )
    
    def test_initialization_dry_run(self, api_dry_run):
        """Test initialization in dry-run mode"""
        assert api_dry_run.dry_run == True
        assert api_dry_run.access_key == "test_access_key"
        assert api_dry_run.secret_key == "test_secret_key"
    
    def test_initialization_live(self, api_live):
        """Test initialization in live mode"""
        assert api_live.dry_run == False
        assert api_live.max_retries == 2
    
    def test_generate_jwt_token(self, api_live):
        """Test JWT token generation"""
        token = api_live._generate_jwt_token()
        
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_generate_jwt_token_with_query(self, api_live):
        """Test JWT token generation with query parameters"""
        query = {'market': 'KRW-BTC', 'state': 'wait'}
        token = api_live._generate_jwt_token(query)
        
        assert isinstance(token, str)
        assert len(token) > 0
    
    def test_create_limit_buy_order_dry_run(self, api_dry_run):
        """Test limit buy order in dry-run mode"""
        result = api_dry_run.create_limit_buy_order(
            market='KRW-BTC',
            price=50000000,
            volume=0.001
        )
        
        assert result is not None
        assert result.get('dry_run') == True
    
    def test_create_limit_sell_order_dry_run(self, api_dry_run):
        """Test limit sell order in dry-run mode"""
        result = api_dry_run.create_limit_sell_order(
            market='KRW-BTC',
            price=51000000,
            volume=0.001
        )
        
        assert result is not None
        assert result.get('dry_run') == True
    
    def test_create_market_buy_order_dry_run(self, api_dry_run):
        """Test market buy order in dry-run mode"""
        result = api_dry_run.create_market_buy_order(
            market='KRW-BTC',
            price=10000
        )
        
        assert result is not None
        assert result.get('dry_run') == True
    
    def test_create_market_sell_order_dry_run(self, api_dry_run):
        """Test market sell order in dry-run mode"""
        result = api_dry_run.create_market_sell_order(
            market='KRW-BTC',
            volume=0.001
        )
        
        assert result is not None
        assert result.get('dry_run') == True
    
    def test_get_order_dry_run(self, api_dry_run):
        """Test get order in dry-run mode"""
        result = api_dry_run.get_order(uuid='test-uuid-123')
        
        assert result is not None
        assert result.get('dry_run') == True
    
    def test_get_open_orders_dry_run(self, api_dry_run):
        """Test get open orders in dry-run mode"""
        result = api_dry_run.get_open_orders(market='KRW-BTC')
        
        assert result is not None
    
    def test_cancel_order_dry_run(self, api_dry_run):
        """Test cancel order in dry-run mode"""
        result = api_dry_run.cancel_order(uuid='test-uuid-123')
        
        assert result is not None
        assert result.get('dry_run') == True
    
    def test_set_dry_run(self, api_live):
        """Test changing dry-run mode"""
        assert api_live.dry_run == False
        
        api_live.set_dry_run(True)
        assert api_live.dry_run == True
        
        api_live.set_dry_run(False)
        assert api_live.dry_run == False
    
    @patch('src.order.upbit_private_api.requests.Session.post')
    def test_create_order_with_retry_on_429(self, mock_post, api_live):
        """Test retry on rate limit (429)"""
        # First call returns 429, second call succeeds
        mock_response_429 = Mock()
        mock_response_429.status_code = 429
        
        mock_response_200 = Mock()
        mock_response_200.status_code = 200
        mock_response_200.json.return_value = {'uuid': 'test-uuid'}
        
        mock_post.side_effect = [mock_response_429, mock_response_200]
        
        with patch('time.sleep'):  # Skip actual sleep
            result = api_live.create_market_buy_order(
                market='KRW-BTC',
                price=10000
            )
        
        assert result is not None
        assert result.get('uuid') == 'test-uuid'
        assert mock_post.call_count == 2
    
    @patch('src.order.upbit_private_api.requests.Session.get')
    def test_get_order_success(self, mock_get, api_live):
        """Test successful order retrieval"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'uuid': 'test-uuid',
            'market': 'KRW-BTC',
            'state': 'wait'
        }
        
        mock_get.return_value = mock_response
        
        result = api_live.get_order('test-uuid')
        
        assert result is not None
        assert result['uuid'] == 'test-uuid'
        assert result['market'] == 'KRW-BTC'
    
    @patch('src.order.upbit_private_api.requests.Session.delete')
    def test_cancel_order_success(self, mock_delete, api_live):
        """Test successful order cancellation"""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'uuid': 'test-uuid',
            'state': 'cancel'
        }
        
        mock_delete.return_value = mock_response
        
        result = api_live.cancel_order('test-uuid')
        
        assert result is not None
        assert result['uuid'] == 'test-uuid'
        assert result['state'] == 'cancel'
    
    def test_get_account_info_dry_run(self, api_dry_run):
        """Test get account info in dry-run mode"""
        result = api_dry_run.get_account_info()
        
        assert result is not None

