"""Database manager supporting SQLite and MySQL"""
from typing import List, Optional, Dict, Any
from datetime import datetime
import os
import json
from pathlib import Path

from sqlalchemy import create_engine, desc
from sqlalchemy.orm import sessionmaker, Session

from .models import (
    Base,
    Trade,
    Position,
    SystemState,
    FibonacciLevel,
    EntryTrigger,
    EntryOrder,
    SafetyState,
    ExitOrder,
    DailyPnL,
    RiskEvent,
)


class Database:
    """Database manager"""

    def __init__(self, db_url: Optional[str] = None):
        """
        db_url 우선순위:
        1) 인자로 전달된 db_url
        2) 환경변수 DATABASE_URL
        3) 기본값: sqlite:///data/trading.db
        """
        if db_url is None:
            db_url = os.getenv("DATABASE_URL", "sqlite:///data/trading.db")

        self.db_url = db_url

        if self.db_url.startswith("sqlite:///"):
            # SQLite 파일 경로 생성
            db_path = self.db_url.replace("sqlite:///", "")
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
            self.engine = create_engine(self.db_url, echo=False)
        elif self.db_url.startswith("mysql"):
            # MySQL 커넥션 풀 설정
            self.engine = create_engine(
                self.db_url,
                echo=False,
                pool_size=10,
                max_overflow=20,
                pool_timeout=30,
                pool_recycle=3600,
            )
        else:
            # 그 외 URL은 그대로 시도
            self.engine = create_engine(self.db_url, echo=False)

        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine)

    def get_session(self) -> Session:
        """Get database session"""
        return self.SessionLocal()
    
    def add_trade(
        self,
        ticker: str,
        signal_type: str,
        price: float,
        amount: Optional[float] = None,
        strategy: Optional[str] = None,
        reason: Optional[str] = None,
        status: str = "pending",
        mode: str = "dry_run",
        order_result: Optional[Dict[str, Any]] = None
    ) -> Trade:
        """Add trade record"""
        session = self.get_session()
        try:
            trade = Trade(
                ticker=ticker,
                signal_type=signal_type,
                price=price,
                amount=amount,
                strategy=strategy,
                reason=reason,
                status=status,
                mode=mode,
                order_result=json.dumps(order_result) if order_result else None
            )
            session.add(trade)
            session.commit()
            session.refresh(trade)
            return trade
        finally:
            session.close()
    
    def get_trades(
        self, 
        ticker: Optional[str] = None, 
        limit: int = 100
    ) -> List[Trade]:
        """Get trade history"""
        session = self.get_session()
        try:
            query = session.query(Trade)
            if ticker:
                query = query.filter(Trade.ticker == ticker)
            return query.order_by(desc(Trade.timestamp)).limit(limit).all()
        finally:
            session.close()
    
    def update_position(
        self,
        ticker: str,
        amount: float,
        avg_buy_price: float,
        current_price: float
    ) -> Position:
        """Update or create position"""
        session = self.get_session()
        try:
            position = session.query(Position).filter(Position.ticker == ticker).first()
            
            if position:
                position.amount = amount
                position.avg_buy_price = avg_buy_price
                position.current_price = current_price
                position.updated_at = datetime.utcnow()
            else:
                position = Position(
                    ticker=ticker,
                    amount=amount,
                    avg_buy_price=avg_buy_price,
                    current_price=current_price
                )
                session.add(position)
            
            session.commit()
            session.refresh(position)
            return position
        finally:
            session.close()
    
    def get_positions(self) -> List[Position]:
        """Get all positions"""
        session = self.get_session()
        try:
            return session.query(Position).filter(Position.amount > 0).all()
        finally:
            session.close()
    
    def get_position(self, ticker: str) -> Optional[Position]:
        """Get position for specific ticker"""
        session = self.get_session()
        try:
            return session.query(Position).filter(Position.ticker == ticker).first()
        finally:
            session.close()
    
    def set_system_state(self, key: str, value: str) -> SystemState:
        """Set system state"""
        session = self.get_session()
        try:
            state = session.query(SystemState).filter(SystemState.key == key).first()
            
            if state:
                state.value = value
                state.updated_at = datetime.utcnow()
            else:
                state = SystemState(key=key, value=value)
                session.add(state)
            
            session.commit()
            session.refresh(state)
            return state
        finally:
            session.close()
    
    def get_system_state(self, key: str) -> Optional[str]:
        """Get system state"""
        session = self.get_session()
        try:
            state = session.query(SystemState).filter(SystemState.key == key).first()
            return state.value if state else None
        finally:
            session.close()
    
    def add_fibonacci_level(
        self,
        run_id: str,
        ticker: str,
        signal_time: datetime,
        swing_low: float,
        swing_high: float,
        swing_range: float,
        fib_0: float,
        fib_382: float,
        fib_500: float,
        fib_618: float,
        fib_100: float,
        lookback_period: int
    ) -> Optional[FibonacciLevel]:
        """
        Add fibonacci level record
        
        Args:
            run_id: 신호별 고유 ID (중복 방지용)
            ticker: 종목 코드
            signal_time: 신호 발생 시각
            swing_low: 스윙 로우
            swing_high: 스윙 하이
            swing_range: 스윙 범위
            fib_0: 0% 레벨 (swing_high)
            fib_382: 38.2% 레벨
            fib_500: 50% 레벨
            fib_618: 61.8% 레벨
            fib_100: 100% 레벨 (swing_low)
            lookback_period: SwingLow를 찾은 기간
        
        Returns:
            FibonacciLevel 또는 None (중복시)
        """
        session = self.get_session()
        try:
            # 중복 체크
            existing = session.query(FibonacciLevel).filter(
                FibonacciLevel.run_id == run_id
            ).first()
            
            if existing:
                # 이미 존재하면 None 반환 (중복 방지)
                return None
            
            # 새 레코드 생성
            fib_level = FibonacciLevel(
                run_id=run_id,
                ticker=ticker,
                signal_time=signal_time,
                swing_low=swing_low,
                swing_high=swing_high,
                swing_range=swing_range,
                fib_0=fib_0,
                fib_382=fib_382,
                fib_500=fib_500,
                fib_618=fib_618,
                fib_100=fib_100,
                lookback_period=lookback_period
            )
            
            session.add(fib_level)
            session.commit()
            session.refresh(fib_level)
            
            return fib_level
        finally:
            session.close()
    
    def get_fibonacci_levels(
        self,
        ticker: Optional[str] = None,
        run_id: Optional[str] = None,
        limit: int = 100
    ) -> List[FibonacciLevel]:
        """
        Get fibonacci level records
        
        Args:
            ticker: 종목 필터
            run_id: run_id 필터
            limit: 최대 개수
        
        Returns:
            FibonacciLevel 리스트
        """
        session = self.get_session()
        try:
            query = session.query(FibonacciLevel)
            
            if ticker:
                query = query.filter(FibonacciLevel.ticker == ticker)
            
            if run_id:
                query = query.filter(FibonacciLevel.run_id == run_id)
            
            return query.order_by(desc(FibonacciLevel.signal_time)).limit(limit).all()
        finally:
            session.close()
    
    def get_fibonacci_by_run_id(self, run_id: str) -> Optional[FibonacciLevel]:
        """
        Get fibonacci level by run_id
        
        Args:
            run_id: 신호 고유 ID
        
        Returns:
            FibonacciLevel 또는 None
        """
        session = self.get_session()
        try:
            return session.query(FibonacciLevel).filter(
                FibonacciLevel.run_id == run_id
            ).first()
        finally:
            session.close()
    
    def init_entry_triggers(
        self,
        run_id: str,
        ticker: str,
        fib_levels: List[str] = ['382', '500', '618']
    ) -> List[EntryTrigger]:
        """
        Initialize entry trigger records for fibonacci levels
        
        Args:
            run_id: FibonacciLevel의 run_id
            ticker: 종목 코드
            fib_levels: 모니터링할 피보나치 레벨 리스트
        
        Returns:
            생성된 EntryTrigger 리스트
        """
        session = self.get_session()
        try:
            triggers = []
            
            for level in fib_levels:
                # 이미 존재하는지 확인
                existing = session.query(EntryTrigger).filter(
                    EntryTrigger.run_id == run_id,
                    EntryTrigger.fib_level == level
                ).first()
                
                if not existing:
                    trigger = EntryTrigger(
                        run_id=run_id,
                        ticker=ticker,
                        fib_level=level,
                        is_triggered=0
                    )
                    session.add(trigger)
                    triggers.append(trigger)
            
            session.commit()
            
            # Refresh all
            for trigger in triggers:
                session.refresh(trigger)
            
            return triggers
        finally:
            session.close()
    
    def update_entry_trigger(
        self,
        run_id: str,
        fib_level: str,
        trigger_time: datetime,
        touch_price: float,
        touch_time: datetime,
        bounce_candle_open: float,
        bounce_candle_close: float
    ) -> Optional[EntryTrigger]:
        """
        Update entry trigger when triggered
        
        Args:
            run_id: FibonacciLevel의 run_id
            fib_level: 피보나치 레벨 ('382', '500', '618')
            trigger_time: 트리거 발생 시각
            touch_price: 레벨 도달 가격
            touch_time: 레벨 도달 시각
            bounce_candle_open: 반등 캔들 시가
            bounce_candle_close: 반등 캔들 종가
        
        Returns:
            업데이트된 EntryTrigger 또는 None
        """
        session = self.get_session()
        try:
            trigger = session.query(EntryTrigger).filter(
                EntryTrigger.run_id == run_id,
                EntryTrigger.fib_level == fib_level
            ).first()
            
            if not trigger:
                return None
            
            # 이미 트리거된 경우 업데이트하지 않음
            if trigger.is_triggered:
                return None
            
            # 업데이트
            trigger.is_triggered = 1
            trigger.trigger_time = trigger_time
            trigger.touch_price = touch_price
            trigger.touch_time = touch_time
            trigger.bounce_candle_open = bounce_candle_open
            trigger.bounce_candle_close = bounce_candle_close
            
            session.commit()
            session.refresh(trigger)
            
            return trigger
        finally:
            session.close()
    
    def get_entry_triggers(
        self,
        run_id: Optional[str] = None,
        ticker: Optional[str] = None,
        fib_level: Optional[str] = None,
        is_triggered: Optional[bool] = None
    ) -> List[EntryTrigger]:
        """
        Get entry trigger records
        
        Args:
            run_id: run_id 필터
            ticker: 종목 필터
            fib_level: 레벨 필터
            is_triggered: 트리거 상태 필터
        
        Returns:
            EntryTrigger 리스트
        """
        session = self.get_session()
        try:
            query = session.query(EntryTrigger)
            
            if run_id:
                query = query.filter(EntryTrigger.run_id == run_id)
            
            if ticker:
                query = query.filter(EntryTrigger.ticker == ticker)
            
            if fib_level:
                query = query.filter(EntryTrigger.fib_level == fib_level)
            
            if is_triggered is not None:
                query = query.filter(EntryTrigger.is_triggered == (1 if is_triggered else 0))
            
            return query.all()
        finally:
            session.close()
    
    def is_level_triggered(self, run_id: str, fib_level: str) -> bool:
        """
        Check if a fibonacci level has been triggered
        
        Args:
            run_id: FibonacciLevel의 run_id
            fib_level: 피보나치 레벨
        
        Returns:
            True if already triggered, False otherwise
        """
        session = self.get_session()
        try:
            trigger = session.query(EntryTrigger).filter(
                EntryTrigger.run_id == run_id,
                EntryTrigger.fib_level == fib_level
            ).first()
            
            return trigger.is_triggered == 1 if trigger else False
        finally:
            session.close()
    
    # ===== Entry Order Management =====
    
    def create_entry_order(
        self,
        run_id: str,
        ticker: str,
        fib_level: str,
        order_type: str,
        side: str,
        price: Optional[float],
        volume: Optional[float],
        amount: float
    ) -> EntryOrder:
        """
        Create entry order record
        
        Args:
            run_id: FibonacciLevel의 run_id
            ticker: 종목 코드
            fib_level: 피보나치 레벨
            order_type: 'limit' or 'market'
            side: 'bid' or 'ask'
            price: 주문 가격 (limit order)
            volume: 주문 수량
            amount: 주문 금액
        
        Returns:
            생성된 EntryOrder
        """
        session = self.get_session()
        try:
            order = EntryOrder(
                run_id=run_id,
                ticker=ticker,
                fib_level=fib_level,
                order_type=order_type,
                side=side,
                price=price,
                volume=volume,
                amount=amount,
                state='pending'
            )
            
            session.add(order)
            session.commit()
            session.refresh(order)
            
            return order
        finally:
            session.close()
    
    def update_order_submitted(
        self,
        order_id: int,
        order_uuid: str,
        submitted_at: datetime
    ) -> Optional[EntryOrder]:
        """Update order as submitted"""
        session = self.get_session()
        try:
            order = session.query(EntryOrder).filter(EntryOrder.id == order_id).first()
            
            if order:
                order.order_uuid = order_uuid
                order.state = 'submitted'
                order.submitted_at = submitted_at
                
                session.commit()
                session.refresh(order)
            
            return order
        finally:
            session.close()
    
    def update_order_filled(
        self,
        order_uuid: str,
        filled_volume: float,
        avg_price: float,
        upbit_state: str
    ) -> Optional[EntryOrder]:
        """Update order as filled"""
        session = self.get_session()
        try:
            order = session.query(EntryOrder).filter(EntryOrder.order_uuid == order_uuid).first()
            
            if order:
                order.filled_volume = filled_volume
                order.avg_price = avg_price
                order.upbit_state = upbit_state
                
                if upbit_state == 'done':
                    order.state = 'filled'
                    order.filled_at = datetime.utcnow()
                
                session.commit()
                session.refresh(order)
            
            return order
        finally:
            session.close()
    
    def update_order_cancelled(
        self,
        order_uuid: str,
        reason: str
    ) -> Optional[EntryOrder]:
        """Update order as cancelled"""
        session = self.get_session()
        try:
            order = session.query(EntryOrder).filter(EntryOrder.order_uuid == order_uuid).first()
            
            if order:
                order.state = 'cancelled'
                order.cancelled_at = datetime.utcnow()
                order.error_message = reason
                
                session.commit()
                session.refresh(order)
            
            return order
        finally:
            session.close()
    
    def update_order_failed(
        self,
        order_id: int,
        error_message: str
    ) -> Optional[EntryOrder]:
        """Update order as failed"""
        session = self.get_session()
        try:
            order = session.query(EntryOrder).filter(EntryOrder.id == order_id).first()
            
            if order:
                order.state = 'failed'
                order.error_message = error_message
                
                session.commit()
                session.refresh(order)
            
            return order
        finally:
            session.close()
    
    def get_entry_orders(
        self,
        run_id: Optional[str] = None,
        fib_level: Optional[str] = None,
        state: Optional[str] = None
    ) -> List[EntryOrder]:
        """Get entry orders"""
        session = self.get_session()
        try:
            query = session.query(EntryOrder)
            
            if run_id:
                query = query.filter(EntryOrder.run_id == run_id)
            
            if fib_level:
                query = query.filter(EntryOrder.fib_level == fib_level)
            
            if state:
                query = query.filter(EntryOrder.state == state)
            
            return query.order_by(desc(EntryOrder.created_at)).all()
        finally:
            session.close()
    
    def has_order_for_level(self, run_id: str, fib_level: str) -> bool:
        """Check if order already exists for this level"""
        session = self.get_session()
        try:
            order = session.query(EntryOrder).filter(
                EntryOrder.run_id == run_id,
                EntryOrder.fib_level == fib_level,
                EntryOrder.state.in_(['pending', 'submitted', 'filled'])
            ).first()
            
            return order is not None
        finally:
            session.close()
    
    # ===== Safety State Management =====
    
    def set_safety_state(
        self,
        key: str,
        value: str,
        reason: Optional[str] = None
    ) -> SafetyState:
        """Set safety state"""
        session = self.get_session()
        try:
            state = session.query(SafetyState).filter(SafetyState.key == key).first()
            
            if state:
                state.value = value
                state.reason = reason
                if value == 'active':
                    state.activated_at = datetime.utcnow()
            else:
                state = SafetyState(
                    key=key,
                    value=value,
                    reason=reason,
                    activated_at=datetime.utcnow() if value == 'active' else None
                )
                session.add(state)
            
            session.commit()
            session.refresh(state)
            
            return state
        finally:
            session.close()
    
    def get_safety_state(self, key: str) -> Optional[str]:
        """Get safety state value"""
        session = self.get_session()
        try:
            state = session.query(SafetyState).filter(SafetyState.key == key).first()
            return state.value if state else None
        finally:
            session.close()
    
    def is_safe_mode_active(self) -> bool:
        """Check if safe mode is active"""
        return self.get_safety_state('safe_mode') == 'active'
    
    def is_kill_switch_active(self) -> bool:
        """Check if kill switch is active"""
        return self.get_safety_state('kill_switch') == 'active'
    
    # ===== Position Management =====
    
    def get_active_positions(self) -> List[Position]:
        """Get all active positions"""
        session = self.get_session()
        try:
            return session.query(Position).filter(
                Position.is_active == 1,
                Position.amount > 0
            ).all()
        finally:
            session.close()
    
    def get_position_by_id(self, position_id: int) -> Optional[Position]:
        """Get position by ID"""
        session = self.get_session()
        try:
            return session.query(Position).filter(Position.id == position_id).first()
        finally:
            session.close()
    
    def update_position_with_swing(
        self,
        ticker: str,
        amount: float,
        avg_buy_price: float,
        current_price: float,
        swing_low: Optional[float] = None,
        swing_high: Optional[float] = None
    ) -> Position:
        """Update position with swing levels"""
        session = self.get_session()
        try:
            position = session.query(Position).filter(Position.ticker == ticker).first()
            
            if position:
                position.amount = amount
                position.avg_buy_price = avg_buy_price
                position.current_price = current_price
                if swing_low is not None:
                    position.swing_low = swing_low
                if swing_high is not None:
                    position.swing_high = swing_high
                if not position.peak_price or current_price > position.peak_price:
                    position.peak_price = current_price
                position.is_active = 1
                position.updated_at = datetime.utcnow()
            else:
                position = Position(
                    ticker=ticker,
                    amount=amount,
                    avg_buy_price=avg_buy_price,
                    current_price=current_price,
                    swing_low=swing_low,
                    swing_high=swing_high,
                    peak_price=current_price,
                    is_active=1
                )
                session.add(position)
            
            session.commit()
            session.refresh(position)
            return position
        finally:
            session.close()
    
    def update_position_peak(self, position_id: int, peak_price: float) -> Optional[Position]:
        """Update position peak price"""
        session = self.get_session()
        try:
            position = session.query(Position).filter(Position.id == position_id).first()
            
            if position:
                position.peak_price = peak_price
                position.updated_at = datetime.utcnow()
                session.commit()
                session.refresh(position)
            
            return position
        finally:
            session.close()
    
    def update_position_current_price(self, position_id: int, current_price: float) -> Optional[Position]:
        """Update position current price"""
        session = self.get_session()
        try:
            position = session.query(Position).filter(Position.id == position_id).first()
            
            if position:
                position.current_price = current_price
                position.updated_at = datetime.utcnow()
                session.commit()
                session.refresh(position)
            
            return position
        finally:
            session.close()
    
    def close_position(self, position_id: int) -> Optional[Position]:
        """Close a position"""
        session = self.get_session()
        try:
            position = session.query(Position).filter(Position.id == position_id).first()
            
            if position:
                position.is_active = 0
                position.closed_at = datetime.utcnow()
                position.updated_at = datetime.utcnow()
                session.commit()
                session.refresh(position)
            
            return position
        finally:
            session.close()
    
    # ===== Exit Order Management =====
    
    def add_exit_order(
        self,
        position_id: int,
        ticker: str,
        signal_type: str,
        order_uuid: Optional[str],
        amount: float,
        exit_price: float,
        reason: str
    ) -> ExitOrder:
        """Add exit order record"""
        session = self.get_session()
        try:
            exit_order = ExitOrder(
                position_id=position_id,
                ticker=ticker,
                signal_type=signal_type,
                order_uuid=order_uuid,
                amount=amount,
                exit_price=exit_price,
                reason=reason,
                state='pending'
            )
            
            session.add(exit_order)
            session.commit()
            session.refresh(exit_order)
            
            return exit_order
        finally:
            session.close()
    
    def has_exit_order(self, position_id: int) -> bool:
        """Check if exit order exists for position"""
        session = self.get_session()
        try:
            order = session.query(ExitOrder).filter(
                ExitOrder.position_id == position_id,
                ExitOrder.state.in_(['pending', 'submitted', 'filled'])
            ).first()
            
            return order is not None
        finally:
            session.close()
    
    def update_exit_order_submitted(
        self,
        order_id: int,
        order_uuid: str
    ) -> Optional[ExitOrder]:
        """Update exit order as submitted"""
        session = self.get_session()
        try:
            order = session.query(ExitOrder).filter(ExitOrder.id == order_id).first()
            
            if order:
                order.order_uuid = order_uuid
                order.state = 'submitted'
                order.submitted_at = datetime.utcnow()
                session.commit()
                session.refresh(order)
            
            return order
        finally:
            session.close()
    
    def update_exit_order_filled(
        self,
        order_uuid: str,
        filled_volume: float,
        avg_price: float
    ) -> Optional[ExitOrder]:
        """Update exit order as filled"""
        session = self.get_session()
        try:
            order = session.query(ExitOrder).filter(ExitOrder.order_uuid == order_uuid).first()
            
            if order:
                order.state = 'filled'
                order.filled_volume = filled_volume
                order.avg_price = avg_price
                order.filled_at = datetime.utcnow()
                session.commit()
                session.refresh(order)
            
            return order
        finally:
            session.close()
    
    def update_exit_order_cancelled(
        self,
        order_uuid: str,
        error_message: str
    ) -> Optional[ExitOrder]:
        """Update exit order as cancelled"""
        session = self.get_session()
        try:
            order = session.query(ExitOrder).filter(ExitOrder.order_uuid == order_uuid).first()
            
            if order:
                order.state = 'cancelled'
                order.error_message = error_message
                order.cancelled_at = datetime.utcnow()
                session.commit()
                session.refresh(order)
            
            return order
        finally:
            session.close()
    
    def get_unfilled_exit_orders(self) -> List[ExitOrder]:
        """Get unfilled exit orders"""
        session = self.get_session()
        try:
            return session.query(ExitOrder).filter(
                ExitOrder.state == 'submitted',
                ExitOrder.order_uuid.isnot(None)
            ).all()
        finally:
            session.close()
    
    # ===== Daily PnL Management =====
    
    def get_or_create_daily_pnl(self, date: str, ticker: Optional[str]) -> DailyPnL:
        """Get or create daily PnL record"""
        session = self.get_session()
        try:
            pnl = session.query(DailyPnL).filter(
                DailyPnL.date == date,
                DailyPnL.ticker == ticker
            ).first()
            
            if not pnl:
                pnl = DailyPnL(
                    date=date,
                    ticker=ticker,
                    realized_pnl=0.0,
                    unrealized_pnl=0.0,
                    total_pnl=0.0,
                    num_trades=0,
                    num_wins=0,
                    num_losses=0,
                    consecutive_losses=0
                )
                session.add(pnl)
                session.commit()
                session.refresh(pnl)
            
            return pnl
        finally:
            session.close()
    
    def update_daily_pnl(self, pnl: DailyPnL):
        """Update daily PnL record"""
        session = self.get_session()
        try:
            session.merge(pnl)
            session.commit()
        finally:
            session.close()
    
    def get_daily_pnl_history(
        self,
        ticker: Optional[str] = None,
        limit: int = 30
    ) -> List[DailyPnL]:
        """Get daily PnL history"""
        session = self.get_session()
        try:
            query = session.query(DailyPnL)
            
            if ticker is not None:
                query = query.filter(DailyPnL.ticker == ticker)
            
            return query.order_by(desc(DailyPnL.date)).limit(limit).all()
        finally:
            session.close()
    
    # ===== Risk Event Management =====
    
    def add_risk_event(
        self,
        event_type: str,
        severity: str,
        ticker: Optional[str],
        current_value: float,
        limit_value: float,
        message: str,
        actions_taken: Optional[str] = None
    ) -> RiskEvent:
        """Add risk event"""
        session = self.get_session()
        try:
            event = RiskEvent(
                event_type=event_type,
                severity=severity,
                ticker=ticker,
                current_value=current_value,
                limit_value=limit_value,
                message=message,
                actions_taken=actions_taken
            )
            
            session.add(event)
            session.commit()
            session.refresh(event)
            
            return event
        finally:
            session.close()
    
    def get_risk_events(
        self,
        event_type: Optional[str] = None,
        severity: Optional[str] = None,
        limit: int = 100
    ) -> List[RiskEvent]:
        """Get risk events"""
        session = self.get_session()
        try:
            query = session.query(RiskEvent)
            
            if event_type:
                query = query.filter(RiskEvent.event_type == event_type)
            
            if severity:
                query = query.filter(RiskEvent.severity == severity)
            
            return query.order_by(desc(RiskEvent.created_at)).limit(limit).all()
        finally:
            session.close()

