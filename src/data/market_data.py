"""Market data manager"""
from typing import Dict, Any, Optional
import pandas as pd
from .upbit_client import UpbitClient


class MarketDataManager:
    """Manages market data fetching and caching"""
    
    def __init__(self, client: UpbitClient):
        self.client = client
        self._cache: Dict[str, Any] = {}
    
    def get_current_price(self, ticker: str) -> Optional[float]:
        """Get current price for ticker"""
        return self.client.get_current_price(ticker)
    
    def get_historical_data(
        self, 
        ticker: str, 
        interval: str = "day", 
        count: int = 200
    ) -> pd.DataFrame:
        """Get historical OHLCV data"""
        df = self.client.get_ohlcv(ticker, interval=interval, count=count)
        
        if df is None or df.empty:
            raise Exception(f"No data available for {ticker}")
        
        return df
    
    def get_market_summary(self, ticker: str) -> Dict[str, Any]:
        """Get market summary including price and volume"""
        price = self.get_current_price(ticker)
        df = self.get_historical_data(ticker, count=1)
        
        return {
            "ticker": ticker,
            "current_price": price,
            "volume": float(df['volume'].iloc[-1]) if not df.empty else 0.0,
            "timestamp": df.index[-1] if not df.empty else None
        }

