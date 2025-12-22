"""Candle data fetcher with rate limiting and error handling"""
import time
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import pandas as pd
import requests
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class CandleFetcher:
    """
    Upbit REST API로 1분봉 캔들을 가져오는 클래스
    
    기능:
    - 단일 종목 KRW-XXX 지원
    - 최근 K개 캔들 갱신
    - 중복 캔들 자동 병합 (timestamp 기준)
    - 결측 처리 (forward fill)
    - pandas DataFrame 반환
    - 레이트리밋/네트워크 오류 시 exponential backoff 재시도
    """
    
    BASE_URL = "https://api.upbit.com/v1"
    MAX_CANDLES_PER_REQUEST = 200  # Upbit API 제한
    RATE_LIMIT_DELAY = 0.1  # 초당 10회 제한 대응
    
    def __init__(
        self,
        ticker: str,
        max_retries: int = 3,
        backoff_factor: float = 2.0,
        initial_delay: float = 1.0
    ):
        """
        Args:
            ticker: 종목 코드 (예: 'KRW-BTC')
            max_retries: 최대 재시도 횟수
            backoff_factor: 백오프 배수
            initial_delay: 초기 대기 시간 (초)
        """
        self.ticker = ticker
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.initial_delay = initial_delay
        self.session = requests.Session()
        self.cache_df: Optional[pd.DataFrame] = None
        self.last_request_time = 0.0
        
        logger.info(
            "candle_fetcher_initialized",
            extra={"ticker": ticker, "max_retries": max_retries}
        )
    
    def _wait_for_rate_limit(self) -> None:
        """레이트리밋 준수를 위한 대기"""
        elapsed = time.time() - self.last_request_time
        if elapsed < self.RATE_LIMIT_DELAY:
            time.sleep(self.RATE_LIMIT_DELAY - elapsed)
    
    def _make_request_with_retry(
        self,
        url: str,
        params: Dict[str, Any]
    ) -> Optional[list]:
        """
        Exponential backoff를 사용한 HTTP 요청
        
        Returns:
            API 응답 데이터 (list) 또는 None (실패시)
        """
        delay = self.initial_delay
        
        for attempt in range(self.max_retries):
            try:
                self._wait_for_rate_limit()
                
                response = self.session.get(url, params=params, timeout=10)
                self.last_request_time = time.time()
                
                # 레이트리밋 체크 (429 Too Many Requests)
                if response.status_code == 429:
                    logger.warning(
                        "rate_limit_exceeded",
                        extra={"attempt": attempt + 1, "delay": delay}
                    )
                    time.sleep(delay)
                    delay *= self.backoff_factor
                    continue
                
                # 성공
                if response.status_code == 200:
                    return response.json()
                
                # 기타 에러
                logger.error(
                    "api_error",
                    extra={
                        "status_code": response.status_code,
                        "response": response.text[:200]
                    }
                )
                
                if attempt < self.max_retries - 1:
                    time.sleep(delay)
                    delay *= self.backoff_factor
                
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
        
        logger.error("max_retries_exceeded", extra={"url": url})
        return None
    
    def fetch_candles(
        self,
        count: int = 200,
        to: Optional[str] = None
    ) -> Optional[pd.DataFrame]:
        """
        1분봉 캔들 데이터 가져오기
        
        Args:
            count: 가져올 캔들 개수 (최대 200)
            to: 마지막 캔들 시각 (ISO 8601 format, 예: '2024-01-01T00:00:00')
                None이면 현재 시각 기준
        
        Returns:
            DataFrame with columns: [timestamp, open, high, low, close, volume]
            실패시 None
        """
        if count > self.MAX_CANDLES_PER_REQUEST:
            logger.warning(
                "count_exceeds_limit",
                extra={"count": count, "max": self.MAX_CANDLES_PER_REQUEST}
            )
            count = self.MAX_CANDLES_PER_REQUEST
        
        url = f"{self.BASE_URL}/candles/minutes/1"
        params = {
            "market": self.ticker,
            "count": count
        }
        
        if to:
            params["to"] = to
        
        data = self._make_request_with_retry(url, params)
        
        if data is None or len(data) == 0:
            logger.warning("no_candle_data", extra={"ticker": self.ticker})
            return None
        
        # DataFrame 생성
        df = pd.DataFrame(data)
        
        # 필요한 컬럼만 선택 및 이름 변경
        df = df[[
            'candle_date_time_kst',
            'opening_price',
            'high_price',
            'low_price',
            'trade_price',
            'candle_acc_trade_volume'
        ]].rename(columns={
            'candle_date_time_kst': 'timestamp',
            'opening_price': 'open',
            'high_price': 'high',
            'low_price': 'low',
            'trade_price': 'close',
            'candle_acc_trade_volume': 'volume'
        })
        
        # timestamp를 datetime으로 변환
        df['timestamp'] = pd.to_datetime(df['timestamp'])
        
        # timestamp를 인덱스로 설정
        df.set_index('timestamp', inplace=True)
        
        # 내림차순으로 정렬 (최신 -> 과거)
        df.sort_index(ascending=False, inplace=True)
        
        logger.info(
            "candles_fetched",
            extra={
                "ticker": self.ticker,
                "count": len(df),
                "latest": df.index[0].isoformat() if len(df) > 0 else None
            }
        )
        
        return df
    
    def update_candles(
        self,
        count: int = 200,
        merge_duplicates: bool = True,
        fill_missing: bool = True
    ) -> Optional[pd.DataFrame]:
        """
        캔들 데이터 갱신 (캐시와 병합)
        
        Args:
            count: 가져올 최근 캔들 개수
            merge_duplicates: 중복 캔들 병합 여부 (최신 데이터 우선)
            fill_missing: 결측값 처리 여부 (forward fill)
        
        Returns:
            갱신된 DataFrame
        """
        new_df = self.fetch_candles(count=count)
        
        if new_df is None:
            logger.warning("update_failed_no_new_data")
            return self.cache_df
        
        # 캐시가 없으면 새 데이터를 캐시로
        if self.cache_df is None:
            self.cache_df = new_df
            logger.info("cache_initialized", extra={"rows": len(new_df)})
            return self.cache_df
        
        # 캐시와 병합
        if merge_duplicates:
            # concat 후 중복 제거 (최신 데이터 우선 = keep first)
            combined = pd.concat([new_df, self.cache_df])
            combined = combined[~combined.index.duplicated(keep='first')]
            combined.sort_index(ascending=False, inplace=True)
        else:
            combined = pd.concat([new_df, self.cache_df])
            combined.sort_index(ascending=False, inplace=True)
        
        # 결측값 처리
        if fill_missing:
            # forward fill (과거 값으로 채움)
            combined = combined.sort_index(ascending=True)
            combined.fillna(method='ffill', inplace=True)
            combined.sort_index(ascending=False, inplace=True)
        
        self.cache_df = combined
        
        logger.info(
            "cache_updated",
            extra={
                "new_rows": len(new_df),
                "total_rows": len(self.cache_df),
                "latest": self.cache_df.index[0].isoformat()
            }
        )
        
        return self.cache_df
    
    def get_latest_n_candles(self, n: int) -> Optional[pd.DataFrame]:
        """
        캐시에서 최근 N개 캔들 반환
        
        Args:
            n: 반환할 캔들 개수
        
        Returns:
            최근 N개 캔들 DataFrame (최신 -> 과거 순)
        """
        if self.cache_df is None:
            logger.warning("cache_empty")
            return None
        
        return self.cache_df.head(n).copy()
    
    def clear_cache(self) -> None:
        """캐시 초기화"""
        self.cache_df = None
        logger.info("cache_cleared", extra={"ticker": self.ticker})
    
    def get_cache_info(self) -> Dict[str, Any]:
        """캐시 정보 반환"""
        if self.cache_df is None:
            return {"cached": False}
        
        return {
            "cached": True,
            "rows": len(self.cache_df),
            "latest": self.cache_df.index[0].isoformat(),
            "oldest": self.cache_df.index[-1].isoformat(),
            "columns": list(self.cache_df.columns)
        }

