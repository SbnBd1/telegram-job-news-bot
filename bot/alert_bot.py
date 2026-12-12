#!/usr/bin/env python3
"""Daily job + news alert bot for Fontenay-sous-Bois. Stdlib only.

Fetches RSS feeds, keeps fresh relevant items, de-duplicates with
data/seen.json, writes docs/data.json for the dashboard, and sends a
Telegram summary when TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID are set.
Without secrets, or with --dry-run, it only prints the message.
"""
import argparse, email.utils, hashlib, html, json, os, re, sys
import urllib.parse, urllib.request, xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEEN_PATH = ROOT / "data" / "seen.json"
DASH_PATH = ROOT / "docs" / "data.json"
UA = {"User-Agent": "ShabAlertBot/1.0"}
MAX_AGE_DAYS, JOB_MAX_AGE_DAYS, DASH_KEEP = 7, 30, 120
PLACES = ["Fontenay-sous-Bois", "Val-de-Marne", "Vincennes", "Montreuil",
          "Nogent-sur-Marne", "Champigny-sur-Marne", "Rosny-sous-Bois",
          "Créteil", "Saint-Maur-des-Fossés", "Neuilly-sur-Marne",
          "Joinville-le-Pont", "Paris", "Île-de-France"]
JOB_TAGS = ["hôtel", "réceptionniste", "restaurant", "restauration", "supermarché",
            "caisse", "libre-service", "polyvalent", "équipier", "cuisinier",
            "serveur", "CDI", "CDD", "intérim"]
NEWS_TAGS = ["CAF", "CPAM", "ANEF", "préfecture", "titre de séjour",
             "France Travail", "RER", "mairie", "impôts", "logement", "APL",
             "chèque énergie", "RSA", "prime"]

def gnews(q):
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q, "hl": "fr", "gl": "FR", "ceid": "FR:fr"})

FEEDS = [
    ("job", "Google News · emplois Fontenay", gnews("emploi Fontenay-sous-Bois recrutement hôtel restaurant supermarché CDI")),
    ("job", "Google News · réception hôtel", gnews("emploi réceptionniste hôtel Val-de-Marne Vincennes Montreuil CDI")),
    ("job", "Google News · restauration polyvalent", gnews("emploi équipier polyvalent restauration Fontenay Val-de-Marne")),
    ("job", "Google News · supermarché caisse", gnews("recrutement employé libre-service caisse supermarché Val-de-Marne")),
    ("news", "Google News · Fontenay / 94", gnews("Fontenay-sous-Bois Val-de-Marne actualités mairie services")),
    ("news", "Google News · préfecture / ANEF", gnews("préfecture Val-de-Marne ANEF titre de séjour rendez-vous")),
    ("news", "Google News · CAF / CPAM / France Travail", gnews("CAF CPAM France Travail Val-de-Marne annonce date limite")),
    ("news", "Google News · RER A / transports", gnews("RER A Île-de-France transport perturbation Val-de-Marne")),
    ("news", "Google News · France service public", gnews("France actualités service public démarches CAF impôts logement")),
]

SAMPLE = [
    {"title": "Exemple — Réceptionniste hôtel à Vincennes (CDI)", "link": "https://example.org/sample-job-1", "summary": "Test local.", "published": None, "source": "Test local", "hint": "job", "is_sample": True},
    {"title": "Exemple — Équipier polyvalent restauration à Fontenay-sous-Bois", "link": "https://example.org/sample-job-2", "summary": "Test local.", "published": None, "source": "Test local", "hint": "job", "is_sample": True},
    {"title": "Exemple — Préfecture du Val-de-Marne : rendez-vous ANEF", "link": "https://example.org/sample-news-1", "summary": "Test local.", "published": None, "source": "Test local", "hint": "news", "is_sample": True},
    {"title": "Exemple — RER A : travaux ce week-end", "link": "https://example.org/sample-news-2", "summary": "Test local.", "published": None, "source": "Test local", "hint": "news", "is_sample": True},
]


def local(tag):
    return tag.rsplit("}", 1)[-1]

def clean(text, limit=280):
    text = html.unescape(re.sub("<[^>]*>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()[:limit]

def parse_date(raw):
    if not raw:
        return None
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        return dt.astimezone(timezone.utc) if dt else None
    except Exception:
        pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except Exception:
        return None

def item_hash(title, link):
    return hashlib.sha256(((title or "") + "|" + (link or "")).lower().encode()).hexdigest()[:16]

def classify(item):
    text = (item["title"] + " " + item.get("summary", "")).lower()
    jt = [t for t in JOB_TAGS if t.lower() in text]
    nt = [t for t in NEWS_TAGS if t.lower() in text]
    if item.get("hint") == "job" or len(jt) >= 2:
        cat, tags = "job", jt
    elif item.get("hint") == "news" or len(nt) >= 1:
        cat, tags = "news", nt
    else:
        cat, tags = item.get("hint", "news"), jt or nt
    place = next((p for p in PLACES if p.lower() in (item["title"] + item.get("summary", "")).lower()), "")
    strong = [x for x in nt if x.lower() not in ("mairie", "logement")]
    if cat == "news" and not place and not strong and not item.get("is_sample"):
        item["irrelevant"] = True
    item.update(category=cat, tags=tags[:5], place=place)
    return item

def fetch_feed(cat, name, url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=20) as r:
        data = r.read()
    root = ET.fromstring(data)
    out = []
    nodes = [n for n in root.iter() if local(n.tag) in ("item", "entry")]
    for node in nodes:
        fields = {}
        link = ""
        for ch in node:
            k = local(ch.tag)
            if k == "link":
                link = ch.text or ch.attrib.get("href", "")
            elif k in ("title", "description", "summary", "pubDate", "published", "updated"):
                fields[k] = ch.text or ""
        title = clean(fields.get("title", ""), 200)
        link = (link or "").strip()
        if title and link:
            out.append({"title": title, "link": link,
                        "summary": clean(fields.get("description") or fields.get("summary", "")),
                        "published_raw": fields.get("pubDate") or fields.get("published") or fields.get("updated", ""),
                        "source": name, "hint": cat, "is_sample": False})
    return out

def load_seen():
    try:
        return json.loads(SEEN_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}

def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

def esc(s):
    return html.escape(s or "", quote=True)

def format_item(it):
    lines = ['• <a href="%s">%s</a>' % (esc(it["link"]), esc(it["title"]))]
    meta = " · ".join(x for x in [it.get("place", ""), it.get("source", "")] if x)
    if meta:
        lines.append("  " + esc(meta))
    if it.get("summary"):
        lines.append("  " + esc(it["summary"][:160]))
    return "\n".join(lines)

def build_message(new_items, now):
    jobs = [i for i in new_items if i["category"] == "job"][:10]
    news = [i for i in new_items if i["category"] == "news"][:8]
    parts = ["<b>সকালের অ্যালার্ট — Fontenay-sous-Bois</b>",
             esc(now.strftime("%d %B %Y · %H:%M UTC")), ""]
    if jobs:
        parts.append("<b>নতুন চাকরি (%d)</b>" % len(jobs))
        parts += [format_item(i) for i in jobs]
        parts.append("")
    if news:
        parts.append("<b>গুরুত্বপূর্ণ খবর (%d)</b>" % len(news))
        parts += [format_item(i) for i in news]
        parts.append("")
    if not jobs and not news:
        parts += ["আজ নতুন কিছু নেই।", "ড্যাশবোর্ড: পরে data.json আপডেট হবে।"]
    return "\n".join(parts).strip()

def send_telegram(message):
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        return False
    url = "https://api.telegram.org/bot%s/sendMessage" % token
    chunks, cur = [], ""
    for para in message.split("\n"):
        if len(cur) + len(para) + 1 > 3800 and cur:
            chunks.append(cur); cur = para
        else:
            cur = (cur + "\n" + para) if cur else para
    if cur:
        chunks.append(cur)
    for chunk in chunks:
        body = json.dumps({"chat_id": chat, "text": chunk, "parse_mode": "HTML",
                           "disable_web_page_preview": True}).encode()
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            resp = json.loads(r.read().decode())
        if not resp.get("ok"):
            raise RuntimeError("Telegram error: %s" % resp)
    return True

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sample", action="store_true", help="use built-in sample items (local test only)")
    args = ap.parse_args()
    dry = args.dry_run or os.environ.get("DRY_RUN") == "1"
    now = datetime.now(timezone.utc)
    seen = load_seen()
    old_items = []
    if DASH_PATH.exists():
        try:
            old_items = json.loads(DASH_PATH.read_text(encoding="utf-8")).get("items", [])
        except Exception:
            old_items = []

    raw_items = []
    if args.sample:
        raw_items = list(SAMPLE)
    else:
        for cat, name, url in FEEDS:
            try:
                got = fetch_feed(cat, name, url)
                print("Feed OK %s: %d" % (name, len(got)))
                raw_items += got
            except Exception as e:
                print("Feed failed %s: %s" % (name, e), file=sys.stderr)

    cutoff = now - timedelta(days=MAX_AGE_DAYS)
    new_items, fresh = [], []
    seen_now = {it.get("id"): it for it in old_items if it.get("id")}
    for it in raw_items:
        it = classify(dict(it))
        if it.pop("irrelevant", False):
            continue
        dt = parse_date(it.get("published_raw") or it.get("published"))
        limit = JOB_MAX_AGE_DAYS if it["category"] == "job" else MAX_AGE_DAYS
        if dt and not it.get("is_sample") and dt < now - timedelta(days=limit):
            continue
        it["published_at"] = dt.isoformat() if dt else None
        it.pop("published_raw", None); it.pop("published", None); it.pop("hint", None)
        hid = item_hash(it["title"], it["link"])
        it["id"] = hid
        if hid in seen and hid in seen_now:
            fresh.append(seen_now[hid]); continue
        if hid in seen:
            fresh.append(it); continue
        seen[hid] = now.isoformat()
        new_items.append(it); fresh.append(it)

    merged = {it["id"]: it for it in fresh}
    for it in old_items:
        merged.setdefault(it.get("id") or item_hash(it.get("title", ""), it.get("link", "")), it)
    items = sorted(merged.values(),
                   key=lambda x: (x.get("published_at") or x.get("first_seen") or ""),
                   reverse=True)[:DASH_KEEP]
    for it in items:
        it.setdefault("first_seen", (seen.get(it["id"]) or now.isoformat()))

    save_json(SEEN_PATH, seen)
    save_json(DASH_PATH, {"generated_at": now.isoformat(),
                          "counts": {"jobs": sum(1 for i in items if i.get("category") == "job"),
                                     "news": sum(1 for i in items if i.get("category") == "news"),
                                     "new_today": len(new_items)},
                          "items": items})
    message = build_message(new_items, now)
    print("=== ALERT MESSAGE ===")
    print(message)
    print("=== END (new=%d total=%d dry=%s) ===" % (len(new_items), len(items), dry))
    if dry:
        print("Dry run: Telegram not sent.")
        return 0
    try:
        sent = send_telegram(message)
        print("Telegram sent." if sent else "Telegram secrets not set — message printed only.")
    except Exception as e:
        print("Telegram failed: %s" % e, file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
