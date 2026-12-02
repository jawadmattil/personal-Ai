"""
Jawad's AI - FULL FINAL CODE - Reminder On-Time Fix
Features: Text/Voice, Malayalam/Manglish/English, 【entity-Wikipedia¦canonical_name=Wikipedia】+Web,
Reminders IST + File Save + UptimeRobot Check + Call Reminder Voice
"""
import os
import re
import io
import json
import time
import threading
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from flask import Flask, request
from gtts import gTTS

app = Flask(__name__)

# ---------- CONFIG ----------
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "mybot123")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "").strip()
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "").strip()
GROQ_KEY = os.environ.get("GROQ_API_KEY", "").strip()
OWNER_NUMBER = os.environ.get("OWNER_NUMBER", "").strip()

MP = "wha" + "tsapp"
AI_NAME = "Jawad's AI"
GRAPH_URL = "https://graph.facebook.com/v21.0"
GROQ_URL = "https://api.groq.com/openai/v1"
MAX_TEXT_LEN = 1000

IST = ZoneInfo("Asia/Kolkata")
def now_ist():
    return datetime.now(IST)

TEMP_REMINDERS = {}

# ---------- HELPERS ----------
def safe_text(text, max_len=MAX_TEXT_LEN):
    if not isinstance(text, str):
        return ""
    return text.strip()[:max_len]

def detect_language(text):
    if not text:
        return "english"
    if any("\u0d00" <= c <= "\u0d7f" for c in text):
        return "malayalam"
    manglish = ["sugano", "sukham", "entha", "engane", "evide", "aano", "njan", "nee", "ningal", "eppo", "parayu", "aara", "yaara", "cheyy", "nale", "vilikk", "vilich"]
    low = text.lower()
    if any(w in low for w in manglish):
        return "manglish"
    return "english"

# ---------- KNOWLEDGE ----------
def search_wikipedia(query):
    try:
        clean = re.sub(r"[^a-zA-Z0-9 ]", "", query.lower())
        for w in ["who is", "what is", "tell me about", "about"]:
            clean = clean.replace(w, "").strip()
        if len(clean) < 3:
            return None
        for lang in ["en", "ml"]:
            r = requests.get(
                f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{clean}",
                headers={"User-Agent": "JawadsAI/1.0"}, timeout=8
            )
            if r.status_code == 200:
                desc = r.json().get("extract", "")
                if len(desc) > 50:
                    return desc[:1000]
    except Exception:
        pass
    return None

def search_web(query):
    try:
        r = requests.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"},
            timeout=8
        )
        if r.status_code == 200:
            data = r.json()
            if data.get("AbstractText"):
                return data["AbstractText"][:1000]
            topics = data.get("RelatedTopics", [])
            if topics and isinstance(topics[0], dict) and "Text" in topics[0]:
                return topics[0]["Text"][:1000]
    except Exception:
        pass
    return None

# ---------- AI ----------
def ask_ai(user_text, lang, is_owner=False):
    instructions = {
        "malayalam": "Reply ONLY in Malayalam script.",
        "manglish": "Reply ONLY in Manglish (Malayalam in English letters).",
        "english": "Reply ONLY in English."
    }
    owner_line = "Talking to OWNER Jawad Mattil. Treat as boss." if is_owner else "Talking to a guest. Be polite."
    extra = ""
    low = user_text.lower()
    if any(k in low for k in ["who is", "what is", "about", "history", "where", "when", "price", "news", "capital", "meaning"]):
        wiki = search_wikipedia(user_text)
        extra = f"\nWIKIPEDIA FACT: {wiki}\n" if wiki else ""
        if not extra:
            web = search_web(user_text)
            if web:
                extra = f"\nWEB FACT: {web}\n"
    system = f"""Your name is {AI_NAME}. Personal assistant of Jawad Mattil from Tirur, Kerala.
{owner_line}
{extra}
If asked 'who are you / nee aara' - say you are Jawad's AI, his personal AI.
{instructions.get(lang, instructions['english'])}
Keep reply SHORT, max 3 sentences, friendly. Never switch language."""
    for model in ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]:
        try:
            r = requests.post(
                f"{GROQ_URL}/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                json={"model": model,
                      "messages": [{"role": "system", "content": system},
                                   {"role": "user", "content": user_text}],
                      "max_tokens": 400, "temperature": 0.7},
                timeout=25
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
        except Exception:
            continue
    return "Sorry, AI is busy. Try again."

def translate_manglish(text):
    try:
        r = requests.post(
            f"{GROQ_URL}/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
            json={"model": "openai/gpt-oss-20b",
                  "messages": [{"role": "system", "content": "Translate Manglish to Malayalam script ONLY. Return only Malayalam script."},
                               {"role": "user", "content": text}],
                  "max_tokens": 300, "temperature": 0.1},
            timeout=15
        )
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"]
    except Exception:
        pass
    return text

# ---------- REMINDER - IST + FILE SAVE + ON-TIME FIX ----------
REMINDERS_FILE = "reminders.json"

def load_reminders():
    try:
        if os.path.exists(REMINDERS_FILE):
            with open(REMINDERS_FILE, "r") as f:
                data = json.load(f)
                out = []
                for r in data:
                    r["time"] = datetime.fromisoformat(r["time"])
                    if r["time"].tzinfo is None:
                        r["time"] = r["time"].replace(tzinfo=IST)
                    out.append(r)
                return out
    except Exception as e:
        print(f"LOAD REMINDER ERROR: {e}", flush=True)
    return []

def save_reminders():
    try:
        data = []
        for r in REMINDERS:
            data.append({"to": r["to"], "task": r["task"], "time": r["time"].isoformat(), "is_call": r.get("is_call", False)})
        with open(REMINDERS_FILE, "w") as f:
            json.dump(data, f)
    except Exception as e:
        print(f"SAVE REMINDER ERROR: {e}", flush=True)

REMINDERS = load_reminders()
print(f"LOADED REMINDERS: {len(REMINDERS)}", flush=True)

def parse_reminder(text):
    low = text.lower()
    if not any(k in low for k in ["remind", "reminder", "event", "alarm", "orima", "call"]):
        return None

    # Time: 5:42pm, 6pm, 18:00
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", low)
    if not m:
        return None
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0

    # NEW TASK LOGIC - Remove all junk words, what remains is task
    task = text
    # Remove: remind me, reminder, event, alarm
    task = re.sub(r"(remind me|remind|reminder|event|alarm)", "", task, flags=re.I)
    # Remove: time like 5:42pm, 5:42 pm, 6pm
    task = re.sub(r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?", "", task, flags=re.I)
    # Remove: today, tomorrow, nale, innu, on, at, to, on Dec 10, Dec 10
    task = re.sub(r"\b(today|tomorrow|nale|innu|on|at|to|for)\b", "", task, flags=re.I)
    task = re.sub(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}", "", task, flags=re.I)
    task = re.sub(r"\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", "", task, flags=re.I)
    task = re.sub(r"\d{1,2}[/-]\d{1,2}([/-]\d{2,4})?", "", task)
    task = re.sub(r"\s+", " ", task).strip(" ,.:")
    # If task empty or just "today" / "call" -> use default
    if not task or task.lower() in ["today", "tomorrow", "call", "me"]:
        task = "Call reminder"
    if "call" in low and "call" not in task.lower():
        task = f"CALL: {task}"

    is_call = "call" in low or "vilikk" in low or "vilich" in low

    # DATE - IST
    target = now_ist()
    if "tomorrow" in low or "nale" in low:
        target += timedelta(days=1)
    dm = re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})", low)
    dm2 = re.search(r"(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", low)
    dm3 = re.search(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", low)
    months = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}
    try:
        if dm:
            target = target.replace(month=months[dm.group(1)[:3]], day=int(dm.group(2)))
        elif dm2:
            target = target.replace(month=months[dm2.group(2)[:3]], day=int(dm2.group(1)))
        elif dm3:
            target = target.replace(day=int(dm3.group(1)), month=int(dm3.group(2)))
    except ValueError:
        pass
    target = target.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target < now_ist():
        target += timedelta(days=1)
    print(f"REMINDER PARSED IST: {task} at {target} is_call={is_call}", flush=True)
    return {"task": task, "time": target, "is_call": is_call}
def check_and_send_reminders():
    now = now_ist()
    changed = False
    for item in REMINDERS[:]:
        if now >= item["time"]:
            print(f"FIRING REMINDER: {item} NOW: {now}", flush=True)
            try:
                if item.get("is_call"):
                    call_text = f"Jawad, time aayi! {item['task']}. Ippo vilikku."
                    lang = detect_language(item['task'])
                    send_voice(item["to"], call_text, lang)
                    time.sleep(2)
                    send_text(item["to"], f"📞 CALL REMINDER Jawad!\n\n{item['task']}\n\nTime: {item['time'].strftime('%I:%M %p, %d %b %Y')} (IST)")
                else:
                    send_text(item["to"], f"⏰ REMINDER Jawad!\n\n{item['task']}\n\nTime: {item['time'].strftime('%I:%M %p, %d %b %Y')} (IST)")
            except Exception as e:
                print(f"REMINDER SEND FAIL: {e}", flush=True)
            REMINDERS.remove(item)
            changed = True
    if changed:
        save_reminders()
    return changed

def reminder_worker():
    while True:
        try:
            check_and_send_reminders()
        except Exception as e:
            print(f"REMINDER LOOP ERROR: {e}", flush=True)
        time.sleep(20)

threading.Thread(target=reminder_worker, daemon=True).start()

# ---------- SEND ----------
def send_text(to, text):
    try:
        r = requests.post(
            f"{GRAPH_URL}/{PHONE_NUMBER_ID}/messages",
            headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"},
            json={"messaging_product": MP, "to": to, "type": "text", "text": {"body": safe_text(text)}},
            timeout=20
        )
        print(f"SEND: {r.status_code}", flush=True)
    except Exception as e:
        print(f"SEND ERROR: {e}", flush=True)

def send_reminder_button(to, task, time_str):
    try:
        requests.post(
            f"{GRAPH_URL}/{PHONE_NUMBER_ID}/messages",
            headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"},
            json={"messaging_product": MP, "to": to, "type": "interactive",
                  "interactive": {"type": "button",
                                "body": {"text": f"Set this reminder Jawad?\n\n📝 {task}\n🕒 {time_str} (IST)"},
                                "action": {"buttons": [
                                    {"type": "reply", "reply": {"id": "SET_REMINDER", "title": "✅ Set Reminder"}},
                                    {"type": "reply", "reply": {"id": "CANCEL_REMINDER", "title": "❌ Cancel"}}
                                ]}}},
            timeout=20
        )
    except Exception as e:
        print(f"BUTTON ERROR: {e}", flush=True)

def send_voice(to, text, lang):
    try:
        if lang == "malayalam":
            tts_text, tts_lang = text, "ml"
        elif lang == "manglish":
            tts_text, tts_lang = translate_manglish(text), "ml"
        else:
            tts_text, tts_lang = text, "en"
        tts = gTTS(text=tts_text, lang=tts_lang, slow=False)
        buf = io.BytesIO()
        tts.write_to_fp(buf)
        buf.seek(0)
        up = requests.post(
            f"{GRAPH_URL}/{PHONE_NUMBER_ID}/media",
            headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"},
            files={"file": ("reply.mp3", buf, "audio/mpeg"),
                   "messaging_product": (None, MP), "type": (None, "audio/mpeg")},
            timeout=40
        )
        media_id = up.json().get("id") if up.status_code == 200 else None
        if not media_id:
            send_text(to, text)
            return
        requests.post(
            f"{GRAPH_URL}/{PHONE_NUMBER_ID}/messages",
            headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"},
            json={"messaging_product": MP, "to": to, "type": "audio", "audio": {"id": media_id}},
            timeout=20
        )
    except Exception:
        send_text(to, text)

def transcribe_audio(media_id):
    try:
        r = requests.get(f"{GRAPH_URL}/{media_id}", headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"}, timeout=20)
        url = r.json().get("url")
        if not url:
            return None
        audio = requests.get(url, headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"}, timeout=20).content
        tr = requests.post(
            f"{GROQ_URL}/audio/transcriptions",
            headers={"Authorization": f"Bearer {GROQ_KEY}"},
            files={"file": ("voice.ogg", audio, "audio/ogg")},
            data={"model": "whisper-large-v3"}, timeout=50
        )
        if tr.status_code == 200:
            return tr.json().get("text")
    except Exception:
        pass
    return None

# ---------- WEBHOOK + DEBUG ROUTES ----------
@app.route("/", methods=["GET"])
def home():
    return f"{AI_NAME} - Live!"

@app.route("/check-reminders", methods=["GET"])
def check_reminders_route():
    fired = check_and_send_reminders()
    return f"Checked at {now_ist().strftime('%I:%M:%S %d %b')} - Fired: {fired} - Pending: {len(REMINDERS)}", 200

@app.route("/reminders", methods=["GET"])
def list_reminders():
    if not REMINDERS:
        return "No reminders pending. If you set one and it's not here, it was lost on redeploy.", 200
    out = "Pending Reminders (IST):<br><br>"
    for r in REMINDERS:
        out += f"📝 {r['task']} - 🕒 {r['time'].strftime('%I:%M %p, %d %b %Y')} - To: {r['to']} - Call: {r.get('is_call')}<br>"
    return out, 200

@app.route("/webhook", methods=["GET", "POST"])
def webhook():
    if request.method == "GET":
        if request.args.get("hub.verify_token") == VERIFY_TOKEN:
            return request.args.get("hub.challenge"), 200
        return "Verification failed", 403

    data = request.get_json(silent=True) or {}
    try:
        entry = data.get("entry", [{}])[0].get("changes", [{}])[0].get("value", {})
        if "messages" not in entry:
            return "OK", 200
        msg = entry["messages"][0]
        from_num = msg.get("from", "")
        msg_type = msg.get("type", "")
        is_owner = (from_num == OWNER_NUMBER) and bool(OWNER_NUMBER)

        if msg_type == "text":
            user_text = safe_text(msg.get("text", {}).get("body", ""))
            if not user_text:
                return "OK", 200
            lang = detect_language(user_text)
            reminder = parse_reminder(user_text)
            if reminder:
                TEMP_REMINDERS[from_num] = {"to": from_num, "task": reminder["task"], "time": reminder["time"], "is_call": reminder.get("is_call", False)}
                send_reminder_button(from_num, reminder["task"], reminder["time"].strftime("%I:%M %p, %d %b %Y"))
            else:
                send_text(from_num, ask_ai(user_text, lang, is_owner))

        elif msg_type == "interactive":
            btn = msg.get("interactive", {}).get("button_reply", {}).get("id", "")
            if btn == "SET_REMINDER" and from_num in TEMP_REMINDERS:
                saved = TEMP_REMINDERS.pop(from_num)
                REMINDERS.append(saved)
                save_reminders()
                print(f"REMINDER SAVED TO FILE: {saved}", flush=True)
                send_text(from_num, f"Done Jawad! ✅\nReminder set (IST):\n📝 {saved['task']}\n🕒 {saved['time'].strftime('%I:%M %p, %d %b %Y')}\nI will remind you as {'VOICE CALL' if saved.get('is_call') else 'MESSAGE'}")
            elif btn == "CANCEL_REMINDER":
                TEMP_REMINDERS.pop(from_num, None)
                send_text(from_num, "Okay Jawad, cancelled ❌")

        elif msg_type == "audio":
            send_text(from_num, "Kettu... onnu wait cheyyu 🎧")
            user_text = transcribe_audio(msg.get("audio", {}).get("id", ""))
            if user_text:
                lang = detect_language(user_text)
                reminder = parse_reminder(user_text)
                if reminder:
                    TEMP_REMINDERS[from_num] = {"to": from_num, "task": reminder["task"], "time": reminder["time"], "is_call": reminder.get("is_call", False)}
                    send_reminder_button(from_num, reminder["task"], reminder["time"].strftime("%I:%M %p, %d %b %Y"))
                else:
                    send_voice(from_num, ask_ai(f"[Voice]: {user_text}", lang, is_owner), lang)
            else:
                send_text(from_num, "Voice kettilla Jawad, onnu koode ayachoo?")
        else:
            send_text(from_num, "Text allel voice ayachu Jawad 🙂")
    except Exception as e:
        print(f"WEBHOOK ERROR: {e}", flush=True)
    return "OK", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
