"""
Backtest Engine

실거래 전략 코드를 재사용하는 백테스트 엔진
"""
import pandas as pd
from typing import List, Dict, Any, Optional, Callable
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from ..data.event_bus import EventBus, CandleEvent
from ..logging.json_logger import get_logger


logger = get_logger(__name__)


@dataclass
class BacktestConfig:
    """백테스트 설정"""
    initial_balance: float = 1000000  # 초기 자금
    maker_fee: float = 0.0005  # 0.05% 메이커 수수료
    taker_fee: float = 0.0005  # 0.05% 테이커 수수료
    slippage: float = 0.001  # 0.1% 슬리피지
    
    # 리스크 관리 (선택)
    max_position_size: Optional[float] = None  # 최대 포지션 크기
    max_drawdown: Optional[float] = None  # 최대 손실률 (중지)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'initial_balance': self.initial_balance,
            'maker_fee': self.maker_fee,
            'taker_fee': self.taker_fee,
            'slippage': self.slippage,
            'max_position_size': self.max_position_size,
            'max_drawdown': self.max_drawdown
        }


@dataclass
class Trade:
    """거래 기록"""
    trade_id: int
    ticker: str
    side: str  # 'buy', 'sell'
    entry_time: datetime
    entry_price: float
    entry_amount: float
    entry_value: float  # 진입 금액 (수수료 포함)
    
    exit_time: Optional[datetime] = None
    exit_price: Optional[float] = None
    exit_amount: Optional[float] = None
    exit_value: Optional[float] = None  # 청산 금액 (수수료 포함)
    
    pnl: float = 0.0  # 실현 손익
    pnl_pct: float = 0.0  # 손익률
    
    reason: str = ""  # 진입/청산 이유
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'trade_id': self.trade_id,
            'ticker': self.ticker,
            'side': self.side,
            'entry_time': self.entry_time.isoformat(),
            'entry_price': self.entry_price,
            'entry_amount': self.entry_amount,
            'entry_value': self.entry_value,
            'exit_time': self.exit_time.isoformat() if self.exit_time else None,
            'exit_price': self.exit_price,
            'exit_amount': self.exit_amount,
            'exit_value': self.exit_value,
            'pnl': self.pnl,
            'pnl_pct': self.pnl_pct,
            'reason': self.reason
        }


@dataclass
class BacktestState:
    """백테스트 상태"""
    current_time: datetime
    balance: float
    positions: Dict[str, float] = field(default_factory=dict)  # {ticker: amount}
    position_avg_prices: Dict[str, float] = field(default_factory=dict)  # {ticker: avg_price}
    
    equity_curve: List[float] = field(default_factory=list)
    equity_times: List[datetime] = field(default_factory=list)
    
    trades: List[Trade] = field(default_factory=list)
    open_trades: Dict[str, Trade] = field(default_factory=dict)  # {ticker: Trade}
    
    trade_id_counter: int = 0
    
    def get_equity(self, current_prices: Dict[str, float]) -> float:
        """총 자산 계산"""
        position_value = sum(
            self.positions.get(ticker, 0) * current_prices.get(ticker, 0)
            for ticker in self.positions
        )
        return self.balance + position_value
    
    def update_equity_curve(self, current_prices: Dict[str, float]):
        """자산 곡선 업데이트"""
        equity = self.get_equity(current_prices)
        self.equity_curve.append(equity)
        self.equity_times.append(self.current_time)


class BacktestOrderExecutor:
    """
    백테스트용 주문 실행기
    
    실거래와 동일한 인터페이스, 가상 체결
    """
    
    def __init__(self, state: BacktestState, config: BacktestConfig):
        self.state = state
        self.config = config
        
        logger.info("backtest_order_executor_initialized")
    
    def buy(
        self,
        ticker: str,
        amount: float,
        price: float,
        order_type: str = 'market',
        reason: str = ""
    ) -> Dict[str, Any]:
        """
        매수 주문
        
        Args:
            ticker: 종목
            amount: 금액 (KRW)
            price: 현재가
            order_type: 'market' or 'limit'
            reason: 주문 이유
            
        Returns:
            주문 결과
        """
        # 슬리피지 적용 (매수시 불리하게)
        execution_price = price * (1 + self.config.slippage)
        
        # 수수료 계산
        fee_rate = self.config.taker_fee if order_type == 'market' else self.config.maker_fee
        fee = amount * fee_rate
        
        # 총 비용
        total_cost = amount + fee
        
        # 잔고 확인
        if total_cost > self.state.balance:
            logger.warning(
                "insufficient_balance",
                extra={
                    "ticker": ticker,
                    "required": total_cost,
                    "balance": self.state.balance
                }
            )
            return {
                'success': False,
                'error': 'Insufficient balance'
            }
        
        # 매수 수량 계산
        volume = amount / execution_price
        
        # 잔고 차감
        self.state.balance -= total_cost
        
        # 포지션 추가
        current_amount = self.state.positions.get(ticker, 0)
        current_avg_price = self.state.position_avg_prices.get(ticker, 0)
        
        # 평균 단가 계산
        new_amount = current_amount + volume
        new_avg_price = ((current_amount * current_avg_price) + (volume * execution_price)) / new_amount if new_amount > 0 else 0
        
        self.state.positions[ticker] = new_amount
        self.state.position_avg_prices[ticker] = new_avg_price
        
        # 거래 기록
        self.state.trade_id_counter += 1
        trade = Trade(
            trade_id=self.state.trade_id_counter,
            ticker=ticker,
            side='buy',
            entry_time=self.state.current_time,
            entry_price=execution_price,
            entry_amount=volume,
            entry_value=total_cost,
            reason=reason
        )
        
        self.state.open_trades[ticker] = trade
        
        logger.info(
            "backtest_buy_executed",
            extra={
                "ticker": ticker,
                "price": execution_price,
                "volume": volume,
                "cost": total_cost,
                "balance": self.state.balance
            }
        )
        
        return {
            'success': True,
            'trade_id': trade.trade_id,
            'price': execution_price,
            'volume': volume,
            'fee': fee
        }
    
    def sell(
        self,
        ticker: str,
        volume: Optional[float] = None,
        price: float = 0,
        order_type: str = 'market',
        reason: str = ""
    ) -> Dict[str, Any]:
        """
        매도 주문
        
        Args:
            ticker: 종목
            volume: 수량 (None이면 전량)
            price: 현재가
            order_type: 'market' or 'limit'
            reason: 주문 이유
            
        Returns:
            주문 결과
        """
        # 보유 수량 확인
        current_amount = self.state.positions.get(ticker, 0)
        
        if current_amount <= 0:
            logger.warning("no_position_to_sell", extra={"ticker": ticker})
            return {
                'success': False,
                'error': 'No position to sell'
            }
        
        # 매도 수량
        sell_volume = volume if volume else current_amount
        sell_volume = min(sell_volume, current_amount)
        
        # 슬리피지 적용 (매도시 불리하게)
        execution_price = price * (1 - self.config.slippage)
        
        # 매도 금액
        sell_amount = sell_volume * execution_price
        
        # 수수료 계산
        fee_rate = self.config.taker_fee if order_type == 'market' else self.config.maker_fee
        fee = sell_amount * fee_rate
        
        # 순 수령액
        net_amount = sell_amount - fee
        
        # 잔고 증가
        self.state.balance += net_amount
        
        # 포지션 감소
        self.state.positions[ticker] = current_amount - sell_volume
        
        # 손익 계산
        avg_price = self.state.position_avg_prices.get(ticker, 0)
        entry_value = sell_volume * avg_price
        pnl = net_amount - entry_value
        pnl_pct = (execution_price - avg_price) / avg_price if avg_price > 0 else 0
        
        # 거래 기록 업데이트
        if ticker in self.state.open_trades:
            trade = self.state.open_trades[ticker]
            trade.exit_time = self.state.current_time
            trade.exit_price = execution_price
            trade.exit_amount = sell_volume
            trade.exit_value = net_amount
            trade.pnl = pnl
            trade.pnl_pct = pnl_pct
            trade.reason += f" / Exit: {reason}" if reason else ""
            
            self.state.trades.append(trade)
            del self.state.open_trades[ticker]
        
        logger.info(
            "backtest_sell_executed",
            extra={
                "ticker": ticker,
                "price": execution_price,
                "volume": sell_volume,
                "amount": net_amount,
                "pnl": pnl,
                "pnl_pct": pnl_pct,
                "balance": self.state.balance
            }
        )
        
        return {
            'success': True,
            'price': execution_price,
            'volume': sell_volume,
            'amount': net_amount,
            'fee': fee,
            'pnl': pnl,
            'pnl_pct': pnl_pct
        }


class BacktestEngine:
    """
    백테스트 엔진
    
    과거 데이터를 리플레이하며 실거래 전략 실행
    """
    
    def __init__(
        self,
        data: pd.DataFrame,
        config: BacktestConfig,
        event_bus: Optional[EventBus] = None
    ):
        """
        Args:
            data: 캔들 데이터 (pandas DataFrame)
            config: 백테스트 설정
            event_bus: 이벤트 버스 (None이면 새로 생성)
        """
        self.data = data.sort_values('candle_date_time_kst').reset_index(drop=True)
        self.config = config
        self.event_bus = event_bus or EventBus()
        
        # 상태 초기화
        self.state = BacktestState(
            current_time=self.data.iloc[0]['candle_date_time_kst'],
            balance=config.initial_balance
        )
        
        # 주문 실행기
        self.order_executor = BacktestOrderExecutor(self.state, config)
        
        # 현재가 추적
        self.current_prices = {}
        
        logger.info(
            "backtest_engine_initialized",
            extra={
                "data_length": len(self.data),
                "initial_balance": config.initial_balance
            }
        )
    
    def run(self, on_progress: Optional[Callable[[int, int], None]] = None):
        """
        백테스트 실행
        
        Args:
            on_progress: 진행률 콜백 (current, total)
        """
        logger.info("backtest_started")
        
        print("\n" + "="*80)
        print("📊 BACKTEST STARTED")
        print("="*80)
        print(f"Period:  {self.data.iloc[0]['candle_date_time_kst']} ~ {self.data.iloc[-1]['candle_date_time_kst']}")
        print(f"Candles: {len(self.data)}")
        print(f"Balance: ₩{self.config.initial_balance:,.0f}")
        print("="*80 + "\n")
        
        total_candles = len(self.data)
        
        for idx, row in self.data.iterrows():
            # 상태 업데이트
            self.state.current_time = row['candle_date_time_kst']
            
            ticker = row.get('ticker', 'KRW-BTC')  # DataFrame에 ticker 컬럼이 있다고 가정
            price = row['trade_price']
            
            self.current_prices[ticker] = price
            
            # CandleEvent 생성 및 발행
            event = CandleEvent(
                ticker=ticker,
                interval='1m',
                candle_time=row['candle_date_time_kst'],
                open=row['opening_price'],
                high=row['high_price'],
                low=row['low_price'],
                close=row['trade_price'],
                volume=row['candle_acc_trade_volume'],
                trade_price=row['candle_acc_trade_price']
            )
            
            # 이벤트 발행 (전략이 구독)
            self.event_bus.publish('candle', event)
            
            # 자산 곡선 업데이트
            self.state.update_equity_curve(self.current_prices)
            
            # 진행률 콜백
            if on_progress and idx % 100 == 0:
                on_progress(idx + 1, total_candles)
            
            # MDD 체크
            if self.config.max_drawdown:
                if self._check_max_drawdown():
                    logger.warning("max_drawdown_reached")
                    print("\n⚠️  Max drawdown reached. Stopping backtest.")
                    break
        
        # 미청산 포지션 정리
        self._close_all_positions()
        
        logger.info("backtest_completed")
        
        print("\n" + "="*80)
        print("✅ BACKTEST COMPLETED")
        print("="*80 + "\n")
    
    def _check_max_drawdown(self) -> bool:
        """최대 손실률 확인"""
        if not self.state.equity_curve:
            return False
        
        peak = max(self.state.equity_curve)
        current = self.state.equity_curve[-1]
        drawdown = (peak - current) / peak
        
        return drawdown >= self.config.max_drawdown
    
    def _close_all_positions(self):
        """모든 포지션 청산"""
        for ticker, amount in list(self.state.positions.items()):
            if amount > 0:
                price = self.current_prices.get(ticker, 0)
                if price > 0:
                    self.order_executor.sell(
                        ticker=ticker,
                        volume=amount,
                        price=price,
                        reason="Backtest end"
                    )
    
    def get_order_executor(self) -> BacktestOrderExecutor:
        """주문 실행기 반환 (전략에서 사용)"""
        return self.order_executor
    
    def get_state(self) -> BacktestState:
        """백테스트 상태 반환"""
        return self.state

