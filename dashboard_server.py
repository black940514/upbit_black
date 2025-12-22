"""
Dashboard Server

FastAPI 대시보드를 독립 실행
"""
import uvicorn
from src.storage.database import Database
from src.dashboard.dashboard_api import create_dashboard_app
from src.logging.json_logger import setup_json_logger


def main():
    """대시보드 서버 실행"""
    setup_json_logger()
    
    # 데이터베이스 연결
    # - DATABASE_URL 환경변수가 설정되어 있으면 그것을 사용
    # - 없으면 sqlite:///data/trading.db (기본값) 사용
    db = Database()
    
    # FastAPI 앱 생성
    app = create_dashboard_app(db)
    
    print("\n" + "="*80)
    print("🌐 Starting Dashboard Server")
    print("="*80)
    print("URL: http://localhost:8000")
    print("Username: admin")
    print("Password: admin123")
    print("="*80 + "\n")
    
    # Uvicorn 서버 실행
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
        log_level="info"
    )


if __name__ == "__main__":
    main()

