#!/usr/bin/env python3
"""
Contrarian Value Betting Strategy
Buys the cheap side when crowd panic-buys the other side
"""

import requests
from typing import Optional, Dict

class ContrarianStrategy:
    def __init__(self, panic_threshold: float = 0.75, value_threshold: float = 0.25):
        self.binance_api = "https://api.binance.com/api/v3"
        self.panic_threshold = panic_threshold
        self.value_threshold = value_threshold
        
    def get_btc_price(self) -> float:
        """Get current BTC price"""
        try:
            resp = requests.get(f"{self.binance_api}/ticker/price",
                              params={"symbol": "BTCUSDT"},
                              timeout=5)
            resp.raise_for_status()
            return float(resp.json()["price"])
        except Exception as e:
            raise Exception(f"Failed to fetch BTC price: {e}")
            
    def analyze(self, window_ts: int, market_info: Optional[Dict] = None) -> Optional[Dict]:
        """
        Contrarian analysis: look for mispricing opportunities
        """
        try:
            # Use shared BTC price from market_info if available
            current_price = None
            if market_info:
                current_price = market_info.get("btc_price")
            if current_price is None:
                current_price = self.get_btc_price()
            
            # If we have market info (live trading), use real token prices
            if market_info:
                up_price = market_info.get("up_price", 0.50)
                down_price = market_info.get("down_price", 0.50)
            else:
                return None
            
            signal = None
            
            # Scenario 1: Crowd buying UP, DOWN is cheap
            if up_price >= self.panic_threshold and down_price <= self.value_threshold:
                signal = {
                    "direction": "down",
                    "reason": "contrarian_value",
                    "entry_price": down_price,
                    "payout_multiple": 1.0 / down_price,
                    "panic_side": "up",
                    "panic_price": up_price,
                    "value_side": "down",
                    "quality": self._assess_opportunity_quality(down_price, up_price)
                }
                
            # Scenario 2: Crowd buying DOWN, UP is cheap
            elif down_price >= self.panic_threshold and up_price <= self.value_threshold:
                signal = {
                    "direction": "up",
                    "reason": "contrarian_value",
                    "entry_price": up_price,
                    "payout_multiple": 1.0 / up_price,
                    "panic_side": "down",
                    "panic_price": down_price,
                    "value_side": "up",
                    "quality": self._assess_opportunity_quality(up_price, down_price)
                }
                
            if signal:
                # Add confidence based on opportunity quality
                signal["confidence"] = self._calculate_confidence(signal)
                signal["current_price"] = current_price
                signal["window_ts"] = window_ts
                
            return signal
            
        except Exception:
            return None
            
    def _assess_opportunity_quality(self, cheap_price: float, expensive_price: float) -> str:
        """
        Assess opportunity quality
        """
        if cheap_price <= 0.03 and expensive_price >= 0.95:
            return "EXCELLENT"
        elif cheap_price <= 0.05 and expensive_price >= 0.93:
            return "GREAT"
        elif cheap_price <= 0.07 and expensive_price >= 0.90:
            return "GOOD"
        else:
            return "MARGINAL"
            
    def _calculate_confidence(self, signal: Dict) -> float:
        """
        Calculate confidence based on entry price and panic level
        """
        entry_price = signal["entry_price"]
        panic_price = signal["panic_price"]
        
        # Base confidence from payout multiple
        if entry_price <= 0.03:
            base = 0.80
        elif entry_price <= 0.05:
            base = 0.70
        elif entry_price <= 0.07:
            base = 0.60
        else:
            base = 0.40
            
        # Boost for extreme panic
        panic_boost = 0
        if panic_price >= 0.97:
            panic_boost = 0.15
        elif panic_price >= 0.95:
            panic_boost = 0.10
        elif panic_price >= 0.93:
            panic_boost = 0.05
            
        return min(0.95, base + panic_boost)
