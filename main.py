
import os
import json
import urllib.request
import urllib.parse
import urllib.error

# Einstellungen
SYMBOL = "BTCUSDT"
INTERVAL = "4h"
MODEL = "claude-haiku-4-5-20251001"

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
ANTHROPIC_KEY = os.environ["ANTHROPIC_API_KEY"]


def get_json(url, headers=None, data=None):
    req = urllib.request.Request(url, data=data, headers=headers or {})
    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode())


def get_market_data():
    url = (
        "https://data-api.binance.vision/api/v3/klines"
        "?symbol=BTCUSDT&interval=4h&limit=210"
    )
    candles = get_json(url)

    # Nur vollständig abgeschlossene Kerzen
    candles = candles[:-1]

    closes = [float(c[4]) for c in candles]
    highs = [float(c[2]) for c in candles]
    lows = [float(c[3]) for c in candles]
    volumes = [float(c[5]) for c in candles]

    return closes, highs, lows, volumes


def ema(values, period):
    result = values[0]
    multiplier = 2 / (period + 1)

    for value in values[1:]:
        result = value * multiplier + result * (1 - multiplier)

    return result


def rsi(values, period=14):
    changes = [
        values[i] - values[i - 1]
        for i in range(len(values) - period, len(values))
    ]

    gains = sum(max(x, 0) for x in changes) / period
    losses = sum(max(-x, 0) for x in changes) / period

    if losses == 0:
        return 100.0

    return 100 - (100 / (1 + gains / losses))


def atr(highs, lows, closes, period=14):
    ranges = []

    for i in range(len(closes) - period, len(closes)):
        previous = closes[i - 1]
        ranges.append(max(
            highs[i] - lows[i],
            abs(highs[i] - previous),
            abs(lows[i] - previous)
        ))

    return sum(ranges) / len(ranges)


def claude_analysis(metrics):
    prompt = f"""
Du bist ein vorsichtiger BTC-Marktanalyst.
Bewerte ausschließlich die folgenden technischen Daten.
Erfinde keine zusätzlichen Marktdaten.

Daten:
{json.dumps(metrics)}

Antworte auf Deutsch mit:
1. LONG, SHORT oder WAIT
2. Trendbewertung
3. Begründung
4. Wichtigstes Risiko

Kein Hebel. Keine garantierten Gewinne.
Wenn die Daten widersprüchlich sind, wähle WAIT.
Maximal 100 Wörter.
"""

    payload = json.dumps({
        "model": MODEL,
        "max_tokens": 250,
        "messages": [
            {"role": "user", "content": prompt}
        ]
    }).encode()

    headers = {
        "x-api-key": ANTHROPIC_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json"
    }

    result = get_json(
        "https://api.anthropic.com/v1/messages",
        headers=headers,
        data=payload
    )

    return result["content"][0]["text"]


def send_telegram(message):
    url = (
        "https://api.telegram.org/bot"
        + TELEGRAM_TOKEN
        + "/sendMessage"
    )

    data = urllib.parse.urlencode({
        "chat_id": TELEGRAM_CHAT_ID,
        "text": message
    }).encode()

    get_json(url, data=data)


def main():
    closes, highs, lows, volumes = get_market_data()

    if len(closes) < 200:
        raise ValueError("Nicht genügend BTC-Kursdaten")

    price = closes[-1]
    ema50 = ema(closes, 50)
    ema200 = ema(closes, 200)
    rsi14 = rsi(closes)
    atr14 = atr(highs, lows, closes)

    average_volume = sum(volumes[-21:-1]) / 20
    volume_ratio = volumes[-1] / average_volume

    # Grundlegende technische Vorauswahl
    if (
        ema50 > ema200
        and price > ema50
        and 50 < rsi14 < 68
        and volume_ratio > 1.1
    ):
        setup = "LONG-Kandidat"
        stop = price - 1.5 * atr14
        target = price + 2 * atr14

    elif (
        ema50 < ema200
        and price < ema50
        and 32 < rsi14 < 50
        and volume_ratio > 1.1
    ):
        setup = "SHORT-Kandidat"
        stop = price + 1.5 * atr14
        target = price - 2 * atr14

    else:
        setup = "Kein klares Setup"
        stop = None
        target = None

    metrics = {
        "price": round(price, 2),
        "EMA50": round(ema50, 2),
        "EMA200": round(ema200, 2),
        "RSI14": round(rsi14, 2),
        "volume_ratio": round(volume_ratio, 2),
        "ATR14": round(atr14, 2),
        "technical_setup": setup
    }

    analysis = claude_analysis(metrics)

    message = (
        "BTC AI SIGNAL BOT\n\n"
        f"BTC/USDT: {price:,.2f} USD\n"
        f"Zeitrahmen: 4 Stunden\n"
        f"Setup: {setup}\n\n"
        f"EMA 50: {ema50:,.2f}\n"
        f"EMA 200: {ema200:,.2f}\n"
        f"RSI: {rsi14:.2f}\n"
        f"Volumen: {volume_ratio:.2f}x Durchschnitt\n\n"
    )

    if stop is not None:
        message += (
            f"Orientierungseinstieg: {price:,.2f} USD\n"
            f"Stop-Loss: {stop:,.2f} USD\n"
            f"Take-Profit: {target:,.2f} USD\n\n"
        )

    message += (
        "CLAUDE ANALYSE:\n"
        + analysis
        + "\n\nNur Analyse – keine automatische Order."
    )

    send_telegram(message)


if __name__ == "__main__":
    main()
