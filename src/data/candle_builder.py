"""
Candle Builder

WebSocket 체결 데이터로부터 캔들 생성 및 확정 캔들 이벤트 발행
"""
import asyncio
from typing import Dict, Optional, List
from datetime import datetime, timedelta
from collections import defaultdict
from dataclasses import dataclass, field
import pandas as pd
from .event_bus import EventBus, CandleEvent, get_event_bus
from .candle_fetcher import CandleFetcher
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


@dataclass
class CandleData:
    """캔들 데이터"""
    ticker: str
    interval: str
    candle_time: datetime
    open: float = 0.0
    high: float = 0.0
    low: float = float('inf')
    close: float = 0.0
    volume: float = 0.0
    trade_price: float = 0.0
    trade_count: int = 0
    
    def update_trade(self, price: float, volume: float, trade_price: float):
        """체결 데이터로 캔들 업데이트"""
        if self.open == 0.0:
            self.open = price
        
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.close = price
        self.volume += volume
        self.trade_price += trade_price
        self.trade_count += 1
    
    def to_candle_event(self) -> CandleEvent:
        """CandleEvent로 변환"""
        return CandleEvent(
            ticker=self.ticker,
            interval=self.interval,
            candle_time=self.candle_time,
            open=self.open,
            high=self.high,
            low=self.low,
            close=self.close,
            volume=self.volume,
            trade_price=self.trade_price
        )


class CandleBuilder:
    """
    실시간 캔들 빌더
    
    WebSocket 체결 데이터로 캔들 생성하고 확정 시 이벤트 발행
    """
    
    def __init__(
        self,
        tickers: List[str],
        event_bus: Optional[EventBus] = None,
        intervals: List[str] = ['1m']
    ):
        """
        Args:
            tickers: 종목 리스트
            event_bus: 이벤트 버스 (None이면 글로벌 사용)
            intervals: 캔들 주기 리스트 (['1m', '5m'] 등)
        """
        self.tickers = tickers
        self.event_bus = event_bus or get_event_bus()
        self.intervals = intervals
        
        # 현재 작성 중인 캔들들
        # {ticker: {interval: CandleData}}
        self.current_candles: Dict[str, Dict[str, CandleData]] = defaultdict(dict)
        
        # 캔들 페처 (REST API fallback용)
        self.candle_fetchers = {
            ticker: CandleFetcher(ticker)
            for ticker in tickers
        }
        
        # 마지막 체결 시각 추적 (끊김 감지용)
        self.last_trade_time: Dict[str, datetime] = {}
        
        # 연결 끊김 플래그
        self.connection_lost: Dict[str, bool] = {ticker: False for ticker in tickers}
        
        logger.info(
            "candle_builder_initialized",
            extra={
                "tickers": tickers,
                "intervals": intervals
            }
        )
    
    def process_trade(self, trade_data: Dict):
        """
        체결 데이터 처리
        
        Args:
            trade_data: WebSocket 체결 데이터
                {
                    'type': 'trade',
                    'code': 'KRW-BTC',
                    'trade_price': 50000000,
                    'trade_volume': 0.001,
                    'timestamp': 1234567890,
                    ...
                }
        """
        if trade_data.get('type') != 'trade':
            return
        
        ticker = trade_data.get('code')
        if ticker not in self.tickers:
            return
        
        try:
            # 체결 정보
            price = float(trade_data.get('trade_price', 0))
            volume = float(trade_data.get('trade_volume', 0))
            trade_price = price * volume
            
            # 타임스탬프 (밀리초)
            timestamp_ms = trade_data.get('timestamp', 0)
            trade_time = datetime.fromtimestamp(timestamp_ms / 1000)
            
            # 마지막 체결 시각 업데이트
            self.last_trade_time[ticker] = trade_time
            
            # 각 인터벌에 대해 캔들 업데이트
            for interval in self.intervals:
                self._update_candle(ticker, interval, trade_time, price, volume, trade_price)
            
        except Exception as e:
            logger.error(
                "trade_process_error",
                extra={"error": str(e), "trade_data": trade_data},
                exc_info=True
            )
    
    def _update_candle(
        self,
        ticker: str,
        interval: str,
        trade_time: datetime,
        price: float,
        volume: float,
        trade_price: float
    ):
        """캔들 업데이트"""
        # 캔들 시작 시각 계산
        candle_time = self._get_candle_start_time(trade_time, interval)
        
        # 현재 캔들 가져오기
        current_candle = self.current_candles[ticker].get(interval)
        
        # 새 캔들 시작
        if current_candle is None or current_candle.candle_time != candle_time:
            # 기존 캔들 확정
            if current_candle is not None:
                self._finalize_candle(current_candle)
            
            # 새 캔들 생성
            current_candle = CandleData(
                ticker=ticker,
                interval=interval,
                candle_time=candle_time
            )
            self.current_candles[ticker][interval] = current_candle
            
            logger.debug(
                "new_candle_started",
                extra={
                    "ticker": ticker,
                    "interval": interval,
                    "candle_time": candle_time.isoformat()
                }
            )
        
        # 캔들 업데이트
        current_candle.update_trade(price, volume, trade_price)
    
    def _get_candle_start_time(self, trade_time: datetime, interval: str) -> datetime:
        """캔들 시작 시각 계산"""
        if interval == '1m':
            return trade_time.replace(second=0, microsecond=0)
        elif interval == '5m':
            minute = (trade_time.minute // 5) * 5
            return trade_time.replace(minute=minute, second=0, microsecond=0)
        elif interval == '15m':
            minute = (trade_time.minute // 15) * 15
            return trade_time.replace(minute=minute, second=0, microsecond=0)
        elif interval == '1h':
            return trade_time.replace(minute=0, second=0, microsecond=0)
        else:
            return trade_time.replace(second=0, microsecond=0)
    
    def _finalize_candle(self, candle: CandleData):
        """캔들 확정 및 이벤트 발행"""
        logger.info(
            "candle_finalized",
            extra={
                "ticker": candle.ticker,
                "interval": candle.interval,
                "candle_time": candle.candle_time.isoformat(),
                "open": candle.open,
                "high": candle.high,
                "low": candle.low,
                "close": candle.close,
                "volume": candle.volume,
                "trade_count": candle.trade_count
            }
        )
        
        # CandleEvent 생성 및 발행
        event = candle.to_candle_event()
        self.event_bus.publish('candle', event)
    
    def mark_connection_lost(self, ticker: str):
        """연결 끊김 표시"""
        self.connection_lost[ticker] = True
        
        logger.warning(
            "connection_lost_marked",
            extra={"ticker": ticker}
        )
    
    async def recover_missing_candles(self, ticker: str, from_time: datetime, to_time: datetime):
        """
        연결 끊김 시 누락된 캔들 복구
        
        Args:
            ticker: 종목
            from_time: 시작 시각
            to_time: 종료 시각
        """
        logger.info(
            "recovering_missing_candles",
            extra={
                "ticker": ticker,
                "from_time": from_time.isoformat(),
                "to_time": to_time.isoformat()
            }
        )
        
        try:
            # REST API로 누락 캔들 조회
            fetcher = self.candle_fetchers.get(ticker)
            if not fetcher:
                return
            
            # 캔들 개수 계산
            delta = to_time - from_time
            count = int(delta.total_seconds() / 60) + 5  # 여유분 추가
            
            # 캔들 조회
            df = fetcher.fetch_candles(count=min(count, 200))
            
            if df is None or len(df) == 0:
                logger.warning("no_candles_fetched_for_recovery", extra={"ticker": ticker})
                return
            
            # 누락 기간의 캔들만 필터
            df['candle_date_time_kst'] = pd.to_datetime(df['candle_date_time_kst'])
            missing_candles = df[
                (df['candle_date_time_kst'] >= from_time) &
                (df['candle_date_time_kst'] <= to_time)
            ]
            
            # 확정 캔들 이벤트 발행
            for _, row in missing_candles.iterrows():
                event = CandleEvent(
                    ticker=ticker,
                    interval='1m',
                    candle_time=row['candle_date_time_kst'],
                    open=row['opening_price'],
                    high=row['high_price'],
                    low=row['low_price'],
                    close=row['trade_price'],
                    volume=row['candle_acc_trade_volume'],
                    trade_price=row['candle_acc_trade_price']
                )
                
                self.event_bus.publish('candle', event)
            
            logger.info(
                "missing_candles_recovered",
                extra={
                    "ticker": ticker,
                    "recovered_count": len(missing_candles)
                }
            )
            
            # 연결 끊김 플래그 해제
            self.connection_lost[ticker] = False
            
        except Exception as e:
            logger.error(
                "candle_recovery_error",
                extra={"ticker": ticker, "error": str(e)},
                exc_info=True
            )
    
    async def check_and_recover(self):
        """주기적으로 연결 끊김 확인 및 복구"""
        while True:
            try:
                now = datetime.utcnow()
                
                for ticker in self.tickers:
                    # 마지막 체결 시각 확인
                    last_time = self.last_trade_time.get(ticker)
                    
                    if last_time:
                        time_since_last = (now - last_time).total_seconds()
                        
                        # 5분 이상 체결 없음 -> 연결 끊김 의심
                        if time_since_last > 300 and not self.connection_lost[ticker]:
                            self.mark_connection_lost(ticker)
                    
                    # 연결 끊김 상태면 복구 시도
                    if self.connection_lost[ticker]:
                        if last_time:
                            await self.recover_missing_candles(
                                ticker,
                                last_time,
                                now
                            )
                
                # 1분마다 체크
                await asyncio.sleep(60)
                
            except Exception as e:
                logger.error(
                    "check_and_recover_error",
                    extra={"error": str(e)},
                    exc_info=True
                )
                await asyncio.sleep(60)
    
    def force_finalize_all(self):
        """모든 현재 캔들 강제 확정 (종료시)"""
        for ticker, intervals_dict in self.current_candles.items():
            for interval, candle in intervals_dict.items():
                if candle:
                    self._finalize_candle(candle)
        
        self.current_candles.clear()
        
        logger.info("all_candles_force_finalized")

