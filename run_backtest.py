#!/usr/bin/env python3
"""
Universal Backtester
Loads data from 'market_data.pkl' and runs strategies with custom thresholds.
"""

import pickle
import pandas as pd
import numpy as np

def get_user_input(prompt: str, default_val: float) -> float:
    try:
        user_val = input(f"{prompt} (default {default_val}): ").strip()
        if not user_val:
            return default_val
        return float(user_val)
    except ValueError:
        print(f"Invalid input. Using default {default_val}")
        return default_val

class BacktestEngine:
    def __init__(self, datafile="market_data.pkl"):
        print(f"📂 Loading data from {datafile}...")
        try:
            with open(datafile, "rb") as f:
                self.markets = pickle.load(f)
            print(f"✅ Loaded {len(self.markets)} markets.")
        except FileNotFoundError:
            print("❌ File not found! Run 'python fetch_data.py' first.")
            self.markets = []

    def strategy_sniper(self, threshold_pct: float = 0.05):
        print("\n" + "="*70)
        print("STRATEGY 1: High-Res Latency Sniper")
        print("="*70)
        print(f"Logic: When BTC moves >{threshold_pct}%, buy if price < $0.30")
        
        trades = []
        thresh_decimal = threshold_pct / 100.0
        
        for m in self.markets:
            btc_df = m['btc_1s_df']
            poly_up_df = m['poly_up_df']
            poly_down_df = m['poly_down_df']
            
            if btc_df.empty or poly_up_df.empty or poly_down_df.empty:
                continue
            
            btc_reset = btc_df.reset_index().rename(columns={'time': 'ts'})
            up_reset = poly_up_df.reset_index().rename(columns={'t': 'ts', 'p': 'up_price'})
            down_reset = poly_down_df.reset_index().rename(columns={'t': 'ts', 'p': 'down_price'})
            
            btc_reset['ts'] = btc_reset['ts'].astype('datetime64[ns]')
            up_reset['ts'] = up_reset['ts'].astype('datetime64[ns]')
            down_reset['ts'] = down_reset['ts'].astype('datetime64[ns]')
            
            merged = pd.merge_asof(btc_reset.sort_values('ts'), up_reset[['ts', 'up_price']].sort_values('ts'), on='ts', direction='backward')
            merged = pd.merge_asof(merged.sort_values('ts'), down_reset[['ts', 'down_price']].sort_values('ts'), on='ts', direction='backward')
            
            initial_btc = merged.iloc[0]['open']
            trade_taken = False
            
            for _, row in merged.iterrows():
                if trade_taken: break
                if pd.isna(row.get('up_price')) or pd.isna(row.get('down_price')): continue
                
                btc_change = (row['close'] - initial_btc) / initial_btc
                
                if btc_change > thresh_decimal and row['up_price'] <= 0.30:
                    won = ("up" == m['winner'])
                    trades.append({"profit": (1.0 - row['up_price']) if won else -row['up_price']})
                    trade_taken = True
                elif btc_change < -thresh_decimal and row['down_price'] <= 0.30:
                    won = ("down" == m['winner'])
                    trades.append({"profit": (1.0 - row['down_price']) if won else -row['down_price']})
                    trade_taken = True
                        
        self.print_stats(trades, "Sniper")

    def strategy_ta(self, delta_threshold_pct: float = 0.1):
        print("\n" + "="*70)
        print("STRATEGY 2: TA Momentum")
        print("="*70)
        print(f"Logic: When BTC moves >{delta_threshold_pct}% from open, bet with trend")
        
        trades = []
        thresh_decimal = delta_threshold_pct / 100.0
        
        for m in self.markets:
            btc_df = m['btc_1s_df']
            poly_up_df = m['poly_up_df']
            poly_down_df = m['poly_down_df']
            
            if btc_df.empty or poly_up_df.empty or poly_down_df.empty: continue
            
            btc_reset = btc_df.reset_index().rename(columns={'time': 'ts'})
            up_reset = poly_up_df.reset_index().rename(columns={'t': 'ts', 'p': 'up_price'})
            down_reset = poly_down_df.reset_index().rename(columns={'t': 'ts', 'p': 'down_price'})
            
            btc_reset['ts'] = btc_reset['ts'].astype('datetime64[ns]')
            up_reset['ts'] = up_reset['ts'].astype('datetime64[ns]')
            down_reset['ts'] = down_reset['ts'].astype('datetime64[ns]')
            
            merged = pd.merge_asof(btc_reset.sort_values('ts'), up_reset[['ts', 'up_price']].sort_values('ts'), on='ts', direction='backward')
            merged = pd.merge_asof(merged.sort_values('ts'), down_reset[['ts', 'down_price']].sort_values('ts'), on='ts', direction='backward')
            
            initial_btc = merged.iloc[0]['open']
            trade_taken = False
            
            for _, row in merged.iterrows():
                if trade_taken: break
                if pd.isna(row.get('up_price')) or pd.isna(row.get('down_price')): continue
                
                btc_change = (row['close'] - initial_btc) / initial_btc
                
                if btc_change > thresh_decimal and row['up_price'] < 0.98:
                    won = ("up" == m['winner'])
                    trades.append({"profit": (1.0 - row['up_price']) if won else -row['up_price']})
                    trade_taken = True
                elif btc_change < -thresh_decimal and row['down_price'] < 0.98:
                    won = ("down" == m['winner'])
                    trades.append({"profit": (1.0 - row['down_price']) if won else -row['down_price']})
                    trade_taken = True
                
        self.print_stats(trades, "TA Momentum")

    def strategy_contrarian(self, panic_thresh: float = 0.85, value_thresh: float = 0.15):
        print("\n" + "="*70)
        print("STRATEGY 3: Contrarian")
        print("="*70)
        print(f"Logic: Buy cheap side (<${value_thresh}) when expensive side >${panic_thresh}")
        
        trades = []
        for m in self.markets:
            poly_up_df = m['poly_up_df']
            poly_down_df = m['poly_down_df']
            if poly_up_df.empty or poly_down_df.empty: continue
            
            up_min = poly_up_df['p'].min()
            down_min = poly_down_df['p'].min()
            up_max = poly_up_df['p'].max()
            down_max = poly_down_df['p'].max()
            
            bet_direction = None
            entry_price = None
            
            if down_min <= value_thresh and up_max >= panic_thresh:
                bet_direction = "down"
                entry_price = down_min
            elif up_min <= value_thresh and down_max >= panic_thresh:
                bet_direction = "up"
                entry_price = up_min
                
            if bet_direction:
                won = (bet_direction == m['winner'])
                trades.append({"profit": (1.0 - entry_price) if won else -entry_price})
                
        self.print_stats(trades, "Contrarian")

    def print_stats(self, trades, strategy_name):
        if not trades:
            print(f"\n{strategy_name}: No trades found.")
            return

        df = pd.DataFrame(trades)
        total_trades = len(df)
        wins = len(df[df['profit'] > 0])
        total_profit = df['profit'].sum()
        win_rate = (wins / total_trades) * 100 if total_trades > 0 else 0
        
        print(f"\n{strategy_name} Results:")
        print(f"  Total Trades: {total_trades}")
        print(f"  Win Rate:     {win_rate:.1f}%")
        print(f"  Total Profit: {total_profit:.2f} units")
        print("-" * 70)

if __name__ == "__main__":
    print("Backtest Configuration")
    print("----------------------")
    
    sniper_t = get_user_input("Sniper BTC Threshold (%)", 0.05)
    ta_t = get_user_input("TA BTC Delta Threshold (%)", 0.1)
    contra_p = get_user_input("Contrarian Panic ($)", 0.85)
    contra_v = get_user_input("Contrarian Value ($)", 0.15)
    
    engine = BacktestEngine()
    
    if engine.markets:
        print("\nRunning backtest...\n")
        engine.strategy_sniper(sniper_t)
        engine.strategy_ta(ta_t)
        engine.strategy_contrarian(contra_p, contra_v)
