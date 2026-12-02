"""
Jawad's AI - 
- Web + 【entity-Wikipedia¦canonical_name=Wikipedia】 + Today News + Weather
- Voice in SAME language: Malayalam / English / Manglish
- Malayalam Voice FIXED: clean + chunk + Manglish to Malayalam
- Reminders: IST, File, Time-Over, On-Time
"""
import os
import re
import io
import json
import time
import threading
import requests
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from flask import Flask, request, jsonify
from gtts import gTTS

# ================= CONFIG =================
app = Flask(__name__)
VERIFY_TOKEN = os.environ.get("VERIFY_TOKEN", "")
WHATSAPP_TOKEN = os.environ.get("WHATSAPP_TOKEN", "")
PHONE_NUMBER_ID = os.environ.get("PHONE_NUMBER_ID", "")
GROQ_KEY = os.environ.get("GROQ_API_KEY", "")
OWNER_NUMBER = os.environ.get("OWNER_NUMBER", "")

GRAPH_URL = "https://graph.facebook.com/v21.0"
GROQ_URL = "https://api.groq.com/openai/v1"
MP = "wha" + "tsapp"
AI_NAME = "Jawad's AI"
MAX_LEN = 1000
REMINDERS_FILE = "reminders.json"
IST = ZoneInfo("Asia/Kolkata")
TEMP_REMINDERS = {}

def now_ist():
    return datetime.now(IST)

def log(msg):
    print(f"[{now_ist().strftime('%H:%M:%S')}] {msg}", flush=True)

# ================= HELPERS =================
def safe_text(text, max_len=MAX_LEN):
    if not isinstance(text, str):
        return ""
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", text).strip()[:max_len]

def detect_language(text):
    if not text:
        return "english"
    if any("\u0d00" <= c <= "\u0d7f" for c in text):
        return "malayalam"
    low = text.lower()
    manglish = ["sugano","sukham","entha","engane","evide","aano","njan","nee","ningal","eppo","parayu","nale","innu","vilikk","vilich","cheyy","vaikku","vekk","vend","aayi","kazhinju","samayam","ormma","orkk","alle","eda","edi","ini","ippol","enthokke"]
    if any(w in low for w in manglish):
        return "manglish"
    return "english"

# ================= LANGUAGE MESSAGES =================
def msg_time_over(lang, given, now):
    if lang == "malayalam":
        return f"Samayam kazhinju, Jawad!\n\nNee thanna samayam: {given} (IST)\nIppozhathe samayam: {now} (IST)\n\nAa samayam kazhinju poyi. Varunna samayam tharoo."
    if lang == "manglish":
        return f"Samayam kazhinju, Jawad!\n\nNee thanna samayam: {given} (IST)\nIppozhathe samayam: {now} (IST)\n\nAa samayam kazhinju poyi. Varunna samayam tharoo."
    return f"Time is over, Jawad!\n\nYou gave: {given} (IST)\nNow: {now} (IST)\n\nThat time already passed. Please give a future time."

def msg_reminder_set(lang, task, time_str, is_call):
    if lang == "malayalam":
        return f"Shari, Jawad! Reminder vechu (IST):\n{task}\n{time_str}\nNjan {'voice message aayi' if is_call else 'message aayi'} ormippikkam."
    if lang == "manglish":
        return f"Shari, Jawad! Orma vachu (IST):\n{task}\n{time_str}\nNjan {'voice message aayi' if is_call else 'message aayi'} ormippikkam."
    return f"Done, Jawad! Reminder set (IST):\n{task}\n{time_str}\nI will remind you as {'voice message' if is_call else 'message'}."

def msg_reminder_fire(lang, task, time_str, is_call):
    if lang == "malayalam":
        return f"Vili orma, Jawad! {task} vilikkan samayam aayi. {time_str} (IST) Ippo vilikku." if is_call else f"Orma, Jawad! {task} cheyyan samayam aayi. {time_str} (IST)"
    if lang == "manglish":
        return f"Vili orma, Jawad! {task} vilikkan samayam aayi. {time_str} (IST) Ippo vilikku." if is_call else f"Orma, Jawad! {task} cheyyan samayam aayi. {time_str} (IST)"
    return f"CALL REMINDER, Jawad! Time to call: {task}. {time_str} (IST) Call now." if is_call else f"REMINDER, Jawad! Time to: {task}. {time_str} (IST)"

def msg_button_body(lang, task, time_str):
    if lang == "malayalam":
        return f"Ee orma vekkatte, Jawad?\n\n{task}\n{time_str} (IST)"
    if lang == "manglish":
        return f"Ee orma vekkatte, Jawad?\n\n{task}\n{time_str} (IST)"
    return f"Set this reminder, Jawad?\n\n{task}\n{time_str} (IST)"

def msg_button_yes(lang):
    if lang in ["malayalam", "manglish"]:
        return "Vekku"
    return "Set It"

def msg_button_no(lang):
    if lang in ["malayalam", "manglish"]:
        return "Venda"
    return "Cancel"

def msg_cancel(lang):
    if lang in ["malayalam", "manglish"]:
        return "Shari, Jawad, ozhivakki"
    return "Okay, Jawad, cancelled"

def msg_listening(lang):
    if lang in ["malayalam", "manglish"]:
        return "Kettu... onnu kaathirikku"
    return "Got it... one sec"

def msg_voice_fail(lang):
    if lang in ["malayalam", "manglish"]:
        return "Voice kettilla, Jawad, onnu koode ayachoo?"
    return "Could not hear your voice, Jawad, send again?"

def msg_only_text(lang):
    if lang in ["malayalam", "manglish"]:
        return "Text allel voice ayachu, Jawad"
    return "Send text or voice, Jawad"

def voice_text_for_reminder(lang, task):
    clean = re.sub(r"[📞⏰✅❌📝🕒⚠️]", "", task).strip()
    clean = re.sub(r"^CALL:\s*", "", clean, flags=re.I)
    if clean.lower() == "call reminder":
        clean = "vilikkan ullathu" if lang in ["malayalam", "manglish"] else "your call"
    if lang == "malayalam":
        return f"Jawad, samayam aayi. {clean} cheyyan samayam aayi."
    if lang == "manglish":
        return f"Jawad, samayam aayi. {clean} cheyyan samayam aayi."
    return f"Jawad, time is up. Time to {clean}."

# ================= REAL-TIME: WEB + 【entity-WIKIPEDIA¦canonical_name=Wikipedia】 + NEWS =================
def search_wikipedia(query):
    try:
        clean = re.sub(r"[^a-zA-Z0-9 ]", "", query.lower())
        for w in ["who is", "what is", "tell me about", "about"]:
            clean = clean.replace(w, "").strip()
        if len(clean) < 3:
            return None
        for lang in ["en", "ml"]:
            r = requests.get(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{clean}", headers={"User-Agent": "JawadsAI/1.0"}, timeout=8)
            if r.status_code == 200 and len(r.json().get("extract", "")) > 50:
                return r.json()["extract"][:1000]
    except Exception:
        pass
    return None

def search_web(query):
    try:
        r = requests.get("https://api.duckduckgo.com/", params={"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}, timeout=8)
        if r.status_code == 200:
            d = r.json()
            if d.get("AbstractText"):
                return d["AbstractText"][:1000]
            topics = d.get("RelatedTopics", [])
            if topics and isinstance(topics[0], dict) and "Text" in topics[0]:
                return topics[0]["Text"][:1000]
    except Exception:
        pass
    return None

def get_today_news(lang, topic=""):
    try:
        q = topic if topic else "Kerala"
        if lang == "malayalam":
            feed_url = f"https://news.google.com/rss/search?q={q}+when:1d&hl=ml&gl=IN&ceid=IN:ml"
        else:
            feed_url = f"https://news.google.com/rss/search?q={q}+when:1d&hl=en-IN&gl=IN&ceid=IN:en"
        r = requests.get(feed_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        if r.status_code != 200:
            return None
        root = ET.fromstring(r.content)
        items = []
        for item in root.findall(".//item")[:5]:
            title = item.findtext("title", "") or ""
            title = re.sub(r"\s*-\s*[^-]+$", "", title)
            if title:
                items.append(f"- {title}")
        if items:
            return "\n".join(items)
    except Exception as e:
        log(f"News failed: {e}")
    return None

def get_weather_kerala():
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", params={"latitude": 10.9, "longitude": 75.9, "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m", "timezone": "Asia/Kolkata"}, timeout=8)
        if r.status_code == 200:
            c = r.json()["current"]
            codes = {0: "Clear Sky", 1: "Mostly Clear", 2: "Partly Cloudy", 3: "Overcast", 45: "Fog", 51: "Light Drizzle", 61: "Light Rain", 63: "Rain", 65: "Heavy Rain", 80: "Rain Showers", 95: "Thunderstorm"}
            desc = codes.get(c.get("weather_code", 0), "Cloudy")
            return f"{c['temperature_2m']}C, {desc}, Humidity {c['relative_humidity_2m']}%, Wind {c['wind_speed_10m']} km/h"
    except Exception:
        pass
    return None

def get_today_happening(lang, user_text):
    low = user_text.lower()
    if any(k in low for k in ["weather", "mazha", "rain", "vepp", "kalavasta", "temperature"]):
        w = get_weather_kerala()
        if w:
            if lang == "malayalam":
                return f"Innathe kalavastha - Tirur, Kerala:\n{w}\n(Real-time)"
            if lang == "manglish":
                return f"Innathe kalavastha - Tirur, Kerala:\n{w}\n(Real-time)"
            return f"Today's Weather - Tirur, Kerala:\n{w}\n(Real-time)"
    if any(k in low for k in ["news", "today", "innu", "ippol", "happening", "nadakk", "samacharam", "latest", "headlines", "kerala news", "india news", "world news", "sports"]):
        topic = "Kerala"
        if "india" in low:
            topic = "India"
        if "world" in low:
            topic = "World"
        if "sports" in low or "cricket" in low or "football" in low:
            topic = "Sports"
        if "tech" in low:
            topic = "Technology"
        if "movie" in low or "cinema" in low:
            topic = "Malayalam Cinema"
        news = get_today_news(lang, topic)
        if news:
            if lang == "malayalam":
                return f"Innathe pradhana varthakal - {topic}:\n\n{news}\n\n(Google News - Live, {now_ist().strftime('%d %b %Y, %I:%M %p')})"
            if lang == "manglish":
                return f"Innathe pradhana varthakal - {topic}:\n\n{news}\n\n(Google News - Live, {now_ist().strftime('%d %b %Y, %I:%M %p')})"
            return f"Today's Top News - {topic}:\n\n{news}\n\n(Google News - Live, {now_ist().strftime('%d %b %Y, %I:%M %p')})"
    return None

# ================= AI =================
def ask_ai(user_text, lang, is_owner=False):
    realtime = get_today_happening(lang, user_text)
    if realtime:
        return realtime
    lang_map = {
        "malayalam": "Reply ONLY in Malayalam script, smooth natural Malayalam like a Kerala friend. Use simple words, short sentences.",
        "manglish": "Reply ONLY in Manglish (Malayalam in English letters). Never use Malayalam script. Never use pure English.",
        "english": "Reply ONLY in English. Never use Malayalam or Manglish.",
    }
    owner = "Talking to OWNER Jawad Mattil. Treat as boss." if is_owner else "Talking to a guest."
    extra = ""
    low = user_text.lower()
    if any(k in low for k in ["who is", "what is", "about", "history", "where", "when", "price", "capital", "meaning", "aara", "entha", "evide"]):
        wiki = search_wikipedia(user_text)
        extra = f"\nWIKIPEDIA FACT: {wiki}\n" if wiki else ""
        if not extra:
            web = search_web(user_text)
            if web:
                extra = f"\nWEB FACT: {web}\n"
    if any(k in low for k in ["search", "google", "web", "internet", "online", "browse"]):
        web = search_web(user_text)
        if web:
            extra += f"\nWEB SEARCH RESULT: {web}\n"
    system = f"You are {AI_NAME}, assistant of Jawad Mattil from Tirur, Kerala. Today is {now_ist().strftime('%A, %d %B %Y, %I:%M %p')} IST.\n{owner}\n{extra}\n{lang_map.get(lang, lang_map['english'])}\nKeep reply SHORT, max 3 sentences, friendly. Match user's language exactly."
    for model in ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]:
        try:
            r = requests.post(f"{GROQ_URL}/chat/completions", headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                              json={"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user_text}], "max_tokens": 400, "temperature": 0.7}, timeout=25)
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
        except Exception:
            continue
    if lang in ["malayalam", "manglish"]:
        return "Sorry, AI ippo thirakkilanu. Onnu koode try cheyyu."
    return "Sorry, AI is busy. Try again."

def translate_manglish(text):
    try:
        r = requests.post(f"{GROQ_URL}/chat/completions", headers={"Authorization": f"Bearer {GROQ_KEY}", "Content-Type": "application/json"},
                          json={"model": "openai/gpt-oss-20b", "messages": [{"role": "system", "content": "Translate Manglish/English to smooth Malayalam script ONLY. Return only Malayalam. Keep names as is."}, {"role": "user", "content": text}], "max_tokens": 300, "temperature": 0.1}, timeout=15)
        if r.status_code == 200:
            return r.json()["choices"][0]["message"]["content"]
    except Exception:
        pass
    return text

# ================= MALAYALAM VOICE FIX =================
def clean_for_tts(text, lang):
    """FIX: Remove emojis, links, numbers that break Malayalam TTS"""
    if not text:
        return ""
    t = text
    # Remove emojis, symbols, links
    t = re.sub(r"http\S+", "", t)
    t = re.sub(r"[^\w\s\u0d00-\u0d7f.,?!'\",-]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    # If Malayalam/Manglish: Convert English words to Malayalam for smooth voice
    if lang in ["malayalam", "manglish"]:
        # Common English words that sound bad in Malayalam TTS
        fixes = {"Jawad": "Jawad", "Amma": "Amma", "call": "vilikkan", "reminder": "orma", "time": "samayam"}
        for k, v in fixes.items():
            t = re.sub(rf"\b{k}\b", v, t, flags=re.I)
    # Limit: gTTS breaks on long text, keep under 900 chars
    return t[:900]

def split_for_tts(text, max_len=180):
    """Split long text into small chunks at sentence / comma - gTTS works best on short"""
    if len(text) <= max_len:
        return [text]
    chunks = []
    # Split by sentence first
    parts = re.split(r"(?<=[.!?])\s+", text)
    cur = ""
    for p in parts:
        if len(cur) + len(p) + 1 <= max_len:
            cur = (cur + " " + p).strip()
        else:
            if cur:
                chunks.append(cur)
            # If single part still too long, split by comma
            if len(p) > max_len:
                sub = re.split(r",\s+", p)
                sc = ""
                for s in sub:
                    if len(sc) + len(s) + 1 <= max_len:
                        sc = (sc + ", " + s).strip(", ")
                    else:
                        if sc:
                            chunks.append(sc)
                        sc = s
                cur = sc
            else:
                cur = p
    if cur:
        chunks.append(cur)
    return chunks

def make_tts_audio(text, lang_code):
    """Make one audio file from chunks - smooth, no cut"""
    buf = io.BytesIO()
    chunks = split_for_tts(text)
    for ch in chunks:
        ch = ch.strip()
        if not ch:
            continue
        try:
            tts = gTTS(text=ch, lang=lang_code, slow=False)
            tmp = io.BytesIO()
            tts.write_to_fp(tmp)
            tmp.seek(0)
            buf.write(tmp.read())
            time.sleep(0.2)
        except Exception as e:
            log(f"TTS chunk failed: {e}")
            continue
    buf.seek(0)
    if buf.getbuffer().nbytes < 500:
        return None
    return buf

# ================= REMINDER =================
def load_reminders():
    try:
        if os.path.exists(REMINDERS_FILE):
            with open(REMINDERS_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                out = []
                for r in data:
                    if not all(k in r for k in ["to", "task", "time"]):
                        continue
                    dt = datetime.fromisoformat(r["time"])
                    if dt.tzinfo is None:
                        dt = dt.replace(tzinfo=IST)
                    out.append({"to": str(r["to"]), "task": str(r["task"])[:200], "time": dt, "is_call": bool(r.get("is_call")), "lang": r.get("lang", "english")})
                return out
    except Exception as e:
        log(f"Load failed: {e}")
    return []

def save_reminders():
    try:
        data = [{"to": r["to"], "task": r["task"], "time": r["time"].isoformat(), "is_call": r.get("is_call", False), "lang": r.get("lang", "english")} for r in REMINDERS]
        tmp = REMINDERS_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.replace(tmp, REMINDERS_FILE)
    except Exception as e:
        log(f"Save failed: {e}")

REMINDERS = load_reminders()
log(f"Loaded: {len(REMINDERS)}")

def parse_reminder(text):
    low = text.lower()
    if not any(k in low for k in ["remind", "reminder", "event", "alarm", "orima", "call"]):
        return None
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", low)
    if not m:
        return None
    hour, minute, ampm = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if hour > 23 or minute > 59:
        return None
    if ampm == "pm" and hour < 12:
        hour += 12
    if ampm == "am" and hour == 12:
        hour = 0
    task = text
    task = re.sub(r"(remind me|remind|reminder|event|alarm)", "", task, flags=re.I)
    task = re.sub(r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?", "", task, flags=re.I)
    task = re.sub(r"\b(today|tomorrow|nale|innu|on|at|to|for)\b", "", task, flags=re.I)
    task = re.sub(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}", "", task, flags=re.I)
    task = re.sub(r"\d{1,2}\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", "", task, flags=re.I)
    task = re.sub(r"\d{1,2}[/-]\d{1,2}([/-]\d{2,4})?", "", task)
    task = re.sub(r"\s+", " ", task).strip(" ,.:")
    if not task or task.lower() in ["today", "tomorrow", "call", "me"]:
        task = "Call reminder"
    if "call" in low and "call" not in task.lower():
        task = f"CALL: {task}"
    is_call = "call" in low or "vilikk" in low or "vilich" in low
    target = now_ist()
    if "tomorrow" in low or "nale" in low:
        target += timedelta(days=1)
    months = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12}
    try:
        dm = re.search(r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})", low)
        dm2 = re.search(r"(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", low)
        dm3 = re.search(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?", low)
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
        return {"task": task, "time": target, "is_call": is_call, "expired": True}
    return {"task": task, "time": target, "is_call": is_call}

def check_and_send_reminders():
    now = now_ist()
    changed = False
    for item in REMINDERS[:]:
        if now >= item["time"]:
            log(f"Firing: {item['task']}")
            try:
                lang = item.get("lang", "english")
                time_str = item["time"].strftime("%I:%M %p, %d %b %Y")
                send_voice(item["to"], voice_text_for_reminder(lang, item["task"]), lang)
                time.sleep(1)
                send_text(item["to"], msg_reminder_fire(lang, item["task"], time_str, item.get("is_call", False)))
            except Exception as e:
                log(f"Send failed: {e}")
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
            log(f"Worker: {e}")
        time.sleep(20)

threading.Thread(target=reminder_worker, daemon=True).start()

# ================= SEND =================
def send_text(to, text):
    if not to or not text or not WHATSAPP_TOKEN or not PHONE_NUMBER_ID:
        return
    try:
        requests.post(f"{GRAPH_URL}/{PHONE_NUMBER_ID}/messages", headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"},
                      json={"messaging_product": MP, "to": to, "type": "text", "text": {"body": safe_text(text)}}, timeout=20)
    except Exception as e:
        log(f"Send failed: {e}")

def send_reminder_button(to, task, time_str, lang):
    try:
        requests.post(f"{GRAPH_URL}/{PHONE_NUMBER_ID}/messages", headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"},
                      json={"messaging_product": MP, "to": to, "type": "interactive", "interactive": {"type": "button", "body": {"text": msg_button_body(lang, task, time_str)}, "action": {"buttons": [{"type": "reply", "reply": {"id": "SET_REMINDER", "title": msg_button_yes(lang)}}, {"type": "reply", "reply": {"id": "CANCEL_REMINDER", "title": msg_button_no(lang)}}]}}}, timeout=20)
    except Exception as e:
        log(f"Button: {e}")

def send_voice(to, text, lang):
    if not to or not text:
        return
    try:
        # FIX: Clean + Convert Manglish to Malayalam BEFORE TTS
        if lang == "malayalam":
            # If text is Manglish (English letters) convert to Malayalam script for smooth voice
            if not any("\u0d00" <= c <= "\u0d7f" for c in text):
                text = translate_manglish(text)
            tts_text = clean_for_tts(text, "malayalam")
            lang_code = "ml"
        elif lang == "manglish":
            # Manglish voice = Speak in Malayalam for soft voice
            tts_text = clean_for_tts(translate_manglish(text), "malayalam")
            lang_code = "ml"
        else:
            tts_text = clean_for_tts(text, "english")
            lang_code = "en"
        if not tts_text:
            send_text(to, text)
            return
        buf = make_tts_audio(tts_text, lang_code)
        if not buf:
            send_text(to, text)
            return
        up = requests.post(f"{GRAPH_URL}/{PHONE_NUMBER_ID}/media", headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"},
                           files={"file": ("reply.mp3", buf, "audio/mpeg"), "messaging_product": (None, MP), "type": (None, "audio/mpeg")}, timeout=40)
        media_id = up.json().get("id") if up.status_code == 200 else None
        if not media_id:
            send_text(to, text)
            return
        requests.post(f"{GRAPH_URL}/{PHONE_NUMBER_ID}/messages", headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}", "Content-Type": "application/json"},
                      json={"messaging_product": MP, "to": to, "type": "audio", "audio": {"id": media_id}}, timeout=20)
    except Exception as e:
        log(f"Voice failed: {e}")
        send_text(to, text)

def transcribe_audio(media_id):
    try:
        r = requests.get(f"{GRAPH_URL}/{media_id}", headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"}, timeout=20)
        url = r.json().get("url")
        if not url:
            return None
        audio = requests.get(url, headers={"Authorization": f"Bearer {WHATSAPP_TOKEN}"}, timeout=20).content
        tr = requests.post(f"{GROQ_URL}/audio/transcriptions", headers={"Authorization": f"Bearer {GROQ_KEY}"},
                           files={"file": ("voice.ogg", audio, "audio/ogg")}, data={"model": "whisper-large-v3"}, timeout=50)
        if tr.status_code == 200:
            return tr.json().get("text")
    except Exception:
        pass
    return None

# ================= ROUTES =================
@app.route("/", methods=["GET"])
def home():
    return f"{AI_NAME} - Live!"

@app.route("/check-reminders", methods=["GET"])
def check_route():
    fired = check_and_send_reminders()
    return f"Checked at {now_ist().strftime('%I:%M:%S %d %b')} - Fired: {fired} - Pending: {len(REMINDERS)}", 200

@app.route("/reminders", methods=["GET"])
def list_rem():
    if not REMINDERS:
        return "No reminders pending.", 200
    out = "Pending Reminders (IST):<br><br>"
    for r in REMINDERS:
        out += f"{r['task']} - {r['time'].strftime('%I:%M %p, %d %b %Y')} - Lang: {r.get('lang')}<br>"
    return out, 200

@app.route("/news", methods=["GET"])
def news_route():
    topic = request.args.get("topic", "Kerala")
    news = get_today_news("english", topic)
    return f"Today News - {topic}:<br><br>{news or 'No news found'}", 200

@app.route("/weather", methods=["GET"])
def weather_route():
    return f"Tirur Weather: {get_weather_kerala() or 'Unavailable'}", 200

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
        from_num = str(msg.get("from", ""))
        msg_type = msg.get("type", "")
        if not from_num.isdigit() or len(from_num) < 10:
            return "OK", 200
        is_owner = (from_num == OWNER_NUMBER) and bool(OWNER_NUMBER)
        if msg_type == "text":
            user_text = safe_text(msg.get("text", {}).get("body", ""))
            if not user_text:
                return "OK", 200
            lang = detect_language(user_text)
            reminder = parse_reminder(user_text)
            if reminder and reminder.get("expired"):
                send_text(from_num, msg_time_over(lang, reminder['time'].strftime('%I:%M %p, %d %b %Y'), now_ist().strftime('%I:%M %p, %d %b %Y')))
            elif reminder:
                TEMP_REMINDERS[from_num] = {"to": from_num, "task": reminder["task"], "time": reminder["time"], "is_call": reminder.get("is_call", False), "lang": lang}
                send_reminder_button(from_num, reminder["task"], reminder["time"].strftime("%I:%M %p, %d %b %Y"), lang)
            else:
                send_text(from_num, ask_ai(user_text, lang, is_owner))
        elif msg_type == "interactive":
            btn = msg.get("interactive", {}).get("button_reply", {}).get("id", "")
            if btn == "SET_REMINDER" and from_num in TEMP_REMINDERS:
                saved = TEMP_REMINDERS.pop(from_num)
                REMINDERS.append(saved)
                save_reminders()
                lang = saved.get("lang", "english")
                send_text(from_num, msg_reminder_set(lang, saved["task"], saved["time"].strftime("%I:%M %p, %d %b %Y"), saved.get("is_call", False)))
            elif btn == "CANCEL_REMINDER":
                lang = TEMP_REMINDERS.get(from_num, {}).get("lang", "english")
                TEMP_REMINDERS.pop(from_num, None)
                send_text(from_num, msg_cancel(lang))
        elif msg_type == "audio":
            user_text = transcribe_audio(msg.get("audio", {}).get("id", ""))
            if user_text:
                lang = detect_language(user_text)
                send_text(from_num, msg_listening(lang))
                reminder = parse_reminder(user_text)
                if reminder and reminder.get("expired"):
                    send_text(from_num, msg_time_over(lang, reminder['time'].strftime('%I:%M %p, %d %b %Y'), now_ist().strftime('%I:%M %p, %d %b %Y')))
                elif reminder:
                    TEMP_REMINDERS[from_num] = {"to": from_num, "task": reminder["task"], "time": reminder["time"], "is_call": reminder.get("is_call", False), "lang": lang}
                    send_reminder_button(from_num, reminder["task"], reminder["time"].strftime("%I:%M %p, %d %b %Y"), lang)
                else:
                    send_voice(from_num, ask_ai(f"[Voice]: {user_text}", lang, is_owner), lang)
            else:
                send_text(from_num, msg_voice_fail("english"))
        else:
            send_text(from_num, msg_only_text("english"))
    except Exception as e:
        log(f"Webhook: {e}")
    return "OK", 200

@app.errorhandler(404)
def not_found(e):
    return jsonify({"error": "Not found"}), 404

@app.errorhandler(500)
def server_error(e):
    return jsonify({"error": "Server error"}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
