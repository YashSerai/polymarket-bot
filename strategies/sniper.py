#!/usr/bin/env python3
"""
Sniper Strategy - High-Frequency Latency Arbitrage
Catches Polymarket prices lagging behind BTC movement
"""

import requests
from typing import Optional, Dict

class SniperStrategy:
    def __init__(self, btc_move_threshold: float = 0.03):
        self.binance_api = "https://api.binance.com/api/v3"
        self.last_btc_price = None
        self.window_open_price = None
        self.btc_move_threshold = btc_move_threshold
        
    def get_btc_price(self) -> float:
        """Get current BTC price"""
        try:
            resp = requests.get(f"{self.binance_api}/ticker/price",
                              params={"symbol": "BTCUSDT"},
                              timeout=3)
            resp.raise_for_status()
            return float(resp.json()["price"])
        except Exception as e:
            raise Exception(f"Failed to fetch BTC price: {e}")
            
    def get_window_open_price(self, window_ts: int) -> Optional[float]:
        """Get BTC price at window open"""
        try:
            resp = requests.get(f"{self.binance_api}/klines",
                              params={
                                  "symbol": "BTCUSDT",
                                  "interval": "1m",
                                  "startTime": window_ts * 1000,
                                  "limit": 1
                              },
                              timeout=5)
            resp.raise_for_status()
            candles = resp.json()
            if candles:
                return float(candles[0][1])  # Open price
            return None
        except:
            return None
            
    def analyze(self, window_ts: int, market_info: Optional[Dict] = None) -> Optional[Dict]:
        """
        Sniper analysis: Watch for BTC moves that Polymarket hasn't priced in yet
        """
        try:
            # Get window open price if we don't have it
            if self.window_open_price is None:
                self.window_open_price = self.get_window_open_price(window_ts)
                if not self.window_open_price:
                    return None
                    
            # Use shared BTC price from market_info if available
            current_btc = None
            if market_info:
                current_btc = market_info.get("btc_price")
            if current_btc is None:
                current_btc = self.get_btc_price()
            
            # Calculate BTC move from window open
            btc_change_pct = (current_btc - self.window_open_price) / self.window_open_price * 100
            
            # Determine direction using configured threshold
            if btc_change_pct > self.btc_move_threshold:
                direction = "up"
                abs_move = btc_change_pct
            elif btc_change_pct < -self.btc_move_threshold:
                direction = "down"
                abs_move = abs(btc_change_pct)
            else:
                # Not enough movement yet
                return None
                
            # If we have market info (live trading), check token prices
            if market_info:
                up_price = market_info.get("up_price", 0.50)
                down_price = market_info.get("down_price", 0.50)
                
                # Check if the matching side is still cheap (relaxed to $0.50 for live markets)
                if direction == "up" and up_price <= 0.50:
                    return {
                        "direction": "up",
                        "reason": "sniper",
                        "btc_move": btc_change_pct,
                        "token_price": up_price,
                        "edge": "BTC moved {:.2%} but UP token still at ${:.2f}".format(
                            btc_change_pct/100, up_price
                        ),
                        "confidence": min(0.70 + (abs_move * 2), 0.95)
                    }
                elif direction == "down" and down_price <= 0.50:
                    return {
                        "direction": "down",
                        "reason": "sniper",
                        "btc_move": btc_change_pct,
                        "token_price": down_price,
                        "edge": "BTC moved {:.2%} but DOWN token still at ${:.2f}".format(
                            btc_change_pct/100, down_price
                        ),
                        "confidence": min(0.70 + (abs_move * 2), 0.95)
                    }
                else:
                    # BTC moved but tokens already priced it in
                    return None
            else:
                # For dry run without market info
                return {
                    "direction": direction,
                    "reason": "sniper",
                    "btc_move": btc_change_pct,
                    "confidence": min(0.70 + (abs_move * 2), 0.95)
                }
                
        except Exception:
            return None
            
    def reset_window(self):
        """Call this at start of new window"""
        self.window_open_price = None
        self.last_btc_price = None
