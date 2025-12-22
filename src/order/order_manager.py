"""Order manager to coordinate order execution"""
from typing import Dict, Any
from .order_executor import OrderExecutor, DryRunExecutor, LiveExecutor
from ..strategy.base_strategy import Signal
from ..data.upbit_client import UpbitClient


class OrderManager:
    """Manages order execution with mode selection"""
    
    def __init__(self, is_dry_run: bool = True, client: UpbitClient = None):
        self.is_dry_run = is_dry_run
        
        if is_dry_run:
            self.executor: OrderExecutor = DryRunExecutor()
        else:
            if client is None:
                raise ValueError("Live mode requires UpbitClient")
            self.executor = LiveExecutor(client)
    
    def execute_signal(self, signal: Signal) -> Dict[str, Any]:
        """Execute signal using appropriate executor"""
        return self.executor.execute(signal)
    
    def get_order_history(self):
        """Get order execution history"""
        return self.executor.orders

