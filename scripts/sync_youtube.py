#!/usr/bin/env python3
"""Pull new Wanna Know Tech uploads from the public YouTube RSS feed into content/videos.json.
No API key. Existing videos keep their stored title, summary, length and curated flag;
only their description and published date follow YouTube. New videos get thumbnails in
assets/thumbs/ and topics from the keyword map in content/youtube.json.
Writes content/new-videos.json only when there are new videos. Safe to run again: no change, no diff.
Needs Pillow for thumbnails.  Run: python3 scripts/sync_youtube.py"""
import io, json, os, re, sys, urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "content", "videos.json")
CONFIG = os.path.join(ROOT, "content", "youtube.json")
NEW = os.path.join(ROOT, "content", "new-videos.json")
THUMBS = os.path.join(ROOT, "assets", "thumbs")
UA = {"User-Agent": "Mozilla/5.0 (compatible; wannaknowtech-site-sync)"}
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "m": "http://search.yahoo.com/mrss/"}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return r.status, r.read()

def clean_description(text):
    """Drop email addresses and links that are not YouTube or wannaknowtech.com."""
    text = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", "", text or "")
    def keep(m):
        host = (urlparse(m.group(0)).hostname or "").lower()
        ok = any(host == d or host.endswith("." + d) for d in ("youtube.com", "youtu.be", "wannaknowtech.com"))
        return m.group(0) if ok else ""
    text = re.sub(r"https?://[^\s<>\"']+", keep, text)
    text = "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", text).strip()

def topics_for(text, topic_map):
    text = text.lower()
    return [slug for slug, words in topic_map.items()
            if any(re.search(r"(?<!\w)" + re.escape(w.lower()) + r"(?!\w)", text) for w in words)]

def save_thumbnails(i, short):
    from PIL import Image
    names = [f"{i}.webp"] if short else [f"{i}.webp", f"{i}-640.webp"]
    if all(os.path.exists(os.path.join(THUMBS, n)) for n in names):
        return
    if short:  # vertical Shorts thumbnail, fall back to a center crop of the 16:9 one
        try:
            _, raw = get(f"https://i.ytimg.com/vi/{i}/oardefault.jpg")
        except Exception:
            _, raw = get(f"https://i.ytimg.com/vi/{i}/hqdefault.jpg")
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        w, h = img.size
        if w / h > 9 / 16:
            cw = round(h * 9 / 16); img = img.crop(((w - cw) // 2, 0, (w - cw) // 2 + cw, h))
        sizes = [(names[0], (540, 960))]
    else:
        try:
            _, raw = get(f"https://i.ytimg.com/vi/{i}/maxresdefault.jpg")
        except Exception:
            _, raw = get(f"https://i.ytimg.com/vi/{i}/hqdefault.jpg")
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        sizes = [(names[0], (960, 540)), (names[1], (640, 360))]
    for name, size in sizes:
        img.resize(size, Image.LANCZOS).save(os.path.join(THUMBS, name), "WEBP", quality=82, method=6)

def main():
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    data = json.load(open(DATA, encoding="utf-8")) if os.path.exists(DATA) else {"videos": []}
    known = {v["id"]: v for v in data["videos"]}

    _, raw = get(f"https://www.youtube.com/feeds/videos.xml?channel_id={cfg['channel_id']}")
    entries = ET.fromstring(raw).findall("a:entry", NS)
    if not entries:
        sys.exit("FAIL: feed has no entries")

    new = []
    for e in entries:
        i = e.find("yt:videoId", NS).text
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", i):
            sys.exit(f"FAIL: unexpected video id {i!r}")
        title = re.sub(r"\s*#shorts\s*$", "", e.find("a:title", NS).text.strip(), flags=re.I)
        published = e.find("a:published", NS).text
        desc = clean_description(e.find("m:group/m:description", NS).text)
        short = "/shorts/" in e.find("a:link", NS).get("href", "")
        if i in known:
            known[i].update(published=published, description=desc)
            continue
        v = dict(id=i, title=title, published=published, description=desc, short=short,
                 topics=topics_for(title + "\n" + re.sub(r"#\w+", "", desc), cfg["topics"]))  # hashtags dropped: most descriptions repeat the same ones
        save_thumbnails(i, short)
        known[i] = v
        new.append(v)

    videos = sorted(known.values(), key=lambda v: (v["published"], v["id"]), reverse=True)
    out = json.dumps({"videos": videos}, indent=2, ensure_ascii=False) + "\n"
    if not os.path.exists(DATA) or open(DATA, encoding="utf-8").read() != out:
        open(DATA, "w", encoding="utf-8").write(out)

    if new:
        new.sort(key=lambda v: v["published"], reverse=True)
        listing = [dict(id=v["id"], title=v["title"], published=v["published"], short=v["short"],
                        topics=v["topics"], page=f"/videos/{v['id']}/",
                        youtube=("https://www.youtube.com/shorts/" if v["short"] else "https://www.youtube.com/watch?v=") + v["id"])
                   for v in new]
        open(NEW, "w", encoding="utf-8").write(json.dumps({"videos": listing}, indent=2, ensure_ascii=False) + "\n")
    print(f"feed: {len(entries)} videos, new: {len(new)}, total stored: {len(videos)}")
    for v in new:
        print(f"NEW {v['id']} {v['title']}")

if __name__ == "__main__":
    main()
