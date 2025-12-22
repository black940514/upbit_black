"""Test WebSocket and Event Bus"""
import pytest
import asyncio
from datetime import datetime
from src.data.event_bus import EventBus, CandleEvent, TickerEvent, get_event_bus, reset_event_bus
from src.data.upbit_websocket import UpbitWebSocket, WebSocketManager
from src.data.candle_builder import CandleBuilder, CandleData


class TestEventBus:
    """Test EventBus"""
    
    @pytest.fixture
    def event_bus(self):
        """Create event bus"""
        reset_event_bus()
        return EventBus()
    
    def test_initialization(self, event_bus):
        """Test event bus initialization"""
        assert event_bus.get_subscriber_count('candle') == 0
        assert event_bus.get_subscriber_count('ticker') == 0
    
    def test_subscribe_and_publish(self, event_bus):
        """Test subscribe and publish"""
        received_events = []
        
        def callback(event):
            received_events.append(event)
        
        # Subscribe
        event_bus.subscribe('candle', callback)
        
        assert event_bus.get_subscriber_count('candle') == 1
        
        # Publish
        event = CandleEvent(
            ticker='KRW-BTC',
            interval='1m',
            candle_time=datetime.utcnow(),
            open=50000000,
            high=51000000,
            low=49000000,
            close=50500000,
            volume=1.5,
            trade_price=75000000
        )
        
        event_bus.publish('candle', event)
        
        assert len(received_events) == 1
        assert received_events[0].ticker == 'KRW-BTC'
    
    def test_unsubscribe(self, event_bus):
        """Test unsubscribe"""
        received_events = []
        
        def callback(event):
            received_events.append(event)
        
        event_bus.subscribe('candle', callback)
        event_bus.unsubscribe('candle', callback)
        
        assert event_bus.get_subscriber_count('candle') == 0
        
        # Publish after unsubscribe
        event = CandleEvent(
            ticker='KRW-BTC',
            interval='1m',
            candle_time=datetime.utcnow(),
            open=50000000,
            high=51000000,
            low=49000000,
            close=50500000,
            volume=1.5,
            trade_price=75000000
        )
        
        event_bus.publish('candle', event)
        
        assert len(received_events) == 0
    
    def test_multiple_subscribers(self, event_bus):
        """Test multiple subscribers"""
        received_1 = []
        received_2 = []
        
        def callback_1(event):
            received_1.append(event)
        
        def callback_2(event):
            received_2.append(event)
        
        event_bus.subscribe('candle', callback_1)
        event_bus.subscribe('candle', callback_2)
        
        event = CandleEvent(
            ticker='KRW-BTC',
            interval='1m',
            candle_time=datetime.utcnow(),
            open=50000000,
            high=51000000,
            low=49000000,
            close=50500000,
            volume=1.5,
            trade_price=75000000
        )
        
        event_bus.publish('candle', event)
        
        assert len(received_1) == 1
        assert len(received_2) == 1
    
    def test_global_event_bus(self):
        """Test global event bus"""
        reset_event_bus()
        
        bus1 = get_event_bus()
        bus2 = get_event_bus()
        
        assert bus1 is bus2


class TestCandleData:
    """Test CandleData"""
    
    def test_candle_data_initialization(self):
        """Test candle data initialization"""
        candle = CandleData(
            ticker='KRW-BTC',
            interval='1m',
            candle_time=datetime.utcnow()
        )
        
        assert candle.ticker == 'KRW-BTC'
        assert candle.interval == '1m'
        assert candle.open == 0.0
        assert candle.high == 0.0
        assert candle.low == float('inf')
    
    def test_update_trade(self):
        """Test trade update"""
        candle = CandleData(
            ticker='KRW-BTC',
            interval='1m',
            candle_time=datetime.utcnow()
        )
        
        # First trade
        candle.update_trade(50000000, 0.001, 50000)
        
        assert candle.open == 50000000
        assert candle.high == 50000000
        assert candle.low == 50000000
        assert candle.close == 50000000
        assert candle.volume == 0.001
        assert candle.trade_count == 1
        
        # Second trade
        candle.update_trade(51000000, 0.002, 102000)
        
        assert candle.open == 50000000  # Unchanged
        assert candle.high == 51000000  # Updated
        assert candle.low == 50000000   # Unchanged
        assert candle.close == 51000000 # Updated
        assert candle.volume == 0.003
        assert candle.trade_count == 2
    
    def test_to_candle_event(self):
        """Test conversion to CandleEvent"""
        candle = CandleData(
            ticker='KRW-BTC',
            interval='1m',
            candle_time=datetime.utcnow()
        )
        
        candle.update_trade(50000000, 0.001, 50000)
        
        event = candle.to_candle_event()
        
        assert isinstance(event, CandleEvent)
        assert event.ticker == 'KRW-BTC'
        assert event.open == 50000000


class TestCandleBuilder:
    """Test CandleBuilder"""
    
    @pytest.fixture
    def event_bus(self):
        """Create event bus"""
        reset_event_bus()
        return EventBus()
    
    @pytest.fixture
    def candle_builder(self, event_bus):
        """Create candle builder"""
        return CandleBuilder(
            tickers=['KRW-BTC'],
            event_bus=event_bus,
            intervals=['1m']
        )
    
    def test_initialization(self, candle_builder):
        """Test candle builder initialization"""
        assert 'KRW-BTC' in candle_builder.tickers
        assert '1m' in candle_builder.intervals
    
    def test_process_trade(self, candle_builder, event_bus):
        """Test trade processing"""
        received_events = []
        
        def callback(event):
            received_events.append(event)
        
        event_bus.subscribe('candle', callback)
        
        # Simulate trade data
        now = datetime.utcnow()
        timestamp_ms = int(now.timestamp() * 1000)
        
        trade_data = {
            'type': 'trade',
            'code': 'KRW-BTC',
            'trade_price': 50000000,
            'trade_volume': 0.001,
            'timestamp': timestamp_ms
        }
        
        candle_builder.process_trade(trade_data)
        
        # Check current candle created
        assert 'KRW-BTC' in candle_builder.current_candles
        assert '1m' in candle_builder.current_candles['KRW-BTC']
    
    def test_candle_finalization(self, candle_builder, event_bus):
        """Test candle finalization"""
        received_events = []
        
        def callback(event):
            received_events.append(event)
        
        event_bus.subscribe('candle', callback)
        
        # Create and finalize candle
        candle = CandleData(
            ticker='KRW-BTC',
            interval='1m',
            candle_time=datetime.utcnow()
        )
        candle.update_trade(50000000, 0.001, 50000)
        
        candle_builder._finalize_candle(candle)
        
        assert len(received_events) == 1
        assert received_events[0].ticker == 'KRW-BTC'


class TestWebSocketManager:
    """Test WebSocketManager"""
    
    def test_initialization(self):
        """Test manager initialization"""
        manager = WebSocketManager()
        
        assert len(manager.connections) == 0
        assert len(manager.tasks) == 0
    
    def test_add_connection(self):
        """Test adding connection"""
        manager = WebSocketManager()
        
        ws = manager.add_connection(
            name='test',
            tickers=['KRW-BTC']
        )
        
        assert 'test' in manager.connections
        assert isinstance(ws, UpbitWebSocket)
    
    def test_get_connection(self):
        """Test getting connection"""
        manager = WebSocketManager()
        
        manager.add_connection('test', ['KRW-BTC'])
        
        ws = manager.get_connection('test')
        
        assert ws is not None
        assert ws.tickers == ['KRW-BTC']
    
    def test_is_connected(self):
        """Test connection status"""
        manager = WebSocketManager()
        
        manager.add_connection('test', ['KRW-BTC'])
        
        # Initially not connected
        assert manager.is_connected('test') == False

