"""
Event Bus for Real-time Trading Events

이벤트 기반 아키텍처를 위한 이벤트 버스
"""
from typing import Callable, Dict, List, Any, Optional
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
import pandas as pd
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


@dataclass
class CandleEvent:
    """확정 캔들 이벤트"""
    ticker: str
    interval: str  # '1m', '5m', etc.
    candle_time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    trade_price: float  # 체결 금액
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'ticker': self.ticker,
            'interval': self.interval,
            'candle_time': self.candle_time.isoformat(),
            'open': self.open,
            'high': self.high,
            'low': self.low,
            'close': self.close,
            'volume': self.volume,
            'trade_price': self.trade_price
        }
    
    def to_series(self) -> pd.Series:
        """pandas Series로 변환"""
        return pd.Series({
            'candle_date_time_kst': self.candle_time,
            'opening_price': self.open,
            'high_price': self.high,
            'low_price': self.low,
            'trade_price': self.close,
            'candle_acc_trade_volume': self.volume,
            'candle_acc_trade_price': self.trade_price
        })


@dataclass
class TickerEvent:
    """실시간 현재가 이벤트"""
    ticker: str
    trade_price: float
    change: str  # 'RISE', 'FALL', 'EVEN'
    change_rate: float
    signed_change_price: float
    trade_volume: float
    acc_trade_volume_24h: float
    timestamp: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'ticker': self.ticker,
            'trade_price': self.trade_price,
            'change': self.change,
            'change_rate': self.change_rate,
            'signed_change_price': self.signed_change_price,
            'trade_volume': self.trade_volume,
            'acc_trade_volume_24h': self.acc_trade_volume_24h,
            'timestamp': self.timestamp.isoformat()
        }


@dataclass
class OrderbookEvent:
    """실시간 호가 이벤트"""
    ticker: str
    orderbook_units: List[Dict[str, float]]  # [{'ask_price', 'bid_price', 'ask_size', 'bid_size'}, ...]
    total_ask_size: float
    total_bid_size: float
    timestamp: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'ticker': self.ticker,
            'orderbook_units': self.orderbook_units,
            'total_ask_size': self.total_ask_size,
            'total_bid_size': self.total_bid_size,
            'timestamp': self.timestamp.isoformat()
        }


class EventBus:
    """
    이벤트 버스 (Observer Pattern)
    
    전략/모듈들이 실시간 이벤트를 구독할 수 있음
    """
    
    def __init__(self):
        self._subscribers: Dict[str, List[Callable]] = {
            'candle': [],
            'ticker': [],
            'orderbook': [],
            'trade': []
        }
        self._lock = Lock()
        
        logger.info("event_bus_initialized")
    
    def subscribe(self, event_type: str, callback: Callable):
        """
        이벤트 구독
        
        Args:
            event_type: 'candle', 'ticker', 'orderbook', 'trade'
            callback: 콜백 함수 (event를 인자로 받음)
        """
        if event_type not in self._subscribers:
            raise ValueError(f"Invalid event type: {event_type}")
        
        with self._lock:
            self._subscribers[event_type].append(callback)
        
        logger.info(
            "event_subscribed",
            extra={
                "event_type": event_type,
                "callback": callback.__name__
            }
        )
    
    def unsubscribe(self, event_type: str, callback: Callable):
        """이벤트 구독 취소"""
        if event_type not in self._subscribers:
            return
        
        with self._lock:
            if callback in self._subscribers[event_type]:
                self._subscribers[event_type].remove(callback)
        
        logger.info(
            "event_unsubscribed",
            extra={
                "event_type": event_type,
                "callback": callback.__name__
            }
        )
    
    def publish(self, event_type: str, event: Any):
        """
        이벤트 발행
        
        Args:
            event_type: 이벤트 타입
            event: 이벤트 객체
        """
        if event_type not in self._subscribers:
            return
        
        with self._lock:
            callbacks = self._subscribers[event_type].copy()
        
        # 각 구독자에게 이벤트 전달
        for callback in callbacks:
            try:
                callback(event)
            except Exception as e:
                logger.error(
                    "event_callback_error",
                    extra={
                        "event_type": event_type,
                        "callback": callback.__name__,
                        "error": str(e)
                    },
                    exc_info=True
                )
    
    def get_subscriber_count(self, event_type: str) -> int:
        """구독자 수 조회"""
        return len(self._subscribers.get(event_type, []))


# 글로벌 이벤트 버스 인스턴스
_global_event_bus: Optional[EventBus] = None


def get_event_bus() -> EventBus:
    """글로벌 이벤트 버스 가져오기"""
    global _global_event_bus
    if _global_event_bus is None:
        _global_event_bus = EventBus()
    return _global_event_bus


def reset_event_bus():
    """이벤트 버스 리셋 (테스트용)"""
    global _global_event_bus
    _global_event_bus = None

