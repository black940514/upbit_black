"""
Data Loader for Backtest

CSV 또는 API에서 과거 데이터 로드
"""
import pandas as pd
from typing import Optional
from datetime import datetime
from ..data.candle_fetcher import CandleFetcher
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


class BacktestDataLoader:
    """백테스트 데이터 로더"""
    
    @staticmethod
    def load_from_csv(file_path: str, ticker: str = 'KRW-BTC') -> pd.DataFrame:
        """
        CSV 파일에서 데이터 로드
        
        Args:
            file_path: CSV 파일 경로
            ticker: 종목 코드
            
        Returns:
            DataFrame
            
        Expected CSV format:
            candle_date_time_kst, opening_price, high_price, low_price, trade_price,
            candle_acc_trade_volume, candle_acc_trade_price
        """
        logger.info("loading_data_from_csv", extra={"file_path": file_path})
        
        try:
            df = pd.read_csv(file_path)
            
            # 날짜 컬럼 변환
            if 'candle_date_time_kst' in df.columns:
                df['candle_date_time_kst'] = pd.to_datetime(df['candle_date_time_kst'])
            elif 'timestamp' in df.columns:
                df['candle_date_time_kst'] = pd.to_datetime(df['timestamp'])
            
            # ticker 컬럼 추가
            if 'ticker' not in df.columns:
                df['ticker'] = ticker
            
            # 필수 컬럼 확인
            required_cols = [
                'candle_date_time_kst',
                'opening_price',
                'high_price',
                'low_price',
                'trade_price',
                'candle_acc_trade_volume',
                'candle_acc_trade_price'
            ]
            
            missing_cols = [col for col in required_cols if col not in df.columns]
            
            if missing_cols:
                raise ValueError(f"Missing columns: {missing_cols}")
            
            # 정렬
            df = df.sort_values('candle_date_time_kst').reset_index(drop=True)
            
            logger.info(
                "data_loaded_from_csv",
                extra={
                    "rows": len(df),
                    "start": df.iloc[0]['candle_date_time_kst'].isoformat(),
                    "end": df.iloc[-1]['candle_date_time_kst'].isoformat()
                }
            )
            
            return df
            
        except Exception as e:
            logger.error(
                "csv_load_error",
                extra={"error": str(e)},
                exc_info=True
            )
            raise
    
    @staticmethod
    def load_from_api(
        ticker: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        count: int = 200
    ) -> pd.DataFrame:
        """
        업비트 API에서 데이터 로드
        
        Args:
            ticker: 종목 코드
            start_date: 시작 날짜 (선택)
            end_date: 종료 날짜 (선택)
            count: 캔들 개수
            
        Returns:
            DataFrame
        """
        logger.info(
            "loading_data_from_api",
            extra={
                "ticker": ticker,
                "count": count
            }
        )
        
        try:
            fetcher = CandleFetcher(ticker)
            
            # 데이터 조회
            df = fetcher.fetch_candles(count=count)
            
            if df is None or len(df) == 0:
                raise ValueError("No data fetched from API")
            
            # ticker 컬럼 추가
            if 'ticker' not in df.columns:
                df['ticker'] = ticker
            
            # 날짜 필터링
            if start_date:
                df = df[df['candle_date_time_kst'] >= start_date]
            
            if end_date:
                df = df[df['candle_date_time_kst'] <= end_date]
            
            logger.info(
                "data_loaded_from_api",
                extra={
                    "rows": len(df),
                    "start": df.iloc[0]['candle_date_time_kst'].isoformat(),
                    "end": df.iloc[-1]['candle_date_time_kst'].isoformat()
                }
            )
            
            return df
            
        except Exception as e:
            logger.error(
                "api_load_error",
                extra={"error": str(e)},
                exc_info=True
            )
            raise
    
    @staticmethod
    def save_to_csv(df: pd.DataFrame, file_path: str):
        """
        DataFrame을 CSV로 저장
        
        Args:
            df: DataFrame
            file_path: 저장 경로
        """
        logger.info("saving_data_to_csv", extra={"file_path": file_path})
        
        try:
            df.to_csv(file_path, index=False)
            
            logger.info("data_saved_to_csv", extra={"rows": len(df)})
            
        except Exception as e:
            logger.error(
                "csv_save_error",
                extra={"error": str(e)},
                exc_info=True
            )
            raise

