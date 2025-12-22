"""
Example: Real-time Trading with WebSocket

WebSocket 실시간 데이터 기반 거래 예제
"""
import asyncio
from datetime import datetime
from src.data.realtime_system import RealtimeTradingSystem
from src.data.event_bus import CandleEvent, TickerEvent, get_event_bus
from src.logging.json_logger import setup_json_logger


def example_basic_websocket():
    """기본 WebSocket 예제"""
    
    print("\n" + "="*80)
    print("Example 1: Basic WebSocket Connection")
    print("="*80 + "\n")
    
    async def run():
        # 실시간 시스템 생성
        system = RealtimeTradingSystem(tickers=['KRW-BTC'])
        
        # 캔들 이벤트 구독
        def on_candle(event: CandleEvent):
            print(f"\n📊 Candle Confirmed: {event.ticker}")
            print(f"   Time:   {event.candle_time.strftime('%H:%M:%S')}")
            print(f"   Open:   ₩{event.open:,.0f}")
            print(f"   High:   ₩{event.high:,.0f}")
            print(f"   Low:    ₩{event.low:,.0f}")
            print(f"   Close:  ₩{event.close:,.0f}")
            print(f"   Volume: {event.volume:.4f}")
        
        system.subscribe_to_candles(on_candle)
        
        # 시스템 시작
        await system.start()
        
        # 5분간 실행
        print("Running for 5 minutes...")
        print("Press Ctrl+C to stop\n")
        
        try:
            await asyncio.sleep(300)
        except KeyboardInterrupt:
            print("\n\nStopping...")
        
        # 시스템 중지
        await system.stop()
    
    asyncio.run(run())


def example_ticker_subscription():
    """Ticker 구독 예제"""
    
    print("\n" + "="*80)
    print("Example 2: Real-time Ticker Subscription")
    print("="*80 + "\n")
    
    async def run():
        system = RealtimeTradingSystem(tickers=['KRW-BTC', 'KRW-ETH'])
        
        # Ticker 이벤트 구독
        ticker_count = {'BTC': 0, 'ETH': 0}
        
        def on_ticker(event: TickerEvent):
            coin = event.ticker.split('-')[1]
            ticker_count[coin] += 1
            
            # 10번마다 출력
            if ticker_count[coin] % 10 == 0:
                change_symbol = '🔴' if event.change == 'FALL' else '🟢' if event.change == 'RISE' else '⚪'
                
                print(f"{change_symbol} {event.ticker}: ₩{event.trade_price:,.0f} "
                      f"({event.change_rate:+.2%})")
        
        system.subscribe_to_tickers(on_ticker)
        
        await system.start()
        
        print("Monitoring tickers for 3 minutes...")
        print("Press Ctrl+C to stop\n")
        
        try:
            await asyncio.sleep(180)
        except KeyboardInterrupt:
            print("\n\nStopping...")
        
        await system.stop()
        
        print(f"\nTotal tickers received:")
        print(f"  BTC: {ticker_count['BTC']}")
        print(f"  ETH: {ticker_count['ETH']}")
    
    asyncio.run(run())


def example_strategy_with_websocket():
    """전략과 WebSocket 통합 예제"""
    
    print("\n" + "="*80)
    print("Example 3: Strategy with Real-time Candles")
    print("="*80 + "\n")
    
    async def run():
        from collections import deque
        
        system = RealtimeTradingSystem(tickers=['KRW-BTC'])
        
        # 최근 캔들 저장
        recent_candles = deque(maxlen=10)
        
        def on_candle(event: CandleEvent):
            recent_candles.append(event)
            
            print(f"\n📊 New Candle: {event.candle_time.strftime('%H:%M')}")
            print(f"   Close: ₩{event.close:,.0f}")
            
            # 간단한 전략: 최근 5개 캔들 평균
            if len(recent_candles) >= 5:
                avg_close = sum(c.close for c in list(recent_candles)[-5:]) / 5
                current_close = event.close
                
                diff_pct = (current_close - avg_close) / avg_close
                
                print(f"   5-candle avg: ₩{avg_close:,.0f}")
                print(f"   Diff: {diff_pct:+.2%}")
                
                if diff_pct > 0.005:
                    print(f"   🚀 Signal: Price above 5-MA by {diff_pct:.2%}")
                elif diff_pct < -0.005:
                    print(f"   📉 Signal: Price below 5-MA by {diff_pct:.2%}")
        
        system.subscribe_to_candles(on_candle)
        
        await system.start()
        
        print("Running strategy for 10 minutes...")
        print("Press Ctrl+C to stop\n")
        
        try:
            await asyncio.sleep(600)
        except KeyboardInterrupt:
            print("\n\nStopping...")
        
        await system.stop()
    
    asyncio.run(run())


def example_connection_recovery():
    """연결 끊김 복구 예제"""
    
    print("\n" + "="*80)
    print("Example 4: Connection Recovery")
    print("="*80 + "\n")
    
    async def run():
        system = RealtimeTradingSystem(tickers=['KRW-BTC'])
        
        candle_times = []
        
        def on_candle(event: CandleEvent):
            candle_times.append(event.candle_time)
            print(f"📊 Candle: {event.candle_time.strftime('%H:%M:%S')} - ₩{event.close:,.0f}")
        
        system.subscribe_to_candles(on_candle)
        
        await system.start()
        
        print("Running with recovery monitoring...")
        print("If connection drops, missing candles will be recovered from REST API")
        print("Press Ctrl+C to stop\n")
        
        try:
            # 상태 모니터링
            while True:
                await asyncio.sleep(30)
                
                status = system.get_connection_status()
                
                print(f"\n[Status Check]")
                print(f"  Connected: {status['is_connected']}")
                print(f"  Queue size: {status['queue_size']}")
                print(f"  Candles received: {len(candle_times)}")
                
        except KeyboardInterrupt:
            print("\n\nStopping...")
        
        await system.stop()
    
    asyncio.run(run())


def example_event_bus_pattern():
    """이벤트 버스 패턴 예제"""
    
    print("\n" + "="*80)
    print("Example 5: Event Bus Pattern")
    print("="*80 + "\n")
    
    async def run():
        from src.data.event_bus import get_event_bus
        
        system = RealtimeTradingSystem(tickers=['KRW-BTC'])
        event_bus = get_event_bus()
        
        # 여러 구독자
        def strategy_1(event: CandleEvent):
            if event.close > event.open:
                print(f"[Strategy 1] Bullish candle at {event.candle_time.strftime('%H:%M')}")
        
        def strategy_2(event: CandleEvent):
            if event.volume > 1.0:
                print(f"[Strategy 2] High volume ({event.volume:.2f}) at {event.candle_time.strftime('%H:%M')}")
        
        def logger_callback(event: CandleEvent):
            print(f"[Logger] Candle logged: {event.ticker} @ {event.candle_time.strftime('%H:%M')}")
        
        # 모두 구독
        event_bus.subscribe('candle', strategy_1)
        event_bus.subscribe('candle', strategy_2)
        event_bus.subscribe('candle', logger_callback)
        
        print(f"Subscribers: {event_bus.get_subscriber_count('candle')}")
        print()
        
        await system.start()
        
        print("Running with multiple subscribers...")
        print("Press Ctrl+C to stop\n")
        
        try:
            await asyncio.sleep(180)
        except KeyboardInterrupt:
            print("\n\nStopping...")
        
        await system.stop()
    
    asyncio.run(run())


if __name__ == "__main__":
    setup_json_logger()
    
    print("\n" + "="*80)
    print("REAL-TIME WEBSOCKET EXAMPLES")
    print("="*80)
    
    print("\nSelect example:")
    print("1. Basic WebSocket Connection")
    print("2. Real-time Ticker Subscription")
    print("3. Strategy with Real-time Candles")
    print("4. Connection Recovery")
    print("5. Event Bus Pattern")
    print()
    
    choice = input("Enter choice (1-5): ").strip()
    
    if choice == '1':
        example_basic_websocket()
    elif choice == '2':
        example_ticker_subscription()
    elif choice == '3':
        example_strategy_with_websocket()
    elif choice == '4':
        example_connection_recovery()
    elif choice == '5':
        example_event_bus_pattern()
    else:
        print("Invalid choice")

