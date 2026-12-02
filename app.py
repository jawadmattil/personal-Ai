import os, requests
from flask import Flask, request

app = Flask(__name__)

VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "mybot123")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "").strip()
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()

def ask_ai(user_text):
    models = [
        "llama-3.1-8b-instant",
        "openai/gpt-oss-20b",
        "openai/gpt-oss-120b",
        "llama-3.3-70b-versatile"
    ]
    for model in models:
        try:
            url = "https://api.groq.com/openai/v1/chat/completions"
            headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
            data = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are a helpful personal AI assistant on WhatsApp. Reply short, friendly, in same language as user."},
                    {"role": "user", "content": user_text}
                ],
                "max_tokens": 500,
                "temperature": 0.7
            }
            r = requests.post(url, headers=headers, json=data, timeout=30)
            print(f"GROQ TRY {model} STATUS: {r.status_code} {r.text[:400]}", flush=True)
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"GROQ {model} ERROR: {e}", flush=True)
            continue
    return "Sorry, AI is busy. Try again."

def send_whatsapp(to, text):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
    data = {"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}}
    r = requests.post(url, headers=headers, json=data, timeout=30)
    print(f"WHATSAPP SEND STATUS: {r.status_code} {r.text[:300]}", flush=True)

@app.route("/", methods=["GET"])
def home():
    return "Personal AI - Groq (Meta Llama) is Live!"

@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        if request.args.get("hub.verify_token") == VERIFY_TOKEN:
            return request.args.get("hub.challenge"), 200
        return "Verification failed", 403

    data = request.get_json(silent=True) or {}
    print(f"WEBHOOK: {data}", flush=True)
    try:
        entry = data["entry"][0]["changes"][0]["value"]
        if "messages" in entry:
            msg = entry["messages"][0]
            from_num = msg["from"]
            user_text = msg["text"]["body"]
            print(f"FROM {from_num} TEXT {user_text}", flush=True)
            reply = ask_ai(user_text)
            send_whatsapp(from_num, reply)
    except Exception as e:
        print(f"WEBHOOK ERROR: {e}", flush=True)
    return "OK", 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
