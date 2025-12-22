"""Risk management for trading"""
from typing import Dict, Any, Optional
from ..strategy.base_strategy import Signal, SignalType
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class RiskManager:
    """Manages trading risk and validates orders"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.max_position_size = config.get('max_position_size', 1000000)  # KRW
        self.max_daily_loss = config.get('max_daily_loss', 100000)  # KRW
        self.min_order_amount = config.get('min_order_amount', 5000)  # KRW
        self.daily_loss = 0.0
        self.total_positions = 0.0
    
    def validate_signal(
        self, 
        signal: Signal, 
        current_balance: float,
        current_positions: Dict[str, float]
    ) -> tuple[bool, Optional[str]]:
        """
        Validate signal against risk parameters
        
        Returns:
            (is_valid, reason)
        """
        
        if signal.signal_type == SignalType.HOLD:
            return True, None
        
        # Check daily loss limit
        if self.daily_loss >= self.max_daily_loss:
            reason = f"Daily loss limit reached: {self.daily_loss}"
            logger.warning("risk_check_failed", extra={"reason": reason})
            return False, reason
        
        # Check buy order
        if signal.signal_type == SignalType.BUY:
            if signal.amount is None:
                return False, "Buy signal missing amount"
            
            # Check minimum order amount
            if signal.amount < self.min_order_amount:
                reason = f"Order amount below minimum: {signal.amount} < {self.min_order_amount}"
                return False, reason
            
            # Check balance
            if signal.amount > current_balance:
                reason = f"Insufficient balance: {signal.amount} > {current_balance}"
                return False, reason
            
            # Check position size limit
            total_position_value = sum(current_positions.values())
            if total_position_value + signal.amount > self.max_position_size:
                reason = f"Position size limit exceeded: {total_position_value + signal.amount} > {self.max_position_size}"
                return False, reason
        
        # Check sell order
        if signal.signal_type == SignalType.SELL:
            ticker_key = signal.ticker.split('-')[1] if '-' in signal.ticker else signal.ticker
            if ticker_key not in current_positions or current_positions[ticker_key] <= 0:
                reason = f"No position to sell for {signal.ticker}"
                return False, reason
        
        logger.info(
            "risk_check_passed",
            extra={
                "signal_type": signal.signal_type.value,
                "ticker": signal.ticker,
                "amount": signal.amount
            }
        )
        
        return True, None
    
    def update_daily_loss(self, loss: float) -> None:
        """Update daily loss tracker"""
        self.daily_loss += loss
        logger.info("daily_loss_updated", extra={"daily_loss": self.daily_loss})
    
    def reset_daily_metrics(self) -> None:
        """Reset daily metrics (call at start of each day)"""
        self.daily_loss = 0.0
        logger.info("daily_metrics_reset")

