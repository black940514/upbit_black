"""
FastAPI Web Dashboard

거래 봇 모니터링 및 제어 대시보드
"""
from fastapi import FastAPI, HTTPException, Depends, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from typing import List, Dict, Any, Optional
import secrets
import asyncio
from datetime import datetime, date
from pathlib import Path
from ..storage.database import Database
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


# 간단한 인증
security = HTTPBasic()
DASHBOARD_PASSWORD = "admin123"  # 환경변수로 설정 권장


def verify_credentials(credentials: HTTPBasicCredentials = Depends(security)):
    """비밀번호 확인"""
    correct_password = secrets.compare_digest(
        credentials.password,
        DASHBOARD_PASSWORD
    )
    
    if not correct_password:
        raise HTTPException(
            status_code=401,
            detail="Incorrect password",
            headers={"WWW-Authenticate": "Basic"},
        )
    
    return credentials.username


class DashboardAPI:
    """대시보드 API"""
    
    def __init__(self, db: Database):
        self.app = FastAPI(title="Upbit Trading Bot Dashboard")
        self.db = db
        
        # WebSocket 연결 관리
        self.active_connections: List[WebSocket] = []
        
        # 라우트 설정
        self._setup_routes()
        
        logger.info("dashboard_api_initialized")
    
    def _setup_routes(self):
        """라우트 설정"""
        
        # 정적 파일 (HTML, CSS, JS)
        static_path = Path(__file__).parent / "static"
        if static_path.exists():
            self.app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
        
        # 홈페이지
        @self.app.get("/", response_class=HTMLResponse)
        async def home(username: str = Depends(verify_credentials)):
            """대시보드 홈"""
            html_path = Path(__file__).parent / "templates" / "dashboard.html"
            
            if html_path.exists():
                return FileResponse(html_path)
            else:
                return """
                <html>
                <head><title>Trading Bot Dashboard</title></head>
                <body>
                    <h1>Trading Bot Dashboard</h1>
                    <p>Dashboard template not found. Use API endpoints:</p>
                    <ul>
                        <li>GET /api/status - System status</li>
                        <li>GET /api/positions - Active positions</li>
                        <li>GET /api/trades - Recent trades</li>
                        <li>POST /api/killswitch - Toggle kill switch</li>
                    </ul>
                </body>
                </html>
                """
        
        # API 엔드포인트
        @self.app.get("/api/status")
        async def get_status(username: str = Depends(verify_credentials)):
            """시스템 상태"""
            return self._get_system_status()
        
        @self.app.get("/api/positions")
        async def get_positions(username: str = Depends(verify_credentials)):
            """활성 포지션"""
            return self._get_positions()
        
        @self.app.get("/api/trades")
        async def get_trades(
            limit: int = 20,
            username: str = Depends(verify_credentials)
        ):
            """최근 거래"""
            return self._get_recent_trades(limit)
        
        @self.app.get("/api/orders")
        async def get_orders(
            state: Optional[str] = None,
            username: str = Depends(verify_credentials)
        ):
            """주문 목록"""
            return self._get_orders(state)
        
        @self.app.get("/api/pnl")
        async def get_pnl(username: str = Depends(verify_credentials)):
            """손익 요약"""
            return self._get_pnl_summary()
        
        @self.app.post("/api/killswitch")
        async def toggle_killswitch(
            action: str,
            username: str = Depends(verify_credentials)
        ):
            """킬스위치 토글"""
            return self._toggle_killswitch(action)
        
        @self.app.get("/api/logs")
        async def get_logs(
            lines: int = 100,
            username: str = Depends(verify_credentials)
        ):
            """최근 로그"""
            return self._get_recent_logs(lines)
        
        @self.app.websocket("/ws/logs")
        async def websocket_logs(websocket: WebSocket):
            """로그 스트리밍 WebSocket"""
            await self._websocket_logs(websocket)
        
        @self.app.get("/api/risk")
        async def get_risk_summary(username: str = Depends(verify_credentials)):
            """리스크 요약"""
            return self._get_risk_summary()
    
    def _get_system_status(self) -> Dict[str, Any]:
        """시스템 상태 조회"""
        # 안전모드 확인
        is_safe_mode = self.db.is_safe_mode_active()
        is_kill_switch = self.db.is_kill_switch_active()
        
        # 활성 포지션 수
        positions = self.db.get_active_positions()
        
        # 오늘 거래 수
        today = date.today().isoformat()
        daily_pnl = self.db.get_or_create_daily_pnl(today, None)
        
        return {
            "status": "running",
            "safe_mode": is_safe_mode,
            "kill_switch": is_kill_switch,
            "active_positions": len(positions),
            "tickers": [pos.ticker for pos in positions],
            "trades_today": daily_pnl.num_trades,
            "daily_pnl": daily_pnl.total_pnl,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    def _get_positions(self) -> List[Dict[str, Any]]:
        """활성 포지션 조회"""
        positions = self.db.get_active_positions()
        
        return [
            {
                "id": pos.id,
                "ticker": pos.ticker,
                "amount": pos.amount,
                "avg_buy_price": pos.avg_buy_price,
                "current_price": pos.current_price,
                "unrealized_pnl": (pos.current_price - pos.avg_buy_price) * pos.amount,
                "unrealized_pnl_pct": ((pos.current_price - pos.avg_buy_price) / pos.avg_buy_price) if pos.avg_buy_price > 0 else 0,
                "created_at": pos.created_at.isoformat() if pos.created_at else None
            }
            for pos in positions
        ]
    
    def _get_recent_trades(self, limit: int) -> List[Dict[str, Any]]:
        """최근 거래 조회"""
        trades = self.db.get_trades(limit=limit)
        
        return [
            {
                "id": trade.id,
                "timestamp": trade.timestamp.isoformat(),
                "ticker": trade.ticker,
                "signal_type": trade.signal_type,
                "price": trade.price,
                "amount": trade.amount,
                "status": trade.status,
                "mode": trade.mode,
                "reason": trade.reason
            }
            for trade in trades
        ]
    
    def _get_orders(self, state: Optional[str]) -> List[Dict[str, Any]]:
        """주문 목록 조회"""
        orders = self.db.get_entry_orders(state=state)
        
        return [
            {
                "id": order.id,
                "run_id": order.run_id,
                "ticker": order.ticker,
                "fib_level": order.fib_level,
                "order_uuid": order.order_uuid,
                "order_type": order.order_type,
                "side": order.side,
                "price": order.price,
                "volume": order.volume,
                "amount": order.amount,
                "state": order.state,
                "created_at": order.created_at.isoformat() if order.created_at else None,
                "filled_at": order.filled_at.isoformat() if order.filled_at else None
            }
            for order in orders
        ]
    
    def _get_pnl_summary(self) -> Dict[str, Any]:
        """손익 요약"""
        today = date.today().isoformat()
        daily_pnl = self.db.get_or_create_daily_pnl(today, None)
        
        # 최근 30일 통계
        history = self.db.get_daily_pnl_history(ticker=None, limit=30)
        
        total_pnl_30d = sum(h.total_pnl for h in history)
        total_trades_30d = sum(h.num_trades for h in history)
        total_wins_30d = sum(h.num_wins for h in history)
        
        win_rate_30d = total_wins_30d / total_trades_30d if total_trades_30d > 0 else 0
        
        return {
            "today": {
                "total_pnl": daily_pnl.total_pnl,
                "num_trades": daily_pnl.num_trades,
                "num_wins": daily_pnl.num_wins,
                "num_losses": daily_pnl.num_losses,
                "win_rate": daily_pnl.num_wins / daily_pnl.num_trades if daily_pnl.num_trades > 0 else 0,
                "consecutive_losses": daily_pnl.consecutive_losses
            },
            "last_30_days": {
                "total_pnl": total_pnl_30d,
                "num_trades": total_trades_30d,
                "win_rate": win_rate_30d
            },
            "chart_data": [
                {
                    "date": h.date,
                    "pnl": h.total_pnl
                }
                for h in history
            ]
        }
    
    def _toggle_killswitch(self, action: str) -> Dict[str, Any]:
        """킬스위치 토글"""
        if action == "activate":
            # Kill switch 파일 생성
            Path("killswitch/KILL_SWITCH").touch()
            
            self.db.set_safety_state(
                'kill_switch',
                'active',
                'Activated from dashboard'
            )
            
            logger.warning("kill_switch_activated_from_dashboard")
            
            return {
                "status": "success",
                "kill_switch": True,
                "message": "Kill switch activated"
            }
        
        elif action == "deactivate":
            # Kill switch 파일 삭제
            kill_file = Path("killswitch/KILL_SWITCH")
            if kill_file.exists():
                kill_file.unlink()
            
            self.db.set_safety_state(
                'kill_switch',
                'inactive',
                'Deactivated from dashboard'
            )
            
            logger.info("kill_switch_deactivated_from_dashboard")
            
            return {
                "status": "success",
                "kill_switch": False,
                "message": "Kill switch deactivated"
            }
        
        else:
            raise HTTPException(status_code=400, detail="Invalid action")
    
    def _get_recent_logs(self, lines: int) -> List[Dict[str, Any]]:
        """최근 로그 조회"""
        log_file = Path("logs/trading.log")
        
        if not log_file.exists():
            return []
        
        try:
            with open(log_file, 'r') as f:
                log_lines = f.readlines()
            
            # 최근 N줄
            recent = log_lines[-lines:]
            
            # JSON 파싱 시도
            logs = []
            for line in recent:
                try:
                    import json
                    log_data = json.loads(line.strip())
                    logs.append(log_data)
                except:
                    # JSON이 아니면 텍스트로
                    logs.append({
                        "message": line.strip(),
                        "timestamp": datetime.utcnow().isoformat()
                    })
            
            return logs
            
        except Exception as e:
            logger.error("log_read_error", extra={"error": str(e)})
            return []
    
    async def _websocket_logs(self, websocket: WebSocket):
        """로그 스트리밍"""
        await websocket.accept()
        self.active_connections.append(websocket)
        
        try:
            while True:
                # 로그 파일 모니터링 (tail -f 처럼)
                logs = self._get_recent_logs(10)
                
                if logs:
                    await websocket.send_json({
                        "type": "logs",
                        "data": logs
                    })
                
                await asyncio.sleep(2)
                
        except WebSocketDisconnect:
            self.active_connections.remove(websocket)
    
    def _get_risk_summary(self) -> Dict[str, Any]:
        """리스크 요약"""
        today = date.today().isoformat()
        daily_pnl = self.db.get_or_create_daily_pnl(today, None)
        
        positions = self.db.get_active_positions()
        
        return {
            "daily_loss_limit_reached": daily_pnl.daily_loss_limit_hit == 1,
            "consecutive_losses": daily_pnl.consecutive_losses,
            "active_positions": len(positions),
            "safe_mode_active": self.db.is_safe_mode_active(),
            "kill_switch_active": self.db.is_kill_switch_active()
        }


def create_dashboard_app(db: Database) -> FastAPI:
    """대시보드 앱 생성"""
    dashboard = DashboardAPI(db)
    return dashboard.app

