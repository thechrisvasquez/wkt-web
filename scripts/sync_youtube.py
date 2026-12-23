#!/usr/bin/env python3
"""Pull every public Wanna Know Tech upload (regular videos and Shorts) into content/videos.json.
No API key. Discovery tries, in order, until one source lists uploads:
  1. the public RSS feed (15 newest, exact dates), retried 3 times with backoff;
  2. the channel /videos and /shorts pages (ytInitialData), or the Innertube browse endpoint
     when a page does not load; publish date and description come from the Innertube next endpoint;
  3. the full uploads playlist through yt-dlp.
YouTube often refuses yt-dlp from datacenter IPs and sometimes answers the RSS feed with 503,
so the channel pages are the fallback that works from GitHub Actions.
Existing videos keep their stored summary and curated flag. Titles of videos that are not curated
follow YouTube; description and published date follow YouTube when the source gives an exact value.
Missing lengths are filled in. Thumbnails in assets/thumbs/ are compared with the current YouTube
thumbnail on every run and replaced when YouTube has a different image. New videos also get topics
from the keyword map in content/youtube.json. Writes content/new-videos.json only when there are
new videos. If no source answers, nothing is written and the run ends without an error, so the next
hourly run tries again. Every video ID is checked
against YouTube's oEmbed endpoint: a new video is added only when it is reachable, and a stored video
is removed only when YouTube says it is gone. --verify-only checks the stored IDs without writing and
exits 1 if any is gone. Safe to run again: no change, no diff.
Needs Pillow for thumbnails; yt-dlp is optional.  Run: python3 scripts/sync_youtube.py"""
import datetime, io, json, os, re, subprocess, sys, time, urllib.error, urllib.request
from urllib.parse import parse_qs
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

OEMBED = "https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={}&format=json"
GONE = (400, 401, 403, 404)  # oEmbed answers these for deleted, private or invalid videos

def reachable(i):
    """True when YouTube's oEmbed endpoint serves the video, False when it says the video is gone,
    None when the answer is unclear (network error, 429 or 5xx), so a blip never drops a video."""
    for attempt in (1, 2):
        try:
            return get(OEMBED.format(i))[0] == 200
        except urllib.error.HTTPError as e:
            if e.code in GONE:
                return False
            why = f"HTTP {e.code}"
        except Exception as e:
            why = str(e)
        if attempt == 1:
            time.sleep(3)
    print(f"WARN: could not check video {i} ({why})")
    return None

def verify_only():
    """Check every video ID in content/videos.json and content/new-videos.json without writing.
    Exits 1 if any video is gone, so the sync workflow stops before it commits."""
    ids = []
    for path in (DATA, NEW):
        if os.path.exists(path):
            ids += [v["id"] for v in json.load(open(path, encoding="utf-8"))["videos"]]
    ids = list(dict.fromkeys(ids))
    gone = [i for i in ids if reachable(i) is False]
    for i in gone:
        print(f"GONE {i} is not reachable on YouTube", file=sys.stderr)
    print(f"verify: {len(ids)} video ids checked, {len(ids) - len(gone)} reachable or unchecked, {len(gone)} gone")
    sys.exit(1 if gone else 0)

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

def uploads_from_rss(channel_id, attempts=3):
    """The 15 newest uploads from the public RSS feed, tried up to three times, or []."""
    url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
    for n in range(1, attempts + 1):
        try:
            _, raw = get(url)
            entries = ET.fromstring(raw).findall("a:entry", NS)
            break
        except Exception as e:
            print(f"RSS feed unavailable (attempt {n}/{attempts}): {e}")
            if n < attempts:
                time.sleep(5 * n)
    else:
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

BROWSER_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/131.0 Safari/537.36",
              "Accept-Language": "en-US,en;q=0.9"}
INNERTUBE = {"client": {"clientName": "WEB", "clientVersion": "2.20261221.00.00", "hl": "en", "gl": "US"}}
TAB_PARAMS = {"videos": "EgZ2aWRlb3PyBgQKAjoA", "shorts": "EgZzaG9ydHPyBgUKA5oBAA=="}

def innertube(endpoint, body):
    req = urllib.request.Request(f"https://www.youtube.com/youtubei/v1/{endpoint}?prettyPrint=false",
                                 data=json.dumps({"context": INNERTUBE, **body}).encode(),
                                 headers={**BROWSER_UA, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def walk(o, key, out):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key:
                out.append(v)
            walk(v, key, out)
    elif isinstance(o, list):
        for v in o:
            walk(v, key, out)
    return out

def tab_grid(data, tab):
    """Items of the named channel tab's grid, or of a continuation reply."""
    for t in walk(data, "tabRenderer", []):
        if (t.get("title") or "").lower() == tab and "richGridRenderer" in t.get("content", {}):
            return t["content"]["richGridRenderer"].get("contents", [])
    items = []
    for a in walk(data, "appendContinuationItemsAction", []):
        items += a.get("continuationItems", [])
    return items

def grid_uploads(items, short):
    """(uploads, next continuation token) from rich grid items."""
    out, token = [], None
    for item in items:
        if "continuationItemRenderer" in item:
            token = item["continuationItemRenderer"].get("continuationEndpoint", {}) \
                        .get("continuationCommand", {}).get("token")
        for l in walk(item, "shortsLockupViewModel" if short else "lockupViewModel", []):
            if short:
                i = l.get("onTap", {}).get("innertubeCommand", {}).get("reelWatchEndpoint", {}).get("videoId")
                title = l.get("overlayMetadata", {}).get("primaryText", {}).get("content", "")
            else:
                if l.get("contentType") not in (None, "LOCKUP_CONTENT_TYPE_VIDEO"):
                    continue
                i = l.get("contentId")
                title = l.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title", {}).get("content", "")
            if i:
                out.append(dict(id=i, title=re.sub(r"\s*#shorts\s*$", "", title.strip(), flags=re.I),
                                short=short))
    return out, token

def channel_tab(channel_id, tab):
    """Uploads listed on one channel tab: the page first, then the Innertube browse endpoint."""
    short = tab == "shorts"
    data = None
    try:
        req = urllib.request.Request(f"https://www.youtube.com/channel/{channel_id}/{tab}", headers=BROWSER_UA)
        with urllib.request.urlopen(req, timeout=30) as r:
            page = r.read().decode("utf-8", "replace")
        m = re.search(r"var ytInitialData = (\{.*?\});<\/script>", page)
        data = json.loads(m.group(1)) if m else None
    except Exception as e:
        print(f"channel /{tab} page unavailable: {e}")
    if data is None or not tab_grid(data, tab):
        data = innertube("browse", {"browseId": channel_id, "params": TAB_PARAMS[tab]})
    uploads, token = grid_uploads(tab_grid(data, tab), short)
    for _ in range(50):  # later pages, if the channel grows past the first page
        if not token:
            break
        more, token = grid_uploads(tab_grid(innertube("browse", {"continuation": token}), tab), short)
        uploads += more
    return uploads

def link_target(run):
    cmd = run.get("onTap", {}).get("innertubeCommand", {})
    url = cmd.get("urlEndpoint", {}).get("url") or \
        cmd.get("commandMetadata", {}).get("webCommandMetadata", {}).get("url", "")
    if "youtube.com/redirect" in url:
        url = parse_qs(urlparse(url).query).get("q", [url])[0]
    return url

def rebuild_description(t):
    """Description text with links as written on YouTube. The next endpoint shows a linked video as
    its title chip and chapters as plain timestamps, so video chips are turned back into their URL."""
    u16 = t.get("content", "").encode("utf-16-le")
    out, pos = "", 0
    for r in sorted(t.get("commandRuns", []), key=lambda r: r["startIndex"]):
        a, b = r["startIndex"], r["startIndex"] + r["length"]
        seg = u16[2 * a:2 * b].decode("utf-16-le")
        url = link_target(r)
        vid = re.search(r"(?:/watch\?v=|youtu\.be/|/shorts/)([A-Za-z0-9_-]{11})", url)
        if "\u2022" in seg and vid:
            seg = ("https://youtube.com/shorts/" if "/shorts/" in url else "https://youtu.be/") + vid.group(1)
        elif url and not url.startswith("/") and not seg.startswith(("http://", "https://")):
            seg = url
        out += u16[2 * pos:2 * a].decode("utf-16-le") + seg
        pos = b
    return out + u16[2 * pos:].decode("utf-16-le")

def video_details(i):
    """(description, publish day, relative age) from the Innertube next endpoint; description is None on failure."""
    for attempt in (1, 2):
        try:
            d = innertube("next", {"videoId": i})
            break
        except Exception as e:
            if attempt == 2:
                print(f"details unavailable for {i}: {e}")
                return None, "", ""
            time.sleep(3)
    headers = walk(d, "videoDescriptionHeaderRenderer", [])
    bodies = walk(d, "expandableVideoDescriptionBodyRenderer", [])
    desc = rebuild_description(bodies[0].get("attributedDescriptionBodyText", {})) if bodies else ""
    day = headers[0].get("publishDate", {}).get("simpleText", "") if headers else ""
    primary = walk(d, "videoPrimaryInfoRenderer", [])
    age = primary[0].get("relativeDateText", {}).get("simpleText", "") if primary else ""
    return clean_description(desc), day, age

def estimate_published(day, age, now):
    """Approximate publish time for a new video when only the channel pages answer.
    Uses the relative age when it is finer than a day, otherwise the publish day at 12:00 UTC."""
    m = re.match(r"(?:streamed\s+)?(\d+)\s+(second|minute|hour)s?\s+ago", age or "")
    if m:
        unit = {"second": 1, "minute": 60, "hour": 3600}[m.group(2)]
        t = now - datetime.timedelta(seconds=int(m.group(1)) * unit)
        return t.replace(microsecond=0).isoformat()
    try:
        d = datetime.datetime.strptime(day, "%b %d, %Y").replace(hour=12, tzinfo=datetime.timezone.utc)
        return d.isoformat()
    except ValueError:
        return now.replace(microsecond=0).isoformat()

def uploads_from_channel(channel_id):
    """Uploads listed on the channel /videos and /shorts tabs. Returns [] when neither tab can be read."""
    out, ok = [], 0
    for tab in ("videos", "shorts"):
        try:
            out += channel_tab(channel_id, tab)
            ok += 1
        except Exception as e:
            print(f"channel /{tab} unavailable: {e}")
    seen, uniq = set(), []
    for u in out:
        if u["id"] not in seen:
            seen.add(u["id"]); uniq.append(u)
    return uniq if ok else []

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

    entries, source, exact = [], "", True
    rss = uploads_from_rss(cfg["channel_id"])
    if rss:
        entries, source = rss, "RSS feed"
    if not entries:
        channel = uploads_from_channel(cfg["channel_id"])
        if channel:
            entries, source, exact = channel, "channel pages", False
    if not entries:
        try:
            found = uploads_from_ytdlp(cfg["channel_id"])
        except Exception as e:
            print(f"yt-dlp unavailable: {e}")
            found = []
        if found:
            entries, source = found, "uploads playlist (yt-dlp)"
    if not entries:
        print("SKIP: no uploads found (RSS, channel pages and yt-dlp all failed); "
              "content/videos.json left unchanged")
        return
    if len(entries) < len(known):
        print(f"note: {source} lists {len(entries)} uploads, {len(known)} stored; stored videos are kept")
    now = datetime.datetime.now(datetime.timezone.utc)

    new, refreshed = [], []
    listed = set()
    for e in entries:
        i, title, published, desc, short = e["id"], e["title"], e.get("published", ""), e.get("description"), e["short"]
        listed.add(i)
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", i):
            sys.exit(f"FAIL: unexpected video id {i!r}")
        if i in known:
            if not exact:  # channel pages: read the description, keep the stored exact publish time
                desc = video_details(i)[0]
                published = known[i]["published"]
            known[i]["published"] = published
            if desc is not None:
                known[i]["description"] = desc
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
        if not exact:  # channel pages: publish date and description come from the next endpoint
            d, day, age = video_details(i)
            desc = d or ""
            published = estimate_published(day, age, now)
        ok = reachable(i)
        if ok is not True:  # gone, or not verifiable yet: do not add a reference that may be broken
            print(f"SKIP new video {i} {title}: " + ("not reachable on YouTube" if ok is False else "could not verify"))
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

    for i, v in known.items():  # stored videos the source did not list still get a thumbnail check
        if i not in listed:
            try:
                if save_thumbnails(i, v["short"]):
                    refreshed.append(i)
            except Exception as ex:
                print(f"thumbnail check failed for {i}: {ex}")

    for v in known.values():  # fill in lengths that were never stored; stored lengths stay as they are
        if not v.get("length"):
            length = fetch_length(v["id"])
            if length:
                v["length"] = length

    dropped = [i for i in known if reachable(i) is False]
    for i in dropped:
        print(f"SKIP stored video {i} {known[i]['title']}: not reachable on YouTube, removed")
        del known[i]
    new = [v for v in new if v["id"] in known]
    if dropped and not new and os.path.exists(NEW):  # keep the last new-video list free of removed videos
        listing = json.load(open(NEW, encoding="utf-8"))
        kept = [v for v in listing["videos"] if v["id"] not in dropped]
        if len(kept) != len(listing["videos"]):
            open(NEW, "w", encoding="utf-8").write(json.dumps({"videos": kept}, indent=2, ensure_ascii=False) + "\n")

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
    verify_only() if "--verify-only" in sys.argv[1:] else main()
