"""
Health Check and Metrics Server

Docker 헬스체크 및 메트릭 엔드포인트
"""
from aiohttp import web
import asyncio
import time
from typing import Dict, Any
from datetime import datetime
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class HealthCheckServer:
    """헬스체크 및 메트릭 서버"""
    
    def __init__(self, port: int = 8080):
        self.port = port
        self.app = web.Application()
        self.runner = None
        self.site = None
        
        # 메트릭 데이터
        self.metrics = {
            'start_time': time.time(),
            'uptime': 0,
            'is_healthy': True,
            'websocket_connected': False,
            'last_candle_time': None,
            'total_trades': 0,
            'active_positions': 0,
            'daily_pnl': 0.0,
            'balance': 0.0,
            'errors_24h': 0
        }
        
        # 라우트 설정
        self.app.router.add_get('/health', self.health_handler)
        self.app.router.add_get('/metrics', self.metrics_handler)
        self.app.router.add_get('/status', self.status_handler)
        
        logger.info("health_check_server_initialized", extra={"port": port})
    
    async def health_handler(self, request):
        """
        헬스체크 엔드포인트
        
        Returns:
            200: Healthy
            503: Unhealthy
        """
        if self.metrics['is_healthy']:
            return web.json_response({
                'status': 'healthy',
                'uptime': time.time() - self.metrics['start_time']
            }, status=200)
        else:
            return web.json_response({
                'status': 'unhealthy',
                'reason': 'Service not responding'
            }, status=503)
    
    async def metrics_handler(self, request):
        """
        메트릭 엔드포인트 (Prometheus 형식)
        
        Returns:
            Prometheus 텍스트 형식 메트릭
        """
        uptime = time.time() - self.metrics['start_time']
        
        # Prometheus 형식
        metrics_text = f"""# HELP upbit_bot_uptime_seconds Bot uptime in seconds
# TYPE upbit_bot_uptime_seconds counter
upbit_bot_uptime_seconds {uptime}

# HELP upbit_bot_websocket_connected WebSocket connection status
# TYPE upbit_bot_websocket_connected gauge
upbit_bot_websocket_connected {int(self.metrics['websocket_connected'])}

# HELP upbit_bot_total_trades Total number of trades
# TYPE upbit_bot_total_trades counter
upbit_bot_total_trades {self.metrics['total_trades']}

# HELP upbit_bot_active_positions Number of active positions
# TYPE upbit_bot_active_positions gauge
upbit_bot_active_positions {self.metrics['active_positions']}

# HELP upbit_bot_daily_pnl Daily profit/loss in KRW
# TYPE upbit_bot_daily_pnl gauge
upbit_bot_daily_pnl {self.metrics['daily_pnl']}

# HELP upbit_bot_balance Current balance in KRW
# TYPE upbit_bot_balance gauge
upbit_bot_balance {self.metrics['balance']}

# HELP upbit_bot_errors_24h Number of errors in last 24 hours
# TYPE upbit_bot_errors_24h counter
upbit_bot_errors_24h {self.metrics['errors_24h']}

# HELP upbit_bot_healthy Health status (1=healthy, 0=unhealthy)
# TYPE upbit_bot_healthy gauge
upbit_bot_healthy {int(self.metrics['is_healthy'])}
"""
        
        return web.Response(text=metrics_text, content_type='text/plain')
    
    async def status_handler(self, request):
        """
        상세 상태 엔드포인트 (JSON)
        
        Returns:
            JSON 형식 상세 상태
        """
        uptime = time.time() - self.metrics['start_time']
        
        status = {
            'status': 'healthy' if self.metrics['is_healthy'] else 'unhealthy',
            'uptime_seconds': uptime,
            'uptime_human': self._format_uptime(uptime),
            'timestamp': datetime.utcnow().isoformat(),
            'websocket': {
                'connected': self.metrics['websocket_connected'],
                'last_candle': self.metrics['last_candle_time']
            },
            'trading': {
                'total_trades': self.metrics['total_trades'],
                'active_positions': self.metrics['active_positions'],
                'daily_pnl': self.metrics['daily_pnl'],
                'balance': self.metrics['balance']
            },
            'system': {
                'errors_24h': self.metrics['errors_24h']
            }
        }
        
        return web.json_response(status)
    
    def update_metrics(self, **kwargs):
        """메트릭 업데이트"""
        self.metrics.update(kwargs)
    
    def _format_uptime(self, seconds: float) -> str:
        """업타임 포맷팅"""
        days = int(seconds // 86400)
        hours = int((seconds % 86400) // 3600)
        minutes = int((seconds % 3600) // 60)
        
        if days > 0:
            return f"{days}d {hours}h {minutes}m"
        elif hours > 0:
            return f"{hours}h {minutes}m"
        else:
            return f"{minutes}m"
    
    async def start(self):
        """서버 시작"""
        self.runner = web.AppRunner(self.app)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, '0.0.0.0', self.port)
        await self.site.start()
        
        logger.info("health_check_server_started", extra={"port": self.port})
        
        print(f"✅ Health check server started on port {self.port}")
        print(f"   - Health: http://localhost:{self.port}/health")
        print(f"   - Metrics: http://localhost:{self.port}/metrics")
        print(f"   - Status: http://localhost:{self.port}/status")
    
    async def stop(self):
        """서버 중지"""
        if self.site:
            await self.site.stop()
        if self.runner:
            await self.runner.cleanup()
        
        logger.info("health_check_server_stopped")


# 글로벌 헬스체크 서버 인스턴스
_health_server: HealthCheckServer = None


def get_health_server(port: int = 8080) -> HealthCheckServer:
    """글로벌 헬스체크 서버 가져오기"""
    global _health_server
    if _health_server is None:
        _health_server = HealthCheckServer(port)
    return _health_server

