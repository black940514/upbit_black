"""
Docker-aware Main Entry Point

Docker 환경에서 실행되는 메인 프로그램
"""
import asyncio
import signal
import sys
from pathlib import Path
from src.logging.json_logger import setup_json_logger, get_logger
from src.monitoring.health_check import get_health_server
from src.data.realtime_system import RealtimeTradingSystem
from src.storage.database import Database


logger = get_logger(__name__)


class TradingBotApplication:
    """Trading Bot Application"""
    
    def __init__(self):
        self.health_server = get_health_server(port=8080)
        self.trading_system = None
        self.db = None
        self.running = False
        
        logger.info("application_initialized")
    
    async def start(self):
        """애플리케이션 시작"""
        logger.info("starting_application")
        
        print("\n" + "="*80)
        print("🚀 Upbit Trading Bot Starting...")
        print("="*80)
        
        try:
            # 헬스체크 서버 시작
            await self.health_server.start()
            
            # 데이터베이스 초기화
            self.db = Database("data/trading.db")
            
            # 실시간 거래 시스템 초기화
            tickers = ['KRW-BTC']  # 설정에서 로드 가능
            self.trading_system = RealtimeTradingSystem(tickers=tickers)
            
            # 실시간 시스템 시작
            await self.trading_system.start()
            
            # 헬스체크 업데이트
            self.health_server.update_metrics(
                is_healthy=True,
                websocket_connected=True
            )
            
            self.running = True
            
            print("✅ Application started successfully")
            print("="*80 + "\n")
            
            logger.info("application_started")
            
        except Exception as e:
            logger.error("application_start_error", extra={"error": str(e)}, exc_info=True)
            
            self.health_server.update_metrics(is_healthy=False)
            raise
    
    async def stop(self):
        """애플리케이션 중지"""
        logger.info("stopping_application")
        
        print("\n" + "="*80)
        print("⏹️  Stopping Upbit Trading Bot...")
        print("="*80)
        
        self.running = False
        
        # 실시간 시스템 중지
        if self.trading_system:
            await self.trading_system.stop()
        
        # 헬스체크 서버 중지
        await self.health_server.stop()
        
        print("✅ Application stopped")
        print("="*80 + "\n")
        
        logger.info("application_stopped")
    
    async def run(self):
        """메인 실행 루프"""
        await self.start()
        
        # 시그널 핸들러 설정
        def signal_handler(sig, frame):
            logger.info("signal_received", extra={"signal": sig})
            self.running = False
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # 메인 루프
        try:
            while self.running:
                await asyncio.sleep(1)
                
                # 주기적 헬스체크 업데이트
                if self.trading_system:
                    status = self.trading_system.get_connection_status()
                    self.health_server.update_metrics(
                        websocket_connected=status['is_connected']
                    )
        
        except Exception as e:
            logger.error("main_loop_error", extra={"error": str(e)}, exc_info=True)
        
        finally:
            await self.stop()


async def main():
    """메인 함수"""
    # 로깅 설정
    setup_json_logger()
    
    # 애플리케이션 실행
    app = TradingBotApplication()
    
    try:
        await app.run()
    except KeyboardInterrupt:
        logger.info("keyboard_interrupt")
    except Exception as e:
        logger.error("fatal_error", extra={"error": str(e)}, exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
