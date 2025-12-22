"""
Real-time Trading System with WebSocket

WebSocket 실시간 데이터 기반 자동매매 시스템
"""
import asyncio
from typing import List, Optional
from datetime import datetime
from .upbit_websocket import UpbitWebSocket, WebSocketManager
from .candle_builder import CandleBuilder
from .event_bus import EventBus, CandleEvent, TickerEvent, get_event_bus
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class RealtimeTradingSystem:
    """
    실시간 거래 시스템
    
    WebSocket으로 실시간 데이터를 받아 캔들을 생성하고
    전략 엔진에 확정 캔들 이벤트를 전달
    """
    
    def __init__(
        self,
        tickers: List[str],
        event_bus: Optional[EventBus] = None
    ):
        """
        Args:
            tickers: 구독할 종목 리스트
            event_bus: 이벤트 버스 (None이면 글로벌 사용)
        """
        self.tickers = tickers
        self.event_bus = event_bus or get_event_bus()
        
        # WebSocket 관리자
        self.ws_manager = WebSocketManager()
        
        # 캔들 빌더
        self.candle_builder = CandleBuilder(
            tickers=tickers,
            event_bus=self.event_bus,
            intervals=['1m']
        )
        
        # WebSocket 연결 추가
        self.ws = self.ws_manager.add_connection(
            name='main',
            tickers=tickers,
            message_callback=self._on_websocket_message
        )
        
        # ticker와 trade 구독
        self.ws.set_subscriptions(ticker=True, trade=True, orderbook=False)
        
        # 복구 태스크
        self.recovery_task: Optional[asyncio.Task] = None
        
        logger.info(
            "realtime_trading_system_initialized",
            extra={"tickers": tickers}
        )
        
        print("\n" + "="*80)
        print("🔴 Real-time Trading System Initialized")
        print("="*80)
        print(f"Tickers:     {', '.join(tickers)}")
        print(f"WebSocket:   Upbit WSS")
        print(f"Intervals:   1m")
        print("="*80 + "\n")
    
    async def _on_websocket_message(self, data: dict):
        """WebSocket 메시지 핸들러"""
        msg_type = data.get('type')
        
        if msg_type == 'trade':
            # 체결 데이터 -> 캔들 빌더로 전달
            self.candle_builder.process_trade(data)
        
        elif msg_type == 'ticker':
            # 현재가 데이터 -> TickerEvent 발행
            await self._process_ticker(data)
    
    async def _process_ticker(self, data: dict):
        """Ticker 데이터 처리"""
        try:
            ticker = data.get('code')
            
            event = TickerEvent(
                ticker=ticker,
                trade_price=float(data.get('trade_price', 0)),
                change=data.get('change', 'EVEN'),
                change_rate=float(data.get('change_rate', 0)),
                signed_change_price=float(data.get('signed_change_price', 0)),
                trade_volume=float(data.get('trade_volume', 0)),
                acc_trade_volume_24h=float(data.get('acc_trade_volume_24h', 0)),
                timestamp=datetime.fromtimestamp(data.get('timestamp', 0) / 1000)
            )
            
            # 이벤트 발행
            self.event_bus.publish('ticker', event)
            
        except Exception as e:
            logger.error(
                "ticker_process_error",
                extra={"error": str(e), "data": data},
                exc_info=True
            )
    
    async def start(self):
        """시스템 시작"""
        logger.info("starting_realtime_trading_system")
        
        print("🚀 Starting WebSocket connection...")
        
        # WebSocket 시작
        await self.ws_manager.start_connection('main')
        
        # 복구 태스크 시작
        self.recovery_task = asyncio.create_task(
            self.candle_builder.check_and_recover()
        )
        
        print("✅ WebSocket connected")
        print("✅ Candle builder started")
        print("✅ Recovery task started")
        print()
    
    async def stop(self):
        """시스템 중지"""
        logger.info("stopping_realtime_trading_system")
        
        print("\n⏹️  Stopping Real-time Trading System...")
        
        # 복구 태스크 중지
        if self.recovery_task:
            self.recovery_task.cancel()
            try:
                await self.recovery_task
            except asyncio.CancelledError:
                pass
        
        # 모든 현재 캔들 확정
        self.candle_builder.force_finalize_all()
        
        # WebSocket 중지
        await self.ws_manager.stop_all()
        
        print("✅ System stopped")
        print()
    
    def subscribe_to_candles(self, callback):
        """캔들 이벤트 구독"""
        self.event_bus.subscribe('candle', callback)
    
    def subscribe_to_tickers(self, callback):
        """Ticker 이벤트 구독"""
        self.event_bus.subscribe('ticker', callback)
    
    def get_connection_status(self) -> dict:
        """연결 상태 조회"""
        return {
            'is_connected': self.ws_manager.is_connected('main'),
            'queue_size': self.ws.get_queue_size(),
            'tickers': self.tickers
        }

