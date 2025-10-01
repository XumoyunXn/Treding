import MetaTrader5 as mt5
import pandas as pd
import time
import telebot
from datetime import datetime, timedelta
import matplotlib.pyplot as plt
import threading
from telebot import types

# === Telegram bot konfiguratsiya ===
API_TOKEN = "8397077006:AAEC7M6R6Fu9J3KqDnRGGIx6ybLRRZvrTuE"
CHAT_ID = "7589484102"
bot = telebot.TeleBot(API_TOKEN)

# === MT5 konfiguratsiya ===
SYMBOL = "GOLD"
TIMEFRAME = mt5.TIMEFRAME_M15

# Risk parametrlari
SL_PIPS = 20
TP_PIPS = 120

# EMA + RSI filter parametrlari
EMA_FAST = 9
EMA_SLOW = 21
EMA_TREND = 50
RSI_PERIOD = 14
RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30

# MT5 ga ulanish
if not mt5.initialize():
    print("❌ MT5 connect error")
    quit()
print("✅ MT5 connected.")

# Signal tarixini saqlash
signal_history = []

# === Funksiyalar ===
def get_signals():
    rates = mt5.copy_rates_from_pos(SYMBOL, TIMEFRAME, 0, 300)
    if rates is None or len(rates) == 0:
        return None

    df = pd.DataFrame(rates)
    df['time'] = pd.to_datetime(df['time'], unit='s')

    # EMA + RSI
    df['EMA_fast'] = df['close'].ewm(span=EMA_FAST).mean()
    df['EMA_slow'] = df['close'].ewm(span=EMA_SLOW).mean()
    df['EMA_trend'] = df['close'].ewm(span=EMA_TREND).mean()
    df['RSI'] = df['close'].rolling(RSI_PERIOD).apply(
        lambda x: ((x.diff().clip(lower=0).sum()) / (x.diff().abs().sum()) * 100) if x.diff().abs().sum() != 0 else 50
    )

    signal = None
    tick = mt5.symbol_info_tick(SYMBOL)
    point = mt5.symbol_info(SYMBOL).point
    signal_time = datetime.now()

    strong_trend_up = df['close'].iloc[-1] > df['EMA_trend'].iloc[-1]*1.01
    strong_trend_down = df['close'].iloc[-1] < df['EMA_trend'].iloc[-1]*0.99

    # EMA crossover + RSI + kuchli trend
    if df['EMA_fast'].iloc[-2] < df['EMA_slow'].iloc[-2] and df['EMA_fast'].iloc[-1] > df['EMA_slow'].iloc[-1]:
        if strong_trend_up and df['RSI'].iloc[-1] < RSI_OVERBOUGHT:
            entry_price = tick.ask
            sl = entry_price - SL_PIPS*point
            tp = entry_price + TP_PIPS*point
            signal = ('BUY', entry_price, sl, tp, signal_time, df)
    elif df['EMA_fast'].iloc[-2] > df['EMA_slow'].iloc[-2] and df['EMA_fast'].iloc[-1] < df['EMA_slow'].iloc[-1]:
        if strong_trend_down and df['RSI'].iloc[-1] > RSI_OVERSOLD:
            entry_price = tick.bid
            sl = entry_price + SL_PIPS*point
            tp = entry_price - TP_PIPS*point
            signal = ('SELL', entry_price, sl, tp, signal_time, df)

    return signal

def send_signal(signal):
    direction, entry, sl, tp, time_signal, df = signal

    # Grafik chizish
    plt.figure(figsize=(12,6))
    plt.plot(df['time'], df['close'], label='Close', color='black')
    plt.plot(df['time'], df['EMA_fast'], label=f'EMA {EMA_FAST}', color='blue')
    plt.plot(df['time'], df['EMA_slow'], label=f'EMA {EMA_SLOW}', color='orange')
    plt.scatter(df['time'].iloc[-1], df['close'].iloc[-1],
                marker='^' if direction=='BUY' else 'v',
                color='green' if direction=='BUY' else 'red',
                s=150, label=f'{direction} Signal')
    plt.legend()
    plt.grid(True)
    filename = f"{direction}_{time_signal.strftime('%H%M%S')}.png"
    plt.savefig(filename)
    plt.close()

    # Telegram xabari
    msg = (f"📢 Signal: {direction}\n"
           f"🕒 Local Time: {time_signal.strftime('%Y-%m-%d %H:%M')}\n"
           f"💰 Entry price: {entry:.2f}\n"
           f"⛔ StopLoss: {sl:.2f}\n"
           f"🎯 TakeProfit: {tp:.2f}\n"
           f"📊 SL/TP = {SL_PIPS}/{TP_PIPS} pips (faqat kuchli trendda!)")
    bot.send_message(CHAT_ID, msg)
    bot.send_photo(CHAT_ID, photo=open(filename,'rb'))

    signal_history.append(signal)

# === /start handler va Button ===
@bot.message_handler(commands=['start'])
def start_handler(message):
    keyboard = types.ReplyKeyboardMarkup(resize_keyboard=True)
    keyboard.row("Oxirgi 1 soat signal", "Oxirgi 3 soat signal")
    welcome_msg = (
        "👋 Xn Signal botiga xush kelibsiz!\n\n"
        "Men sizga 100 va 120 pips yuradigan singnallarni yuboraman.\n"
        "💹 Trading strategy: EMA crossover + 50 EMA trend + RSI filter.\n\n"
        "Pastdagi tugmalar orqali oxirgi 1 yoki 3 soat oldingi signalni ko‘rishingiz mumkin."
    )
    bot.send_message(message.chat.id, welcome_msg, reply_markup=keyboard)

# === Button handler ===
@bot.message_handler(func=lambda message: True)
def button_handler(message):
    if message.text not in ["Oxirgi 1 soat signal", "Oxirgi 3 soat signal"]:
        return

    hours = 1 if message.text == "Oxirgi 1 soat signal" else 3
    cutoff = datetime.now() - timedelta(hours=hours)
    recent_signals = [s for s in signal_history if s[4] >= cutoff]

    if not recent_signals:
        bot.send_message(message.chat.id, f"⚠️ So‘nggi {hours} soat ichida signal topilmadi.")
        return

    for sig in recent_signals:
        direction, entry, sl, tp, time_signal, _ = sig
        msg = (f"📢 Signal: {direction}\n"
               f"🕒 Local Time: {time_signal.strftime('%Y-%m-%d %H:%M')}\n"
               f"💰 Entry price: {entry:.2f}\n"
               f"⛔ StopLoss: {sl:.2f}\n"
               f"🎯 TakeProfit: {tp:.2f}\n"
               f"📊 SL/TP = {SL_PIPS}/{TP_PIPS} pips")
        bot.send_message(message.chat.id, msg)

# === Doimiy tekshirish ===
last_signal_type = None
def main_loop():
    global last_signal_type
    while True:
        signal = get_signals()
        if signal:
            if last_signal_type != signal[0]:
                send_signal(signal)
                last_signal_type = signal[0]
        time.sleep(60)

# === Botni ishga tushirish ===
threading.Thread(target=main_loop, daemon=True).start()
bot.infinity_polling()
