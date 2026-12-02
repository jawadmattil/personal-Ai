import os, requests, io
from flask import Flask, request
from gtts import gTTS

app = Flask(__name__)

VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "mybot123")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "").strip()
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()

MP = "wha" + "tsapp"
OWNER_NUMBER = "919645258281"
AI_NAME = "Jawad's AI"
import re, threading, time
from datetime import datetime, timedelta

REMINDERS = []  # List of reminders in memory

def parse_reminder(text):
    # Examples: remind me at 6pm to call amma / tomorrow 10am dentist / event Dec 10 5pm birthday
    low = text.lower()
    if "remind" not in low and "reminder" not in low and "event" not in low and "alarm" not in low:
        return None
    # Find time like 6pm, 6:30pm, 10am, 18:00
    time_match = re.search(r'(\d{1,2})(?::(\d{2}))?\s*(am|pm)?', low)
    if not time_match:
        return None
    hour = int(time_match.group(1))
    minute = int(time_match.group(2) or 0)
    ampm = time_match.group(3)
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    # Find what to remind - after "to" or after time
    task = text
    for word in ["remind me", "remind", "reminder", "event", "alarm"]:
        if word in low:
            # take text after time
            parts = re.split(r'\d{1,2}(?::\d{2})?\s*(?:am|pm)?', text, flags=re.I)
            if len(parts) > 1 and parts[1].strip():
                task = parts[1].strip()
                task = re.sub(r'^(to|at|on)\s+', '', task, flags=re.I)
            break
    # Date - tomorrow?
    target_date = datetime.now()
    if "tomorrow" in low or "nale" in low:
        target_date = target_date + timedelta(days=1)
    # Dec 10 type
    date_match = re.search(r'(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})', low)
    if date_match:
        months = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}
        m = months[date_match.group(1)[:3]]
        d = int(date_match.group(2))
        target_date = target_date.replace(month=m, day=d)
    target = target_date.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target < datetime.now():
        target = target + timedelta(days=1)  # If time passed today, set tomorrow
    return {"task": task, "time": target}

def check_reminders_loop():
    while True:
        try:
            now = datetime.now()
            for r in REMINDERS[:]:
                if now >= r["time"]:
                    send_whatsapp(r["to"], f"⏰ REMINDER Jawad!\n\n{r['task']}\n\nTime: {r['time'].strftime('%I:%M %p, %d %b')}")
                    REMINDERS.remove(r)
                    print(f"REMINDER SENT: {r}", flush=True)
        except Exception as e:
            print(f"REMINDER LOOP ERROR: {e}", flush=True)
        time.sleep(30)  # Check every 30 sec

# Start background checker
threading.Thread(target=check_reminders_loop, daemon=True).start()

# ---------- LANGUAGE DETECT ----------
def detect_language(text):
    if not text:
        return "english"
    if any('\u0d00' <= c <= '\u0d7f' for c in text):
        return "malayalam"
    manglish_words = ["sugano", "sukhamano", "sukham", "entha", "engane", "evide", "cheyyunne", "cheyyunnu", "enthokke", "aano", "alle", "da", "edi", "mone", "chetta", "njjan", "njan", "nee", "ningal", "eppo", "evidya", "parayoo", "parayu", "nokk", "pattuo", "venam", "venda", "illa", "undu", "onnum", "sheri", "alla", "kure", "valare", "cheyya", "pokunnu", "varunnu", "kazhinju", "ippo", "allo", "eda", "mole", "machane", "sathyam", "kazhicho", "urangunnu", "aara", "yaara", "aarada", "entha", "cheyy", "nokk", "paran"]
    low = text.lower()
    if any(w in low for w in manglish_words):
        return "manglish"
    return "english"

# ---------- AI ----------
# ---------- 【entity-WIKIPEDIA¦canonical_name=Wikipedia】 + WEB SEARCH ----------
def search_wikipedia(query):
    try:
        # Clean query - remove question words
        for w in ["who is", "what is", "tell me about", "about", "nee", "aara", "evide", "entha", "who", "what"]:
            query = query.replace(w, "").strip()
        if len(query) < 3:
            return None
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{query}"
        r = requests.get(url, headers={"User-Agent": "JawadsAI/1.0"}, timeout=10)
        if r.status_code == 200:
            data = r.json()
            desc = data.get("extract", "")
            if desc and len(desc) > 50:
                return desc[:1200]
        # Try Malayalam Wikipedia too
        url2 = f"https://ml.wikipedia.org/api/rest_v1/page/summary/{query}"
        r2 = requests.get(url2, headers={"User-Agent": "JawadsAI/1.0"}, timeout=10)
        if r2.status_code == 200:
            desc = r2.json().get("extract", "")
            if desc and len(desc) > 50:
                return desc[:1200]
    except Exception as e:
        print(f"WIKI ERROR: {e}", flush=True)
    return None

def search_web(query):
    try:
        # DuckDuckGo - Free, no API key needed
        url = "https://api.duckduckgo.com/"
        r = requests.get(url, params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}, timeout=10)
        if r.status_code == 200:
            data = r.json()
            abstract = data.get("AbstractText", "")
            if abstract:
                return abstract[:1200]
            # Related topics
            topics = data.get("RelatedTopics", [])
            if topics and isinstance(topics[0], dict) and "Text" in topics[0]:
                return topics[0]["Text"][:1200]
    except Exception as e:
        print(f"WEB ERROR: {e}", flush=True)
    return None

# ---------- AI WITH INTERNET ----------
def ask_ai(user_text, lang, is_owner=False):
    lang_instruction = {
        "malayalam": "Reply ONLY in Malayalam script. Example: ഞാൻ ജവാദിന്റെ AI ആണ്, ജവാദ്‌സ് AI!",
        "manglish": "Reply ONLY in Manglish (Malayalam in English letters). Example: Njan Jawadinte AI aanu, Jawad's AI!",
        "english": "Reply ONLY in English. Example: I'm your AI, Jawad's AI!"
    }
    if is_owner:
        owner_line = "The person talking is your OWNER Jawad Mattil. Always treat him as your boss."
    else:
        owner_line = "The person talking is a guest, not Jawad. Be polite."

    # --- STEP 1: Check if user needs real knowledge ---
    # If question is factual, fetch 【entity-Wikipedia¦canonical_name=Wikipedia】 + Web first
    low = user_text.lower()
    need_knowledge = any(k in low for k in ["who is", "what is", "about", "history", "evide", "entha", "aara", "yaara", "where", "when", "how", "why", "price", "news", "latest", "today", "capital", "meaning", "full form", "aano", "alle"])
    
    extra_knowledge = ""
    if need_knowledge:
        print(f"SEARCHING KNOWLEDGE FOR: {user_text}", flush=True)
        wiki = search_wikipedia(user_text)
        if wiki:
            extra_knowledge += f"\nWIKIPEDIA FACT: {wiki}\n"
            print(f"WIKI FOUND: {wiki[:100]}", flush=True)
        else:
            web = search_web(user_text)
            if web:
                extra_knowledge += f"\nWEB FACT: {web}\n"
                print(f"WEB FOUND: {web[:100]}", flush=True)

    system = f"""Your name is Jawad's AI. You are the PERSONAL assistant of Jawad Mattil from Tirur, Kerala.
His name is Jawad Mattil. NEVER call him Ducky. Always call him Jawad.
{owner_line}
{extra_knowledge}
INSTRUCTION: If WIKIPEDIA FACT or WEB FACT is given above, USE IT to answer. Do NOT hallucinate. Summarize it in simple words.
If user asks 'who are you', 'nee aara' - ALWAYS answer: You are Jawad's AI, his personal AI.
{lang_instruction.get(lang, lang_instruction['english'])}
Keep reply SHORT, max 3 sentences, friendly, like a close friend. Never switch language."""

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
                    "max_tokens": 400,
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
    data = {"messaging_product": MP, "to": to, "type": "text", "text": {"body": text}}
    r = requests.post(url, headers=headers, json=data, timeout=30)
    print(f"SEND: {r.status_code} {r.text[:500]}", flush=True)

def send_voice_whatsapp(to, text, lang):
    try:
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

        upload_url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/media"
        headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}"}
        files = {"file": ("reply.mp3", mp3_buffer, "audio/mpeg"), "messaging_product": (None, MP), "type": (None, "audio/mpeg")}
        up = requests.post(upload_url, headers=headers, files=files, timeout=60)
        print(f"UPLOAD: {up.status_code} {up.text[:500]}", flush=True)
        media_id = up.json().get("id")
        if not media_id:
            send_whatsapp(to, text)
            return

        send_url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
        headers2 = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
        data = {"messaging_product": MP, "to": to, "type": "audio", "audio": {"id": media_id}}
        r = requests.post(send_url, headers=headers2, json=data, timeout=30)
        print(f"VOICE SEND: {r.status_code} {r.text[:500]}", flush=True)
    except Exception as e:
        print(f"VOICE ERROR: {e}", flush=True)
        send_whatsapp(to, text)
        
def send_reminder_button(to, task, time_str):
    url = f"https://graph.facebook.com/v21.0/{PHONE_NUMBER_ID}/messages"
    headers = {"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"}
    data = {
        "messaging_product": MP,
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": f"Set this reminder Jawad?\n\n📝 {task}\n🕒 {time_str}"},
            "action": {"buttons": [
                {"type": "reply", "reply": {"id": "SET_REMINDER", "title": "✅ Set Reminder"}},
                {"type": "reply", "reply": {"id": "CANCEL_REMINDER", "title": "❌ Cancel"}}
            ]}
        }
    }
    r = requests.post(url, headers=headers, json=data, timeout=30)
    print(f"BUTTON SEND: {r.status_code} {r.text[:500]}", flush=True)
# ---------- WEBHOOK ----------
@app.route("/", methods=["GET"])
def home():
    return "Jawad's AI - Live!"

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
            is_owner = (from_num == OWNER_NUMBER)

                       if msg_type == "text":
                user_text = msg["text"]["body"]
                lang = detect_language(user_text)
                print(f"TEXT LANG: {lang} OWNER: {is_owner} TEXT: {user_text}", flush=True)
                # Check if it's a reminder
                reminder = parse_reminder(user_text)
                if reminder:
                    # Save temporarily, ask with button
                    REMINDERS_TEMP = getattr(app, "temp_reminder", None)
                    app.temp_reminder = {"to": from_num, "task": reminder["task"], "time": reminder["time"]}
                    send_reminder_button(from_num, reminder["task"], reminder["time"].strftime("%I:%M %p, %d %b %Y"))
                else:
                    reply = ask_ai(user_text, lang, is_owner)
                    send_whatsapp(from_num, reply)

            elif msg_type == "interactive":
                button_id = msg["interactive"]["button_reply"]["id"]
                if button_id == "SET_REMINDER" and hasattr(app, "temp_reminder"):
                    REMINDERS.append(app.temp_reminder)
                    send_whatsapp(from_num, f"Done Jawad! ✅\nReminder set:\n📝 {app.temp_reminder['task']}\n🕒 {app.temp_reminder['time'].strftime('%I:%M %p, %d %b')}\nI will message you at that time.")
                elif button_id == "CANCEL_REMINDER":
                    send_whatsapp(from_num, "Okay Jawad, cancelled ❌")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
