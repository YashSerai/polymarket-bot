import sys
import os
sys.path.append(os.getcwd())
try:
    from strategies import SniperStrategy, ContrarianStrategy, EnhancedTradingStrategy, MomentumStrategy, ArbitrageStrategy
    print("Strategy imports successful")
    # We can't import run_bot easily because it has code that runs on import (user input) if not guarded properly?
    # run_bot has `if __name__ == "__main__":` which guards the input.
    # But it has imports at top level.
    import run_bot
    print("run_bot import successful")
except Exception as e:
    print(f"Import failed: {e}")
    sys.exit(1)
