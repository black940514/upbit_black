# CandleFetcher 사용 가이드

업비트 REST API로 1분봉 캔들 데이터를 효율적으로 가져오는 모듈입니다.

## 주요 기능

- ✅ 단일 종목 (KRW-XXX) 1분봉 데이터 조회
- ✅ 최근 K개 캔들 자동 갱신
- ✅ 중복 캔들 자동 병합 (timestamp 기준, 최신 데이터 우선)
- ✅ 결측값 자동 처리 (forward fill)
- ✅ pandas DataFrame 반환
- ✅ 레이트리밋 자동 처리 (초당 10회 제한)
- ✅ 네트워크 오류 시 exponential backoff 재시도
- ✅ 캐시 기반 효율적인 데이터 관리

## 빠른 시작

```python
from src.data.candle_fetcher import CandleFetcher

# Fetcher 생성
fetcher = CandleFetcher("KRW-BTC")

# 최근 100개 캔들 가져오기
df = fetcher.fetch_candles(count=100)

print(df.head())
#                      open       high        low      close  volume
# timestamp                                                           
# 2024-01-01 10:02:00  50000000  50100000  49900000  50050000    10.5
# 2024-01-01 10:01:00  49900000  50000000  49800000  50000000     8.3
# ...
```

## API

### CandleFetcher 초기화

```python
fetcher = CandleFetcher(
    ticker="KRW-BTC",      # 종목 코드
    max_retries=3,         # 최대 재시도 횟수
    backoff_factor=2.0,    # 백오프 배수
    initial_delay=1.0      # 초기 대기 시간(초)
)
```

### 메서드

#### 1. `fetch_candles(count, to=None)`
새로운 캔들 데이터를 가져옵니다.

```python
# 최근 200개 캔들 (최대값)
df = fetcher.fetch_candles(count=200)

# 특정 시점까지의 캔들
df = fetcher.fetch_candles(count=100, to="2024-01-01T12:00:00")
```

#### 2. `update_candles(count, merge_duplicates=True, fill_missing=True)`
캔들 데이터를 갱신하고 캐시와 병합합니다.

```python
# 최근 50개 캔들 가져와서 캐시에 병합
df = fetcher.update_candles(count=50)

# 중복 병합 없이 (모든 데이터 유지)
df = fetcher.update_candles(count=50, merge_duplicates=False)

# 결측값 처리 없이
df = fetcher.update_candles(count=50, fill_missing=False)
```

#### 3. `get_latest_n_candles(n)`
캐시에서 최근 N개 캔들을 반환합니다.

```python
# 최근 10개 캔들
latest = fetcher.get_latest_n_candles(10)
```

#### 4. `get_cache_info()`
캐시 정보를 반환합니다.

```python
info = fetcher.get_cache_info()
print(info)
# {
#     'cached': True,
#     'rows': 150,
#     'latest': '2024-01-01T10:30:00',
#     'oldest': '2024-01-01T08:00:00',
#     'columns': ['open', 'high', 'low', 'close', 'volume']
# }
```

#### 5. `clear_cache()`
캐시를 초기화합니다.

```python
fetcher.clear_cache()
```

## DataFrame 구조

반환되는 DataFrame은 다음 구조를 가집니다:

```python
# Index: timestamp (DatetimeIndex, KST 기준)
# Columns:
#   - open: 시가 (float)
#   - high: 고가 (float)
#   - low: 저가 (float)
#   - close: 종가 (float)
#   - volume: 거래량 (float)
```

데이터는 **최신 -> 과거 순서**로 정렬됩니다 (descending).

## 사용 예제

### 예제 1: 기본 사용

```python
from src.data.candle_fetcher import CandleFetcher

# BTC 1분봉 가져오기
fetcher = CandleFetcher("KRW-BTC")
df = fetcher.fetch_candles(count=100)

# 최근 종가 확인
latest_close = df['close'].iloc[0]
print(f"최근 종가: {latest_close:,.0f}원")

# 최근 10분 평균 거래량
avg_volume = df.head(10)['volume'].mean()
print(f"최근 10분 평균 거래량: {avg_volume:.2f}")
```

### 예제 2: 주기적 갱신

```python
import time
from src.data.candle_fetcher import CandleFetcher

fetcher = CandleFetcher("KRW-ETH")

# 초기 데이터 로드
fetcher.update_candles(count=100)

# 매 1분마다 갱신
while True:
    time.sleep(60)
    
    # 최근 10개 캔들만 가져와서 병합
    df = fetcher.update_candles(count=10)
    
    if df is not None:
        latest = df.iloc[0]
        print(f"[{latest.name}] Close: {latest['close']:,.0f}, Volume: {latest['volume']:.2f}")
```

### 예제 3: 이동평균 계산

```python
from src.data.candle_fetcher import CandleFetcher

fetcher = CandleFetcher("KRW-BTC")
df = fetcher.fetch_candles(count=200)

# 단순 이동평균 계산
df['ma5'] = df['close'].rolling(window=5).mean()
df['ma20'] = df['close'].rolling(window=20).mean()

# 최근 크로스오버 확인
recent = df.head(2)
if recent['ma5'].iloc[0] > recent['ma20'].iloc[0] and \
   recent['ma5'].iloc[1] <= recent['ma20'].iloc[1]:
    print("골든크로스 발생!")
```

### 예제 4: 여러 종목 동시 관리

```python
from src.data.candle_fetcher import CandleFetcher

tickers = ["KRW-BTC", "KRW-ETH", "KRW-XRP"]
fetchers = {ticker: CandleFetcher(ticker) for ticker in tickers}

# 모든 종목 데이터 가져오기
for ticker, fetcher in fetchers.items():
    df = fetcher.fetch_candles(count=50)
    if df is not None:
        print(f"{ticker}: {df['close'].iloc[0]:,.0f}원")
```

## 에러 처리

### 레이트리밋 (429 Too Many Requests)
자동으로 exponential backoff 재시도를 수행합니다.

```python
# max_retries=3, initial_delay=1.0일 때:
# 1차 시도 실패 -> 1초 대기 -> 2차 시도
# 2차 시도 실패 -> 2초 대기 -> 3차 시도
# 3차 시도 실패 -> None 반환
```

### 네트워크 오류
Timeout, ConnectionError 등도 동일하게 재시도합니다.

```python
from src.data.candle_fetcher import CandleFetcher

# 재시도 파라미터 조정
fetcher = CandleFetcher(
    "KRW-BTC",
    max_retries=5,      # 최대 5회 재시도
    initial_delay=2.0,  # 초기 대기 2초
    backoff_factor=1.5  # 1.5배씩 증가
)
```

### 에러 로깅
모든 에러는 JSON 로그에 기록됩니다.

```json
{
  "timestamp": "2024-01-01T10:00:00",
  "level": "ERROR",
  "message": "rate_limit_exceeded",
  "attempt": 1,
  "delay": 1.0
}
```

## 테스트 실행

```bash
# 캔들 fetcher 테스트만 실행
pytest tests/test_candle_fetcher.py -v

# 커버리지 포함
pytest tests/test_candle_fetcher.py --cov=src/data/candle_fetcher

# 특정 테스트만
pytest tests/test_candle_fetcher.py::TestCandleFetcher::test_fetch_candles_success
```

## 예제 실행

```bash
# 예제 스크립트 실행
python examples/candle_fetcher_example.py
```

## 성능 최적화 팁

1. **캐시 활용**: `update_candles()`를 사용하여 중복 데이터 요청 최소화
2. **적절한 count**: 필요한 만큼만 가져오기 (과도한 데이터 요청 방지)
3. **레이트리밋 준수**: 자동으로 처리되지만, 초당 10회 이상 요청 시 지연 발생
4. **캐시 정리**: 오래된 데이터가 많으면 `clear_cache()` 후 재로드

## 주의사항

- 업비트 API는 초당 최대 10회 요청 제한이 있습니다
- 1회 요청당 최대 200개 캔들만 조회 가능합니다
- timestamp는 KST (한국 표준시) 기준입니다
- 실시간 거래에는 WebSocket API를 권장합니다 (REST는 주기적 갱신용)

