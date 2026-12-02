import os, requests, io
from flask import Flask, request
from gtts import gTTS

app = Flask(__name__)

VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "mybot123")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "").strip()
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()

def ask_ai(user_text):
    models = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
    for model in models:
        try:
            url = "https://api.groq.com/openai/v1/chat/completions"
            headers = {"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"}
            data = {
                "model": model,
                "messages": [
                    {"role": "system", "content": "You are a helpful personal AI assistant on 【entity-WhatsApp¦canonical_name=WhatsApp】 for Jawad from Kerala. RULE: Always reply in EXACT same language and script as user. If user writes Malayalam script, reply in Malayalam script. If user writes Manglish (Malayalam in English letters), reply in Manglish. If English, reply in English. Never switch language. Keep replies SHORT - max 2 sentences - because it will be spoken as voice. Friendly like a Malayali friend."},
                    {"role": "user", "content": user_text}
                ],
                "max_tokens": 300,
                "temperature": 0.7
            }
            r = requests.post(url, headers=headers, json=data, timeout=30)
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"GROQ ERROR: {e}", flush=True)
            continue
    return "Sorry, AI is busy. Try again."

def transcribe_audio(media_id):
    try:
        url = f"https://graph.facebook.com/v21.0/{media_id}"
        headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
        r = requests.get(url, headers=headers, timeout=30)
        download_url = r.json().get("url")
        if not download_url:
            return None
        audio_data = requests.get(download_url, headers=headers, timeout=30).content
        groq_url = "https://api.groq.com/openai/v1/audio/transcriptions"
        groq_headers = {"Authorization": f"Bearer {GROQ_KEY}"}
        files = {"file": ("voice.ogg", audio_data, "audio/ogg")}
        data = {"model": "whisper-large-v3", "language": "ml"}
        tr = requests.post(groq_url, headers=groq_headers, files=files, data=data, timeout=60)
        print(f"WHISPER STATUS: {tr.status_code} {tr.text[:300]}", flush=True)
        if tr.status_code == 200:
            return tr.json().get("text")
        return None
    except Exception as e:
        print(f"TRANSCRIBE ERROR: {e}", flush=True)
        return None

def send_whatsapp(to, text):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
    data = {"messaging_product": "【entity-whatsapp¦canonical_name=WhatsApp】", "to": to, "type": "text", "text": {"body": text}}
    requests.post(url, headers=headers, json=data, timeout=30)

def send_voice_whatsapp(to, text):
    try:
        # Detect language: Malayalam characters?
        has_malayalam = any('\u0d00' <= c <= '\u0d7f' for c in text)
        lang = "ml" if has_malayalam else "en"
        print(f"TTS LANG: {lang} TEXT: {text}", flush=True)

        # 1. Create voice mp3
        tts = gTTS(text=text, lang=lang, slow=False)
        mp3_buffer = io.BytesIO()
        tts.write_to_fp(mp3_buffer)
        mp3_buffer.seek(0)

        # 2. Upload to WhatsApp
        upload_url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/media"
        headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
        files = {"file": ("reply.mp3", mp3_buffer, "audio/mpeg"), "messaging_product": (None, "whatsapp"), "type": (None, "audio/mpeg")}
        up = requests.post(upload_url, headers=headers, files=files, timeout=60)
        print(f"UPLOAD STATUS: {up.status_code} {up.text[:300]}", flush=True)
        media_id = up.json().get("id")
        if not media_id:
            send_whatsapp(to, text)
            return

        # 3. Send voice message
        send_url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
        headers2 = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
        data = {"messaging_product": "whatsapp", "to": to, "type": "audio", "audio": {"id": media_id}}
        r = requests.post(send_url, headers=headers2, json=data, timeout=30)
        print(f"VOICE SEND STATUS: {r.status_code} {r.text[:300]}", flush=True)
    except Exception as e:
        print(f"VOICE SEND ERROR: {e}", flush=True)
        send_whatsapp(to, text)

@app.route("/", methods=["GET"])
def home():
    return "Personal AI - Text + Voice Live!"

@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        if request.args.get("hub.verify_token") == VERIFY_TOKEN:
            return request.args.get("hub.challenge"), 200
        return "Verification failed", 403
    data = request.get_json(silent=True) or {}
    try:
        entry = data["entry"][0]["changes"][0]["value"]
        if "messages" in entry:
            msg = entry["messages"][0]
            from_num = msg["from"]
            msg_type = msg.get("type")

            if msg_type == "text":
                user_text = msg["text"]["body"]
                reply = ask_ai(user_text)
                send_whatsapp(from_num, reply)

            elif msg_type == "audio":
                send_whatsapp(from_num, "Kettu... onnu wait cheyyu 🎧")
                media_id = msg["audio"]["id"]
                user_text = transcribe_audio(media_id)
                print(f"TRANSCRIBED: {user_text}", flush=True)
                if user_text:
                    reply = ask_ai(f"[Voice message]: {user_text}")
                    # Reply as VOICE in same language
                    send_voice_whatsapp(from_num, reply)
                else:
                    send_whatsapp(from_num, "Voice kettilla, onnu koode ayachoo?")
            else:
                send_whatsapp(from_num, "Text allel voice ayachu 🙂")
    except Exception as e:
        print(f"WEBHOOK ERROR: {e}", flush=True)
    return "OK", 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
