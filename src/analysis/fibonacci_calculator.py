"""
Fibonacci Retracement Calculator

스윙 하이/로우를 기반으로 피보나치 되돌림 레벨을 계산합니다.
"""
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import pandas as pd
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


# 표준 피보나치 되돌림 비율
FIBONACCI_RATIOS = {
    '0.0': 0.0,      # 100% (Swing High)
    '0.236': 0.236,
    '0.382': 0.382,
    '0.5': 0.5,
    '0.618': 0.618,
    '0.786': 0.786,
    '1.0': 1.0       # 0% (Swing Low)
}


@dataclass
class SwingPoints:
    """스윙 포인트 데이터"""
    swing_low: float
    swing_low_time: datetime
    swing_high: float
    swing_high_time: datetime
    swing_range: float
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "swing_low": self.swing_low,
            "swing_low_time": self.swing_low_time.isoformat(),
            "swing_high": self.swing_high,
            "swing_high_time": self.swing_high_time.isoformat(),
            "swing_range": self.swing_range
        }


@dataclass
class FibonacciLevels:
    """피보나치 되돌림 레벨"""
    swing_points: SwingPoints
    fib_0: float      # 0% (Swing High)
    fib_236: float    # 23.6%
    fib_382: float    # 38.2%
    fib_500: float    # 50%
    fib_618: float    # 61.8%
    fib_786: float    # 78.6%
    fib_100: float    # 100% (Swing Low)
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "swing_points": self.swing_points.to_dict(),
            "levels": {
                "0.0": self.fib_0,
                "23.6": self.fib_236,
                "38.2": self.fib_382,
                "50.0": self.fib_500,
                "61.8": self.fib_618,
                "78.6": self.fib_786,
                "100.0": self.fib_100
            }
        }
    
    def get_level(self, ratio: float) -> Optional[float]:
        """특정 비율의 레벨 반환"""
        level_map = {
            0.0: self.fib_0,
            0.236: self.fib_236,
            0.382: self.fib_382,
            0.5: self.fib_500,
            0.618: self.fib_618,
            0.786: self.fib_786,
            1.0: self.fib_100
        }
        return level_map.get(ratio)


class FibonacciCalculator:
    """
    피보나치 되돌림 레벨 계산기
    
    스윙 규칙 (MVP):
    - SwingLow: 신호 직전 L_LOOKBACK 구간의 최저가 (low 기준)
    - SwingHigh: 신호 발생 캔들의 고가 (high 기준)
    """
    
    def __init__(self, lookback_period: int = 20):
        """
        Args:
            lookback_period: SwingLow를 찾을 lookback 기간
        """
        self.lookback_period = lookback_period
        
        logger.info(
            "fibonacci_calculator_initialized",
            extra={"lookback_period": lookback_period}
        )
    
    def find_swing_points(
        self,
        df: pd.DataFrame,
        signal_time: datetime
    ) -> Optional[SwingPoints]:
        """
        스윙 포인트 찾기
        
        Args:
            df: 캔들 데이터 (최신 -> 과거 순, DatetimeIndex)
            signal_time: 신호 발생 시각
        
        Returns:
            SwingPoints 또는 None (데이터 부족시)
        """
        # 신호 발생 캔들 찾기
        if signal_time not in df.index:
            logger.warning(
                "signal_time_not_in_dataframe",
                extra={"signal_time": signal_time.isoformat()}
            )
            return None
        
        signal_idx = df.index.get_loc(signal_time)
        
        # 데이터 충분한지 확인
        if signal_idx + self.lookback_period > len(df):
            logger.warning(
                "insufficient_data_for_swing",
                extra={
                    "required": signal_idx + self.lookback_period,
                    "available": len(df)
                }
            )
            return None
        
        # SwingHigh: 신호 발생 캔들의 고가
        swing_high = df.iloc[signal_idx]['high']
        swing_high_time = df.index[signal_idx]
        
        # SwingLow: 신호 직전 lookback 구간의 최저가
        # iloc[signal_idx+1 : signal_idx+1+lookback] = 신호 이전 구간
        lookback_window = df.iloc[signal_idx+1 : signal_idx+1+self.lookback_period]
        
        if len(lookback_window) < self.lookback_period:
            logger.warning(
                "insufficient_lookback_data",
                extra={
                    "required": self.lookback_period,
                    "available": len(lookback_window)
                }
            )
            return None
        
        swing_low_idx = lookback_window['low'].idxmin()
        swing_low = lookback_window.loc[swing_low_idx, 'low']
        swing_low_time = swing_low_idx
        
        swing_range = swing_high - swing_low
        
        swing_points = SwingPoints(
            swing_low=swing_low,
            swing_low_time=swing_low_time,
            swing_high=swing_high,
            swing_high_time=swing_high_time,
            swing_range=swing_range
        )
        
        logger.info(
            "swing_points_identified",
            extra={
                "swing_low": swing_low,
                "swing_high": swing_high,
                "swing_range": swing_range,
                "lookback_period": self.lookback_period
            }
        )
        
        return swing_points
    
    def calculate_fibonacci_levels(
        self,
        swing_points: SwingPoints
    ) -> FibonacciLevels:
        """
        피보나치 되돌림 레벨 계산
        
        되돌림 레벨 = SwingHigh - (SwingRange × 피보나치 비율)
        
        Args:
            swing_points: 스윙 포인트 데이터
        
        Returns:
            FibonacciLevels 객체
        """
        swing_high = swing_points.swing_high
        swing_low = swing_points.swing_low
        swing_range = swing_points.swing_range
        
        # 피보나치 레벨 계산
        fib_levels = FibonacciLevels(
            swing_points=swing_points,
            fib_0=swing_high,  # 0% = Swing High
            fib_236=swing_high - (swing_range * 0.236),
            fib_382=swing_high - (swing_range * 0.382),
            fib_500=swing_high - (swing_range * 0.5),
            fib_618=swing_high - (swing_range * 0.618),
            fib_786=swing_high - (swing_range * 0.786),
            fib_100=swing_low  # 100% = Swing Low
        )
        
        logger.info(
            "fibonacci_levels_calculated",
            extra={
                "swing_range": swing_range,
                "fib_382": fib_levels.fib_382,
                "fib_500": fib_levels.fib_500,
                "fib_618": fib_levels.fib_618
            }
        )
        
        return fib_levels
    
    def calculate_from_signal(
        self,
        df: pd.DataFrame,
        signal_time: datetime
    ) -> Optional[FibonacciLevels]:
        """
        신호 시점으로부터 스윙 포인트 찾고 피보나치 레벨 계산
        
        Args:
            df: 캔들 데이터
            signal_time: 신호 발생 시각
        
        Returns:
            FibonacciLevels 또는 None
        """
        # 스윙 포인트 찾기
        swing_points = self.find_swing_points(df, signal_time)
        
        if swing_points is None:
            return None
        
        # 피보나치 레벨 계산
        fib_levels = self.calculate_fibonacci_levels(swing_points)
        
        return fib_levels
    
    def check_price_at_level(
        self,
        current_price: float,
        fib_levels: FibonacciLevels,
        tolerance: float = 0.005  # 0.5% 허용 오차
    ) -> Optional[Tuple[str, float]]:
        """
        현재 가격이 피보나치 레벨 근처인지 확인
        
        Args:
            current_price: 현재 가격
            fib_levels: 피보나치 레벨
            tolerance: 허용 오차 (비율)
        
        Returns:
            (level_name, level_value) 또는 None
        """
        levels = {
            "0%": fib_levels.fib_0,
            "23.6%": fib_levels.fib_236,
            "38.2%": fib_levels.fib_382,
            "50%": fib_levels.fib_500,
            "61.8%": fib_levels.fib_618,
            "78.6%": fib_levels.fib_786,
            "100%": fib_levels.fib_100
        }
        
        for level_name, level_value in levels.items():
            # 허용 오차 범위 계산
            lower_bound = level_value * (1 - tolerance)
            upper_bound = level_value * (1 + tolerance)
            
            if lower_bound <= current_price <= upper_bound:
                return level_name, level_value
        
        return None
    
    def format_levels_for_display(
        self,
        fib_levels: FibonacciLevels
    ) -> str:
        """
        피보나치 레벨을 보기 좋게 포맷
        
        Returns:
            포맷팅된 문자열
        """
        lines = [
            "Fibonacci Retracement Levels:",
            f"  0%   (High): ₩{fib_levels.fib_0:,.0f}",
            f"  23.6%:       ₩{fib_levels.fib_236:,.0f}",
            f"  38.2%:       ₩{fib_levels.fib_382:,.0f}",
            f"  50.0%:       ₩{fib_levels.fib_500:,.0f}",
            f"  61.8%:       ₩{fib_levels.fib_618:,.0f}",
            f"  78.6%:       ₩{fib_levels.fib_786:,.0f}",
            f"  100% (Low):  ₩{fib_levels.fib_100:,.0f}",
            f"",
            f"Swing Range: ₩{fib_levels.swing_points.swing_range:,.0f}"
        ]
        
        return "\n".join(lines)

