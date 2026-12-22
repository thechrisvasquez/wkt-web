#!/usr/bin/env python3
"""Pull every public Wanna Know Tech upload (regular videos and Shorts) into content/videos.json.
No API key. The full uploads playlist is read with yt-dlp, which is not limited to the 15 newest
items of the RSS feed; the RSS feed is merged in when it answers, and used alone if yt-dlp fails.
Existing videos keep their stored summary and curated flag. Titles of videos that are not curated
follow YouTube; description and published date always follow YouTube. Missing lengths are filled in.
Thumbnails in assets/thumbs/ are compared with the current YouTube thumbnail on every run and
replaced when YouTube has a different image. New videos also get topics from the keyword map in
content/youtube.json. Writes content/new-videos.json only when there are new videos.
Safe to run again: no change, no diff.
Needs Pillow for thumbnails and yt-dlp for the full list.  Run: python3 scripts/sync_youtube.py"""
import datetime, io, json, os, re, subprocess, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from slugs import slugify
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
    """Save the current YouTube thumbnail. Returns True when a file was written (new or changed)."""
    from PIL import Image, ImageChops, ImageStat
    names = [f"{i}.webp"] if short else [f"{i}.webp", f"{i}-640.webp"]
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

    def changed(path, fresh):
        if not os.path.exists(path):
            return True
        old = Image.open(path).convert("RGB")
        if old.size != fresh.size:
            return True
        # Re-encoding the same picture differs by well under 1; a new thumbnail differs by far more.
        return sum(ImageStat.Stat(ImageChops.difference(old, fresh)).mean) / 3 > 4

    wrote = False
    for name, size in sizes:
        fresh = img.resize(size, Image.LANCZOS)
        path = os.path.join(THUMBS, name)
        if changed(path, fresh):
            fresh.save(path, "WEBP", quality=82, method=6)
            wrote = True
    return wrote

def uploads_from_ytdlp(channel_id):
    """Every public upload in the channel uploads playlist, with full metadata."""
    playlist = "UU" + channel_id[2:]
    r = subprocess.run(["yt-dlp", "--skip-download", "--ignore-errors", "--no-warnings",
                        "-j", f"https://www.youtube.com/playlist?list={playlist}"],
                       capture_output=True, text=True, timeout=900)
    out = []
    for line in r.stdout.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("availability") not in (None, "public"):
            continue
        if not d.get("timestamp"):
            continue
        out.append(dict(
            id=d["id"],
            title=re.sub(r"\s*#shorts\s*$", "", (d.get("title") or "").strip(), flags=re.I),
            published=datetime.datetime.fromtimestamp(d["timestamp"], datetime.timezone.utc).isoformat(),
            description=clean_description(d.get("description")),
            short=d.get("media_type") == "short",
            length=fmt_length(int(d["duration"])) if d.get("duration") else ""))
    return out

def uploads_from_rss(channel_id):
    """The 15 newest uploads from the public RSS feed, or [] when the feed does not answer."""
    try:
        _, raw = get(f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}")
        entries = ET.fromstring(raw).findall("a:entry", NS)
    except Exception as e:
        print(f"RSS feed unavailable: {e}")
        return []
    out = []
    for e in entries:
        out.append(dict(
            id=e.find("yt:videoId", NS).text,
            title=re.sub(r"\s*#shorts\s*$", "", e.find("a:title", NS).text.strip(), flags=re.I),
            published=e.find("a:published", NS).text,
            description=clean_description(e.find("m:group/m:description", NS).text),
            short="/shorts/" in e.find("a:link", NS).get("href", ""),
            length=""))
    return out

def fmt_length(sec):
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

def fetch_length(i):
    """Video length as M:SS (H:MM:SS from an hour), or "" if YouTube does not give it.
    Tries the watch page, then the public player endpoint (no API key) when the watch page is blocked."""
    sec = 0
    try:
        page = get(f"https://www.youtube.com/watch?v={i}")[1].decode("utf-8", "replace")
        m = re.search(r'"lengthSeconds":"(\d+)"', page)
        if m:
            sec = int(m.group(1))
        else:
            m = re.search(r'itemprop="duration" content="PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?"', page)
            if m and any(m.groups()):
                h, mi, s = (int(x or 0) for x in m.groups())
                sec = h * 3600 + mi * 60 + s
    except Exception:
        pass
    if not sec:
        try:
            body = json.dumps({"context": {"client": {"clientName": "WEB", "clientVersion": "2.20241201.00.00", "hl": "en"}},
                               "videoId": i}).encode()
            req = urllib.request.Request("https://www.youtube.com/youtubei/v1/player?prettyPrint=false", data=body,
                                         headers={**UA, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                vd = json.load(r).get("videoDetails", {})
            if vd.get("videoId") == i:
                sec = int(vd.get("lengthSeconds") or 0)
        except Exception:
            pass
    return fmt_length(sec) if sec > 0 else ""

def main():
    cfg = json.load(open(CONFIG, encoding="utf-8"))
    data = json.load(open(DATA, encoding="utf-8")) if os.path.exists(DATA) else {"videos": []}
    known = {v["id"]: v for v in data["videos"]}

    try:
        found = uploads_from_ytdlp(cfg["channel_id"])
    except Exception as e:
        print(f"yt-dlp unavailable: {e}")
        found = []
    source = "uploads playlist"
    by_id = {u["id"]: u for u in found}
    for u in uploads_from_rss(cfg["channel_id"]):  # RSS wins for the newest items when it answers
        prev = by_id.get(u["id"], {})
        by_id[u["id"]] = {**prev, **u, "length": prev.get("length", "") or u["length"]}
    if not found:
        source = "RSS feed only"
    entries = list(by_id.values())
    if not entries:
        sys.exit("FAIL: no uploads found (yt-dlp and RSS both failed)")
    if found and len(found) < len([v for v in known.values()]):
        print(f"note: playlist lists {len(found)} uploads, {len(known)} stored; stored videos are kept")

    new, refreshed = [], []
    for e in entries:
        i, title, published, desc, short = e["id"], e["title"], e["published"], e["description"], e["short"]
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", i):
            sys.exit(f"FAIL: unexpected video id {i!r}")
        if i in known:
            known[i].update(published=published, description=desc)
            if title and not known[i].get("curated"):
                known[i]["title"] = title
            if e.get("length"):
                known[i]["length"] = e["length"]
            try:
                if save_thumbnails(i, known[i]["short"]):
                    refreshed.append(i)
            except Exception as ex:
                print(f"thumbnail check failed for {i}: {ex}")
            continue
        # For topics, drop hashtags (most descriptions repeat the same ones) and the AI narration
        # disclaimer, so a video that only mentions an AI voice is not filed under AI.
        clean_for_topics = re.sub(r"(?i)\bthe narration in this video uses an ai-generated voice\.?", "", desc)
        clean_for_topics = re.sub(r"(?i)\bai[- ]generated\b", "", clean_for_topics)
        clean_for_topics = re.sub(r"#\w+", "", clean_for_topics)
        v = dict(id=i, title=title, published=published, description=desc, short=short,
                 topics=topics_for(title + "\n" + clean_for_topics, cfg["topics"]))
        length = e.get("length") or fetch_length(i)
        if length:
            v["length"] = length
        save_thumbnails(i, short)
        known[i] = v
        new.append(v)

    # Page slugs: set once, for new videos and any older video without one. A stored slug never changes,
    # so renaming a title on YouTube never breaks its page URL. Slugs also avoid every video id,
    # because the old /videos/<id>/ addresses stay as redirects.
    used = {v["slug"] for v in known.values() if v.get("slug")} | set(known)
    for v in sorted(known.values(), key=lambda v: (v["published"], v["id"])):  # oldest first, so order is stable
        if not v.get("slug"):
            v["slug"] = slugify(v["title"], used)
            used.add(v["slug"])

    for v in known.values():  # fill in lengths that were never stored; stored lengths stay as they are
        if not v.get("length"):
            length = fetch_length(v["id"])
            if length:
                v["length"] = length

    videos = sorted(known.values(), key=lambda v: (v["published"], v["id"]), reverse=True)
    out = json.dumps({"videos": videos}, indent=2, ensure_ascii=False) + "\n"
    if not os.path.exists(DATA) or open(DATA, encoding="utf-8").read() != out:
        open(DATA, "w", encoding="utf-8").write(out)

    if new:
        new.sort(key=lambda v: v["published"], reverse=True)
        listing = [dict(id=v["id"], title=v["title"], published=v["published"], short=v["short"],
                        topics=v["topics"], page=f"/videos/{v['slug']}/",
                        youtube=("https://www.youtube.com/shorts/" if v["short"] else "https://www.youtube.com/watch?v=") + v["id"])
                   for v in new]
        open(NEW, "w", encoding="utf-8").write(json.dumps({"videos": listing}, indent=2, ensure_ascii=False) + "\n")
    print(f"{source}: {len(entries)} videos, new: {len(new)}, thumbnails refreshed: {len(refreshed)}, total stored: {len(videos)}")
    for i in refreshed:
        print(f"THUMB {i} {known[i]['title']}")
    for v in new:
        print(f"NEW {v['id']} {v['title']}")

if __name__ == "__main__":
    main()
