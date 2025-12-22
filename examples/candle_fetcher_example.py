"""
Example: Using CandleFetcher to fetch and update 1-minute candles
"""
from src.data.candle_fetcher import CandleFetcher
from src.logging.json_logger import setup_json_logger
import time


def main():
    # Setup logging
    setup_json_logger()
    
    # Create fetcher for BTC
    fetcher = CandleFetcher("KRW-BTC")
    
    # Initial fetch of 100 candles
    print("\n=== Initial Fetch ===")
    df = fetcher.fetch_candles(count=100)
    
    if df is not None:
        print(f"Fetched {len(df)} candles")
        print(f"\nLatest 5 candles:")
        print(df.head())
        print(f"\nColumns: {df.columns.tolist()}")
        print(f"Index type: {type(df.index)}")
    
    # Update candles (merge with cache)
    print("\n=== Update Candles ===")
    updated_df = fetcher.update_candles(count=50)
    
    if updated_df is not None:
        print(f"Total candles after update: {len(updated_df)}")
        
        # Get cache info
        info = fetcher.get_cache_info()
        print(f"\nCache info:")
        print(f"  Rows: {info['rows']}")
        print(f"  Latest: {info['latest']}")
        print(f"  Oldest: {info['oldest']}")
    
    # Get latest N candles
    print("\n=== Get Latest 10 Candles ===")
    latest = fetcher.get_latest_n_candles(10)
    
    if latest is not None:
        print(latest)
    
    # Simulate periodic updates
    print("\n=== Periodic Updates (3 times, 5 sec interval) ===")
    for i in range(3):
        print(f"\nUpdate {i+1}...")
        time.sleep(5)
        
        updated = fetcher.update_candles(count=10)
        if updated is not None:
            print(f"Total rows: {len(updated)}")
            print(f"Latest timestamp: {updated.index[0]}")
            print(f"Latest close: {updated['close'].iloc[0]:,.0f}")


if __name__ == "__main__":
    main()

