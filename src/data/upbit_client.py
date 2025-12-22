"""Upbit API client wrapper"""
from typing import Optional, List, Dict, Any
import pyupbit


class UpbitClient:
    """Wrapper for Upbit API"""
    
    def __init__(self, access_key: Optional[str] = None, secret_key: Optional[str] = None):
        self.access_key = access_key
        self.secret_key = secret_key
        self.upbit = None
        
        if access_key and secret_key:
            self.upbit = pyupbit.Upbit(access_key, secret_key)
    
    def get_current_price(self, ticker: str) -> Optional[float]:
        """Get current price for a ticker"""
        try:
            price = pyupbit.get_current_price(ticker)
            return float(price) if price else None
        except Exception as e:
            raise Exception(f"Failed to get current price: {e}")
    
    def get_ohlcv(self, ticker: str, interval: str = "day", count: int = 200) -> Any:
        """Get OHLCV data"""
        try:
            return pyupbit.get_ohlcv(ticker, interval=interval, count=count)
        except Exception as e:
            raise Exception(f"Failed to get OHLCV: {e}")
    
    def get_balance(self, ticker: Optional[str] = None) -> float:
        """Get balance for a ticker or KRW"""
        if not self.upbit:
            raise Exception("Upbit client not initialized with API keys")
        
        try:
            balance = self.upbit.get_balance(ticker or "KRW")
            return float(balance) if balance else 0.0
        except Exception as e:
            raise Exception(f"Failed to get balance: {e}")
    
    def get_balances(self) -> List[Dict[str, Any]]:
        """Get all balances"""
        if not self.upbit:
            raise Exception("Upbit client not initialized with API keys")
        
        try:
            return self.upbit.get_balances()
        except Exception as e:
            raise Exception(f"Failed to get balances: {e}")
    
    def buy_market_order(self, ticker: str, amount: float) -> Optional[Dict[str, Any]]:
        """Place a market buy order"""
        if not self.upbit:
            raise Exception("Upbit client not initialized with API keys")
        
        try:
            return self.upbit.buy_market_order(ticker, amount)
        except Exception as e:
            raise Exception(f"Failed to place buy order: {e}")
    
    def sell_market_order(self, ticker: str, volume: float) -> Optional[Dict[str, Any]]:
        """Place a market sell order"""
        if not self.upbit:
            raise Exception("Upbit client not initialized with API keys")
        
        try:
            return self.upbit.sell_market_order(ticker, volume)
        except Exception as e:
            raise Exception(f"Failed to place sell order: {e}")

