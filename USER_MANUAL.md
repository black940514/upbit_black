# Upbit 자동매매 시스템 - 사용자 매뉴얼

## 📚 목차

1. [시스템 개요](#시스템-개요)
2. [설치 및 설정](#설치-및-설정)
3. [기본 사용법](#기본-사용법)
4. [고급 기능](#고급-기능)
5. [모니터링 및 관리](#모니터링-및-관리)
6. [트러블슈팅](#트러블슈팅)
7. [FAQ](#faq)

---

## 시스템 개요

### 주요 기능

#### 1. 실시간 거래
- **WebSocket 실시간 데이터**: 업비트 WebSocket으로 실시간 시세 수신
- **이벤트 기반 아키텍처**: 확정 캔들 이벤트로 전략 실행
- **자동 재연결**: 연결 끊김 시 자동 복구 및 누락 데이터 보정

#### 2. 전략 시스템
- **급등+거래량 전략**: N분 급등률 + 거래량 전고점 돌파 감지
- **피보나치 레벨**: 자동 Swing High/Low 계산 및 되돌림 레벨
- **진입 트리거**: 레벨 터치 + 양봉 확인 후 진입
- **전략 재사용**: 실거래와 백테스트에서 동일한 코드 사용

#### 3. 리스크 관리
- **포지션 관리**: 손절/익절/트레일링 스톱 자동화
- **리스크 제한**: 일일 손실 제한, 연속 손실 제한, 포지션 제한
- **안전 장치**: Kill switch, 안전모드, 미체결 타임아웃

#### 4. 주문 실행
- **안전한 주문**: 중복 방지, 잔고 확인, 최소/최대 금액 체크
- **재시도 로직**: 실패 시 자동 재시도 (exponential backoff)
- **주문 동기화**: 프로그램 시작 시 업비트 상태와 동기화

#### 5. 백테스트
- **과거 데이터**: CSV 또는 API에서 데이터 로드
- **실거래 전략 재사용**: 동일한 전략 코드로 백테스트
- **성과 분석**: 승률, MDD, Sharpe Ratio 등 상세 분석

#### 6. 모니터링
- **웹 대시보드**: 실시간 포지션/손익 모니터링
- **헬스체크**: Docker 헬스체크 및 메트릭 엔드포인트
- **로그 스트리밍**: WebSocket 실시간 로그

### 시스템 아키텍처

```
┌─────────────────────────────────────────────────────────┐
│                    웹 대시보드 (FastAPI)                 │
│         실시간 모니터링 / Kill Switch / 로그             │
└────────────────────┬────────────────────────────────────┘
                     │
┌────────────────────┴────────────────────────────────────┐
│              실시간 거래 시스템 (Async)                  │
├─────────────────────────────────────────────────────────┤
│  WebSocket → 캔들 빌더 → 이벤트 버스 → 전략 엔진        │
└────────────────────┬────────────────────────────────────┘
                     │
        ┌────────────┼────────────┐
        │            │            │
┌───────▼──────┐ ┌──▼────────┐ ┌▼──────────────┐
│ 주문 실행기   │ │리스크 관리│ │포지션 관리    │
│ (Safe Order) │ │(Limiter)  │ │(손절/익절)    │
└───────┬──────┘ └───────────┘ └───────────────┘
        │
┌───────▼──────────────────────────────────────┐
│         업비트 API (REST + WebSocket)         │
└──────────────────────────────────────────────┘
```

---

## 설치 및 설정

### 1. 시스템 요구사항

- Python 3.11+
- Docker & Docker Compose (선택)
- 최소 2GB RAM
- 안정적인 인터넷 연결

### 2. 설치

#### 방법 A: Docker (권장)

```bash
# 1. 프로젝트 클론
git clone <repository>
cd Upbit_Black

# 2. 환경변수 설정
cp .env.example .env
nano .env  # API 키 입력

# 3. 배포 스크립트 실행
chmod +x deploy.sh
./deploy.sh
```

#### 방법 B: 로컬 설치

```bash
# 1. 가상환경 생성
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 2. 의존성 설치
pip install -r requirements.txt

# 3. 환경변수 설정
cp .env.example .env
nano .env

# 4. 디렉토리 생성
mkdir -p logs data config killswitch
```

### 3. 환경변수 설정

`.env` 파일:

```bash
# API 키 (필수)
UPBIT_ACCESS_KEY=your_access_key
UPBIT_SECRET_KEY=your_secret_key

# 거래 모드
DRY_RUN=true  # false로 변경하면 실거래

# 로그 레벨
LOG_LEVEL=INFO

# 대시보드 비밀번호
DASHBOARD_PASSWORD=your_secure_password
```

⚠️ **중요**: 
- 처음에는 반드시 `DRY_RUN=true`로 테스트
- API 키는 절대 Git에 커밋하지 말 것
- `.env` 파일 권한: `chmod 600 .env`

### 4. 설정 파일

`config/trading.yaml`:

```yaml
# 전략 설정
strategy:
  pump_threshold: 0.03      # 3% 급등
  n_minutes: 5              # 5분 기준
  volume_lookback: 20       # 20개 캔들 거래량 비교

# 리스크 관리
risk:
  daily_loss_limit: 100000  # 일일 최대 손실 ₩100,000
  max_consecutive_losses: 3 # 3회 연속 손실시 중지
  max_positions: 5          # 최대 5개 종목 동시 보유
  max_ticker_weight: 0.3    # 종목당 최대 30%
  max_total_exposure: 0.8   # 총 노출 최대 80%

# 포지션 관리
position:
  stop_loss:
    swing_low_enabled: true
    fixed_pct: 0.03         # -3% 고정 손절
  take_profit:
    target_pct: 0.05        # +5% 목표 익절
    fib_extension: true
  trailing_stop:
    trail_pct: 0.02         # -2% 트레일링
    activation_pct: 0.03    # +3%에서 활성화

# 주문 설정
order:
  level_weights:
    '382': 0.3              # 38.2% 레벨에 30% 비중
    '500': 0.4              # 50% 레벨에 40% 비중
    '618': 0.3              # 61.8% 레벨에 30% 비중
  max_total_amount: 100000  # 전략당 최대 ₩100,000
  min_order_amount: 5000    # 최소 주문 ₩5,000
  unfilled_timeout_minutes: 10
```

---

## 기본 사용법

### 1. 시스템 시작

#### Docker 환경

```bash
# 전체 시스템 시작
docker-compose up -d

# 로그 확인
docker-compose logs -f trading-bot

# 상태 확인
docker-compose ps
```

#### 로컬 환경

```bash
# 메인 프로그램 실행
python main.py

# 또는 대시보드만 실행
python dashboard_server.py
```

### 2. 대시보드 접속

브라우저에서 http://localhost:8000 접속

- Username: `admin`
- Password: `.env`의 `DASHBOARD_PASSWORD`

### 3. 첫 거래 시작

1. **드라이런 모드 확인**
   ```bash
   grep DRY_RUN .env
   # DRY_RUN=true 확인
   ```

2. **대시보드에서 상태 확인**
   - 🟢 Running 표시 확인
   - Kill Switch가 비활성화 상태 확인

3. **로그 모니터링**
   - 대시보드의 "Live Logs" 섹션 확인
   - WebSocket 연결 확인
   - 캔들 수신 확인

4. **신호 대기**
   - 급등 신호 발생 대기
   - 로그에서 "PUMP SIGNAL" 확인
   - 피보나치 레벨 계산 확인

5. **실거래 전환** (충분한 테스트 후)
   ```bash
   # .env 수정
   DRY_RUN=false
   
   # 재시작
   docker-compose restart trading-bot
   ```

### 4. Kill Switch 사용

긴급 상황 시:

1. **대시보드에서**
   - 🛑 Kill Switch 버튼 클릭
   - 신규 주문 즉시 중지
   - 기존 포지션 유지

2. **파일로**
   ```bash
   touch killswitch/KILL_SWITCH
   ```

3. **재개**
   - ✅ Resume Trading 버튼 클릭
   - 또는 `rm killswitch/KILL_SWITCH`

---

## 고급 기능

### 1. 백테스트 실행

#### CSV 데이터로 백테스트

```python
from src.backtest import BacktestRunner, BacktestConfig, BacktestDataLoader

# 데이터 로드
df = BacktestDataLoader.load_from_csv('candles.csv', ticker='KRW-BTC')

# 설정
config = BacktestConfig(
    initial_balance=1000000,
    maker_fee=0.0005,
    taker_fee=0.0005,
    slippage=0.001
)

# 전략 설정
def my_strategy(event_bus, order_executor):
    # 전략 로직
    pass

# 백테스트 실행
runner = BacktestRunner(df, my_strategy, config)
results = runner.run()

# 결과 저장
runner.save_results(results)
```

#### API 데이터로 백테스트

```python
# 업비트에서 데이터 다운로드
df = BacktestDataLoader.load_from_api('KRW-BTC', count=200)

# CSV로 저장
BacktestDataLoader.save_to_csv(df, 'btc_200.csv')
```

### 2. 파라미터 최적화

```python
# 파라미터 그리드
pump_thresholds = [0.02, 0.03, 0.04]
volume_lookbacks = [10, 20, 30]

best_params = None
best_pnl = float('-inf')

for pump in pump_thresholds:
    for vol_lb in volume_lookbacks:
        # 설정 업데이트
        config['strategy']['pump_threshold'] = pump
        config['strategy']['volume_lookback'] = vol_lb
        
        # 백테스트 실행
        runner = BacktestRunner(df, strategy, config)
        results = runner.run(show_progress=False)
        
        if results['metrics'].total_pnl > best_pnl:
            best_pnl = results['metrics'].total_pnl
            best_params = {'pump': pump, 'vol_lb': vol_lb}

print(f"Best params: {best_params}, P/L: ₩{best_pnl:,.0f}")
```

### 3. 커스텀 전략 작성

```python
from src.data.event_bus import EventBus, CandleEvent
from collections import deque

def custom_strategy(event_bus: EventBus, order_executor):
    """커스텀 이동평균 전략"""
    
    candles = deque(maxlen=20)
    position = {'has_position': False}
    
    def on_candle(event: CandleEvent):
        candles.append(event.close)
        
        if len(candles) < 20:
            return
        
        # 이동평균 계산
        ma_short = sum(list(candles)[-5:]) / 5
        ma_long = sum(list(candles)[-20:]) / 20
        
        current_price = event.close
        
        # 골든 크로스
        if ma_short > ma_long and not position['has_position']:
            order_executor.buy(
                ticker=event.ticker,
                amount=100000,
                price=current_price,
                reason='Golden Cross'
            )
            position['has_position'] = True
        
        # 데드 크로스
        elif ma_short < ma_long and position['has_position']:
            order_executor.sell(
                ticker=event.ticker,
                price=current_price,
                reason='Dead Cross'
            )
            position['has_position'] = False
    
    event_bus.subscribe('candle', on_candle)
```

### 4. 멀티 종목 거래

```python
from src.data.realtime_system import RealtimeTradingSystem

# 여러 종목 동시 모니터링
tickers = ['KRW-BTC', 'KRW-ETH', 'KRW-XRP']

system = RealtimeTradingSystem(tickers=tickers)

# 종목별 전략
def multi_ticker_strategy(event_bus, order_executor):
    positions = {}
    
    def on_candle(event: CandleEvent):
        ticker = event.ticker
        
        # 종목별 로직
        if ticker not in positions:
            positions[ticker] = {'has_position': False}
        
        # ... 전략 로직
    
    event_bus.subscribe('candle', on_candle)

await system.start()
```

---

## 모니터링 및 관리

### 1. 웹 대시보드

#### 메인 화면

- **상태 표시**: 🟢 Running / 🔴 Safe Mode
- **요약 카드**: 일일 손익, 포지션 수, 거래 수, 30일 손익
- **포지션 테이블**: 실시간 미실현 손익
- **최근 거래**: 최근 10개 거래 내역
- **라이브 로그**: 실시간 로그 스트리밍

#### 주요 기능

1. **자동 새로고침**: 30초마다 자동 업데이트
2. **Kill Switch**: 원클릭 거래 중지
3. **실시간 로그**: WebSocket으로 로그 스트리밍

### 2. API 엔드포인트

```bash
# 시스템 상태
curl -u admin:admin123 http://localhost:8000/api/status

# 활성 포지션
curl -u admin:admin123 http://localhost:8000/api/positions

# 최근 거래
curl -u admin:admin123 http://localhost:8000/api/trades?limit=20

# 손익 요약
curl -u admin:admin123 http://localhost:8000/api/pnl

# Kill switch 활성화
curl -u admin:admin123 -X POST http://localhost:8000/api/killswitch?action=activate
```

### 3. 로그 분석

#### JSON 로그 파싱

```bash
# 에러 로그만 추출
jq 'select(.level=="ERROR")' logs/trading.log

# 오늘 거래 수
jq 'select(.event=="order_placed") | select(.timestamp | startswith("2025-12-22"))' logs/trading.log | wc -l

# 평균 체결 시간
jq 'select(.event=="order_filled") | .duration' logs/trading.log | awk '{sum+=$1; count++} END {print sum/count}'
```

### 4. 데이터베이스 관리

#### SQLite 쿼리

```bash
# DB 접속
sqlite3 data/trading.db

# 활성 포지션 조회
SELECT * FROM positions WHERE is_active = 1;

# 오늘 거래
SELECT * FROM trades WHERE DATE(timestamp) = DATE('now');

# 일일 손익
SELECT * FROM daily_pnl WHERE date = DATE('now');
```

#### DB 백업

```bash
# 백업
cp data/trading.db data/trading_$(date +%Y%m%d).db

# 자동 백업 (cron)
0 0 * * * cp /path/to/data/trading.db /backup/trading_$(date +\%Y\%m\%d).db
```

### 5. Prometheus + Grafana

#### Prometheus 쿼리

```promql
# 시간당 거래 수
rate(upbit_bot_total_trades[1h])

# WebSocket 안정성
avg_over_time(upbit_bot_websocket_connected[5m])

# 일일 손익 추이
upbit_bot_daily_pnl
```

#### Grafana 대시보드

1. **Prometheus 데이터소스 추가**: http://prometheus:9090
2. **패널 생성**:
   - 업타임 (Gauge)
   - 활성 포지션 (Stat)
   - 일일 손익 (Graph)
   - 거래 수 (Counter)

---

## 트러블슈팅

### 문제 1: WebSocket 연결 실패

**증상**: "websocket_connection_closed" 로그 반복

**해결**:
```bash
# 1. 네트워크 확인
ping api.upbit.com

# 2. 방화벽 확인
sudo ufw allow out 443/tcp

# 3. 재시작
docker-compose restart trading-bot
```

### 문제 2: 주문 실패

**증상**: "insufficient_balance" 에러

**해결**:
```bash
# 1. 잔고 확인
curl -u admin:admin123 http://localhost:8000/api/status

# 2. 설정 확인
cat config/trading.yaml | grep max_total_amount

# 3. 최소 주문 금액 확인 (업비트 최소: ₩5,000)
```

### 문제 3: 안전모드 활성화

**증상**: "safe_mode_active" 상태

**원인**:
- 일일 손실 제한 도달
- 연속 손실 제한 도달
- 주문/포지션 불일치

**해결**:
```bash
# 1. 원인 확인
curl -u admin:admin123 http://localhost:8000/api/risk

# 2. DB에서 상태 확인
sqlite3 data/trading.db "SELECT * FROM safety_state WHERE key='safe_mode';"

# 3. 수동 해제 (주의!)
sqlite3 data/trading.db "UPDATE safety_state SET value='inactive' WHERE key='safe_mode';"
```

### 문제 4: 대시보드 접속 불가

**증상**: "Connection refused"

**해결**:
```bash
# 1. 서버 실행 확인
ps aux | grep dashboard

# 2. 포트 확인
netstat -tuln | grep 8000

# 3. 재시작
python dashboard_server.py
```

### 문제 5: 로그 파일 용량 증가

**해결**:
```bash
# 로그 로테이션 설정
cat > /etc/logrotate.d/trading-bot << EOF
/path/to/logs/trading.log {
    daily
    rotate 7
    compress
    missingok
    notifempty
}
EOF
```

---

## FAQ

### Q1: 실거래로 전환하는 시점은?

**A**: 최소 1-2주 드라이런 테스트 후, 다음 조건 만족시:
- 백테스트 결과 양호 (Sharpe > 1.5, MDD < 15%)
- 드라이런에서 안정적 동작 확인
- 리스크 제한이 제대로 작동 확인
- 소액으로 시작 (전체 자금의 10% 이하)

### Q2: 여러 전략을 동시에 실행할 수 있나요?

**A**: 가능합니다. 각 전략을 다른 컨테이너로 실행하거나, 하나의 이벤트 버스에 여러 전략을 구독시키면 됩니다.

```python
# 여러 전략 구독
event_bus.subscribe('candle', strategy_1)
event_bus.subscribe('candle', strategy_2)
event_bus.subscribe('candle', strategy_3)
```

### Q3: API 키 권한은 어떻게 설정하나요?

**A**: 업비트에서 다음 권한 필요:
- ✅ 자산 조회
- ✅ 주문 조회
- ✅ 주문하기
- ❌ 출금하기 (체크 해제!)

### Q4: 시스템이 다운되면?

**A**: Docker의 `restart: unless-stopped` 정책으로 자동 재시작됩니다.
추가로 Systemd 서비스 등록 권장.

### Q5: 슬리피지와 수수료는?

**A**: 
- 수수료: 메이커 0.05%, 테이커 0.05%
- 슬리피지: 백테스트에서 0.1% 기본값
- 실거래에서는 시장가 주문시 슬리피지 발생

### Q6: 서버 비용은?

**A**:
- AWS EC2 t3.small: ~$15/월
- GCP e2-small: ~$13/월
- 또는 집 컴퓨터 24시간 가동

### Q7: 손실이 발생하면?

**A**: 
1. Kill Switch로 즉시 거래 중지
2. 로그 분석으로 원인 파악
3. 백테스트로 전략 검증
4. 파라미터 조정 후 드라이런 재테스트

### Q8: 알림을 받을 수 있나요?

**A**: 현재는 로그와 대시보드만 지원. 향후 추가 예정:
- Telegram 알림
- Slack 알림
- 이메일 알림

### Q9: 다른 거래소도 지원하나요?

**A**: 현재는 업비트만 지원. 다른 거래소는 API 클라이언트만 교체하면 됩니다.

### Q10: 소스코드를 수정해도 되나요?

**A**: 네, 자유롭게 수정 가능합니다. 단, 다음 사항 주의:
- Git으로 버전 관리
- 수정 전 백업
- 드라이런 테스트 필수

---

## 연락처 및 지원

- 이슈: GitHub Issues
- 문서: README.md, DOCKER_DEPLOYMENT.md, DASHBOARD_GUIDE.md
- 로그: logs/trading.log

⚠️ **면책 조항**

이 시스템은 교육 및 연구 목적으로 제공됩니다. 실제 거래로 인한 손실에 대해 개발자는 책임지지 않습니다. 투자는 본인 책임 하에 진행하시기 바랍니다.

