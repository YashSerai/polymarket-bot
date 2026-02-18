#!/usr/bin/env python3
"""
Polymarket Trading Bot - Public Edition
Runs 5 strategies: Sniper, TA, Contrarian, Momentum, Arbitrage
"""

import os
import sys
import time
import json
import random
import requests
from datetime import datetime, timezone
from typing import Optional, Dict

# Import strategies from package
from strategies import (
    SniperStrategy, 
    ContrarianStrategy, 
    EnhancedTradingStrategy,
    MomentumStrategy, 
    ArbitrageStrategy
)

def get_user_input(prompt: str, default_val: float) -> float:
    try:
        user_val = input(f"{prompt} (default {default_val}): ").strip()
        if not user_val:
            return default_val
        return float(user_val)
    except ValueError:
        print(f"Invalid input. Using default {default_val}")
        return default_val

class PolyBot:
    def __init__(self, config: Dict):
        self.config = config
        self.bet_size = config.get("bet_size", 5.0)
        self.dry_run = True  # Default to dry run for safety in public version

        # Initialize Strategies with User Config
        print("\nInitializing strategies...")
        self.strat_sniper = SniperStrategy(
            btc_move_threshold=config.get("sniper_threshold", 0.03)
        )
        self.strat_contra = ContrarianStrategy(
            panic_threshold=config.get("contra_panic", 0.75),
            value_threshold=config.get("contra_value", 0.25)
        )
        self.strat_ta = EnhancedTradingStrategy(
            min_confidence=config.get("ta_conf", 0.40)
        )
        self.strat_momentum = MomentumStrategy()
        self.strat_arb = ArbitrageStrategy()  # Default threshold 0.975

        # Bankrolls
        self.bankrolls = {
            "ta": 100.0, "sniper": 100.0, "contrarian": 100.0,
            "momentum": 100.0, "arb": 100.0
        }
        
        # State
        self.active_trades = []
        self.past_trades = {k: [] for k in self.bankrolls}
        self.tick_prices = []
        self.api_failures = {"polymarket": 0, "binance": 0}
        
        # Caching
        self.last_market_info = None
        self.last_market_info_ts = 0
        
        # Logging
        os.makedirs("logs", exist_ok=True)
        self.log_file = open(f"logs/bot_{int(time.time())}.log", "w", encoding="utf-8")
        self.trades_file = "logs/trades.jsonl"
        self._restore_state()

        print(f"\nBot initialized! Starting main loop...")
        print(f"Logging to logs/bot_*.log")
        
    def log(self, msg: str):
        ts = datetime.now().strftime('%H:%M:%S')
        line = f"[{ts}] {msg}"
        print(line)
        self.log_file.write(line + "\n")
        self.log_file.flush()

    def _restore_state(self):
        if not os.path.exists(self.trades_file):
            return
        try:
            with open(self.trades_file, "r") as f:
                for line in f:
                    if not line.strip(): continue
                    t = json.loads(line)
                    s = t.get("strategy")
                    if s in self.bankrolls:
                        self.past_trades[s].append(t)
                        self.bankrolls[s] += t.get("profit", 0)
        except Exception:
            pass

    def _persist_trade(self, trade: Dict):
        try:
            with open(self.trades_file, "a") as f:
                f.write(json.dumps(trade) + "\n")
        except Exception as e:
            self.log(f"Failed to persist trade: {e}")

    def get_btc_price(self) -> Optional[float]:
        try:
            resp = requests.get("https://api.binance.com/api/v3/ticker/price", 
                              params={"symbol": "BTCUSDT"}, timeout=3)
            if resp.status_code == 200:
                return float(resp.json()["price"])
        except:
            pass
        return None

    def get_market_info(self, window_ts: int) -> Optional[Dict]:
        # Simple fetch for public version (Gamma API)
        # Using the same logic as original but simplified structure for readability
        slug = f"btc-updown-5m-{window_ts}"
        url = "https://gamma-api.polymarket.com/events"
        try:
            resp = requests.get(url, params={"slug": slug}, timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                if not data: return None
                
                # Logic to parse Gamma API response (simplified)
                event = data[0]
                markets = event.get("markets", [])
                
                # Try to find UP and DOWN markets
                up_m = next((m for m in markets if "up" in m.get("question", "").lower()), None)
                down_m = next((m for m in markets if "down" in m.get("question", "").lower()), None)
                
                info = {
                    "slug": slug,
                    "window_ts": window_ts,
                    "up_price": 0.5, "down_price": 0.5,
                    "up_token_id": "", "down_token_id": ""
                }
                
                if up_m and down_m:
                    info["up_price"] = float(up_m.get("price", 0.5))
                    info["down_price"] = float(down_m.get("price", 0.5))
                    # Extract token IDs
                    up_ids = json.loads(up_m.get("clobTokenIds", "[]"))
                    down_ids = json.loads(down_m.get("clobTokenIds", "[]"))
                    if up_ids: info["up_token_id"] = up_ids[0]
                    if down_ids: info["down_token_id"] = down_ids[0]
                    return info
                    
        except Exception:
            pass
        return None

    def get_executable_price(self, token_id: str) -> Optional[float]:
        # CLOB fetch
        if not token_id: return None
        try:
            resp = requests.get("https://clob.polymarket.com/book", 
                              params={"token_id": token_id}, timeout=3)
            if resp.status_code == 200:
                return float(resp.json()["asks"][0]["price"])
        except:
            pass
        return None

    def process_trade(self, strategy: str, signal: Dict, market_info: Optional[Dict], window_close: int):
        direction = signal["direction"]
        
        # Get price
        price = None
        if market_info:
            tid = market_info.get(f"{direction}_token_id")
            price = self.get_executable_price(tid)
            
        if price is None:
            # Fallback to signal price or market info price
            price = signal.get("entry_price") or signal.get("token_price")
            if market_info and not price:
                price = market_info.get(f"{direction}_price")
                
        if not price:
            return

        # Bankroll check
        if self.bankrolls[strategy] < self.bet_size:
            return

        # Execute (Paper)
        shares = self.bet_size / price
        self.log(f"  >>> {strategy.upper()} TRADE: {direction} @ {price:.3f} | Shares: {shares:.2f}")
        
        self.active_trades.append({
            "strategy": strategy,
            "direction": direction,
            "bet": self.bet_size,
            "shares": shares,
            "price": price,
            "window_close": window_close,
            "trade_time": datetime.now(timezone.utc).isoformat(),
            "signal_reason": signal.get("reason", "")
        })

    def check_outcomes(self):
        now = int(time.time())
        remaining = []
        for t in self.active_trades:
            if now > t['window_close'] + 5: # check outcome
                # Simply assume 50/50 for this public demo if we cant check binance efficiently
                # But let's try to check binance
                res = self.check_binance_outcome(t['window_close'] - 300)
                if res:
                    won = (res == t['direction'])
                    pnl = (t['shares'] - t['bet']) if won else -t['bet']
                    self.bankrolls[t['strategy']] += pnl
                    t['won'] = won
                    t['profit'] = pnl
                    self.log(f"  RESULT {t['strategy']}: {'WIN' if won else 'LOSS'} (${pnl:.2f})")
                    self.past_trades[t['strategy']].append(t)
                    self._persist_trade(t)
                else:
                    remaining.append(t)
            else:
                remaining.append(t)
        self.active_trades = remaining

    def check_binance_outcome(self, ts: int) -> Optional[str]:
        try:
            resp = requests.get("https://api.binance.com/api/v3/klines",
                              params={"symbol": "BTCUSDT", "interval": "5m", 
                                     "startTime": ts*1000, "limit": 1}, timeout=5)
            k = resp.json()[0]
            return "up" if float(k[4]) >= float(k[1]) else "down"
        except:
            return None

    def run(self):
        current_window_ts = 0
        has_traded = {k: False for k in self.bankrolls}
        
        print("\nBot running. Press Ctrl+C to stop.")
        
        while True:
            try:
                now = int(time.time())
                window_ts = now - (now % 300)
                window_close = window_ts + 300
                time_to_close = window_close - now
                elapsed = 300 - time_to_close
                
                if window_ts != current_window_ts:
                    self.log(f"\n--- NEW WINDOW {window_ts} ---")
                    current_window_ts = window_ts
                    has_traded = {k: False for k in has_traded}
                    self.strat_sniper.reset_window()
                    self.strat_momentum.reset_window()
                    self.tick_prices = []
                    
                    # Print bankrolls
                    b_str = " | ".join([f"{k.upper()}:${v:.0f}" for k,v in self.bankrolls.items()])
                    self.log(f"Bankrolls: {b_str}")

                # Fetch Data
                market_info = self.get_market_info(window_ts)
                btc_price = self.get_btc_price()
                
                if btc_price:
                    self.tick_prices.append((time.time(), btc_price))
                    self.strat_momentum.on_tick(btc_price, elapsed // 60)
                    
                    if market_info:
                        market_info["btc_price"] = btc_price

                # 1. Sniper
                if not has_traded["sniper"] and time_to_close > 5:
                    sig = self.strat_sniper.analyze(window_ts, market_info)
                    if sig:
                        self.process_trade("sniper", sig, market_info, window_close)
                        has_traded["sniper"] = True

                # 2. Contrarian
                if not has_traded["contrarian"] and 10 < time_to_close < 120:
                    sig = self.strat_contra.analyze(window_ts, market_info)
                    if sig and sig.get("quality") in ["EXCELLENT", "GREAT", "GOOD"]:
                        self.process_trade("contrarian", sig, market_info, window_close)
                        has_traded["contrarian"] = True

                # 3. TA
                if not has_traded["ta"] and time_to_close > 10:
                    sig = self.strat_ta.analyze(window_ts, self.tick_prices, btc_price)
                    if sig and sig["confidence"] > self.strat_ta.min_confidence:
                        self.process_trade("ta", sig, market_info, window_close)
                        has_traded["ta"] = True

                # 4. Momentum
                if not has_traded["momentum"] and btc_price:
                    sig = self.strat_momentum.analyze(btc_price, elapsed)
                    if sig:
                        self.log(f"  MOMENTUM: {sig['reason']}")
                        self.process_trade("momentum", sig, market_info, window_close)
                        has_traded["momentum"] = True
                        
                # 5. Arbitrage
                if not has_traded["arb"] and market_info:
                    # Need executable prices
                    up_p = self.get_executable_price(market_info.get("up_token_id"))
                    down_p = self.get_executable_price(market_info.get("down_token_id"))
                    if up_p and down_p:
                        sig = self.strat_arb.analyze(up_p, down_p)
                        if sig:
                            self.process_trade("arb", sig, market_info, window_close)
                            has_traded["arb"] = True

                self.check_outcomes()
                time.sleep(1)
                
            except KeyboardInterrupt:
                print("\nStopping...")
                break
            except Exception as e:
                print(f"Error: {e}")
                time.sleep(5)

if __name__ == "__main__":
    print("Welcome to Polymarket Bot Setup")
    print("-------------------------------")
    
    cfg = {}
    cfg["bet_size"] = get_user_input("Bet Size ($)", 5.0)
    cfg["sniper_threshold"] = get_user_input("Sniper BTC Move Threshold (%)", 0.03)
    cfg["contra_panic"] = get_user_input("Contrarian Panic Threshold ($)", 0.75)
    cfg["contra_value"] = get_user_input("Contrarian Value Threshold ($)", 0.25)
    cfg["ta_conf"] = get_user_input("Enhanced TA Confidence Threshold (0-1)", 0.40)
    
    bot = PolyBot(cfg)
    bot.run()
