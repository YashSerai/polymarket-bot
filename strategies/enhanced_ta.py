#!/usr/bin/env python3
"""
Enhanced Technical Analysis Strategy with Order Flow Indicators
Combines TA with Binance order book imbalance, CVD, and volume delta
"""

import time
import requests
from collections import deque
from typing import Dict, List, Optional, Tuple

class EnhancedTradingStrategy:
    def __init__(self, min_confidence: float = 0.40):
        self.binance_api = "https://api.binance.com/api/v3"
        self.min_confidence = min_confidence
        self.last_data = {}
        
        # Order flow tracking
        self.trade_history = deque(maxlen=1000)
        self.cvd = 0
        
    def get_btc_price(self) -> float:
        """Get current BTC price from Binance"""
        try:
            resp = requests.get(f"{self.binance_api}/ticker/price", 
                              params={"symbol": "BTCUSDT"}, 
                              timeout=5)
            resp.raise_for_status()
            return float(resp.json()["price"])
        except Exception as e:
            raise Exception(f"Failed to fetch BTC price: {e}")
            
    def get_orderbook(self, limit: int = 100) -> Dict:
        """Fetch order book depth"""
        try:
            resp = requests.get(f"{self.binance_api}/depth",
                              params={"symbol": "BTCUSDT", "limit": limit},
                              timeout=5)
            resp.raise_for_status()
            data = resp.json()
            self.last_data["orderbook"] = data
            return data
        except:
            return self.last_data.get("orderbook", {"bids": [], "asks": []})
            
    def get_recent_trades(self, limit: int = 100) -> List:
        """Fetch recent trades"""
        try:
            resp = requests.get(f"{self.binance_api}/trades",
                              params={"symbol": "BTCUSDT", "limit": limit},
                              timeout=5)
            resp.raise_for_status()
            data = resp.json()
            self.last_data["trades"] = data
            return data
        except:
            return self.last_data.get("trades", [])
            
    def calculate_obi(self, orderbook: Dict, depth_levels: int = 20) -> float:
        """Order Book Imbalance (OBI)"""
        if not orderbook.get("bids") or not orderbook.get("asks"):
            return 0
            
        bids = orderbook["bids"][:depth_levels]
        asks = orderbook["asks"][:depth_levels]
        
        bid_volume = sum(float(b[1]) for b in bids)
        ask_volume = sum(float(a[1]) for a in asks)
        
        total = bid_volume + ask_volume
        if total == 0:
            return 0
            
        return (bid_volume - ask_volume) / total
        
    def calculate_cvd(self, trades: List) -> float:
        """Cumulative Volume Delta (CVD)"""
        for trade in trades:
            qty = float(trade["qty"])
            is_buyer_maker = trade.get("isBuyerMaker", False)
            
            if is_buyer_maker:
                self.cvd -= qty
            else:
                self.cvd += qty
        return self.cvd
        
    def calculate_volume_delta_1m(self, trades: List) -> float:
        """1-minute volume delta"""
        now = time.time() * 1000
        one_min_ago = now - 60000
        
        buy_vol = 0
        sell_vol = 0
        
        for trade in trades:
            if int(trade["time"]) < one_min_ago:
                continue
            qty = float(trade["qty"])
            is_buyer_maker = trade.get("isBuyerMaker", False)
            if is_buyer_maker:
                sell_vol += qty
            else:
                buy_vol += qty
        return buy_vol - sell_vol
        
    def detect_walls(self, orderbook: Dict, current_price: float) -> Dict:
        """Detect buy/sell walls"""
        if not orderbook.get("bids") or not orderbook.get("asks"):
            return {"buy_wall": None, "sell_wall": None}
            
        all_bids = [float(b[1]) for b in orderbook["bids"]]
        all_asks = [float(a[1]) for a in orderbook["asks"]]
        
        avg_bid_vol = sum(all_bids) / len(all_bids) if all_bids else 0
        avg_ask_vol = sum(all_asks) / len(all_asks) if all_asks else 0
        
        buy_wall = None
        sell_wall = None
        
        for bid in orderbook["bids"][:20]:
            price = float(bid[0])
            volume = float(bid[1])
            if volume > avg_bid_vol * 3:
                buy_wall = {"price": price, "volume": volume, 
                           "distance_pct": (current_price - price) / current_price * 100}
                break
                
        for ask in orderbook["asks"][:20]:
            price = float(ask[0])
            volume = float(ask[1])
            if volume > avg_ask_vol * 3:
                sell_wall = {"price": price, "volume": volume,
                            "distance_pct": (price - current_price) / current_price * 100}
                break
                
        return {"buy_wall": buy_wall, "sell_wall": sell_wall}
    
    def get_candles(self, interval: str = "1m", limit: int = 100) -> List[List]:
        try:
            resp = requests.get(f"{self.binance_api}/klines",
                              params={"symbol": "BTCUSDT", "interval": interval, "limit": limit},
                              timeout=10)
            resp.raise_for_status()
            candles = resp.json()
            self.last_data["candles"] = candles
            return candles
        except:
            return self.last_data.get("candles", [])

    def calculate_ema(self, prices: List[float], period: int) -> List[float]:
        if len(prices) < period:
            return []
        ema = []
        multiplier = 2 / (period + 1)
        sma = sum(prices[:period]) / period
        ema.append(sma)
        for price in prices[period:]:
            ema_val = (price - ema[-1]) * multiplier + ema[-1]
            ema.append(ema_val)
        return ema
        
    def calculate_rsi(self, prices: List[float], period: int = 14) -> Optional[float]:
        if len(prices) < period + 1:
            return None
        gains, losses = [], []
        for i in range(1, len(prices)):
            change = prices[i] - prices[i-1]
            gains.append(max(0, change))
            losses.append(abs(min(0, change)))
        if len(gains) < period:
            return None
        avg_gain = sum(gains[-period:]) / period
        avg_loss = sum(losses[-period:]) / period
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return 100 - (100 / (1 + rs))

    def get_window_open_price(self, window_ts: int) -> Optional[float]:
        try:
            resp = requests.get(f"{self.binance_api}/klines",
                              params={"symbol": "BTCUSDT", "interval": "1m",
                                     "startTime": window_ts * 1000, "limit": 1},
                              timeout=10)
            resp.raise_for_status()
            candles = resp.json()
            if candles:
                return float(candles[0][1])
            return None
        except:
            return None

    def analyze_window_delta(self, window_ts: int, current_price: float) -> Tuple[float, float]:
        window_open = self.get_window_open_price(window_ts)
        if not window_open:
            return 0, 0
        delta_pct = (current_price - window_open) / window_open * 100
        abs_delta = abs(delta_pct)
        if abs_delta > 0.10:
            weight = 7
        elif abs_delta > 0.02:
            weight = 5
        elif abs_delta > 0.005:
            weight = 3
        elif abs_delta > 0.001:
            weight = 1
        else:
            weight = 0
        signal = weight if delta_pct > 0 else -weight
        return signal, delta_pct
        
    def analyze_micro_momentum(self, candles: List[List]) -> float:
        if len(candles) < 2:
            return 0
        last_2 = candles[-2:]
        ups = sum(1 for c in last_2 if float(c[4]) >= float(c[1]))
        if ups == 2:
            return 2
        elif ups == 0:
            return -2
        return 0
        
    def analyze_acceleration(self, candles: List[List]) -> float:
        if len(candles) < 3:
            return 0
        prev_move = float(candles[-2][4]) - float(candles[-2][1])
        curr_move = float(candles[-1][4]) - float(candles[-1][1])
        if abs(curr_move) < 0.01:
            return 0
        if curr_move > 0 and prev_move > 0:
            return 1.5 if curr_move > prev_move else 0.5
        elif curr_move < 0 and prev_move < 0:
            return -1.5 if curr_move < prev_move else -0.5
        else:
            return 1.5 if curr_move > 0 else -1.5
            
    def analyze_ema_crossover(self, candles: List[List]) -> float:
        if len(candles) < 21:
            return 0
        closes = [float(c[4]) for c in candles]
        ema9 = self.calculate_ema(closes, 9)
        ema21 = self.calculate_ema(closes, 21)
        if not ema9 or not ema21:
            return 0
        return 1 if ema9[-1] > ema21[-1] else -1
        
    def analyze_rsi(self, candles: List[List]) -> float:
        if len(candles) < 15:
            return 0
        closes = [float(c[4]) for c in candles]
        rsi = self.calculate_rsi(closes, 14)
        if rsi is None:
            return 0
        if rsi > 75:
            return -2
        elif rsi < 25:
            return 2
        elif rsi > 60:
            return -1
        elif rsi < 40:
            return 1
        return 0
        
    def analyze_volume_surge(self, candles: List[List]) -> float:
        if len(candles) < 6:
            return 0
        recent_3_vol = sum(float(c[5]) for c in candles[-3:]) / 3
        prior_3_vol = sum(float(c[5]) for c in candles[-6:-3]) / 3
        if prior_3_vol == 0:
            return 0
        volume_ratio = recent_3_vol / prior_3_vol
        if volume_ratio > 1.5:
            recent_move = float(candles[-1][4]) - float(candles[-3][1])
            return 1 if recent_move > 0 else -1
        return 0
        
    def analyze_tick_trend(self, tick_prices: List[Tuple[float, float]]) -> float:
        if len(tick_prices) < 5:
            return 0
        if len(tick_prices) > 100:
            tick_prices = tick_prices[-100:]
        ups = sum(1 for i in range(1, len(tick_prices)) if tick_prices[i][1] > tick_prices[i-1][1])
        downs = sum(1 for i in range(1, len(tick_prices)) if tick_prices[i][1] < tick_prices[i-1][1])
        total_moves = ups + downs
        if total_moves == 0:
            return 0
        up_pct = ups / total_moves
        down_pct = downs / total_moves
        total_move_pct = (tick_prices[-1][1] - tick_prices[0][1]) / tick_prices[0][1] * 100
        if up_pct > 0.6 and total_move_pct > 0.005:
            return 2
        elif down_pct > 0.6 and total_move_pct < -0.005:
            return -2
        return 0

    def analyze(self, window_ts: int, tick_prices: List[Tuple[float, float]] = None,
                btc_price: float = None) -> Optional[Dict]:
        """
        Complete analysis with order flow enhancement.
        """
        try:
            current_price = btc_price if btc_price is not None else self.get_btc_price()
            candles = self.get_candles(interval="1m", limit=100)
            orderbook = self.get_orderbook(limit=100)
            trades = self.get_recent_trades(limit=200)
            
            if not candles:
                return None
                
            window_delta_signal, window_delta_pct = self.analyze_window_delta(window_ts, current_price)
            micro_momentum = self.analyze_micro_momentum(candles)
            acceleration = self.analyze_acceleration(candles)
            ema_cross = self.analyze_ema_crossover(candles)
            rsi_signal = self.analyze_rsi(candles)
            volume_surge = self.analyze_volume_surge(candles)
            tick_trend = self.analyze_tick_trend(tick_prices or [])
            
            obi = self.calculate_obi(orderbook, depth_levels=20)
            self.calculate_cvd(trades)
            volume_delta_1m = self.calculate_volume_delta_1m(trades)
            walls = self.detect_walls(orderbook, current_price)
            
            obi_signal = 0
            if obi > 0.3: obi_signal = 2
            elif obi > 0.1: obi_signal = 1
            elif obi < -0.3: obi_signal = -2
            elif obi < -0.1: obi_signal = -1
                
            cvd_signal = 0
            if self.cvd > 50: cvd_signal = 1.5
            elif self.cvd < -50: cvd_signal = -1.5
                
            delta_1m_signal = 0
            if volume_delta_1m > 5: delta_1m_signal = 1.5
            elif volume_delta_1m < -5: delta_1m_signal = -1.5
                
            wall_signal = 0
            if walls["buy_wall"] and walls["buy_wall"]["distance_pct"] < 0.5:
                wall_signal += 1
            if walls["sell_wall"] and walls["sell_wall"]["distance_pct"] < 0.5:
                wall_signal -= 1
                
            score = (
                window_delta_signal +
                micro_momentum +
                acceleration +
                ema_cross +
                rsi_signal +
                volume_surge +
                tick_trend +
                obi_signal +
                cvd_signal +
                delta_1m_signal +
                wall_signal
            )
            
            direction = "up" if score > 0 else "down"
            confidence = min(abs(score) / 10.0, 1.0)
            
            return {
                "direction": direction,
                "confidence": confidence,
                "score": score,
                "window_delta_pct": window_delta_pct,
                "components": {
                    "window_delta": window_delta_signal,
                    "micro_momentum": micro_momentum,
                    "acceleration": acceleration,
                    "ema_cross": ema_cross,
                    "rsi": rsi_signal,
                    "volume_surge": volume_surge,
                    "tick_trend": tick_trend,
                    "obi": obi_signal,
                    "cvd": cvd_signal,
                    "volume_delta_1m": delta_1m_signal,
                    "walls": wall_signal
                }
            }
            
        except Exception:
            return None
