"""
Entry Trigger Detector

피보나치 레벨 도달 및 반등 확인 후 entry trigger 발생
"""
from typing import Dict, Any, Optional, List, Tuple
from dataclasses import dataclass
from datetime import datetime
import pandas as pd
from ..analysis.fibonacci_calculator import FibonacciLevels
from ..storage.database import Database
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


@dataclass
class LevelTouch:
    """레벨 도달 정보"""
    level_name: str  # '382', '500', '618'
    level_value: float
    touch_price: float
    touch_time: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "level_name": self.level_name,
            "level_value": self.level_value,
            "touch_price": self.touch_price,
            "touch_time": self.touch_time.isoformat()
        }


@dataclass
class EntryTriggerEvent:
    """Entry trigger 이벤트"""
    run_id: str
    ticker: str
    level_name: str
    level_value: float
    touch_time: datetime
    trigger_time: datetime
    bounce_candle_open: float
    bounce_candle_close: float
    bounce_percentage: float
    
    def to_dict(self) -> Dict[str, Any]:
        """딕셔너리로 변환"""
        return {
            "run_id": self.run_id,
            "ticker": self.ticker,
            "level_name": self.level_name,
            "level_value": self.level_value,
            "touch_time": self.touch_time.isoformat(),
            "trigger_time": self.trigger_time.isoformat(),
            "bounce_candle_open": self.bounce_candle_open,
            "bounce_candle_close": self.bounce_candle_close,
            "bounce_percentage": self.bounce_percentage
        }


class TriggerDetector:
    """
    피보나치 레벨 되돌림 + 반등 확인 트리거 감지기
    
    동작:
    1. 가격이 피보나치 레벨(38.2%, 50%, 61.8%)에 도달 감지
    2. 도달 후 다음 확정 1분봉이 양봉(종가>시가)인지 확인
    3. 양봉이면 entry_trigger = True
    4. 각 레벨별 1회만 트리거 (DB에 상태 저장)
    5. 프로그램 재시작 후에도 중복 방지
    """
    
    def __init__(
        self,
        run_id: str,
        ticker: str,
        fib_levels: FibonacciLevels,
        db: Database,
        tolerance: float = 0.01  # 레벨 도달 허용 오차 (1%)
    ):
        """
        Args:
            run_id: FibonacciLevel의 run_id
            ticker: 종목 코드
            fib_levels: 피보나치 레벨 데이터
            db: Database 인스턴스
            tolerance: 레벨 도달 허용 오차 (비율)
        """
        self.run_id = run_id
        self.ticker = ticker
        self.fib_levels = fib_levels
        self.db = db
        self.tolerance = tolerance
        
        # 모니터링할 레벨 정의
        self.monitored_levels = {
            '382': fib_levels.fib_382,
            '500': fib_levels.fib_500,
            '618': fib_levels.fib_618
        }
        
        # Entry trigger 초기화 (DB에 없으면 생성)
        self.db.init_entry_triggers(
            run_id=run_id,
            ticker=ticker,
            fib_levels=list(self.monitored_levels.keys())
        )
        
        # 레벨 도달 상태 (메모리 캐시)
        self.level_touch_status: Dict[str, Optional[LevelTouch]] = {
            level: None for level in self.monitored_levels.keys()
        }
        
        logger.info(
            "trigger_detector_initialized",
            extra={
                "run_id": run_id,
                "ticker": ticker,
                "levels": list(self.monitored_levels.keys()),
                "tolerance": tolerance
            }
        )
    
    def check_level_touch(
        self,
        current_candle: pd.Series
    ) -> List[LevelTouch]:
        """
        현재 캔들이 피보나치 레벨에 도달했는지 확인
        
        Args:
            current_candle: 현재 캔들 (Series with 'low', 'high', etc.)
        
        Returns:
            도달한 레벨들의 LevelTouch 리스트
        """
        touched_levels = []
        
        candle_low = current_candle['low']
        candle_high = current_candle['high']
        candle_time = current_candle.name  # DatetimeIndex
        
        for level_name, level_value in self.monitored_levels.items():
            # 이미 트리거된 레벨은 스킵
            if self.db.is_level_triggered(self.run_id, level_name):
                continue
            
            # 이미 도달 감지된 레벨은 스킵
            if self.level_touch_status[level_name] is not None:
                continue
            
            # 레벨 도달 확인 (캔들의 low-high 범위가 레벨을 터치)
            lower_bound = level_value * (1 - self.tolerance)
            upper_bound = level_value * (1 + self.tolerance)
            
            # 캔들이 레벨 범위와 겹치는지 확인
            if candle_low <= upper_bound and candle_high >= lower_bound:
                # 도달!
                touch_price = (candle_low + candle_high) / 2  # 중간값 사용
                
                level_touch = LevelTouch(
                    level_name=level_name,
                    level_value=level_value,
                    touch_price=touch_price,
                    touch_time=candle_time
                )
                
                # 메모리에 저장
                self.level_touch_status[level_name] = level_touch
                touched_levels.append(level_touch)
                
                logger.info(
                    "fibonacci_level_touched",
                    extra={
                        "run_id": self.run_id,
                        "ticker": self.ticker,
                        "level": level_name,
                        "level_value": level_value,
                        "touch_price": touch_price,
                        "touch_time": candle_time.isoformat()
                    }
                )
        
        return touched_levels
    
    def check_bounce_confirmation(
        self,
        next_candle: pd.Series
    ) -> List[EntryTriggerEvent]:
        """
        다음 캔들이 양봉인지 확인하여 반등 확인
        
        Args:
            next_candle: 다음 확정 캔들 (Series with 'open', 'close', etc.)
        
        Returns:
            트리거된 EntryTriggerEvent 리스트
        """
        triggered_events = []
        
        candle_open = next_candle['open']
        candle_close = next_candle['close']
        candle_time = next_candle.name
        
        # 양봉인지 확인
        is_bullish = candle_close > candle_open
        
        if not is_bullish:
            return []
        
        bounce_percentage = ((candle_close - candle_open) / candle_open) * 100
        
        # 도달한 레벨들을 확인
        for level_name, level_touch in self.level_touch_status.items():
            if level_touch is None:
                continue
            
            # 이미 트리거된 레벨은 스킵
            if self.db.is_level_triggered(self.run_id, level_name):
                continue
            
            # Entry trigger 발생!
            event = EntryTriggerEvent(
                run_id=self.run_id,
                ticker=self.ticker,
                level_name=level_name,
                level_value=level_touch.level_value,
                touch_time=level_touch.touch_time,
                trigger_time=candle_time,
                bounce_candle_open=candle_open,
                bounce_candle_close=candle_close,
                bounce_percentage=bounce_percentage
            )
            
            # DB에 저장
            updated = self.db.update_entry_trigger(
                run_id=self.run_id,
                fib_level=level_name,
                trigger_time=candle_time,
                touch_price=level_touch.touch_price,
                touch_time=level_touch.touch_time,
                bounce_candle_open=candle_open,
                bounce_candle_close=candle_close
            )
            
            if updated:
                triggered_events.append(event)
                
                # 메모리 캐시 초기화 (이미 트리거됨)
                self.level_touch_status[level_name] = None
                
                logger.info(
                    "entry_trigger_activated",
                    extra={
                        **event.to_dict(),
                        "saved_to_db": True
                    }
                )
        
        return triggered_events
    
    def process_candle_stream(
        self,
        df: pd.DataFrame,
        current_idx: int = 0
    ) -> List[EntryTriggerEvent]:
        """
        캔들 스트림 처리 (레벨 도달 확인 + 반등 확인)
        
        Args:
            df: 캔들 데이터 (최신 -> 과거 순)
            current_idx: 현재 캔들 인덱스 (0 = 최신)
        
        Returns:
            발생한 EntryTriggerEvent 리스트
        """
        if len(df) < current_idx + 2:
            return []
        
        current_candle = df.iloc[current_idx]
        next_candle = df.iloc[current_idx + 1] if current_idx + 1 < len(df) else None
        
        triggered_events = []
        
        # 1. 현재 캔들에서 레벨 도달 확인
        touched_levels = self.check_level_touch(current_candle)
        
        # 2. 다음 캔들이 있고, 도달한 레벨이 있으면 반등 확인
        if next_candle is not None and any(self.level_touch_status.values()):
            events = self.check_bounce_confirmation(next_candle)
            triggered_events.extend(events)
        
        return triggered_events
    
    def get_trigger_status(self) -> Dict[str, Dict[str, Any]]:
        """
        현재 트리거 상태 조회
        
        Returns:
            레벨별 상태 딕셔너리
        """
        status = {}
        
        for level_name in self.monitored_levels.keys():
            is_triggered = self.db.is_level_triggered(self.run_id, level_name)
            touch = self.level_touch_status.get(level_name)
            
            status[level_name] = {
                "is_triggered": is_triggered,
                "is_touched": touch is not None,
                "touch_info": touch.to_dict() if touch else None
            }
        
        return status
    
    def get_untriggered_levels(self) -> List[str]:
        """아직 트리거되지 않은 레벨 리스트 반환"""
        untriggered = []
        
        for level_name in self.monitored_levels.keys():
            if not self.db.is_level_triggered(self.run_id, level_name):
                untriggered.append(level_name)
        
        return untriggered


def format_trigger_event(event: EntryTriggerEvent) -> str:
    """Entry trigger 이벤트를 보기 좋게 포맷"""
    lines = [
        "="*80,
        "🎯 ENTRY TRIGGER ACTIVATED! 🎯",
        "="*80,
        f"Run ID:         {event.run_id}",
        f"Ticker:         {event.ticker}",
        f"Fibonacci:      {event.level_name}% level",
        f"Level Value:    ₩{event.level_value:,.0f}",
        f"",
        f"Touch Time:     {event.touch_time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Trigger Time:   {event.trigger_time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"",
        f"Bounce Candle:",
        f"  Open:         ₩{event.bounce_candle_open:,.0f}",
        f"  Close:        ₩{event.bounce_candle_close:,.0f}",
        f"  Gain:         +{event.bounce_percentage:.2f}%",
        f"",
        f"📝 DRY RUN - No actual order placed",
        "="*80
    ]
    
    return "\n".join(lines)

