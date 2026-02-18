#!/usr/bin/env python3
"""
Sum-to-One Arbitrage Strategy
Checks if the sum of UP and DOWN ask prices is less than 1.0 (minus fees)
"""

from typing import Optional, Dict

class ArbitrageStrategy:
    def __init__(self, arb_threshold: float = 0.975):
        # 0.975 allows for ~2.5% edge (covers 2% fee + slippage)
        self.arb_threshold = arb_threshold

    def analyze(self, up_ask: float, down_ask: float) -> Optional[Dict]:
        """
        Check for arbitrage opportunity
        """
        if up_ask is None or down_ask is None:
            return None
            
        combined = up_ask + down_ask
        
        if combined < self.arb_threshold:
            profit_per_share = 1.0 - combined
            return {
                "direction": "both",
                "reason": "arb_sum_to_one",
                "confidence": 1.0,
                "combined_price": combined,
                "profit_per_share": profit_per_share,
                "up_price": up_ask,
                "down_price": down_ask,
                "edge": f"Combined price ${combined:.3f} < ${self.arb_threshold:.3f}"
            }
            
        return None
