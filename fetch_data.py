#!/usr/bin/env python3
"""
Script 1: Fetch & Save Historical Data
Fetches:
1. Polymarket 5m BTC Markets (Metadata + Outcomes)
2. Polymarket CLOB History for BOTH UP and DOWN tokens
3. Binance BTCUSDT History (1-second resolution)

Saves output to 'market_data.pkl' for the backtester.
"""

import requests
import time
import json
import argparse
import pickle
import pandas as pd
from datetime import datetime, timezone
from typing import List, Dict, Any

class DataFetcher:
    def __init__(self):
        self.poly_gamma = "https://gamma-api.polymarket.com"
        self.poly_clob = "https://clob.polymarket.com"
        self.binance_api = "https://api.binance.com"
        self.headers = {"User-Agent": "Mozilla/5.0"}

    def safe_parse_list(self, data: Any) -> List:
        """Helper to parse fields that might be JSON strings."""
        if isinstance(data, str):
            try: return json.loads(data)
            except: return []
        return data if isinstance(data, list) else []

    def get_poly_candles(self, token_id: str, start_ts: int, end_ts: int) -> pd.DataFrame:
        """Fetch 1-minute OHLCV candles from Polymarket."""
        url = f"{self.poly_clob}/prices-history"
        params = {"market": token_id, "startTs": start_ts, "endTs": end_ts, "fidelity": 1}
        try:
            r = requests.get(url, params=params, timeout=10)
            data = r.json().get("history", [])
            if not data: return pd.DataFrame()
            df = pd.DataFrame(data)
            df['t'] = pd.to_datetime(df['t'], unit='s')
            return df.set_index('t')
        except: return pd.DataFrame()

    def get_binance_seconds(self, start_ts: int, end_ts: int) -> pd.DataFrame:
        """Fetch aggTrades from Binance and build 1-second candles."""
        url = f"{self.binance_api}/api/v3/aggTrades"
        all_trades = []
        params = {"symbol": "BTCUSDT", "startTime": start_ts*1000, "endTime": end_ts*1000, "limit": 1000}
        
        while True:
            try:
                r = requests.get(url, params=params, timeout=10)
                trades = r.json()
                if not trades or isinstance(trades, dict): break
                all_trades.extend(trades)
                
                # Pagination
                if len(trades) >= 1000:
                    last_ts = trades[-1]['T']
                    params['startTime'] = last_ts + 1
                    if params['startTime'] >= params['endTime']: break
                else: break
            except: break
            
        if not all_trades: return pd.DataFrame()
        
        # Process into DataFrame
        df = pd.DataFrame(all_trades)
        df['price'] = df['p'].astype(float)
        df['time'] = pd.to_datetime(df['T'], unit='ms')
        
        # Resample to 1-Second Candles (High Resolution)
        df_1s = df.set_index('time')['price'].resample('1s').ohlc().ffill()
        return df_1s

    def fetch_all(self, hours: int = 24):
        print(f"📥 Fetching data for the last {hours} hours...")
        
        # Calculate Windows
        now = datetime.now(timezone.utc)
        curr_min = now.minute - (now.minute % 5)
        current_window = now.replace(minute=curr_min, second=0, microsecond=0)
        current_ts = int(current_window.timestamp())

        # Start from 1 window ago (to ensure closed)
        start_ts = current_ts - 300
        total_windows = hours * 12
        
        results = []
        
        print(f"🔍 Scanning {total_windows} market windows...")
        
        found_count = 0
        checked_count = 0
        
        for i in range(total_windows):
            ts = start_ts - (i * 300)
            slug = f"btc-updown-5m-{ts}"
            checked_count += 1
            
            try:
                # 1. Get Market Metadata
                resp = requests.get(f"{self.poly_gamma}/events", params={"slug": slug}, headers=self.headers)
                if resp.status_code != 200: continue
                data = resp.json()
                if not data: continue
                
                event = data[0]
                markets = event.get("markets", [])
                
                # NEW FORMAT: Single market with 2 outcomes (Yes/No or Up/Down)
                if len(markets) == 1:
                    market = markets[0]
                    if not event.get("closed"): continue
                    
                    token_ids = self.safe_parse_list(market.get("clobTokenIds"))
                    if len(token_ids) != 2: continue
                    
                    outcome_prices = self.safe_parse_list(market.get("outcomePrices"))
                    if len(outcome_prices) != 2: continue
                    
                    try:
                        price_0 = float(outcome_prices[0])
                        price_1 = float(outcome_prices[1])
                    except: continue
                    
                    if price_0 > 0.5: winner = "up"
                    elif price_1 > 0.5: winner = "down"
                    else: continue
                    
                    up_token_id = token_ids[0]
                    down_token_id = token_ids[1]
                    
                # OLD FORMAT: Two separate markets
                elif len(markets) >= 2:
                    if not event.get("closed"): continue
                    up_market = next((m for m in markets if "up" in m.get("question","").lower()), None)
                    down_market = next((m for m in markets if "down" in m.get("question","").lower()), None)
                    if not up_market or not down_market: continue
                    
                    up_id = self.safe_parse_list(up_market.get("clobTokenIds"))
                    down_id = self.safe_parse_list(down_market.get("clobTokenIds"))
                    if not up_id or not down_id: continue
                    
                    up_token_id = up_id[0]
                    down_token_id = down_id[0]
                    
                    # Determine winner... simplified
                    if float(up_market.get("outcomePrices",["0"])[0]) > 0.5: winner = "up"
                    else: winner = "down"
                else:
                    continue
                
                # 5. Fetch Price History for BOTH tokens
                poly_up_df = self.get_poly_candles(up_token_id, ts, ts+300)
                poly_down_df = self.get_poly_candles(down_token_id, ts, ts+300)
                
                if poly_up_df.empty or poly_down_df.empty: continue

                # 6. Fetch BTC High-Res History (Binance)
                btc_df = self.get_binance_seconds(ts, ts+300)
                if btc_df.empty: continue

                # 7. Store Data Package
                market_data = {
                    "ts": ts,
                    "slug": slug,
                    "up_token_id": up_token_id,
                    "down_token_id": down_token_id,
                    "winner": winner,
                    "poly_up_df": poly_up_df,
                    "poly_down_df": poly_down_df,
                    "btc_1s_df": btc_df
                }
                results.append(market_data)
                found_count += 1
                
                if found_count % 10 == 0:
                    print(f"  ✓ Fetched: {slug} | Winner: {winner.upper()}")
                time.sleep(0.1) 
                
            except Exception:
                pass
        
        filename = "market_data.pkl"
        with open(filename, "wb") as f:
            pickle.dump(results, f)
            
        print(f"\n✅ Saved {len(results)} markets to '{filename}'.")
        print("You can now run 'python run_backtest.py' to test strategies.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=int, default=24, help="Hours of history to fetch")
    args = parser.parse_args()
    
    fetcher = DataFetcher()
    fetcher.fetch_all(args.hours)
