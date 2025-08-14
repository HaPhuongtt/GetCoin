import requests

TOKEN = "7725614230:AAHrJTu1PH3X1u5gDpeSM-b7q-6Ol_l7rhU"  # Token gốc
CHAT_ID = "-1002459459209"  # Chat ID
MESSAGE = "Xin chào từ bot!"

url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
print("DEBUG URL:", url)  # In ra để kiểm tra
payload = {
    "chat_id": CHAT_ID,
    "text": MESSAGE
}

r = requests.post(url, data=payload)
print(r.json())
