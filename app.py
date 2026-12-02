import os, requests, io
from flask import Flask, request
from gtts import gTTS

app = Flask(__name__)

VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "mybot123")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "").strip()
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()

# ---------- LANGUAGE DETECT ----------
def detect_language(text):
    if not text:
        return "english"
    # 1. Malayalam script -> Malayalam
    if any('\u0d00' <= c <= '\u0d7f' for c in text):
        return "malayalam"
    # 2. Manglish words -> Manglish
    manglish_words = ["sugano", "sukhamano", "sukham", "entha", "engane", "evide", "cheyyunne", "cheyyunnu", "enthokke", "aano", "alle", "da", "edi", "mone", "chetta", "njjan", "njan", "nee", "ningal", "eppo", "evidya", "parayoo", "parayu", "nokk", "pattuo", "venam", "venda", "illa", "undu", "onnum", "sheri", "alla", "kure", "valare", "entha", "cheyya", "pokunnu", "varunnu", "kazhinju", "ippo", "allo", "eda", "mole", "machane", "sathyam", "paisa", "food", "kazhicho", "urangunno"]
    low = text.lower()
    if any(w in low for w in manglish_words):
        return "manglish"
    return "english"

# ---------- AI ----------
def ask_ai(user_text, lang):
    lang_instruction = {
        "malayalam": "Reply ONLY in Malayalam script (മലയാളം). Example: സുഖമാണ് ജവാദ്! നീ എന്തൊക്കെ ചെയ്യുന്നു?",
        "manglish": "Reply ONLY in Manglish (Malayalam written in English letters). Example: Sugam aanu Jawad! Nee entha cheyyunne?",
        "english": "Reply ONLY in English. Example: I'm good Jawad! What are you doing?"
    }
    system = f"""You are the PERSONAL assistant of Jawad Mattil from Tirur, Kerala.
His name is Jawad Mattil. NEVER call him Ducky, Ducky Barton, or any other name. Always call him Jawad.
{lang_instruction.get(lang, lang_instruction['english'])}
Keep reply SHORT, max 2 sentences, friendly, like a close Malayali friend. Never switch language."""

    for model in ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]:
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user_text}
                    ],
                    "max_tokens": 300,
                    "temperature": 0.7
                },
                timeout=30
            )
            print(f"GROQ {model} {r.status_code}", flush=True)
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
        except Exception as e:
            print(f"GROQ ERROR: {e}", flush=True)
            continue
    return "Sorry, AI is busy. Try again."

def translate_manglish_to_malayalam_script(manglish_text):
    """For voice: Manglish (Latin) -> Malayalam script so voice sounds correct"""
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
            json={
                "model": "openai/gpt-oss-20b",
                "messages": [
                    {"role": "system", "content": "Translate Manglish (Malayalam in English letters) to Malayalam script ONLY. Return only Malayalam script, no English, no explanation."},
                    {"role": "user", "content": manglish_text}
                ],
                "max_tokens": 300,
                "temperature": 0.1
            },
            timeout=20
        )
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"TRANSLATE ERROR: {e}", flush=True)
    return manglish_text

# ---------- VOICE TRANSCRIBE ----------
def transcribe_audio(media_id):
    try:
        url = f"https://graph.facebook.com/v21.0/{media_id}"
        headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
        r = requests.get(url, headers=headers, timeout=30)
        download_url = r.json().get("url")
        if not download_url:
            return None
        audio_data = requests.get(download_url, headers=headers, timeout=30).content
        # NO language forced - auto detect English / Malayalam / Manglish
        tr = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {GROQ_KEY}"},
            files={"file": ("voice.ogg", audio_data, "audio/ogg")},
            data={"model": "whisper-large-v3"},
            timeout=60
        )
        print(f"WHISPER STATUS: {tr.status_code} {tr.text[:400]}", flush=True)
        if tr.status_code == 200:
            return tr.json().get("text")
        return None
    except Exception as e:
        print(f"TRANSCRIBE ERROR: {e}", flush=True)
        return None

# ---------- SEND ----------
def send_whatsapp(to, text):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
    data = {"messaging_product": "【entity-whatsapp¦canonical_name=WhatsApp】", "to": to, "type": "text", "text": {"body": text}}
    r = requests.post(url, headers=headers, json=data, timeout=30)
    print(f"【entity-WHATSAPP¦canonical_name=WhatsApp】 SEND: {r.status_code}", flush=True)

def send_voice_whatsapp(to, text, lang):
    try:
        # Decide voice language
        # Malayalam -> ml voice with Malayalam script
        # Manglish -> Convert to Malayalam script, then ml voice (same spoken language)
        # English -> en voice
        if lang == "malayalam":
            tts_text = text
            tts_lang = "ml"
        elif lang == "manglish":
            tts_text = translate_manglish_to_malayalam_script(text)
            tts_lang = "ml"
            print(f"MANGLISH TO MALAYALAM FOR VOICE: {tts_text}", flush=True)
        else:
            tts_text = text
            tts_lang = "en"

        print(f"TTS LANG: {tts_lang} TEXT: {tts_text}", flush=True)

        tts = gTTS(text=tts_text, lang=tts_lang, slow=False)
        mp3_buffer = io.BytesIO()
        tts.write_to_fp(mp3_buffer)
        mp3_buffer.seek(0)

        # Upload to 【entity-WhatsApp¦canonical_name=WhatsApp】
        upload_url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/media"
        headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
        files = {"file": ("reply.mp3", mp3_buffer, "audio/mpeg"), "messaging_product": (None, "【entity-whatsapp¦canonical_name=WhatsApp】"), "type": (None, "audio/mpeg")}
        up = requests.post(upload_url, headers=headers, files=files, timeout=60)
        print(f"UPLOAD STATUS: {up.status_code}", flush=True)
        media_id = up.json().get("id")
        if not media_id:
            send_whatsapp(to, text)
            return

        send_url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
        headers2 = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
        data = {"messaging_product": "【entity-whatsapp¦canonical_name=WhatsApp】", "to": to, "type": "audio", "audio": {"id": media_id}}
        r = requests.post(send_url, headers=headers2, json=data, timeout=30)
        print(f"VOICE SEND STATUS: {r.status_code}", flush=True)
    except Exception as e:
        print(f"VOICE SEND ERROR: {e}", flush=True)
        send_whatsapp(to, text)

# ---------- WEBHOOK ----------
@app.route("/", methods=["GET"])
def home():
    return "Jawad's Personal AI - Live!"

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

            # --- TEXT ---
            if msg_type == "text":
                user_text = msg["text"]["body"]
                lang = detect_language(user_text)
                print(f"TEXT LANG: {lang} TEXT: {user_text}", flush=True)
                reply = ask_ai(user_text, lang)
                send_whatsapp(from_num, reply)

            # --- VOICE ---
            elif msg_type == "audio":
                send_whatsapp(from_num, "Kettu... onnu wait cheyyu 🎧")
                user_text = transcribe_audio(msg["audio"]["id"])
                print(f"TRANSCRIBED: {user_text}", flush=True)
                if user_text:
                    lang = detect_language(user_text)
                    print(f"VOICE LANG DETECTED: {lang}", flush=True)
                    reply = ask_ai(f"[Voice message]: {user_text}", lang)
                    send_voice_whatsapp(from_num, reply, lang)
                else:
                    send_whatsapp(from_num, "Voice kettilla Jawad, onnu koode ayachoo?")

            else:
                send_whatsapp(from_num, "Text allel voice ayachu Jawad, njan reply tharam 🙂")
    except Exception as e:
        print(f"WEBHOOK ERROR: {e}", flush=True)
    return "OK", 200

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
