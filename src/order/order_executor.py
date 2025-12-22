"""Order executor with dry-run and live mode support"""
from typing import Optional, Dict, Any
from abc import ABC, abstractmethod
from ..strategy.base_strategy import Signal, SignalType
from ..data.upbit_client import UpbitClient
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class OrderExecutor(ABC):
    """Base order executor interface"""
    
    @abstractmethod
    def execute(self, signal: Signal) -> Dict[str, Any]:
        """Execute order based on signal"""
        pass


class DryRunExecutor(OrderExecutor):
    """Dry-run mode executor (logs only, no real orders)"""
    
    def __init__(self):
        self.orders = []
    
    def execute(self, signal: Signal) -> Dict[str, Any]:
        """Simulate order execution"""
        if signal.signal_type == SignalType.HOLD:
            return {"status": "hold", "signal": signal.to_dict()}
        
        order_info = {
            "mode": "dry_run",
            "status": "simulated",
            "signal": signal.to_dict(),
            "message": f"[DRY RUN] Would execute {signal.signal_type.value} order"
        }
        
        logger.info(
            "dry_run_order",
            extra={
                "signal_type": signal.signal_type.value,
                "ticker": signal.ticker,
                "price": signal.price,
                "amount": signal.amount,
                "reason": signal.reason
            }
        )
        
        self.orders.append(order_info)
        return order_info


class LiveExecutor(OrderExecutor):
    """Live trading mode executor"""
    
    def __init__(self, client: UpbitClient):
        self.client = client
        self.orders = []
    
    def execute(self, signal: Signal) -> Dict[str, Any]:
        """Execute real order"""
        if signal.signal_type == SignalType.HOLD:
            return {"status": "hold", "signal": signal.to_dict()}
        
        try:
            result = None
            
            if signal.signal_type == SignalType.BUY:
                if signal.amount is None:
                    raise ValueError("Buy signal must have amount")
                result = self.client.buy_market_order(signal.ticker, signal.amount)
            
            elif signal.signal_type == SignalType.SELL:
                # Get current balance for the ticker
                coin_ticker = signal.ticker.split('-')[1] if '-' in signal.ticker else signal.ticker
                balance = self.client.get_balance(coin_ticker)
                
                if balance <= 0:
                    logger.warning(
                        "insufficient_balance",
                        extra={"ticker": signal.ticker, "balance": balance}
                    )
                    return {
                        "status": "error",
                        "message": "Insufficient balance",
                        "signal": signal.to_dict()
                    }
                
                result = self.client.sell_market_order(signal.ticker, balance)
            
            order_info = {
                "mode": "live",
                "status": "success",
                "signal": signal.to_dict(),
                "result": result
            }
            
            logger.info(
                "live_order_executed",
                extra={
                    "signal_type": signal.signal_type.value,
                    "ticker": signal.ticker,
                    "price": signal.price,
                    "amount": signal.amount,
                    "result": result
                }
            )
            
            self.orders.append(order_info)
            return order_info
            
        except Exception as e:
            error_info = {
                "mode": "live",
                "status": "error",
                "signal": signal.to_dict(),
                "error": str(e)
            }
            
            logger.error(
                "order_execution_failed",
                extra={
                    "signal": signal.to_dict(),
                    "error": str(e)
                }
            )
            
            return error_info

