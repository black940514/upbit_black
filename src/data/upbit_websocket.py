"""
Upbit WebSocket Client

실시간 ticker/trade/orderbook 구독
"""
import asyncio
import websockets
import json
import uuid
from typing import List, Optional, Callable, Dict, Any
from datetime import datetime
from collections import deque
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class UpbitWebSocket:
    """
    업비트 WebSocket 클라이언트
    
    기능:
    - ticker, trade, orderbook 실시간 구독
    - 자동 재연결
    - 메시지 큐잉
    - 연결 상태 모니터링
    """
    
    WS_URL = "wss://api.upbit.com/websocket/v1"
    
    def __init__(
        self,
        tickers: List[str],
        message_callback: Optional[Callable] = None,
        max_queue_size: int = 1000
    ):
        """
        Args:
            tickers: 구독할 종목 리스트 (예: ['KRW-BTC', 'KRW-ETH'])
            message_callback: 메시지 수신 콜백
            max_queue_size: 최대 메시지 큐 크기
        """
        self.tickers = tickers
        self.message_callback = message_callback
        self.max_queue_size = max_queue_size
        
        self.ws = None
        self.is_running = False
        self.is_connected = False
        
        # 메시지 큐
        self.message_queue = deque(maxlen=max_queue_size)
        
        # 재연결 설정
        self.reconnect_delay = 1  # 초
        self.max_reconnect_delay = 60
        self.reconnect_count = 0
        
        # 구독 설정
        self.subscriptions = {
            'ticker': True,
            'trade': True,
            'orderbook': False  # 호가는 선택적
        }
        
        logger.info(
            "upbit_websocket_initialized",
            extra={
                "tickers": tickers,
                "subscriptions": self.subscriptions
            }
        )
    
    def set_subscriptions(self, ticker: bool = True, trade: bool = True, orderbook: bool = False):
        """구독 설정"""
        self.subscriptions = {
            'ticker': ticker,
            'trade': trade,
            'orderbook': orderbook
        }
    
    async def connect(self):
        """WebSocket 연결"""
        try:
            self.ws = await websockets.connect(self.WS_URL, ping_interval=30, ping_timeout=10)
            self.is_connected = True
            self.reconnect_count = 0
            self.reconnect_delay = 1
            
            # 구독 메시지 전송
            await self._subscribe()
            
            logger.info("websocket_connected")
            
        except Exception as e:
            logger.error(
                "websocket_connect_error",
                extra={"error": str(e)},
                exc_info=True
            )
            self.is_connected = False
            raise
    
    async def _subscribe(self):
        """구독 메시지 전송"""
        subscribe_data = []
        
        if self.subscriptions['ticker']:
            subscribe_data.append({
                "ticket": str(uuid.uuid4())
            })
            subscribe_data.append({
                "type": "ticker",
                "codes": self.tickers
            })
        
        if self.subscriptions['trade']:
            if not subscribe_data:
                subscribe_data.append({
                    "ticket": str(uuid.uuid4())
                })
            subscribe_data.append({
                "type": "trade",
                "codes": self.tickers
            })
        
        if self.subscriptions['orderbook']:
            if not subscribe_data:
                subscribe_data.append({
                    "ticket": str(uuid.uuid4())
                })
            subscribe_data.append({
                "type": "orderbook",
                "codes": self.tickers
            })
        
        # Format 설정 (선택)
        subscribe_data.append({
            "format": "DEFAULT"
        })
        
        await self.ws.send(json.dumps(subscribe_data))
        
        logger.info(
            "websocket_subscribed",
            extra={
                "tickers": self.tickers,
                "types": [k for k, v in self.subscriptions.items() if v]
            }
        )
    
    async def receive_messages(self):
        """메시지 수신 루프"""
        try:
            async for message in self.ws:
                try:
                    # 바이너리 메시지 디코딩
                    if isinstance(message, bytes):
                        message = message.decode('utf-8')
                    
                    data = json.loads(message)
                    
                    # 메시지 큐에 추가
                    self.message_queue.append({
                        'data': data,
                        'received_at': datetime.utcnow()
                    })
                    
                    # 콜백 호출
                    if self.message_callback:
                        await self._safe_callback(data)
                    
                except json.JSONDecodeError as e:
                    logger.warning(
                        "websocket_json_decode_error",
                        extra={"error": str(e), "message": message[:100]}
                    )
                except Exception as e:
                    logger.error(
                        "websocket_message_process_error",
                        extra={"error": str(e)},
                        exc_info=True
                    )
        
        except websockets.exceptions.ConnectionClosed:
            logger.warning("websocket_connection_closed")
            self.is_connected = False
        
        except Exception as e:
            logger.error(
                "websocket_receive_error",
                extra={"error": str(e)},
                exc_info=True
            )
            self.is_connected = False
    
    async def _safe_callback(self, data: Dict[str, Any]):
        """안전한 콜백 호출"""
        try:
            if asyncio.iscoroutinefunction(self.message_callback):
                await self.message_callback(data)
            else:
                self.message_callback(data)
        except Exception as e:
            logger.error(
                "callback_error",
                extra={"error": str(e)},
                exc_info=True
            )
    
    async def run(self):
        """WebSocket 실행 (자동 재연결 포함)"""
        self.is_running = True
        
        while self.is_running:
            try:
                await self.connect()
                await self.receive_messages()
                
            except Exception as e:
                logger.error(
                    "websocket_run_error",
                    extra={"error": str(e)},
                    exc_info=True
                )
            
            # 재연결 대기
            if self.is_running:
                self.reconnect_count += 1
                delay = min(self.reconnect_delay * (2 ** (self.reconnect_count - 1)), self.max_reconnect_delay)
                
                logger.info(
                    "websocket_reconnecting",
                    extra={
                        "attempt": self.reconnect_count,
                        "delay_seconds": delay
                    }
                )
                
                await asyncio.sleep(delay)
    
    async def stop(self):
        """WebSocket 중지"""
        self.is_running = False
        self.is_connected = False
        
        if self.ws:
            await self.ws.close()
        
        logger.info("websocket_stopped")
    
    def get_queue_size(self) -> int:
        """현재 큐 크기"""
        return len(self.message_queue)
    
    def get_recent_messages(self, n: int = 10) -> List[Dict[str, Any]]:
        """최근 n개 메시지 조회"""
        return list(self.message_queue)[-n:]


class WebSocketManager:
    """
    WebSocket 관리자
    
    여러 WebSocket 연결 관리 및 생명주기 제어
    """
    
    def __init__(self):
        self.connections: Dict[str, UpbitWebSocket] = {}
        self.tasks: Dict[str, asyncio.Task] = {}
        
        logger.info("websocket_manager_initialized")
    
    def add_connection(
        self,
        name: str,
        tickers: List[str],
        message_callback: Optional[Callable] = None
    ) -> UpbitWebSocket:
        """연결 추가"""
        ws = UpbitWebSocket(tickers, message_callback)
        self.connections[name] = ws
        
        logger.info(
            "websocket_connection_added",
            extra={"conn_name": name, "tickers": tickers}
        )
        
        return ws
    
    async def start_connection(self, name: str):
        """연결 시작"""
        if name not in self.connections:
            raise ValueError(f"Connection '{name}' not found")
        
        ws = self.connections[name]
        task = asyncio.create_task(ws.run())
        self.tasks[name] = task
        
        logger.info("websocket_connection_started", extra={"conn_name": name})
    
    async def stop_connection(self, name: str):
        """연결 중지"""
        if name in self.connections:
            await self.connections[name].stop()
        
        if name in self.tasks:
            self.tasks[name].cancel()
            try:
                await self.tasks[name]
            except asyncio.CancelledError:
                pass
            del self.tasks[name]
        
        logger.info("websocket_connection_stopped", extra={"conn_name": name})
    
    async def stop_all(self):
        """모든 연결 중지"""
        for name in list(self.connections.keys()):
            await self.stop_connection(name)
        
        logger.info("all_websocket_connections_stopped")
    
    def get_connection(self, name: str) -> Optional[UpbitWebSocket]:
        """연결 조회"""
        return self.connections.get(name)
    
    def is_connected(self, name: str) -> bool:
        """연결 상태 확인"""
        ws = self.connections.get(name)
        return ws.is_connected if ws else False

