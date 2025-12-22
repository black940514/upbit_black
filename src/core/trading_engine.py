"""Main trading engine"""
from typing import Dict, Any, List
import time
from datetime import datetime
from .config_loader import Config
from ..data.upbit_client import UpbitClient
from ..data.market_data import MarketDataManager
from ..strategy.base_strategy import BaseStrategy, SignalType
from ..order.order_manager import OrderManager
from ..risk.risk_manager import RiskManager
from ..storage.database import Database
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class TradingEngine:
    """Main trading engine coordinator"""
    
    def __init__(self, config: Config):
        self.config = config
        self.is_running = False
        
        # Initialize components
        self.client = UpbitClient(
            config.upbit_access_key,
            config.upbit_secret_key
        )
        self.market_data = MarketDataManager(self.client)
        self.order_manager = OrderManager(
            is_dry_run=config.is_dry_run,
            client=self.client if not config.is_dry_run else None
        )
        self.risk_manager = RiskManager(config.get('risk', {}))
        self.db = Database(config.get('database.path', 'data/trading.db'))
        
        # Strategy will be set separately
        self.strategy: BaseStrategy = None
        
        logger.info(
            "trading_engine_initialized",
            extra={
                "mode": "dry_run" if config.is_dry_run else "live",
                "config": str(config.config_path)
            }
        )
    
    def set_strategy(self, strategy: BaseStrategy) -> None:
        """Set trading strategy"""
        self.strategy = strategy
        logger.info("strategy_set", extra={"strategy": strategy.name})
    
    def get_current_positions(self) -> Dict[str, float]:
        """Get current positions with values"""
        positions = {}
        
        if self.config.is_dry_run:
            # In dry-run mode, get from database
            db_positions = self.db.get_positions()
            for pos in db_positions:
                ticker_key = pos.ticker.split('-')[1] if '-' in pos.ticker else pos.ticker
                positions[ticker_key] = pos.amount * pos.current_price
        else:
            # In live mode, get from exchange
            balances = self.client.get_balances()
            for balance in balances:
                ticker = balance['currency']
                if ticker == 'KRW':
                    continue
                amount = float(balance['balance'])
                if amount > 0:
                    current_price = self.market_data.get_current_price(f'KRW-{ticker}')
                    if current_price:
                        positions[ticker] = amount * current_price
        
        return positions
    
    def run_iteration(self, tickers: List[str]) -> None:
        """Run one trading iteration for all tickers"""
        
        for ticker in tickers:
            try:
                # Get market data
                current_price = self.market_data.get_current_price(ticker)
                if not current_price:
                    logger.warning("price_unavailable", extra={"ticker": ticker})
                    continue
                
                historical_data = self.market_data.get_historical_data(
                    ticker,
                    interval=self.config.get('trading.interval', 'minute60'),
                    count=self.config.get('trading.history_count', 200)
                )
                
                # Generate signal
                signal = self.strategy.generate_signal(
                    ticker,
                    current_price,
                    historical_data
                )
                
                logger.info(
                    "signal_generated",
                    extra={
                        "ticker": ticker,
                        "signal": signal.to_dict()
                    }
                )
                
                # Skip if hold signal
                if signal.signal_type == SignalType.HOLD:
                    continue
                
                # Risk check
                current_balance = self.client.get_balance() if not self.config.is_dry_run else 1000000
                current_positions = self.get_current_positions()
                
                is_valid, reason = self.risk_manager.validate_signal(
                    signal,
                    current_balance,
                    current_positions
                )
                
                if not is_valid:
                    logger.warning(
                        "signal_rejected",
                        extra={
                            "ticker": ticker,
                            "signal": signal.to_dict(),
                            "reason": reason
                        }
                    )
                    continue
                
                # Execute order
                result = self.order_manager.execute_signal(signal)
                
                # Save to database
                self.db.add_trade(
                    ticker=signal.ticker,
                    signal_type=signal.signal_type.value,
                    price=signal.price,
                    amount=signal.amount,
                    strategy=self.strategy.name,
                    reason=signal.reason,
                    status=result.get('status', 'unknown'),
                    mode='dry_run' if self.config.is_dry_run else 'live',
                    order_result=result
                )
                
                # Update position if executed
                if result.get('status') in ['success', 'simulated']:
                    self._update_position(signal, current_price)
                
            except Exception as e:
                logger.error(
                    "iteration_error",
                    extra={
                        "ticker": ticker,
                        "error": str(e)
                    },
                    exc_info=True
                )
    
    def _update_position(self, signal, current_price):
        """Update position in database"""
        try:
            ticker_key = signal.ticker.split('-')[1] if '-' in signal.ticker else signal.ticker
            position = self.db.get_position(signal.ticker)
            
            if signal.signal_type == SignalType.BUY:
                if position:
                    # Update existing position
                    total_cost = (position.amount * position.avg_buy_price) + signal.amount
                    new_amount = position.amount + (signal.amount / current_price)
                    new_avg_price = total_cost / new_amount if new_amount > 0 else current_price
                    
                    self.db.update_position(
                        ticker=signal.ticker,
                        amount=new_amount,
                        avg_buy_price=new_avg_price,
                        current_price=current_price
                    )
                else:
                    # New position
                    self.db.update_position(
                        ticker=signal.ticker,
                        amount=signal.amount / current_price,
                        avg_buy_price=current_price,
                        current_price=current_price
                    )
            
            elif signal.signal_type == SignalType.SELL:
                # Close position
                if position:
                    self.db.update_position(
                        ticker=signal.ticker,
                        amount=0,
                        avg_buy_price=0,
                        current_price=current_price
                    )
        except Exception as e:
            logger.error("position_update_error", extra={"error": str(e)})
    
    def run(self, tickers: List[str], interval: int = 60) -> None:
        """Run trading engine continuously"""
        self.is_running = True
        
        if not self.strategy:
            raise ValueError("Strategy not set. Call set_strategy() first.")
        
        logger.info(
            "trading_engine_started",
            extra={
                "tickers": tickers,
                "interval": interval,
                "strategy": self.strategy.name
            }
        )
        
        try:
            while self.is_running:
                start_time = time.time()
                
                logger.info("iteration_start", extra={"timestamp": datetime.now().isoformat()})
                self.run_iteration(tickers)
                logger.info("iteration_complete", extra={"timestamp": datetime.now().isoformat()})
                
                # Sleep for remaining interval
                elapsed = time.time() - start_time
                sleep_time = max(0, interval - elapsed)
                
                if sleep_time > 0:
                    time.sleep(sleep_time)
        
        except KeyboardInterrupt:
            logger.info("trading_engine_stopped", extra={"reason": "user_interrupt"})
        except Exception as e:
            logger.error("trading_engine_error", extra={"error": str(e)}, exc_info=True)
        finally:
            self.is_running = False
    
    def stop(self) -> None:
        """Stop trading engine"""
        self.is_running = False
        logger.info("trading_engine_stop_requested")

