"""Database models"""
from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base


Base = declarative_base()


class Trade(Base):
    """Trade record model"""
    __tablename__ = 'trades'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    ticker = Column(String(50), nullable=False)
    signal_type = Column(String(10), nullable=False)  # buy, sell, hold
    price = Column(Float, nullable=False)
    amount = Column(Float)
    strategy = Column(String(100))
    reason = Column(Text)
    status = Column(String(20))  # pending, executed, failed, simulated
    mode = Column(String(20))  # dry_run, live
    order_result = Column(Text)  # JSON string
    
    def __repr__(self):
        return f"<Trade(id={self.id}, ticker={self.ticker}, type={self.signal_type}, price={self.price})>"


class Position(Base):
    """Current position model"""
    __tablename__ = 'positions'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(50), unique=True, nullable=False)
    amount = Column(Float, default=0.0)
    avg_buy_price = Column(Float, default=0.0)
    current_price = Column(Float, default=0.0)
    
    # Risk management fields
    swing_low = Column(Float)  # SwingLow for stop loss
    swing_high = Column(Float)  # SwingHigh for take profit
    peak_price = Column(Float)  # 포지션 진입 후 최고가 (trailing stop)
    is_active = Column(Integer, default=1)  # 0: closed, 1: active
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    closed_at = Column(DateTime)
    
    def __repr__(self):
        return f"<Position(ticker={self.ticker}, amount={self.amount}, avg_price={self.avg_buy_price})>"


class SystemState(Base):
    """System state model"""
    __tablename__ = 'system_state'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<SystemState(key={self.key}, value={self.value})>"


class FibonacciLevel(Base):
    """Fibonacci retracement levels model"""
    __tablename__ = 'fibonacci_levels'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(100), nullable=False, index=True)  # 신호별 고유 ID
    ticker = Column(String(50), nullable=False)
    signal_time = Column(DateTime, nullable=False)
    
    # Swing points
    swing_low = Column(Float, nullable=False)
    swing_high = Column(Float, nullable=False)
    swing_range = Column(Float, nullable=False)  # high - low
    
    # Fibonacci levels
    fib_0 = Column(Float, nullable=False)      # 0% (swing_high)
    fib_382 = Column(Float, nullable=False)    # 38.2% retracement
    fib_500 = Column(Float, nullable=False)    # 50% retracement
    fib_618 = Column(Float, nullable=False)    # 61.8% retracement
    fib_100 = Column(Float, nullable=False)    # 100% (swing_low)
    
    # Metadata
    lookback_period = Column(Integer)  # L_LOOKBACK 값
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    def __repr__(self):
        return f"<FibonacciLevel(run_id={self.run_id}, ticker={self.ticker}, swing={self.swing_low}-{self.swing_high})>"


class EntryTrigger(Base):
    """Entry trigger records for fibonacci levels"""
    __tablename__ = 'entry_triggers'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(100), nullable=False, index=True)  # FibonacciLevel의 run_id
    ticker = Column(String(50), nullable=False)
    fib_level = Column(String(20), nullable=False)  # '382', '500', '618'
    
    # Trigger status
    is_triggered = Column(Integer, default=0, nullable=False)  # 0: not triggered, 1: triggered
    
    # Trigger details
    trigger_time = Column(DateTime)  # 트리거 발생 시각
    touch_price = Column(Float)  # 레벨 도달 가격
    touch_time = Column(DateTime)  # 레벨 도달 시각
    bounce_candle_open = Column(Float)  # 반등 캔들 시가
    bounce_candle_close = Column(Float)  # 반등 캔들 종가
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<EntryTrigger(run_id={self.run_id}, level={self.fib_level}, triggered={self.is_triggered})>"


class EntryOrder(Base):
    """Entry order records"""
    __tablename__ = 'entry_orders'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(100), nullable=False, index=True)  # FibonacciLevel의 run_id
    ticker = Column(String(50), nullable=False)
    fib_level = Column(String(20), nullable=False)  # '382', '500', '618'
    
    # Order details
    order_uuid = Column(String(100), unique=True)  # Upbit order UUID
    order_type = Column(String(20), nullable=False)  # 'limit', 'market'
    side = Column(String(10), nullable=False)  # 'bid', 'ask'
    price = Column(Float)  # 주문 가격 (limit order)
    volume = Column(Float)  # 주문 수량
    amount = Column(Float)  # 주문 금액 (KRW)
    
    # Order status
    state = Column(String(20), nullable=False)  # 'pending', 'submitted', 'filled', 'cancelled', 'failed'
    upbit_state = Column(String(20))  # Upbit의 state ('wait', 'done', 'cancel')
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    submitted_at = Column(DateTime)  # 주문 제출 시각
    filled_at = Column(DateTime)  # 체결 완료 시각
    cancelled_at = Column(DateTime)  # 취소 시각
    
    # Additional info
    filled_volume = Column(Float, default=0.0)  # 체결 수량
    avg_price = Column(Float)  # 평균 체결가
    error_message = Column(Text)  # 에러 메시지
    
    def __repr__(self):
        return f"<EntryOrder(run_id={self.run_id}, level={self.fib_level}, state={self.state})>"


class SafetyState(Base):
    """Safety state and kill switch"""
    __tablename__ = 'safety_state'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), unique=True, nullable=False)  # 'safe_mode', 'kill_switch', etc.
    value = Column(String(20), nullable=False)  # 'active', 'inactive'
    reason = Column(Text)  # 활성화 이유
    activated_at = Column(DateTime)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<SafetyState(key={self.key}, value={self.value})>"


class ExitOrder(Base):
    """Exit order records (stop loss, take profit, trailing stop)"""
    __tablename__ = 'exit_orders'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    position_id = Column(Integer, nullable=False, index=True)  # Position.id
    ticker = Column(String(50), nullable=False)
    
    # Exit signal
    signal_type = Column(String(20), nullable=False)  # 'stop_loss', 'take_profit', 'trailing_stop'
    reason = Column(Text)  # 청산 이유
    
    # Order details
    order_uuid = Column(String(100), unique=True)  # Upbit order UUID
    amount = Column(Float, nullable=False)  # 청산 수량
    exit_price = Column(Float)  # 청산 목표가
    
    # Order status
    state = Column(String(20), nullable=False, default='pending')  # 'pending', 'submitted', 'filled', 'cancelled', 'failed'
    upbit_state = Column(String(20))  # Upbit의 state ('wait', 'done', 'cancel')
    
    # Timestamps
    issued_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    submitted_at = Column(DateTime)
    filled_at = Column(DateTime)
    cancelled_at = Column(DateTime)
    
    # Results
    filled_volume = Column(Float, default=0.0)
    avg_price = Column(Float)
    error_message = Column(Text)
    
    def __repr__(self):
        return f"<ExitOrder(position_id={self.position_id}, type={self.signal_type}, state={self.state})>"


class DailyPnL(Base):
    """Daily profit/loss tracking"""
    __tablename__ = 'daily_pnl'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    ticker = Column(String(50), index=True)  # None for account total
    
    # P/L tracking
    realized_pnl = Column(Float, default=0.0)  # 실현 손익
    unrealized_pnl = Column(Float, default=0.0)  # 미실현 손익
    total_pnl = Column(Float, default=0.0)  # 총 손익
    
    # Trade stats
    num_trades = Column(Integer, default=0)  # 거래 횟수
    num_wins = Column(Integer, default=0)  # 승리 횟수
    num_losses = Column(Integer, default=0)  # 손실 횟수
    consecutive_losses = Column(Integer, default=0)  # 연속 손실 횟수
    
    # Limits hit
    daily_loss_limit_hit = Column(Integer, default=0)  # 일일 손실 제한 도달
    
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f"<DailyPnL(date={self.date}, ticker={self.ticker}, pnl={self.total_pnl})>"


class RiskEvent(Base):
    """Risk limit events"""
    __tablename__ = 'risk_events'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(50), nullable=False, index=True)  # 'daily_loss_limit', 'consecutive_loss', 'max_positions', etc.
    severity = Column(String(20), nullable=False)  # 'warning', 'critical'
    
    # Event details
    ticker = Column(String(50))  # 종목 (해당시)
    current_value = Column(Float)  # 현재 값
    limit_value = Column(Float)  # 제한 값
    message = Column(Text, nullable=False)  # 이벤트 메시지
    
    # Actions taken
    actions_taken = Column(Text)  # 취한 조치 (JSON)
    
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    
    def __repr__(self):
        return f"<RiskEvent(type={self.event_type}, severity={self.severity})>"


