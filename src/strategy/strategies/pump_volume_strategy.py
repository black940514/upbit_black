"""
Pump & Volume Breakout Strategy

N분 급등 + 거래량 전고점 돌파 신호 감지
"""
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import pandas as pd
from ..base_strategy import BaseStrategy, Signal, SignalType
from ...logging.json_logger import get_logger


logger = get_logger(__name__)


@dataclass
class PumpVolumeSignalData:
    """급등+거래량 신호 데이터"""
    signal_time: datetime
    pump_rate: float  # 급등률 (%)
    volume_now: float  # 현재 거래량
    volume_peak: float  # lookback 기간 최대 거래량
    volume_ratio: float  # vol_now / vol_peak
    price_now: float
    price_ago: float
    is_signal: bool
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "signal_time": self.signal_time.isoformat(),
            "pump_rate": round(self.pump_rate, 4),
            "volume_now": round(self.volume_now, 4),
            "volume_peak": round(self.volume_peak, 4),
            "volume_ratio": round(self.volume_ratio, 4),
            "price_now": round(self.price_now, 2),
            "price_ago": round(self.price_ago, 2),
            "is_signal": self.is_signal
        }


class PumpVolumeStrategy(BaseStrategy):
    """
    N분 급등 + 거래량 전고점 돌파 전략
    
    조건:
    1. pump = (close_now - close_N분전) / close_N분전 >= PUMP_THRESHOLD
    2. vol_now > max(vol in lookback V_LOOKBACK)
    
    두 조건을 모두 만족하면 신호 발생
    """
    
    def __init__(self, config: Dict[str, Any]):
        """
        Args:
            config: {
                'n_minutes': N분 급등 기준 (default: 5)
                'pump_threshold': 급등 임계값 (default: 0.02, 즉 2%)
                'volume_lookback': 거래량 비교 기간 (default: 60)
                'order_amount': 주문 금액 (default: 10000)
            }
        """
        super().__init__(config)
        
        self.n_minutes = config.get('n_minutes', 5)
        self.pump_threshold = config.get('pump_threshold', 0.02)  # 2%
        self.volume_lookback = config.get('volume_lookback', 60)
        self.order_amount = config.get('order_amount', 10000)
        
        # 최소 데이터 요구량
        self.min_data_required = max(self.n_minutes, self.volume_lookback) + 1
        
        logger.info(
            "pump_volume_strategy_initialized",
            extra={
                "n_minutes": self.n_minutes,
                "pump_threshold": self.pump_threshold,
                "volume_lookback": self.volume_lookback
            }
        )
    
    def calculate_pump_rate(
        self,
        df: pd.DataFrame,
        n_minutes: int
    ) -> Tuple[Optional[float], Optional[float], Optional[float]]:
        """
        급등률 계산
        
        Args:
            df: 캔들 데이터 (최신 -> 과거 순)
            n_minutes: N분 전 가격과 비교
        
        Returns:
            (pump_rate, price_now, price_ago) 또는 (None, None, None)
        """
        if len(df) < n_minutes + 1:
            return None, None, None
        
        # df는 최신 -> 과거 순서이므로
        # iloc[0]이 현재, iloc[n_minutes]가 N분 전
        price_now = df['close'].iloc[0]
        price_ago = df['close'].iloc[n_minutes]
        
        if price_ago == 0:
            return None, None, None
        
        pump_rate = (price_now - price_ago) / price_ago
        
        return pump_rate, price_now, price_ago
    
    def check_volume_breakout(
        self,
        df: pd.DataFrame,
        lookback: int
    ) -> Tuple[bool, Optional[float], Optional[float]]:
        """
        거래량 전고점 돌파 확인
        
        Args:
            df: 캔들 데이터 (최신 -> 과거 순)
            lookback: lookback 기간
        
        Returns:
            (is_breakout, volume_now, volume_peak)
        """
        if len(df) < lookback + 1:
            return False, None, None
        
        # 현재 거래량
        volume_now = df['volume'].iloc[0]
        
        # lookback 기간 최대 거래량 (현재 제외)
        volume_peak = df['volume'].iloc[1:lookback+1].max()
        
        is_breakout = volume_now > volume_peak
        
        return is_breakout, volume_now, volume_peak
    
    def analyze_signal(
        self,
        df: pd.DataFrame
    ) -> PumpVolumeSignalData:
        """
        신호 분석 및 계산
        
        Args:
            df: 캔들 데이터 (최신 -> 과거 순, DatetimeIndex)
        
        Returns:
            PumpVolumeSignalData 객체
        """
        signal_time = df.index[0]
        
        # 데이터 부족 체크
        if len(df) < self.min_data_required:
            logger.warning(
                "insufficient_data_for_signal",
                extra={
                    "required": self.min_data_required,
                    "available": len(df)
                }
            )
            return PumpVolumeSignalData(
                signal_time=signal_time,
                pump_rate=0.0,
                volume_now=0.0,
                volume_peak=0.0,
                volume_ratio=0.0,
                price_now=0.0,
                price_ago=0.0,
                is_signal=False
            )
        
        # 1. 급등률 계산
        pump_rate, price_now, price_ago = self.calculate_pump_rate(
            df, self.n_minutes
        )
        
        if pump_rate is None:
            return PumpVolumeSignalData(
                signal_time=signal_time,
                pump_rate=0.0,
                volume_now=0.0,
                volume_peak=0.0,
                volume_ratio=0.0,
                price_now=0.0,
                price_ago=0.0,
                is_signal=False
            )
        
        # 2. 거래량 돌파 확인
        is_volume_breakout, volume_now, volume_peak = self.check_volume_breakout(
            df, self.volume_lookback
        )
        
        if volume_now is None or volume_peak is None:
            return PumpVolumeSignalData(
                signal_time=signal_time,
                pump_rate=pump_rate,
                volume_now=0.0,
                volume_peak=0.0,
                volume_ratio=0.0,
                price_now=price_now,
                price_ago=price_ago,
                is_signal=False
            )
        
        # 3. 신호 판단
        is_pump = pump_rate >= self.pump_threshold
        is_signal = is_pump and is_volume_breakout
        
        volume_ratio = volume_now / volume_peak if volume_peak > 0 else 0.0
        
        signal_data = PumpVolumeSignalData(
            signal_time=signal_time,
            pump_rate=pump_rate,
            volume_now=volume_now,
            volume_peak=volume_peak,
            volume_ratio=volume_ratio,
            price_now=price_now,
            price_ago=price_ago,
            is_signal=is_signal
        )
        
        # 로깅
        if is_signal:
            logger.info(
                "pump_volume_signal_detected",
                extra={
                    **signal_data.to_dict(),
                    "pump_threshold": self.pump_threshold,
                    "n_minutes": self.n_minutes
                }
            )
        else:
            # 조건별 상세 로깅
            reason = []
            if not is_pump:
                reason.append(f"pump={pump_rate:.4f} < threshold={self.pump_threshold}")
            if not is_volume_breakout:
                reason.append(f"vol={volume_now:.2f} <= peak={volume_peak:.2f}")
            
            logger.debug(
                "pump_volume_no_signal",
                extra={
                    **signal_data.to_dict(),
                    "reason": ", ".join(reason)
                }
            )
        
        return signal_data
    
    def generate_signal(
        self,
        ticker: str,
        current_price: float,
        historical_data: pd.DataFrame,
        **kwargs
    ) -> Signal:
        """
        신호 생성 (BaseStrategy 인터페이스 구현)
        
        Args:
            ticker: 종목 코드
            current_price: 현재 가격
            historical_data: 캔들 데이터 (최신 -> 과거 순)
            **kwargs: 추가 파라미터
        
        Returns:
            Signal 객체
        """
        # 신호 분석
        signal_data = self.analyze_signal(historical_data)
        
        # 신호 발생 시 BUY, 아니면 HOLD
        if signal_data.is_signal:
            return Signal(
                signal_type=SignalType.BUY,
                ticker=ticker,
                price=current_price,
                amount=self.order_amount,
                reason=(
                    f"Pump+Volume: {signal_data.pump_rate*100:.2f}% in {self.n_minutes}min, "
                    f"Vol {signal_data.volume_ratio:.2f}x peak"
                )
            )
        else:
            return Signal(
                signal_type=SignalType.HOLD,
                ticker=ticker,
                price=current_price,
                reason="No pump+volume signal"
            )
    
    def get_signal_details(
        self,
        df: pd.DataFrame
    ) -> Dict[str, Any]:
        """
        신호 상세 정보 반환 (디버깅/모니터링용)
        
        Args:
            df: 캔들 데이터
        
        Returns:
            신호 상세 정보 딕셔너리
        """
        signal_data = self.analyze_signal(df)
        
        return {
            "signal_data": signal_data.to_dict(),
            "config": {
                "n_minutes": self.n_minutes,
                "pump_threshold": self.pump_threshold,
                "volume_lookback": self.volume_lookback
            }
        }


class PumpVolumeMonitor:
    """
    급등+거래량 신호 모니터링 클래스
    
    CandleFetcher와 함께 사용하여 실시간으로 신호 감지
    """
    
    def __init__(
        self,
        strategy: PumpVolumeStrategy,
        ticker: str
    ):
        """
        Args:
            strategy: PumpVolumeStrategy 인스턴스
            ticker: 모니터링할 종목
        """
        self.strategy = strategy
        self.ticker = ticker
        self.signal_history = []
        
        logger.info(
            "pump_volume_monitor_initialized",
            extra={"ticker": ticker}
        )
    
    def check_signal(
        self,
        df: pd.DataFrame
    ) -> Optional[PumpVolumeSignalData]:
        """
        현재 데이터에서 신호 체크
        
        Args:
            df: 캔들 데이터
        
        Returns:
            신호 발생시 PumpVolumeSignalData, 아니면 None
        """
        signal_data = self.strategy.analyze_signal(df)
        
        if signal_data.is_signal:
            self.signal_history.append(signal_data)
            
            # 드라이런 로그 (실제 주문하지 않음)
            logger.info(
                "dry_run_pump_volume_signal",
                extra={
                    "ticker": self.ticker,
                    "action": "DRY_RUN_BUY",
                    **signal_data.to_dict()
                }
            )
            
            return signal_data
        
        return None
    
    def get_signal_history(self) -> list:
        """신호 히스토리 반환"""
        return [s.to_dict() for s in self.signal_history]
    
    def clear_history(self) -> None:
        """히스토리 초기화"""
        self.signal_history.clear()

