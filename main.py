"""
Docker-aware Main Entry Point

Docker 환경에서 실행되는 메인 프로그램
"""
import asyncio
import signal
import sys
from pathlib import Path
from typing import List

import requests

from src.logging.json_logger import setup_json_logger, get_logger
from src.monitoring.health_check import get_health_server
from src.data.realtime_system import RealtimeTradingSystem
from src.storage.database import Database
from src.core.config_loader import load_config


logger = get_logger(__name__)


def get_all_krw_tickers() -> List[str]:
    """업비트에서 모든 KRW 마켓 조회"""
    try:
        url = "https://api.upbit.com/v1/market/all"
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        
        markets = response.json()
        krw_tickers = [
            market['market'] 
            for market in markets 
            if market['market'].startswith('KRW-')
        ]
        
        logger.info(
            "krw_tickers_loaded",
            extra={"count": len(krw_tickers), "sample": krw_tickers[:5]}
        )
        
        return krw_tickers
        
    except Exception as e:
        logger.error(
            "failed_to_load_krw_tickers",
            extra={"error": str(e)},
            exc_info=True
        )
        # 기본값 반환
        return ['KRW-BTC', 'KRW-ETH', 'KRW-XRP']


class TradingBotApplication:
    """Trading Bot Application"""
    
    def __init__(self):
        self.config = load_config()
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
            
            # 데이터베이스 초기화 (환경변수 DATABASE_URL 사용)
            self.db = Database()
            
            # 감시할 종목 로드
            ticker_config = self.config.get('trading', {}).get('tickers', 'all')
            
            if ticker_config == "all":
                print("📡 Loading all KRW markets from Upbit...")
                tickers = get_all_krw_tickers()
                print(f"✅ Loaded {len(tickers)} KRW markets")
            elif isinstance(ticker_config, list):
                tickers = ticker_config
                print(f"✅ Monitoring {len(tickers)} selected markets: {tickers}")
            else:
                logger.warning(
                    "invalid_ticker_config",
                    extra={"config": ticker_config}
                )
                tickers = ['KRW-BTC', 'KRW-ETH', 'KRW-XRP']
                print(f"⚠️  Invalid config, using defaults: {tickers}")
            
            # 실시간 거래 시스템 초기화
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
