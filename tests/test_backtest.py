"""Test backtest engine"""
import pytest
import pandas as pd
from datetime import datetime, timedelta
from src.backtest.backtest_engine import BacktestEngine, BacktestConfig, BacktestOrderExecutor, BacktestState
from src.backtest.performance_analyzer import PerformanceAnalyzer
from src.backtest.data_loader import BacktestDataLoader
from src.data.event_bus import EventBus, CandleEvent


class TestBacktestEngine:
    """Test BacktestEngine"""
    
    @pytest.fixture
    def sample_data(self):
        """Create sample candle data"""
        start_time = datetime(2025, 1, 1, 9, 0)
        
        data = []
        for i in range(100):
            candle_time = start_time + timedelta(minutes=i)
            price = 50000000 + (i * 10000)  # Uptrend
            
            data.append({
                'candle_date_time_kst': candle_time,
                'ticker': 'KRW-BTC',
                'opening_price': price,
                'high_price': price + 5000,
                'low_price': price - 5000,
                'trade_price': price + 2000,
                'candle_acc_trade_volume': 1.0,
                'candle_acc_trade_price': price * 1.0
            })
        
        return pd.DataFrame(data)
    
    @pytest.fixture
    def config(self):
        """Create backtest config"""
        return BacktestConfig(
            initial_balance=1000000,
            maker_fee=0.0005,
            taker_fee=0.0005,
            slippage=0.001
        )
    
    def test_initialization(self, sample_data, config):
        """Test engine initialization"""
        engine = BacktestEngine(sample_data, config)
        
        assert engine.state.balance == 1000000
        assert len(engine.data) == 100
    
    def test_buy_order(self, config):
        """Test buy order execution"""
        state = BacktestState(
            current_time=datetime.now(),
            balance=1000000
        )
        
        executor = BacktestOrderExecutor(state, config)
        
        result = executor.buy(
            ticker='KRW-BTC',
            amount=100000,
            price=50000000,
            reason='Test buy'
        )
        
        assert result['success'] == True
        assert state.balance < 1000000  # Balance decreased
        assert 'KRW-BTC' in state.positions
        assert state.positions['KRW-BTC'] > 0
    
    def test_sell_order(self, config):
        """Test sell order execution"""
        state = BacktestState(
            current_time=datetime.now(),
            balance=900000
        )
        
        # Add position
        state.positions['KRW-BTC'] = 0.002
        state.position_avg_prices['KRW-BTC'] = 50000000
        
        executor = BacktestOrderExecutor(state, config)
        
        result = executor.sell(
            ticker='KRW-BTC',
            volume=0.002,
            price=51000000,
            reason='Test sell'
        )
        
        assert result['success'] == True
        assert state.balance > 900000  # Balance increased
        assert 'pnl' in result
    
    def test_backtest_run(self, sample_data, config):
        """Test backtest run"""
        engine = BacktestEngine(sample_data, config)
        
        # Simple strategy: Buy at start, sell at end
        buy_executed = [False]
        
        def strategy(event: CandleEvent):
            if not buy_executed[0]:
                executor = engine.get_order_executor()
                executor.buy(
                    ticker=event.ticker,
                    amount=100000,
                    price=event.close,
                    reason='Test strategy'
                )
                buy_executed[0] = True
        
        engine.event_bus.subscribe('candle', strategy)
        
        engine.run()
        
        assert len(engine.state.trades) > 0  # At least closing trade


class TestPerformanceAnalyzer:
    """Test PerformanceAnalyzer"""
    
    @pytest.fixture
    def state_with_trades(self):
        """Create state with sample trades"""
        from src.backtest.backtest_engine import Trade
        
        state = BacktestState(
            current_time=datetime.now(),
            balance=1100000
        )
        
        # Add some trades
        trades = [
            Trade(
                trade_id=1,
                ticker='KRW-BTC',
                side='buy',
                entry_time=datetime.now(),
                entry_price=50000000,
                entry_amount=0.002,
                entry_value=100000,
                exit_time=datetime.now() + timedelta(hours=1),
                exit_price=51000000,
                exit_amount=0.002,
                exit_value=101000,
                pnl=10000,
                pnl_pct=0.02
            ),
            Trade(
                trade_id=2,
                ticker='KRW-BTC',
                side='buy',
                entry_time=datetime.now(),
                entry_price=51000000,
                entry_amount=0.002,
                entry_value=100000,
                exit_time=datetime.now() + timedelta(hours=2),
                exit_price=50000000,
                exit_amount=0.002,
                exit_value=99000,
                pnl=-5000,
                pnl_pct=-0.01
            )
        ]
        
        state.trades = trades
        state.equity_curve = [1000000, 1010000, 1005000]
        
        return state
    
    def test_analyze(self, state_with_trades):
        """Test performance analysis"""
        config = BacktestConfig(initial_balance=1000000)
        analyzer = PerformanceAnalyzer(state_with_trades, config)
        
        metrics = analyzer.analyze()
        
        assert metrics.total_trades == 2
        assert metrics.winning_trades == 1
        assert metrics.losing_trades == 1
        assert metrics.win_rate == 0.5
    
    def test_trade_list_generation(self, state_with_trades):
        """Test trade list generation"""
        config = BacktestConfig(initial_balance=1000000)
        analyzer = PerformanceAnalyzer(state_with_trades, config)
        
        trade_df = analyzer.generate_trade_list()
        
        assert len(trade_df) == 2
        assert 'pnl' in trade_df.columns
        assert 'entry_price' in trade_df.columns


class TestDataLoader:
    """Test DataLoader"""
    
    def test_csv_format(self, tmp_path):
        """Test CSV loading"""
        # Create sample CSV
        csv_file = tmp_path / "test_data.csv"
        
        data = {
            'candle_date_time_kst': ['2025-01-01 09:00:00', '2025-01-01 09:01:00'],
            'opening_price': [50000000, 50010000],
            'high_price': [50005000, 50015000],
            'low_price': [49995000, 50005000],
            'trade_price': [50002000, 50012000],
            'candle_acc_trade_volume': [1.0, 1.0],
            'candle_acc_trade_price': [50000000, 50010000]
        }
        
        df = pd.DataFrame(data)
        df.to_csv(csv_file, index=False)
        
        # Load
        loaded_df = BacktestDataLoader.load_from_csv(str(csv_file))
        
        assert len(loaded_df) == 2
        assert 'ticker' in loaded_df.columns

