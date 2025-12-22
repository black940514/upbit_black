"""Test candle fetcher module"""
import pytest
import pandas as pd
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime
from src.data.candle_fetcher import CandleFetcher


class TestCandleFetcher:
    """Test CandleFetcher class"""
    
    @pytest.fixture
    def fetcher(self):
        """Create CandleFetcher instance"""
        return CandleFetcher("KRW-BTC", max_retries=2, initial_delay=0.1)
    
    @pytest.fixture
    def mock_api_response(self):
        """Mock API response data"""
        return [
            {
                'candle_date_time_kst': '2024-01-01T10:02:00',
                'opening_price': 50000000,
                'high_price': 50100000,
                'low_price': 49900000,
                'trade_price': 50050000,
                'candle_acc_trade_volume': 10.5
            },
            {
                'candle_date_time_kst': '2024-01-01T10:01:00',
                'opening_price': 49900000,
                'high_price': 50000000,
                'low_price': 49800000,
                'trade_price': 50000000,
                'candle_acc_trade_volume': 8.3
            },
            {
                'candle_date_time_kst': '2024-01-01T10:00:00',
                'opening_price': 49800000,
                'high_price': 49900000,
                'low_price': 49700000,
                'trade_price': 49900000,
                'candle_acc_trade_volume': 12.1
            }
        ]
    
    def test_initialization(self, fetcher):
        """Test fetcher initialization"""
        assert fetcher.ticker == "KRW-BTC"
        assert fetcher.max_retries == 2
        assert fetcher.initial_delay == 0.1
        assert fetcher.cache_df is None
    
    def test_fetch_candles_success(self, fetcher, mock_api_response):
        """Test successful candle fetch"""
        with patch.object(fetcher.session, 'get') as mock_get:
            # Mock successful response
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = mock_api_response
            mock_get.return_value = mock_response
            
            df = fetcher.fetch_candles(count=3)
            
            assert df is not None
            assert len(df) == 3
            assert list(df.columns) == ['open', 'high', 'low', 'close', 'volume']
            assert isinstance(df.index, pd.DatetimeIndex)
            
            # Check descending order (latest first)
            assert df.index[0] > df.index[1]
            assert df.index[1] > df.index[2]
    
    def test_fetch_candles_with_count_limit(self, fetcher):
        """Test count parameter respects max limit"""
        with patch.object(fetcher, '_make_request_with_retry') as mock_request:
            mock_request.return_value = []
            
            fetcher.fetch_candles(count=300)  # Exceeds max of 200
            
            # Should be capped at 200
            call_args = mock_request.call_args
            assert call_args[0][1]['count'] == 200
    
    def test_fetch_candles_api_error(self, fetcher):
        """Test API error handling"""
        with patch.object(fetcher.session, 'get') as mock_get:
            # Mock error response
            mock_response = Mock()
            mock_response.status_code = 500
            mock_response.text = "Internal Server Error"
            mock_get.return_value = mock_response
            
            df = fetcher.fetch_candles(count=10)
            
            assert df is None
    
    def test_retry_on_rate_limit(self, fetcher):
        """Test retry mechanism on rate limit (429)"""
        with patch.object(fetcher.session, 'get') as mock_get:
            # First call returns 429, second call succeeds
            mock_response_429 = Mock()
            mock_response_429.status_code = 429
            
            mock_response_200 = Mock()
            mock_response_200.status_code = 200
            mock_response_200.json.return_value = []
            
            mock_get.side_effect = [mock_response_429, mock_response_200]
            
            # Should retry and succeed
            with patch('time.sleep'):  # Skip actual sleep in test
                result = fetcher._make_request_with_retry(
                    "http://test.com", 
                    {"test": "param"}
                )
            
            assert result == []
            assert mock_get.call_count == 2
    
    def test_retry_on_timeout(self, fetcher):
        """Test retry on timeout"""
        import requests
        
        with patch.object(fetcher.session, 'get') as mock_get:
            # First call times out, second succeeds
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.json.return_value = []
            
            mock_get.side_effect = [
                requests.exceptions.Timeout("Timeout"),
                mock_response
            ]
            
            with patch('time.sleep'):  # Skip actual sleep
                result = fetcher._make_request_with_retry(
                    "http://test.com",
                    {"test": "param"}
                )
            
            assert result == []
            assert mock_get.call_count == 2
    
    def test_update_candles_no_cache(self, fetcher, mock_api_response):
        """Test update_candles with empty cache"""
        with patch.object(fetcher, 'fetch_candles') as mock_fetch:
            mock_df = pd.DataFrame({
                'open': [50000000],
                'high': [50100000],
                'low': [49900000],
                'close': [50050000],
                'volume': [10.5]
            }, index=pd.DatetimeIndex(['2024-01-01 10:00:00']))
            
            mock_fetch.return_value = mock_df
            
            result = fetcher.update_candles(count=10)
            
            assert result is not None
            assert len(result) == 1
            assert fetcher.cache_df is not None
    
    def test_update_candles_merge_duplicates(self, fetcher):
        """Test merging duplicate candles"""
        # Setup initial cache
        old_data = pd.DataFrame({
            'open': [49000000, 48000000],
            'high': [49500000, 48500000],
            'low': [48500000, 47500000],
            'close': [49000000, 48000000],
            'volume': [5.0, 6.0]
        }, index=pd.DatetimeIndex([
            '2024-01-01 10:00:00',
            '2024-01-01 09:59:00'
        ]))
        fetcher.cache_df = old_data
        
        # New data with one duplicate (different values - should keep new)
        new_data = pd.DataFrame({
            'open': [50000000, 49000000],  # Second row duplicates cache
            'high': [50500000, 49500000],
            'low': [49500000, 48500000],
            'close': [50000000, 49200000],  # Different close price
            'volume': [10.0, 7.0]  # Different volume
        }, index=pd.DatetimeIndex([
            '2024-01-01 10:01:00',
            '2024-01-01 10:00:00'  # Duplicate timestamp
        ]))
        
        with patch.object(fetcher, 'fetch_candles') as mock_fetch:
            mock_fetch.return_value = new_data
            
            result = fetcher.update_candles(merge_duplicates=True)
            
            assert len(result) == 3  # No duplicate
            # Should keep new data (close=49200000, not old 49000000)
            row_1000 = result[result.index == '2024-01-01 10:00:00']
            assert row_1000['close'].iloc[0] == 49200000
            assert row_1000['volume'].iloc[0] == 7.0
    
    def test_get_latest_n_candles(self, fetcher):
        """Test getting latest N candles"""
        # Setup cache with 5 candles
        cache_data = pd.DataFrame({
            'open': [50000000, 49000000, 48000000, 47000000, 46000000],
            'high': [51000000, 50000000, 49000000, 48000000, 47000000],
            'low': [49000000, 48000000, 47000000, 46000000, 45000000],
            'close': [50500000, 49500000, 48500000, 47500000, 46500000],
            'volume': [10.0, 9.0, 8.0, 7.0, 6.0]
        }, index=pd.DatetimeIndex([
            '2024-01-01 10:04:00',
            '2024-01-01 10:03:00',
            '2024-01-01 10:02:00',
            '2024-01-01 10:01:00',
            '2024-01-01 10:00:00'
        ]))
        fetcher.cache_df = cache_data
        
        result = fetcher.get_latest_n_candles(3)
        
        assert len(result) == 3
        assert result.index[0] == pd.Timestamp('2024-01-01 10:04:00')
        assert result.index[2] == pd.Timestamp('2024-01-01 10:02:00')
    
    def test_get_latest_n_candles_empty_cache(self, fetcher):
        """Test getting candles with empty cache"""
        result = fetcher.get_latest_n_candles(10)
        assert result is None
    
    def test_clear_cache(self, fetcher):
        """Test cache clearing"""
        # Setup cache
        fetcher.cache_df = pd.DataFrame({'test': [1, 2, 3]})
        
        fetcher.clear_cache()
        
        assert fetcher.cache_df is None
    
    def test_get_cache_info_empty(self, fetcher):
        """Test cache info with empty cache"""
        info = fetcher.get_cache_info()
        
        assert info['cached'] == False
    
    def test_get_cache_info_with_data(self, fetcher):
        """Test cache info with data"""
        cache_data = pd.DataFrame({
            'open': [50000000, 49000000],
            'high': [51000000, 50000000],
            'low': [49000000, 48000000],
            'close': [50500000, 49500000],
            'volume': [10.0, 9.0]
        }, index=pd.DatetimeIndex([
            '2024-01-01 10:01:00',
            '2024-01-01 10:00:00'
        ]))
        fetcher.cache_df = cache_data
        
        info = fetcher.get_cache_info()
        
        assert info['cached'] == True
        assert info['rows'] == 2
        assert 'latest' in info
        assert 'oldest' in info
        assert info['columns'] == ['open', 'high', 'low', 'close', 'volume']
    
    def test_fill_missing_values(self, fetcher):
        """Test forward fill of missing values"""
        # Data with missing values
        data_with_nan = pd.DataFrame({
            'open': [50000000, None, 48000000],
            'high': [51000000, None, 49000000],
            'low': [49000000, None, 47000000],
            'close': [50500000, None, 48500000],
            'volume': [10.0, None, 8.0]
        }, index=pd.DatetimeIndex([
            '2024-01-01 10:02:00',
            '2024-01-01 10:01:00',
            '2024-01-01 10:00:00'
        ]))
        
        fetcher.cache_df = data_with_nan
        
        with patch.object(fetcher, 'fetch_candles') as mock_fetch:
            # Return empty to test fill on existing cache
            mock_fetch.return_value = pd.DataFrame({
                'open': [], 'high': [], 'low': [], 'close': [], 'volume': []
            })
            
            result = fetcher.update_candles(fill_missing=True)
            
            # Middle row should be filled with values from 10:00:00
            if result is not None and len(result) >= 2:
                middle_row = result.iloc[1]
                assert pd.notna(middle_row['open'])

