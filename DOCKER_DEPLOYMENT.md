# Docker Deployment Guide

## 🐳 Quick Start

### 1. 환경변수 설정

`.env` 파일 생성:

```bash
# API 키
UPBIT_ACCESS_KEY=your_access_key_here
UPBIT_SECRET_KEY=your_secret_key_here

# 모드
DRY_RUN=true

# 로그 레벨
LOG_LEVEL=INFO
```

### 2. 디렉토리 생성

```bash
mkdir -p logs data config killswitch monitoring
```

### 3. 실행

```bash
# 빌드 및 실행
docker-compose up -d

# 로그 확인
docker-compose logs -f trading-bot

# 중지
docker-compose down
```

## 📁 볼륨 마운트

```
./logs       → /app/logs       (로그 파일)
./data       → /app/data       (SQLite DB)
./config     → /app/config     (설정 파일, 읽기 전용)
./killswitch → /app/killswitch (Kill switch 파일)
```

## 🔄 재시작 정책

```yaml
restart: unless-stopped
```

- 컨테이너 실패 시 자동 재시작
- `docker-compose down` 으로 명시적 중지 시에만 재시작하지 않음

## 🏥 헬스체크

### 엔드포인트

1. **Health Check** (`/health`)
   ```bash
   curl http://localhost:8080/health
   ```
   
   Response:
   ```json
   {
     "status": "healthy",
     "uptime": 3600.5
   }
   ```

2. **Metrics** (`/metrics`) - Prometheus 형식
   ```bash
   curl http://localhost:8080/metrics
   ```
   
   Response:
   ```
   upbit_bot_uptime_seconds 3600.5
   upbit_bot_websocket_connected 1
   upbit_bot_total_trades 15
   upbit_bot_active_positions 2
   upbit_bot_daily_pnl 125000
   upbit_bot_balance 950000
   ```

3. **Status** (`/status`) - JSON 상세 정보
   ```bash
   curl http://localhost:8080/status
   ```
   
   Response:
   ```json
   {
     "status": "healthy",
     "uptime_seconds": 3600.5,
     "uptime_human": "1h 0m",
     "timestamp": "2025-12-22T10:30:00",
     "websocket": {
       "connected": true,
       "last_candle": "2025-12-22T10:29:00"
     },
     "trading": {
       "total_trades": 15,
       "active_positions": 2,
       "daily_pnl": 125000,
       "balance": 950000
     }
   }
   ```

## 📊 모니터링 (선택사항)

### Prometheus + Grafana

```bash
# 전체 스택 실행
docker-compose up -d

# Prometheus: http://localhost:9090
# Grafana: http://localhost:3000 (admin/admin)
```

### Grafana 대시보드 설정

1. Prometheus 데이터소스 추가: `http://prometheus:9090`
2. 쿼리 예시:
   - 업타임: `upbit_bot_uptime_seconds`
   - 활성 포지션: `upbit_bot_active_positions`
   - 일일 손익: `upbit_bot_daily_pnl`

## 🛑 Kill Switch

```bash
# Kill switch 활성화 (신규 주문 중지)
touch killswitch/KILL_SWITCH

# Kill switch 비활성화
rm killswitch/KILL_SWITCH
```

## 🔧 트러블슈팅

### 로그 확인

```bash
# 실시간 로그
docker-compose logs -f trading-bot

# 최근 100줄
docker-compose logs --tail=100 trading-bot

# 컨테이너 로그 파일
tail -f logs/trading.log
```

### 컨테이너 재시작

```bash
docker-compose restart trading-bot
```

### 데이터베이스 백업

```bash
# SQLite DB 백업
cp data/trading.db data/trading.db.backup
```

### 리소스 사용량 확인

```bash
docker stats trading-bot
```

## 🚀 프로덕션 배포

### 1. 환경변수 보안

```bash
# .env 파일 권한 설정
chmod 600 .env

# Git에서 제외
echo ".env" >> .gitignore
```

### 2. 리소스 제한 조정

`docker-compose.yml`:
```yaml
deploy:
  resources:
    limits:
      cpus: '4'
      memory: 4G
```

### 3. 로그 로테이션

```yaml
logging:
  driver: "json-file"
  options:
    max-size: "50m"
    max-file: "5"
```

### 4. 자동 시작 (systemd)

`/etc/systemd/system/trading-bot.service`:
```ini
[Unit]
Description=Upbit Trading Bot
Requires=docker.service
After=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/path/to/Upbit_Black
ExecStart=/usr/local/bin/docker-compose up -d
ExecStop=/usr/local/bin/docker-compose down
TimeoutStartSec=0

[Install]
WantedBy=multi-user.target
```

Enable:
```bash
sudo systemctl enable trading-bot
sudo systemctl start trading-bot
```

## 📈 메트릭 수집

### Prometheus 쿼리 예시

```promql
# 시간당 거래 수
rate(upbit_bot_total_trades[1h])

# WebSocket 연결 안정성
avg_over_time(upbit_bot_websocket_connected[5m])

# 일일 손익 추이
upbit_bot_daily_pnl
```

## 🔐 보안 권장사항

1. **API 키 보안**
   - `.env` 파일 권한: `600`
   - 절대 Git에 커밋하지 말 것
   - 프로덕션에서는 Docker Secrets 사용 권장

2. **네트워크 보안**
   - 외부에 포트 노출 최소화
   - 방화벽 설정
   - HTTPS 사용 (Nginx 리버스 프록시)

3. **볼륨 백업**
   - 정기적인 DB 백업
   - 로그 파일 백업

## 📝 설정 파일 주입

`config/trading.yaml`:
```yaml
strategy:
  pump_threshold: 0.03
  volume_lookback: 20

risk:
  max_positions: 5
  daily_loss_limit: 100000
```

컨테이너에서 `/app/config/trading.yaml`로 자동 마운트됨

