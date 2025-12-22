# Dashboard Deployment Guide

## 🌐 Quick Start

### 1. 대시보드 서버 실행

```bash
# 로컬 실행
python dashboard_server.py
```

또는 Docker:

```bash
docker-compose up -d
```

### 2. 접속

- URL: http://localhost:8000
- Username: `admin`
- Password: `admin123` (`.env`에서 변경 가능)

## 📊 대시보드 기능

### 1. 실시간 모니터링

- **시스템 상태**: Running / Safe Mode / Kill Switch
- **활성 포지션**: 현재 보유 중인 포지션 목록
- **일일 손익**: 오늘 손익 실시간 표시
- **거래 통계**: 거래 횟수, 승률

### 2. 포지션 관리

- 포지션 상세 정보 (평균 단가, 현재가, 손익률)
- 실시간 미실현 손익
- 포지션별 수익률

### 3. 거래 내역

- 최근 10개 거래 표시
- 거래 시각, 종목, 타입, 가격, 상태
- 실시간 업데이트

### 4. Kill Switch

- 원클릭으로 신규 주문 중지
- 안전하게 거래 재개
- 상태 실시간 반영

### 5. 라이브 로그

- 실시간 로그 스트리밍 (WebSocket)
- 로그 레벨별 색상 구분
- 자동 스크롤

## 🔐 인증 설정

### 환경변수로 비밀번호 변경

`.env`:
```bash
DASHBOARD_PASSWORD=your_secure_password_here
```

또는 코드에서:

```python
# src/dashboard/dashboard_api.py
DASHBOARD_PASSWORD = "your_secure_password"
```

## 🐳 Docker 배포

`docker-compose.yml`에 대시보드 포트 추가:

```yaml
services:
  trading-bot:
    ports:
      - "8080:8080"  # 헬스체크
      - "8000:8000"  # 대시보드
```

## 🔧 커스터마이징

### 1. 포트 변경

```python
# dashboard_server.py
uvicorn.run(
    app,
    host="0.0.0.0",
    port=8000,  # 원하는 포트
    log_level="info"
)
```

### 2. HTTPS 설정 (Nginx 리버스 프록시)

```nginx
server {
    listen 443 ssl;
    server_name your-domain.com;
    
    ssl_certificate /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;
    
    location / {
        proxy_pass http://localhost:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
    }
}
```

### 3. 다중 사용자 인증

JWT 기반 인증으로 확장:

```python
from fastapi_login import LoginManager

manager = LoginManager(secret, token_url='/auth/token')

@app.post('/auth/token')
def login(username: str, password: str):
    # 사용자 인증
    token = manager.create_access_token(data={'sub': username})
    return {'access_token': token}
```

## 📱 모바일 접속

대시보드는 반응형이므로 모바일에서도 사용 가능합니다:

1. 같은 네트워크에 연결
2. 서버 IP로 접속: `http://192.168.x.x:8000`

## 🔥 프로덕션 권장사항

### 1. 강력한 비밀번호 사용

```bash
# .env
DASHBOARD_PASSWORD=$(openssl rand -base64 32)
```

### 2. HTTPS 사용

Let's Encrypt로 무료 SSL 인증서:

```bash
sudo certbot --nginx -d your-domain.com
```

### 3. 방화벽 설정

```bash
# 특정 IP만 허용
sudo ufw allow from 192.168.1.0/24 to any port 8000
```

### 4. Rate Limiting

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

@app.get("/api/status")
@limiter.limit("10/minute")
async def get_status(request: Request):
    ...
```

## 📊 API 엔드포인트

모든 엔드포인트는 Basic Auth 필요:

### GET `/api/status`
시스템 상태
```json
{
  "status": "running",
  "safe_mode": false,
  "kill_switch": false,
  "active_positions": 2,
  "tickers": ["KRW-BTC", "KRW-ETH"],
  "trades_today": 5,
  "daily_pnl": 125000
}
```

### GET `/api/positions`
활성 포지션 목록

### GET `/api/trades?limit=20`
최근 거래

### GET `/api/pnl`
손익 요약

### POST `/api/killswitch?action=activate`
Kill switch 토글

### GET `/api/logs?lines=100`
최근 로그

### WebSocket `/ws/logs`
실시간 로그 스트리밍

## 🐛 트러블슈팅

### 로그 스트림 연결 실패

WebSocket이 막혔는지 확인:
```bash
curl -i -N -H "Connection: Upgrade" -H "Upgrade: websocket" http://localhost:8000/ws/logs
```

### 인증 오류

비밀번호 확인:
```bash
echo $DASHBOARD_PASSWORD
```

### 포트 충돌

다른 포트 사용:
```bash
# dashboard_server.py
uvicorn.run(app, host="0.0.0.0", port=8001)
```

## 📸 스크린샷 기능

대시보드 주요 기능:

1. **실시간 상태 표시**
   - 🟢 Running (정상)
   - 🔴 Safe Mode / Kill Switch (중지)

2. **P/L 카드**
   - 녹색: 수익
   - 빨간색: 손실

3. **포지션 테이블**
   - 실시간 미실현 손익
   - 수익률 표시

4. **Kill Switch 버튼**
   - 🛑 Kill Switch (활성화)
   - ✅ Resume Trading (재개)

5. **라이브 로그**
   - INFO: 파란색
   - WARNING: 노란색
   - ERROR: 빨간색

## 🔄 자동 새로고침

- 30초마다 자동 새로고침
- 로그는 실시간 WebSocket

수동 새로고침:
- 🔄 Refresh 버튼 클릭

