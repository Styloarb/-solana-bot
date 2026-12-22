import os
import requests
from datetime import datetime
from zoneinfo import ZoneInfo

TOPIC = os.getenv("NTFY_TOPIC")
SYMBOL = "SOLUSDT"
MIN_RR = 3.0

def get_candles(interval, limit=100):
    kraken_interval = 240 if interval == "4h" else 15
    url = "https://api.kraken.com/0/public/OHLC"
    r = requests.get(url, params={"pair": "SOLUSD", "interval": kraken_interval}, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    r.raise_for_status()
    data = r.json()
    result = data["result"]
    key = [k for k in result.keys() if k != "last"][0]
    candles = []
    for c in result[key]:
        candles.append({
            "time": c[0],
            "open": float(c[1]),
            "high": float(c[2]),
            "low": float(c[3]),
            "close": float(c[4]),
        })
    return candles[-limit:]

def find_swings(candles, left=2, right=2):
    swings = []
    for i in range(left, len(candles) - right):
        window = candles[i-left:i+right+1]
        if candles[i]["high"] == max(c["high"] for c in window):
            swings.append((i, candles[i]["high"], "high"))
        if candles[i]["low"] == min(c["low"] for c in window):
            swings.append((i, candles[i]["low"], "low"))
    return swings

def get_trend(swings):
    highs = [p for _, p, k in swings if k == "high"][-2:]
    lows = [p for _, p, k in swings if k == "low"][-2:]
    if len(highs) < 2 or len(lows) < 2:
        return "neutral"
    if highs[-1] > highs[-2] and lows[-1] > lows[-2]:
        return "bullish"
    if highs[-1] < highs[-2] and lows[-1] < lows[-2]:
        return "bearish"
    return "neutral"

def notify(title, message):
    requests.post(f"https://ntfy.sh/{TOPIC}", data=message.encode(),
                  headers={"Title": title, "Priority": "high", "Tags": "chart_with_upwards_trend"}, timeout=20)

def main():
    now_london = datetime.now(ZoneInfo("Europe/London"))
    print(f"London time: {now_london:%Y-%m-%d %H:%M}")
    if not (8 <= now_london.hour < 17):
        print("Outside London session, no check.")
        return

    htf = get_candles("4h")
    ltf = get_candles("15m")
    price = ltf[-1]["close"]
    htf_swings, ltf_swings = find_swings(htf), find_swings(ltf)
    trend, ltf_trend = get_trend(htf_swings), get_trend(ltf_swings)
    print(f"SOL price: {price} | 4H trend: {trend} | 15m trend: {ltf_trend}")

    if trend == "neutral" or trend != ltf_trend:
        print("No confirmed entry.")
        return

    htf_highs = [p for _, p, k in htf_swings if k == "high"]
    htf_lows = [p for _, p, k in htf_swings if k == "low"]
    ltf_highs = [p for _, p, k in ltf_swings if k == "high"]
    ltf_lows = [p for _, p, k in ltf_swings if k == "low"]
    if not all([htf_highs, htf_lows, ltf_highs, ltf_lows]):
        print("Not enough swings.")
        return

    signal = None
    if trend == "bearish" and price < ltf_lows[-1]:
        sl, tp = ltf_highs[-1], htf_lows[-1]
        risk, reward = sl - price, price - tp
        if risk > 0 and reward / risk >= MIN_RR:
            signal = ("SHORT", sl, tp, reward / risk)

    if trend == "bullish" and price > ltf_highs[-1]:
        sl, tp = ltf_lows[-1], htf_highs[-1]
        risk, reward = price - sl, tp - price
        if risk > 0 and reward / risk >= MIN_RR:
            signal = ("LONG", sl, tp, reward / risk)

    if not signal:
        print("No confirmed entry / RR below 1:3.")
        return

    direction, sl, tp, rr = signal
    msg = f"SOL/USDT {direction} confirmed\nEntry: {price}\nStop Loss: {sl}\nTake Profit: {tp}\nRR: 1:{rr:.2f}\n4H trend: {trend}, 15m break confirmed"
    print(msg)
    notify(f"Solana {direction} Entry", msg)

if __name__ == "__main__":
    main()
