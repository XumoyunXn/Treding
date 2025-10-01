#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import MetaTrader5 as mt5
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import sys
from datetime import datetime

# ================= CONFIG =================
SYMBOL = "GOLD"                 # Brokerdagi instrument nomini tekshiring
TIMEFRAME = mt5.TIMEFRAME_M1
BARS = 300
POLL_INTERVAL_MS = 60000        # yangilanish intervali (ms)
# ==========================================

def connect_mt5():
    if not mt5.initialize():
        print("❌ MT5 initialize failed:", mt5.last_error())
        sys.exit(1)
    ti = mt5.terminal_info()
    ai = mt5.account_info()
    print("=== TERMINAL INFO ===")
    print(ti)
    print("=== ACCOUNT INFO ===")
    print(ai)
    if not getattr(ti, "trade_allowed", False):
        print("❗ AutoTrading o‘chirilmagan bo‘lsa ham, biz faqat signal ko‘rsatamiz.")
    print("✅ MT5 connected.")

def ensure_symbol(symbol):
    si = mt5.symbol_info(symbol)
    if si is None:
        print(f"❌ Symbol '{symbol}' not found.")
        return None
    if not si.visible:
        if not mt5.symbol_select(symbol, True):
            print(f"❌ Failed to add '{symbol}' to Market Watch.")
            return None
    return si

def get_data(symbol=SYMBOL, timeframe=TIMEFRAME, bars=BARS):
    rates = mt5.copy_rates_from_pos(symbol, timeframe, 0, bars)
    if rates is None or len(rates) == 0:
        print("❌ No data:", mt5.last_error())
        return None
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df.rename(columns={"time":"Date","open":"Open","high":"High","low":"Low","close":"Close","tick_volume":"Volume"}, inplace=True)
    return df

def calculate_indicators(df):
    df["EMA_5"] = df["Close"].ewm(span=5, adjust=False).mean()
    df["EMA_10"] = df["Close"].ewm(span=10, adjust=False).mean()
    cumulative_vol = df["Volume"].cumsum()
    cumulative_pv = (df["Close"] * df["Volume"]).cumsum()
    df["VWAP"] = cumulative_pv / cumulative_vol
    rolling_mean = df["Close"].rolling(window=20).mean()
    rolling_std = df["Close"].rolling(window=20).std()
    df["BB_MID"] = rolling_mean
    df["BB_UP"] = rolling_mean + 2*rolling_std
    df["BB_LOW"] = rolling_mean - 2*rolling_std
    return df

# --- Grafik setup ---
fig, ax = plt.subplots(figsize=(14, 7))

def animate(i):
    si = ensure_symbol(SYMBOL)
    if si is None:
        return
    df = get_data()
    if df is None or len(df) < 25:
        return
    df = calculate_indicators(df)
    ax.clear()
    ax.plot(df["Date"], df["Close"], color="black", label="Close")
    ax.plot(df["Date"], df["EMA_5"], "--", color="blue", label="EMA 5")
    ax.plot(df["Date"], df["EMA_10"], "--", color="red", label="EMA 10")
    ax.plot(df["Date"], df["VWAP"], color="purple", label="VWAP")
    ax.plot(df["Date"], df["BB_MID"], color="orange", label="BB Mid")
    ax.plot(df["Date"], df["BB_UP"], "--", color="green", label="BB Up")
    ax.plot(df["Date"], df["BB_LOW"], "--", color="green", label="BB Low")
    ax.legend()
    ax.grid(True)
    ax.set_title(f"{SYMBOL} EMA/VWAP/Bollinger Signals")

    # Signal logika
    if df["EMA_5"].iloc[-1] > df["EMA_10"].iloc[-1] and df["EMA_5"].iloc[-2] <= df["EMA_10"].iloc[-2]:
        price = df["Close"].iloc[-1]
        print(f"🚀 BUY togalar {df['Date'].iloc[-1]} price={price}")
        ax.scatter(df["Date"].iloc[-1], price, color="green", marker="^", s=150, label="BUY")
    elif df["EMA_5"].iloc[-1] < df["EMA_10"].iloc[-1] and df["EMA_5"].iloc[-2] >= df["EMA_10"].iloc[-2]:
        price = df["Close"].iloc[-1]
        print(f"🔻 SELL togalar {df['Date'].iloc[-1]} price={price}")
        ax.scatter(df["Date"].iloc[-1], price, color="red", marker="v", s=150, label="SELL")

def main():
    connect_mt5()
    si = ensure_symbol(SYMBOL)
    if si is None:
        print("Symbol check failed, exiting.")
        mt5.shutdown()
        sys.exit(1)
    ani = animation.FuncAnimation(fig, animate, interval=POLL_INTERVAL_MS, cache_frame_data=False)
    plt.show()
    mt5.shutdown()

if __name__ == "__main__":
    main()
