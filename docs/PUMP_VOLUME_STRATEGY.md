# Pump & Volume Breakout Strategy

N분 급등 + 거래량 전고점 돌파 신호를 감지하는 전략입니다.

## 전략 개요

### 신호 조건

두 가지 조건을 **모두** 만족해야 신호 발생:

1. **급등 조건**: `pump_rate >= PUMP_THRESHOLD`
   ```
   pump_rate = (close_now - close_N분전) / close_N분전
   ```

2. **거래량 돌파 조건**: `volume_now > volume_peak`
   ```
   volume_peak = max(volume in lookback V_LOOKBACK)
   ```

### 출력 정보

- `is_signal`: 신호 발생 여부 (boolean)
- `signal_time`: 신호 발생 시각
- `pump_rate`: 급등률 (0.02 = 2%)
- `volume_now`: 현재 거래량
- `volume_peak`: lookback 기간 최대 거래량
- `volume_ratio`: volume_now / volume_peak
- `price_now`: 현재 가격
- `price_ago`: N분 전 가격

## 빠른 시작

```python
from src.data.candle_fetcher import CandleFetcher
from src.strategy.strategies.pump_volume_strategy import (
    PumpVolumeStrategy,
    PumpVolumeMonitor
)

# 1. 전략 설정
config = {
    'n_minutes': 5,           # 5분 급등
    'pump_threshold': 0.02,   # 2% 이상
    'volume_lookback': 60,    # 60분 거래량 비교
    'order_amount': 10000     # 주문 금액 (드라이런)
}

# 2. 초기화
fetcher = CandleFetcher("KRW-BTC")
strategy = PumpVolumeStrategy(config)
monitor = PumpVolumeMonitor(strategy, "KRW-BTC")

# 3. 데이터 가져오기
df = fetcher.fetch_candles(count=100)

# 4. 신호 체크
signal_data = monitor.check_signal(df)

if signal_data:
    print(f"🚨 신호 발생!")
    print(f"급등률: {signal_data.pump_rate * 100:.2f}%")
    print(f"거래량 배수: {signal_data.volume_ratio:.2f}x")
```

## API

### PumpVolumeStrategy

메인 전략 클래스입니다.

#### 초기화

```python
strategy = PumpVolumeStrategy({
    'n_minutes': 5,           # N분 급등 기준
    'pump_threshold': 0.02,   # 급등 임계값 (2%)
    'volume_lookback': 60,    # 거래량 비교 기간
    'order_amount': 10000     # 주문 금액
})
```

#### 메서드

**`analyze_signal(df) -> PumpVolumeSignalData`**

캔들 데이터를 분석하여 신호 데이터를 반환합니다.

```python
signal_data = strategy.analyze_signal(df)

if signal_data.is_signal:
    print(f"신호 발생 시각: {signal_data.signal_time}")
    print(f"급등률: {signal_data.pump_rate * 100:.2f}%")
    print(f"거래량: {signal_data.volume_now:.2f}")
```

**`generate_signal(ticker, current_price, historical_data) -> Signal`**

BaseStrategy 인터페이스 구현. BUY 또는 HOLD 신호를 반환합니다.

```python
signal = strategy.generate_signal(
    ticker="KRW-BTC",
    current_price=50000000,
    historical_data=df
)

if signal.signal_type == SignalType.BUY:
    print(f"매수 신호: {signal.reason}")
```

**`get_signal_details(df) -> Dict`**

신호 상세 정보를 딕셔너리로 반환합니다.

```python
details = strategy.get_signal_details(df)
print(details['signal_data'])
print(details['config'])
```

### PumpVolumeMonitor

실시간 모니터링을 위한 헬퍼 클래스입니다.

#### 초기화

```python
monitor = PumpVolumeMonitor(strategy, "KRW-BTC")
```

#### 메서드

**`check_signal(df) -> Optional[PumpVolumeSignalData]`**

신호를 체크하고, 발생시 자동으로 드라이런 로그를 남깁니다.

```python
signal_data = monitor.check_signal(df)

if signal_data:
    print("신호 발생!")
    # 드라이런 로그가 자동으로 기록됨
```

**`get_signal_history() -> List[Dict]`**

신호 히스토리를 반환합니다.

```python
history = monitor.get_signal_history()
print(f"총 {len(history)}개 신호 발생")
```

### PumpVolumeSignalData

신호 데이터를 담는 dataclass입니다.

```python
@dataclass
class PumpVolumeSignalData:
    signal_time: datetime      # 신호 시각
    pump_rate: float          # 급등률
    volume_now: float         # 현재 거래량
    volume_peak: float        # 최대 거래량
    volume_ratio: float       # 거래량 배수
    price_now: float          # 현재 가격
    price_ago: float          # N분 전 가격
    is_signal: bool          # 신호 여부
```

## 사용 예제

### 예제 1: 실시간 모니터링

```python
import time
from src.data.candle_fetcher import CandleFetcher
from src.strategy.strategies.pump_volume_strategy import (
    PumpVolumeStrategy,
    PumpVolumeMonitor
)

# 설정
fetcher = CandleFetcher("KRW-BTC")
strategy = PumpVolumeStrategy({
    'n_minutes': 5,
    'pump_threshold': 0.02,
    'volume_lookback': 60,
    'order_amount': 10000
})
monitor = PumpVolumeMonitor(strategy, "KRW-BTC")

# 초기 데이터
df = fetcher.fetch_candles(count=100)

# 주기적 체크
while True:
    time.sleep(60)  # 1분 대기
    
    df = fetcher.update_candles(count=10)
    signal_data = monitor.check_signal(df)
    
    if signal_data:
        print(f"🚨 신호! Pump: {signal_data.pump_rate*100:.2f}%")
```

### 예제 2: 다중 종목 모니터링

```python
tickers = ["KRW-BTC", "KRW-ETH", "KRW-XRP"]
monitors = {}
fetchers = {}

for ticker in tickers:
    fetchers[ticker] = CandleFetcher(ticker)
    strategy = PumpVolumeStrategy(config)
    monitors[ticker] = PumpVolumeMonitor(strategy, ticker)
    fetchers[ticker].fetch_candles(count=100)

while True:
    time.sleep(60)
    
    for ticker in tickers:
        df = fetchers[ticker].update_candles(count=10)
        signal_data = monitors[ticker].check_signal(df)
        
        if signal_data:
            print(f"🚨 {ticker} 신호!")
```

### 예제 3: 백테스트

```python
# 과거 데이터 가져오기
fetcher = CandleFetcher("KRW-BTC")
df = fetcher.fetch_candles(count=200)

strategy = PumpVolumeStrategy(config)

# 각 시점에서 신호 체크
signals = []
for i in range(len(df) - 70):
    window = df.iloc[i:i+70]
    signal_data = strategy.analyze_signal(window)
    
    if signal_data.is_signal:
        signals.append(signal_data)

print(f"총 {len(signals)}개 신호 발견")
for sig in signals:
    print(f"{sig.signal_time}: Pump {sig.pump_rate*100:.2f}%")
```

## 로그 형식

### 신호 발생 로그 (JSON)

```json
{
  "timestamp": "2024-01-01T10:30:00",
  "level": "INFO",
  "message": "dry_run_pump_volume_signal",
  "ticker": "KRW-BTC",
  "action": "DRY_RUN_BUY",
  "signal_time": "2024-01-01T10:30:00",
  "pump_rate": 0.0523,
  "volume_now": 125.5,
  "volume_peak": 45.2,
  "volume_ratio": 2.78,
  "price_now": 52500000,
  "price_ago": 50000000,
  "is_signal": true
}
```

### 조건 미충족 로그 (DEBUG)

```json
{
  "timestamp": "2024-01-01T10:31:00",
  "level": "DEBUG",
  "message": "pump_volume_no_signal",
  "pump_rate": 0.015,
  "volume_ratio": 0.85,
  "reason": "pump=0.0150 < threshold=0.0200, vol=42.3 <= peak=50.0"
}
```

## 파라미터 튜닝

### n_minutes (급등 시간 윈도우)

- **짧을수록 (1-3분)**: 단기 급등 포착, 신호 빈번, 노이즈 많음
- **중간 (5-10분)**: 균형잡힌 설정
- **길수록 (15-30분)**: 큰 추세만 포착, 신호 적음

```python
# 초단타
config = {'n_minutes': 3, 'pump_threshold': 0.03}  # 3분 3%

# 단타
config = {'n_minutes': 5, 'pump_threshold': 0.02}  # 5분 2%

# 스윙
config = {'n_minutes': 15, 'pump_threshold': 0.05}  # 15분 5%
```

### pump_threshold (급등 임계값)

- **낮을수록 (1-2%)**: 신호 많음, 거짓 신호 위험
- **중간 (2-5%)**: 균형잡힌 설정
- **높을수록 (5-10%)**: 확실한 급등만, 기회 놓칠 수 있음

```python
# 보수적
config = {'pump_threshold': 0.05}  # 5% 이상만

# 적극적
config = {'pump_threshold': 0.01}  # 1% 이상
```

### volume_lookback (거래량 비교 기간)

- **짧을수록 (10-30분)**: 최근 거래량만 비교, 민감
- **중간 (30-60분)**: 균형잡힌 설정
- **길수록 (60-120분)**: 장기 추세 대비, 둔감

```python
# 민감
config = {'volume_lookback': 20}  # 20분

# 안정적
config = {'volume_lookback': 100}  # 100분
```

## 테스트

```bash
# 전략 테스트만 실행
pytest tests/test_pump_volume_strategy.py -v

# 특정 테스트
pytest tests/test_pump_volume_strategy.py::TestPumpVolumeStrategy::test_analyze_signal_full_signal

# 커버리지 포함
pytest tests/test_pump_volume_strategy.py --cov=src/strategy/strategies/pump_volume_strategy
```

## 예제 실행

```bash
python examples/pump_volume_example.py
```

대화형으로 다음 예제 중 선택:
1. 단일 종목 실시간 모니터링
2. 다중 종목 실시간 모니터링
3. 과거 데이터 백테스트

## 주의사항

⚠️ **이 전략은 드라이런 모드로만 동작합니다**

- 신호 발생시 로그만 기록하고 실제 주문은 하지 않습니다
- `DRY_RUN_BUY` 로그를 확인하세요
- 실제 거래에 사용하려면 별도 주문 모듈과 연동이 필요합니다

⚠️ **과최적화 주의**

- 과거 데이터에 맞춰 파라미터를 과도하게 튜닝하면 실전에서 작동하지 않을 수 있습니다
- 다양한 시장 상황에서 테스트하세요

⚠️ **리스크 관리**

- 급등 후 급락할 수 있습니다
- 손절/익절 로직을 추가하세요
- 포지션 크기를 제한하세요

## 확장 아이디어

### 1. 손절/익절 추가

```python
# 포지션 진입 후
stop_loss = entry_price * 0.98  # -2%
take_profit = entry_price * 1.05  # +5%
```

### 2. 필터 추가

```python
# RSI 필터 (과매수 제외)
if rsi > 70:
    return Signal(SignalType.HOLD, ...)

# 추세 필터 (상승 추세에서만)
if ma20 < ma60:
    return Signal(SignalType.HOLD, ...)
```

### 3. 다중 타임프레임

```python
# 1분봉 신호 + 5분봉 추세 확인
signal_1m = analyze_1min_candles(df_1m)
trend_5m = analyze_5min_trend(df_5m)

if signal_1m and trend_5m == 'up':
    return BUY_SIGNAL
```

## 관련 문서

- [CandleFetcher 가이드](./CANDLE_FETCHER.md)
- [전략 개발 가이드](../README.md#전략-개발)

