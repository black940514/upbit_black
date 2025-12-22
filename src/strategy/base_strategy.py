"""Base strategy interface"""
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from enum import Enum
import pandas as pd


class SignalType(Enum):
    """Trading signal types"""
    BUY = "buy"
    SELL = "sell"
    HOLD = "hold"


class Signal:
    """Trading signal"""
    
    def __init__(
        self, 
        signal_type: SignalType, 
        ticker: str, 
        price: float,
        amount: Optional[float] = None,
        reason: Optional[str] = None
    ):
        self.signal_type = signal_type
        self.ticker = ticker
        self.price = price
        self.amount = amount
        self.reason = reason or ""
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert signal to dictionary"""
        return {
            "signal_type": self.signal_type.value,
            "ticker": self.ticker,
            "price": self.price,
            "amount": self.amount,
            "reason": self.reason
        }


class BaseStrategy(ABC):
    """Base class for all trading strategies"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.name = self.__class__.__name__
    
    @abstractmethod
    def generate_signal(
        self, 
        ticker: str, 
        current_price: float,
        historical_data: pd.DataFrame,
        **kwargs
    ) -> Signal:
        """
        Generate trading signal based on market data
        
        Args:
            ticker: Market ticker (e.g., 'KRW-BTC')
            current_price: Current market price
            historical_data: Historical OHLCV data
            **kwargs: Additional parameters
        
        Returns:
            Signal object
        """
        pass
    
    def validate_signal(self, signal: Signal) -> bool:
        """Validate generated signal"""
        if signal.signal_type == SignalType.HOLD:
            return True
        
        if signal.price <= 0:
            return False
        
        if signal.amount is not None and signal.amount <= 0:
            return False
        
        return True

