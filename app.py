import requests
import time
import webbrowser
import threading
import os
import sys
from flask import Flask, render_template, jsonify, request
from concurrent.futures import ThreadPoolExecutor, as_completed

def resource_path(relative_path):
    """Lấy đường dẫn thật khi chạy .exe"""
    try:
        base_path = sys._MEIPASS  # khi chạy exe
    except Exception:
        base_path = os.path.abspath(".")  # khi chạy code gốc
    return os.path.join(base_path, relative_path)

app = Flask(__name__,
            template_folder=resource_path('templates'),
            static_folder=resource_path('static'))



app = Flask(__name__)

BINANCE_24HR_URL = "https://fapi.binance.com/fapi/v1/ticker/24hr"
BINANCE_KLINE_URL = "https://fapi.binance.com/fapi/v1/klines"
CACHE_TTL = 60
cache_store = {"data_24hr": None, "time_24hr": 0, "valid_coins": None, "time_valid": 0}

TELEGRAM_TOKEN = "7725614230:AAHrJTu1PH3X1u5gDpeSM-b7q-6Ol_l7rhU"
TELEGRAM_CHAT_ID = "-1002459459209"

MAX_THREADS = 10  # Số luồng đồng thời kiểm tra nến 1m


def send_telegram_message(message: str):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "HTML"}
    try:
        requests.post(url, json=payload, timeout=3)
    except Exception as e:
        print("Telegram send error:", e)


def get_24hr_data():
    now = time.time()
    if cache_store["data_24hr"] and now - cache_store["time_24hr"] < CACHE_TTL:
        return cache_store["data_24hr"]

    try:
        resp = requests.get(BINANCE_24HR_URL, timeout=5)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print("Error fetching 24hr data:", e)
        return cache_store["data_24hr"] or []

    cache_store["data_24hr"] = data
    cache_store["time_24hr"] = now
    return data


def format_volume(num):
    """Đổi số sang K/M/B"""
    if num >= 1_000_000_000:
        return f"{num/1_000_000_000:.2f}B"
    elif num >= 1_000_000:
        return f"{num/1_000_000:.2f}M"
    elif num >= 1_000:
        return f"{num/1_000:.2f}K"
    else:
        return str(num)

def check_1m_quote_volume(symbol, threshold=100000):
    """Kiểm tra nến 1 phút ĐÃ ĐÓNG gần nhất của symbol có quoteVolume > threshold không"""
    try:
        params = {
            "symbol": symbol,
            "interval": "1m",
            "limit": 2
        }
        resp = requests.get(BINANCE_KLINE_URL, params=params, timeout=5)
        resp.raise_for_status()
        data = resp.json()
        if not data or len(data) < 2:
            return False

        # Lấy nến đã đóng gần nhất
        last_closed_candle = data[0]
        quote_volume_1m = float(last_closed_candle[7])

        # In ra kết quả
        print(f"{symbol} → {format_volume(quote_volume_1m)} ({quote_volume_1m:.0f}) → {'✅' if quote_volume_1m > threshold else '❌'}")

        return quote_volume_1m > threshold
    except Exception as e:
        print(f"Error checking 1m volume for {symbol}: {e}")
        return False



def get_valid_coins():
    now = time.time()
    if cache_store["valid_coins"] and now - cache_store["time_valid"] < CACHE_TTL:
        return cache_store["valid_coins"]

    data = get_24hr_data()
    filtered = [
        item for item in data
        if item['symbol'].endswith("USDT")
        and not item['symbol'].endswith("BUSDUSDT")
        and 100_000_000 < float(item['quoteVolume']) < 800_000_000
    ]

    # --- Lọc thêm nến 1m quoteVolume > 100M ---
    valid_all = []
    with ThreadPoolExecutor(max_workers=MAX_THREADS) as executor:
        future_to_coin = {executor.submit(check_1m_quote_volume, coin['symbol']): coin for coin in filtered}
        for future in as_completed(future_to_coin):
            coin = future_to_coin[future]
            try:
                if future.result():  # nếu nến 1m thỏa điều kiện
                    valid_all.append(coin)
            except Exception as e:
                print(f"Error processing {coin['symbol']}: {e}")

    # Sắp xếp giảm dần theo priceChangePercent
    valid_all.sort(key=lambda x: float(x['priceChangePercent']), reverse=True)

    cache_store["valid_coins"] = valid_all
    cache_store["time_valid"] = now

    # Gửi danh sách coin qua Telegram
    if valid_all:
        msg = "<b>Danh sách coin lọc được:</b>\n"
        for coin in valid_all:
            change_color = "🟢" if float(coin['priceChangePercent']) >= 0 else "🔴"
            msg += f"{change_color} {coin['symbol']} ({coin['priceChangePercent']}%) Vol: {float(coin['quoteVolume'])/1_000_000:.2f}M\n"
        send_telegram_message(msg)

    return valid_all

@app.route('/detail')
def detail():
    return render_template('detail.html')

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api')
def api():
    valid_all = get_valid_coins()
    result = [
        {
            "symbol": coin['symbol'],
            "changePercent": float(coin['priceChangePercent']),
            "quoteVolume": float(coin['quoteVolume'])
        }
        for coin in valid_all
    ]
    return jsonify({"symbols": result})


if __name__ == '__main__':
    if os.environ.get("WERKZEUG_RUN_MAIN") == "true":
        threading.Timer(1, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(debug=True)