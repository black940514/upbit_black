# Upbit Private API Guide

업비트 개인 API를 사용한 실제 주문 생성/조회/취소 가이드입니다.

## 주요 기능

- ✅ **주문 생성**: 지정가/시장가 매수/매도
- ✅ **주문 조회**: 단건/미체결 목록/체결 완료
- ✅ **주문 취소**: UUID로 주문 취소
- ✅ **Dry-run 모드**: 실제 API 호출 없이 요청만 로그 출력
- ✅ **레이트리밋 처리**: 429 에러 시 exponential backoff
- ✅ **환경변수 지원**: .env 파일에서 API 키 로드

## API 키 설정

### 1. 업비트에서 API 키 발급

1. [업비트 Open API 관리](https://upbit.com/mypage/open_api_management) 접속
2. "Open API 키 발급" 클릭
3. 권한 설정:
   - 자산 조회
   - 주문 조회
   - 주문하기 (필요시)
4. IP 주소 등록 (보안을 위해 반드시 설정)
5. API 키 발급 완료

### 2. 환경변수 설정

```bash
# .env.example을 .env로 복사
cp .env.example .env

# .env 파일 편집
UPBIT_ACCESS_KEY=your_access_key_here
UPBIT_SECRET_KEY=your_secret_key_here
TRADING_MODE=dry_run
```

⚠️ **주의**: `.env` 파일은 절대 Git에 커밋하지 마세요!

## 빠른 시작

### Dry-run 모드 (안전)

```python
from src.order.upbit_private_api import UpbitPrivateAPI

# Dry-run 모드 초기화 (실제 API 호출하지 않음)
api = UpbitPrivateAPI(dry_run=True)

# 시장가 매수 (로그만 출력)
result = api.create_market_buy_order(
    market='KRW-BTC',
    price=10000  # 1만원어치
)

print(result)
# {'dry_run': True, 'uuid': '...', 'message': 'This is a dry-run response'}
```

### 실거래 모드 (주의!)

```python
# 환경변수에서 API 키 로드
api = UpbitPrivateAPI(dry_run=False)

# 또는 직접 전달
api = UpbitPrivateAPI(
    access_key="your_key",
    secret_key="your_secret",
    dry_run=False
)

# ⚠️ 실제 주문 발생!
result = api.create_market_buy_order(
    market='KRW-BTC',
    price=10000
)
```

## API 메서드

### 주문 생성

#### 1. 지정가 매수

```python
result = api.create_limit_buy_order(
    market='KRW-BTC',
    price=50000000,  # 주문 가격 (5천만원)
    volume=0.001     # 주문 수량 (0.001 BTC)
)
```

#### 2. 지정가 매도

```python
result = api.create_limit_sell_order(
    market='KRW-BTC',
    price=51000000,  # 주문 가격
    volume=0.001     # 매도 수량
)
```

#### 3. 시장가 매수

```python
result = api.create_market_buy_order(
    market='KRW-BTC',
    price=100000  # 매수 금액 (10만원)
)
```

#### 4. 시장가 매도

```python
result = api.create_market_sell_order(
    market='KRW-BTC',
    volume=0.001  # 매도 수량
)
```

### 주문 조회

#### 개별 주문 조회

```python
order = api.get_order(uuid='order-uuid-here')

print(order)
# {
#     'uuid': '...',
#     'market': 'KRW-BTC',
#     'side': 'bid',
#     'state': 'done',
#     ...
# }
```

#### 미체결 주문 목록

```python
# 전체 미체결 주문
open_orders = api.get_open_orders()

# 특정 마켓의 미체결 주문
open_orders = api.get_open_orders(market='KRW-BTC')

for order in open_orders:
    print(f"{order['market']}: {order['volume']} @ {order['price']}")
```

#### 체결 완료 주문 목록

```python
closed_orders = api.get_closed_orders(
    market='KRW-BTC',
    limit=20
)
```

### 주문 취소

```python
result = api.cancel_order(uuid='order-uuid-here')

print(result)
# {
#     'uuid': '...',
#     'state': 'cancel',
#     ...
# }
```

### 계좌 정보

```python
accounts = api.get_account_info()

for account in accounts:
    currency = account['currency']
    balance = account['balance']
    locked = account['locked']
    
    print(f"{currency}: {balance} (locked: {locked})")
```

## 에러 처리

### 레이트리밋 (429 Too Many Requests)

자동으로 exponential backoff 재시도:

```python
api = UpbitPrivateAPI(
    dry_run=False,
    max_retries=3,       # 최대 3회 재시도
    initial_delay=1.0,   # 초기 1초 대기
    backoff_factor=2.0   # 2배씩 증가
)

# 429 발생시:
# 1차 시도 -> 실패 -> 1초 대기 -> 2차 시도
# 2차 시도 -> 실패 -> 2초 대기 -> 3차 시도
```

### 네트워크 오류

Timeout, ConnectionError 등도 자동 재시도:

```python
result = api.create_market_buy_order('KRW-BTC', 10000)

if result is None:
    print("Request failed after max retries")
elif result.get('error'):
    print(f"API error: {result['message']}")
else:
    print(f"Success: {result['uuid']}")
```

## 모드 전환

```python
# Dry-run으로 시작
api = UpbitPrivateAPI(dry_run=True)

# 테스트
api.create_market_buy_order('KRW-BTC', 10000)

# Live 모드로 전환
api.set_dry_run(False)

# 실제 주문
api.create_market_buy_order('KRW-BTC', 10000)

# 다시 Dry-run으로
api.set_dry_run(True)
```

## 응답 예시

### 성공 응답

```json
{
  "uuid": "cdd92199-2897-4e14-9448-f923320408ad",
  "side": "bid",
  "ord_type": "limit",
  "price": "50000000.0",
  "state": "wait",
  "market": "KRW-BTC",
  "created_at": "2024-01-01T10:30:00+09:00",
  "volume": "0.001",
  "remaining_volume": "0.001",
  "reserved_fee": "25.0",
  "remaining_fee": "25.0",
  "paid_fee": "0.0",
  "locked": "50025.0",
  "executed_volume": "0.0",
  "trades_count": 0
}
```

### 에러 응답

```json
{
  "error": {
    "name": "validation_error",
    "message": "주문 가격이 올바르지 않습니다."
  }
}
```

## 주의사항

⚠️ **실거래 사용시**:

1. **반드시 Dry-run으로 먼저 테스트**
2. **소액으로 시작** (만원 이하)
3. **API 키 관리**:
   - IP 제한 설정
   - 필요한 권한만 부여
   - 정기적으로 키 갱신
4. **레이트리밋 준수**: 초당 10회 이하
5. **에러 처리**: 모든 API 호출에 에러 처리 추가
6. **로그 확인**: JSON 로그에 모든 요청 기록됨

## 예제 실행

```bash
python examples/upbit_private_api_example.py
```

5가지 예제 포함:
1. Dry-run 모드 사용
2. 주문 관리 (조회/취소)
3. Live 모드 사용 (주석 처리)
4. 모드 전환
5. 에러 처리

## 테스트

```bash
# API 클라이언트 테스트
pytest tests/test_upbit_private_api.py -v

# 테스트는 모두 dry-run 또는 mock 사용
```

## 관련 문서

- [업비트 Open API 문서](https://docs.upbit.com/reference)
- [업비트 API 이용 가이드](https://docs.upbit.com/docs)

## FAQ

**Q: API 키가 없어도 사용할 수 있나요?**
A: Dry-run 모드에서는 API 키 없이 사용 가능합니다. 실거래는 반드시 API 키가 필요합니다.

**Q: 레이트리밋은 어떻게 되나요?**
A: 업비트는 초당 약 10회로 제한됩니다. 자동으로 0.1초 대기가 적용됩니다.

**Q: 주문이 체결되지 않으면?**
A: 지정가 주문은 가격이 맞지 않으면 체결되지 않습니다. `get_open_orders()`로 미체결 확인 후 `cancel_order()`로 취소하거나 가격을 조정하세요.

**Q: 시장가 주문과 지정가 주문의 차이는?**
A: 시장가는 즉시 체결되지만 슬리피지가 있을 수 있습니다. 지정가는 원하는 가격에 주문하지만 체결 보장이 없습니다.

