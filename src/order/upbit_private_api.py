"""
Upbit Private API Client

업비트 개인 API 래퍼 (주문 생성/조회/취소)
"""
import os
import time
import hashlib
import uuid
from typing import Dict, Any, Optional, List
from urllib.parse import urlencode, unquote
import jwt
import requests
from dotenv import load_dotenv
from ..logging.json_logger import get_logger


logger = get_logger(__name__)

# .env 파일 로드
load_dotenv()


class UpbitPrivateAPI:
    """
    Upbit Private API Client
    
    기능:
    - 주문 생성 (지정가/시장가 매수/매도)
    - 주문 조회 (단건/미체결 목록)
    - 주문 취소
    - 레이트리밋 자동 처리 (exponential backoff)
    - Dry-run 모드 지원
    """
    
    BASE_URL = "https://api.upbit.com"
    RATE_LIMIT_DELAY = 0.1  # 초당 10회 제한 대응
    
    def __init__(
        self,
        access_key: Optional[str] = None,
        secret_key: Optional[str] = None,
        dry_run: bool = True,
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        initial_delay: float = 1.0
    ):
        """
        Args:
            access_key: Upbit Access Key (None이면 환경변수에서 로드)
            secret_key: Upbit Secret Key (None이면 환경변수에서 로드)
            dry_run: True이면 실제 API 호출하지 않고 로그만 출력
            max_retries: 최대 재시도 횟수
            backoff_factor: 백오프 배수
            initial_delay: 초기 대기 시간
        """
        self.access_key = access_key or os.getenv('UPBIT_ACCESS_KEY')
        self.secret_key = secret_key or os.getenv('UPBIT_SECRET_KEY')
        self.dry_run = dry_run
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.initial_delay = initial_delay
        
        if not self.access_key or not self.secret_key:
            logger.warning(
                "upbit_api_keys_not_set",
                extra={
                    "message": "API keys not found. Set UPBIT_ACCESS_KEY and UPBIT_SECRET_KEY in environment."
                }
            )
        
        self.session = requests.Session()
        self.last_request_time = 0.0
        
        logger.info(
            "upbit_private_api_initialized",
            extra={
                "dry_run": dry_run,
                "has_keys": bool(self.access_key and self.secret_key)
            }
        )
    
    def _wait_for_rate_limit(self) -> None:
        """레이트리밋 준수를 위한 대기"""
        elapsed = time.time() - self.last_request_time
        if elapsed < self.RATE_LIMIT_DELAY:
            time.sleep(self.RATE_LIMIT_DELAY - elapsed)
    
    def _generate_jwt_token(self, query: Optional[Dict[str, Any]] = None) -> str:
        """
        JWT 토큰 생성
        
        Args:
            query: Query parameters (for GET/DELETE with query string)
        
        Returns:
            JWT token string
        """
        payload = {
            'access_key': self.access_key,
            'nonce': str(uuid.uuid4()),
        }
        
        if query:
            # Query hash 생성 (for GET/DELETE)
            query_string = unquote(urlencode(query, doseq=True)).encode()
            m = hashlib.sha512()
            m.update(query_string)
            query_hash = m.hexdigest()
            
            payload['query_hash'] = query_hash
            payload['query_hash_alg'] = 'SHA512'
        
        jwt_token = jwt.encode(payload, self.secret_key, algorithm='HS256')
        
        return jwt_token
    
    def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict[str, Any]] = None,
        json_data: Optional[Dict[str, Any]] = None
    ) -> Optional[Dict[str, Any]]:
        """
        API 요청 with exponential backoff retry
        
        Args:
            method: HTTP method (GET, POST, DELETE)
            endpoint: API endpoint (e.g., '/v1/orders')
            params: Query parameters
            json_data: JSON body data
        
        Returns:
            API response (dict) or None
        """
        url = f"{self.BASE_URL}{endpoint}"
        
        # Generate JWT token
        if params:
            jwt_token = self._generate_jwt_token(params)
        else:
            jwt_token = self._generate_jwt_token()
        
        headers = {
            'Authorization': f'Bearer {jwt_token}'
        }
        
        # Dry-run mode: 로그만 출력
        if self.dry_run:
            log_data = {
                "mode": "DRY_RUN",
                "method": method,
                "url": url,
                "params": params,
                "json_data": json_data
            }
            
            logger.info("dry_run_api_request", extra=log_data)
            
            print("\n" + "="*80)
            print("🔍 DRY RUN - API Request")
            print("="*80)
            print(f"Method: {method}")
            print(f"URL: {url}")
            if params:
                print(f"Params: {params}")
            if json_data:
                print(f"Body: {json_data}")
            print("="*80 + "\n")
            
            # Dry-run에서는 가짜 응답 반환
            return {
                "dry_run": True,
                "uuid": str(uuid.uuid4()),
                "message": "This is a dry-run response"
            }
        
        # 실제 API 호출
        delay = self.initial_delay
        
        for attempt in range(self.max_retries):
            try:
                self._wait_for_rate_limit()
                
                if method == 'GET':
                    response = self.session.get(url, headers=headers, params=params, timeout=10)
                elif method == 'POST':
                    response = self.session.post(url, headers=headers, json=json_data, timeout=10)
                elif method == 'DELETE':
                    response = self.session.delete(url, headers=headers, params=params, timeout=10)
                else:
                    raise ValueError(f"Unsupported HTTP method: {method}")
                
                self.last_request_time = time.time()
                
                # 레이트리밋 체크 (429)
                if response.status_code == 429:
                    logger.warning(
                        "rate_limit_exceeded",
                        extra={"attempt": attempt + 1, "delay": delay}
                    )
                    time.sleep(delay)
                    delay *= self.backoff_factor
                    continue
                
                # 성공
                if response.status_code in [200, 201]:
                    return response.json()
                
                # 에러
                logger.error(
                    "api_error",
                    extra={
                        "status_code": response.status_code,
                        "response": response.text[:500]
                    }
                )
                
                if attempt < self.max_retries - 1:
                    time.sleep(delay)
                    delay *= self.backoff_factor
                else:
                    # 최종 에러 반환
                    return {
                        "error": True,
                        "status_code": response.status_code,
                        "message": response.text
                    }
                
            except requests.exceptions.Timeout:
                logger.warning(
                    "request_timeout",
                    extra={"attempt": attempt + 1, "delay": delay}
                )
                if attempt < self.max_retries - 1:
                    time.sleep(delay)
                    delay *= self.backoff_factor
                    
            except requests.exceptions.RequestException as e:
                logger.error(
                    "request_exception",
                    extra={"error": str(e), "attempt": attempt + 1}
                )
                if attempt < self.max_retries - 1:
                    time.sleep(delay)
                    delay *= self.backoff_factor
        
        logger.error("max_retries_exceeded", extra={"endpoint": endpoint})
        return None
    
    # ===== 주문 생성 =====
    
    def create_limit_buy_order(
        self,
        market: str,
        price: float,
        volume: float
    ) -> Optional[Dict[str, Any]]:
        """
        지정가 매수 주문
        
        Args:
            market: 마켓 코드 (e.g., 'KRW-BTC')
            price: 주문 가격 (KRW)
            volume: 주문 수량 (코인)
        
        Returns:
            주문 결과 (dict)
        """
        params = {
            'market': market,
            'side': 'bid',
            'ord_type': 'limit',
            'price': str(price),
            'volume': str(volume)
        }
        
        logger.info(
            "create_limit_buy_order",
            extra={**params, "dry_run": self.dry_run}
        )
        
        return self._make_request('POST', '/v1/orders', json_data=params)
    
    def create_limit_sell_order(
        self,
        market: str,
        price: float,
        volume: float
    ) -> Optional[Dict[str, Any]]:
        """
        지정가 매도 주문
        
        Args:
            market: 마켓 코드 (e.g., 'KRW-BTC')
            price: 주문 가격 (KRW)
            volume: 주문 수량 (코인)
        
        Returns:
            주문 결과 (dict)
        """
        params = {
            'market': market,
            'side': 'ask',
            'ord_type': 'limit',
            'price': str(price),
            'volume': str(volume)
        }
        
        logger.info(
            "create_limit_sell_order",
            extra={**params, "dry_run": self.dry_run}
        )
        
        return self._make_request('POST', '/v1/orders', json_data=params)
    
    def create_market_buy_order(
        self,
        market: str,
        price: float
    ) -> Optional[Dict[str, Any]]:
        """
        시장가 매수 주문
        
        Args:
            market: 마켓 코드 (e.g., 'KRW-BTC')
            price: 매수 금액 (KRW)
        
        Returns:
            주문 결과 (dict)
        """
        params = {
            'market': market,
            'side': 'bid',
            'ord_type': 'price',
            'price': str(price)
        }
        
        logger.info(
            "create_market_buy_order",
            extra={**params, "dry_run": self.dry_run}
        )
        
        return self._make_request('POST', '/v1/orders', json_data=params)
    
    def create_market_sell_order(
        self,
        market: str,
        volume: float
    ) -> Optional[Dict[str, Any]]:
        """
        시장가 매도 주문
        
        Args:
            market: 마켓 코드 (e.g., 'KRW-BTC')
            volume: 매도 수량 (코인)
        
        Returns:
            주문 결과 (dict)
        """
        params = {
            'market': market,
            'side': 'ask',
            'ord_type': 'market',
            'volume': str(volume)
        }
        
        logger.info(
            "create_market_sell_order",
            extra={**params, "dry_run": self.dry_run}
        )
        
        return self._make_request('POST', '/v1/orders', json_data=params)
    
    # ===== 주문 조회 =====
    
    def get_order(self, uuid: str) -> Optional[Dict[str, Any]]:
        """
        개별 주문 조회
        
        Args:
            uuid: 주문 UUID
        
        Returns:
            주문 정보 (dict)
        """
        params = {'uuid': uuid}
        
        logger.info("get_order", extra=params)
        
        return self._make_request('GET', '/v1/order', params=params)
    
    def get_open_orders(
        self,
        market: Optional[str] = None,
        state: str = 'wait',
        page: int = 1,
        limit: int = 100
    ) -> Optional[List[Dict[str, Any]]]:
        """
        미체결 주문 목록 조회
        
        Args:
            market: 마켓 코드 (None이면 전체)
            state: 주문 상태 ('wait': 체결 대기, 'watch': 예약 주문)
            page: 페이지 번호
            limit: 페이지당 개수 (max 100)
        
        Returns:
            주문 목록 (list of dict)
        """
        params = {
            'state': state,
            'page': page,
            'limit': limit
        }
        
        if market:
            params['market'] = market
        
        logger.info("get_open_orders", extra=params)
        
        return self._make_request('GET', '/v1/orders', params=params)
    
    def get_closed_orders(
        self,
        market: Optional[str] = None,
        state: str = 'done',
        page: int = 1,
        limit: int = 100
    ) -> Optional[List[Dict[str, Any]]]:
        """
        체결 완료 주문 목록 조회
        
        Args:
            market: 마켓 코드 (None이면 전체)
            state: 주문 상태 ('done': 체결 완료, 'cancel': 주문 취소)
            page: 페이지 번호
            limit: 페이지당 개수
        
        Returns:
            주문 목록 (list of dict)
        """
        params = {
            'state': state,
            'page': page,
            'limit': limit
        }
        
        if market:
            params['market'] = market
        
        logger.info("get_closed_orders", extra=params)
        
        return self._make_request('GET', '/v1/orders', params=params)
    
    # ===== 주문 취소 =====
    
    def cancel_order(self, uuid: str) -> Optional[Dict[str, Any]]:
        """
        주문 취소
        
        Args:
            uuid: 주문 UUID
        
        Returns:
            취소 결과 (dict)
        """
        params = {'uuid': uuid}
        
        logger.info("cancel_order", extra=params)
        
        return self._make_request('DELETE', '/v1/order', params=params)
    
    # ===== 유틸리티 =====
    
    def get_account_info(self) -> Optional[List[Dict[str, Any]]]:
        """
        계좌 정보 조회
        
        Returns:
            계좌 정보 (list of dict)
        """
        logger.info("get_account_info")
        
        return self._make_request('GET', '/v1/accounts')
    
    def set_dry_run(self, dry_run: bool) -> None:
        """
        Dry-run 모드 변경
        
        Args:
            dry_run: True이면 dry-run, False이면 실거래
        """
        old_mode = "dry_run" if self.dry_run else "live"
        new_mode = "dry_run" if dry_run else "live"
        
        self.dry_run = dry_run
        
        logger.info(
            "dry_run_mode_changed",
            extra={"old_mode": old_mode, "new_mode": new_mode}
        )
        
        print(f"\n{'='*80}")
        print(f"⚙️  Mode Changed: {old_mode.upper()} → {new_mode.upper()}")
        print(f"{'='*80}\n")

