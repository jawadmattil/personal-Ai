import os, re, requests
from flask import Flask, request, jsonify

app = Flask(__name__)

VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "mysecret123")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "").strip()
_raw_id = os.environ.get("PHONE_NUMBER_ID", "14656864309828225")
PHONE_NUMBER_ID = re.sub(r'\D', '', _raw_id)
GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

def ask_gemini(user_text):
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_KEY}"
        headers = {"Content-Type": "application/json"}
        data = {
            "contents": [{"parts": [{"text": f"You are a helpful personal AI assistant on 【entity-WhatsApp¦canonical_name=WhatsApp】. Reply short, friendly, in same language as user. User: {user_text}"}]}]
        }
        r = requests.post(url, headers=headers, json=data, timeout=30)
        print(f"GEMINI STATUS: {r.status_code} {r.text[:500]}", flush=True)
        if r.status_code == 200:
            return r.json()["candidates"][0]["content"]["parts"][0]["text"]
        return "Sorry, AI is busy. Try again."
    except Exception as e:
        print(f"GEMINI ERROR: {e}", flush=True)
        return "Sorry, something went wrong."

def send_whatsapp(to, text):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
    data = {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}}
    r = requests.post(url, headers=headers, json=data)
    print(f"【entity-WHATSAPP¦canonical_name=WhatsApp】 SEND STATUS: {r.status_code} {r.text[:500]}", flush=True)
    return r

@app.route("/webhook", methods=["GET"])
def verify():
    if request.args.get("hub.verify_token") == VERIFY_TOKEN:
        return request.args.get("hub.challenge")
    return "Forbidden", 403

@app.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json()
    print(f"INCOMING: {data}", flush=True)
    try:
        entry = data["entry"][0]["changes"][0]["value"]
        if "messages" in entry:
            msg = entry["messages"][0]
            from_number = msg["from"]
            user_text = msg.get("text", {}).get("body", "")
            print(f"FROM {from_number} TEXT {user_text}", flush=True)
            reply = ask_gemini(user_text)
            send_whatsapp(from_number, reply)
    except Exception as e:
        print(f"WEBHOOK ERROR: {e}", flush=True)
    return jsonify({"status": "ok"}), 200

@app.route("/", methods=["GET"])
def home():
    return "Personal AI - Gemini is Live!"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
