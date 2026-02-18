# Polymarket Trading Bot (Public Edition)

This is a modular trading bot for Polymarket's BTC-UP/DOWN-5min markets. It includes 5 distinct strategies and a simulator for paper trading.

## Strategies

1. **Sniper**: Uses high-frequency latency arbitrage to catch moves before Polymarket prices update.
2. **Contrarian**: Buys the cheap side when the crowd panic-buys the other side (Value Betting).
3. **Enhanced TA**: Uses RSI, EMA, Order Book Imbalance, and CVD to predict direction.
4. **Momentum**: Tracks price magnitude and candle consistency within the window.
5. **Arbitrage**: Detects risk-free opportunities where UP + DOWN cost < $1.00.

## Installation

### Prerequisites
- Python 3.8+
- Internet connection (for Binance & Polymarket APIs)

### Setup (Windows)
1. Open PowerShell or Command Prompt.
2. Create unique environment:
   ```powershell
   python -m venv venv
   ```
3. Activate environment:
   ```powershell
   .\venv\Scripts\activate
   ```
4. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

### Setup (Mac/Linux)
1. Open Terminal.
2. Create environment:
   ```bash
   python3 -m venv venv
   ```
3. Activate environment:
   ```bash
   source venv/bin/activate
   ```
4. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Usage

Run the bot with the following command:

```bash
python run_bot.py
```

### Configuration
On startup, you will be prompted to enter configuration values. Press ENTER to accept defaults.

- **Bet Size**: Amount to wager per trade (Default: $5.00)
- **Sniper Threshold**: % change in BTC price needed to trigger a trade (Default: 0.03%)
- **Contrarian Panic**: Price above which we consider a side "overbought" (Default: $0.75)
- **Contrarian Value**: Price below which we buy (Default: $0.25)
- **TA Confidence**: Minimum confidence score (0-1) to take a TA trade (Default: 0.40)

## Disclaimer
This software is for educational purposes only. Trading predicted markets involves risk. The authors are not responsible for financial losses.
