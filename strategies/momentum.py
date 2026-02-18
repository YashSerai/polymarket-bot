#!/usr/bin/env python3
"""
Momentum Persistence Strategy
Tracks BTC price movement within the 5-minute window for:
1. Early Magnitude: Large move (>$100) in first 2 minutes
2. Consistency: 3 or 4 consecutive minute candles in same direction
"""

from typing import Optional, Dict

class MomentumStrategy:
    def __init__(self):
        # State tracking
        self.window_open_btc = None
        self.minute_btc_prices = {}  # {minute_index: {"open": price, "close": price}}
        self.has_triggered = False

    def reset_window(self):
        """Reset state at the start of a new window"""
        self.window_open_btc = None
        self.minute_btc_prices = {}
        self.has_triggered = False

    def on_tick(self, btc_price: float, current_minute: int):
        """Update internal state with latest BTC price"""
        if self.window_open_btc is None:
            self.window_open_btc = btc_price
            
        # Track per-minute open/close
        if current_minute not in self.minute_btc_prices:
            self.minute_btc_prices[current_minute] = {"open": btc_price, "close": btc_price}
        else:
            self.minute_btc_prices[current_minute]["close"] = btc_price

    def analyze(self, btc_price: float, elapsed_seconds: int) -> Optional[Dict]:
        """
        Analyze logic for Momentum Persistence
        """
        if self.has_triggered:
            return None
            
        if btc_price is None or self.window_open_btc is None:
            return None
            
        current_minute = elapsed_seconds // 60
        
        # Build list of completed minute directions
        completed_minutes = []
        for m in sorted(self.minute_btc_prices.keys()):
            if m < current_minute:  # Only count completed minutes
                mp = self.minute_btc_prices[m]
                direction = "up" if mp["close"] >= mp["open"] else "down"
                completed_minutes.append(direction)

        n_completed = len(completed_minutes)

        # 1. Early Magnitude: BTC moved >$100 in first 2 min
        if elapsed_seconds >= 120 and n_completed >= 2:
            btc_dollar_move = abs(btc_price - self.window_open_btc)
            if btc_dollar_move >= 100:
                mag_dir = "up" if btc_price > self.window_open_btc else "down"
                mag_conf = 0.88 if btc_dollar_move < 200 else 0.93
                
                self.has_triggered = True
                return {
                    "direction": mag_dir,
                    "reason": "momentum_magnitude",
                    "btc_move": btc_dollar_move,
                    "confidence": mag_conf,
                    "edge": f"BTC moved ${btc_dollar_move:.0f} in {elapsed_seconds}s"
                }

        # 2. 4-min consistency (strongest)
        if n_completed >= 4:
            if all(d == completed_minutes[0] for d in completed_minutes[:4]):
                cons_dir = completed_minutes[0]
                self.has_triggered = True
                return {
                    "direction": cons_dir,
                    "reason": "momentum_4min",
                    "confidence": 0.96,
                    "candles": completed_minutes[:4],
                    "edge": "4 consecutive minute candles in same direction"
                }

        # 3. 3-min consistency
        elif n_completed >= 3:
            if all(d == completed_minutes[0] for d in completed_minutes[:3]):
                cons_dir = completed_minutes[0]
                self.has_triggered = True
                return {
                    "direction": cons_dir,
                    "reason": "momentum_3min",
                    "confidence": 0.80,
                    "candles": completed_minutes[:3],
                    "edge": "3 consecutive minute candles in same direction"
                }
                
        return None
