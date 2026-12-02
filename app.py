import os, json, requests
from flask import Flask, request, jsonify
from dotenv import load_dotenv

load_dotenv()
app = Flask(__name__)

TOKEN = os.getenv("WHATSAPP_TOKEN", "")
PHONE_ID = os.getenv("PHONE_NUMBER_ID", "")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "mysecret123")

def get_ai_reply(text):
    key = os.getenv("GEMINI_API_KEY", "")
    if not key:
        return "Gemini key missing in Render"
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.0-flash:generateContent?key={key}"
        payload = {
            "contents": [{"parts": [{"text": f"You are a helpful personal AI assistant on WhatsApp. Reply short and friendly. User: {text}"}]}]
        }
        r = requests.post(url, json=payload, timeout=30)
        data = r.json()
        print("GEMINI STATUS:", r.status_code, flush=True)
        print("GEMINI RESPONSE:", str(data)[:500], flush=True)
        if "candidates" in data:
            return data["candidates"][0]["content"]["parts"][0]["text"]
        else:
            return f"Gemini error: {data}"
    except Exception as e:
        print("GEMINI ERROR:", e, flush=True)
        return f"AI error: {e}"

@app.route("/", methods=["GET"])
def home():
    return "Personal AI is running!"

@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        if request.args.get("hub.verify_token") == VERIFY_TOKEN:
            return request.args.get("hub.challenge"), 200
        return "Invalid token", 403
    try:
        data = request.get_json()
        print("INCOMING:", json.dumps(data)[:500], flush=True)
        entry = data["entry"][0]["changes"][0]["value"]
        if "messages" in entry:
            msg = entry["messages"][0]
            from_num = msg["from"]
            text = msg["text"]["body"]
            print(f"FROM {from_num} TEXT {text}", flush=True)
            reply = get_ai_reply(text)
            print(f"REPLY: {reply[:100]}", flush=True)
            url = f"https://graph.facebook.com/v21.0/{PHONE_ID}/messages"
            headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
            payload = {"messaging_product": "whatsapp", "to": from_num, "type": "text", "text": {"body": reply}}
            resp = requests.post(url, headers=headers, json=payload)
            print(f"WHATSAPP SEND STATUS: {resp.status_code} BODY: {resp.text[:500]}", flush=True)
        else:
            print("No messages in entry, got:", list(entry.keys()), flush=True)
    except Exception as e:
        print("Webhook error:", e, flush=True)
    return "OK", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
