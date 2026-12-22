#!/usr/bin/env python3
"""Generate the Wanna Know Tech hub site from the content kit.
Copy below is taken verbatim from content/content.md.
Run: python3 build.py   (writes the .html files; no dependencies)"""
import hashlib, html, json, os, re
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(ROOT, "content", "content.md")  # read-only copy of the content kit
SITE = "https://wannaknowtech.com"
CSS_V = hashlib.sha256(open(os.path.join(ROOT, "assets", "site.css"), "rb").read()).hexdigest()[:8]
JS_V = hashlib.sha256(open(os.path.join(ROOT, "assets", "site.js"), "rb").read()).hexdigest()[:8]
LOGO_V = hashlib.sha256(open(os.path.join(ROOT, "assets", "logo-512.png"), "rb").read()).hexdigest()[:8]
E = html.escape

# GitHub Pages cannot send security headers, so the policy ships as a <meta> tag.
# frame-src also allows 'self' for the same-origin interactive explainer on /topics/home-labs/.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://i.ytimg.com; "
       "frame-src 'self' https://www.youtube-nocookie.com https://www.youtube.com; font-src 'self'; connect-src 'self'; "
       "base-uri 'self'; form-action 'self'; upgrade-insecure-requests")
YT = "https://www.youtube.com/@WannaKnowTech"
SOCIAL = [("YouTube", YT), ("X", "https://x.com/WannaKnowTech"),
          ("Instagram", "https://www.instagram.com/wannaknow.tech/"),
          ("TikTok", "https://www.tiktok.com/@wannaknowtech")]
# Shown on /links/ only; the home Follow tiles and footer icons stay the four socials.
GITHUB = ("GitHub", "https://github.com/thechrisvasquez/wkt-web")

kit = open(KIT, encoding="utf-8").read()
# Shared brand copy lives in content/brand.json; scripts/check.py keeps the built pages in step with it.
BRAND = json.load(open(os.path.join(ROOT, "content", "brand.json"), encoding="utf-8"))

# ---- verify every quoted string exists verbatim in content.md (fails the build if copy drifts)
def q(s):
    if s not in kit:
        raise SystemExit(f"COPY NOT IN content.md: {s!r}")
    return E(s)

def watch(i): return f"https://www.youtube.com/watch?v={i}"
def shorts(i): return f"https://www.youtube.com/shorts/{i}"

# Videos: content/videos.json, newest first. Curated videos keep their hand-written title, summary and length.
VIDEOS = json.load(open(os.path.join(ROOT, "content", "videos.json"), encoding="utf-8"))["videos"]
BY_ID = {v["id"]: v for v in VIDEOS}
# Each video's page is /videos/<slug>/; the slug is stored in videos.json and never changes.
# A video without a stored slug falls back to its YouTube id.
def vslug(i): return BY_ID[i].get("slug") or i
REG = {v["id"]: (v["title"], v.get("summary", ""), v.get("length", "")) for v in VIDEOS if not v["short"]}
SHORT = {v["id"]: (v["title"], v.get("summary", ""), v.get("length", "")) for v in VIDEOS if v["short"]}
START = [  # home "Start here", in order
 ("nbRw9xsCVmY", "A small, quiet computer at home doing jobs you'd otherwise rent from a company every month."),
 ("gpNwP8ROpwk", "Three ways to get a first home server for $0 to $70, and the only three specs that matter."),
 ("rfV18WAyigo", "How one mini PC acts like several separate computers, and why a snapshot is not a backup."),
]
TOPICS = [
 ("home-labs", "Home Labs & Self-Hosting", "Run your own apps on your own box."),
 ("mini-pcs", "Mini PCs & Hardware", "Cheap, quiet boxes that make great first servers."),
 ("virtualization", "Virtualization", "One computer, many computers."),
 ("backups", "Backups", "The boring part that saves the day."),
 ("maker-diy", "Maker & DIY", "3D printing, small boards and hands-on builds."),
 ("ai-robotics-space", "AI, Robotics & Space", "What's new, explained without the hype."),
]
PLACEHOLDER = "First videos on the way. Until then, the channel has everything so far."
# Copy that contains double quotes, kept out of f-string expressions (a backslash there fails on Python 3.11).
HOME_INTRO_NOTE = "Three short videos, in order. Watch them back to back and you'll know more than most people who nod along when someone says \"home lab.\""
VIDEOS_START_NOTE = "New to the channel? Watch these in order. They go from \"what even is a home lab\" to running your own stuff at home."


NAV = [("/videos/", "Videos"), ("/topics/", "Topics"), ("/about/", "About"), ("/links/", "Follow")]
FULL = [v["id"] for v in VIDEOS if not v["short"]]      # regular videos, newest first
SHORTS_ALL = [v["id"] for v in VIDEOS if v["short"]]    # Shorts, newest first
LATEST = FULL[:3]
SHORTS_HOME = SHORTS_ALL[:4]

# Curated titles and summaries are kit copy and must match it word for word.
# Titles and descriptions that come from YouTube (new videos) are exempt.
def qt(i, s):
    return q(s) if BY_ID[i].get("curated") else E(s)

for v in VIDEOS:
    if v.get("curated"):
        q(v["title"]); q(v["summary"])

# ---- icons (purely visual, inline SVG sprite)
ICONS = {
 "home-labs": '<rect x="4" y="3" width="16" height="7" rx="2"/><rect x="4" y="14" width="16" height="7" rx="2"/><path d="M8 6.5h.01M8 17.5h.01M12 6.5h4M12 17.5h4"/>',
 "mini-pcs": '<rect x="3" y="7" width="18" height="10" rx="2.5"/><path d="M7 12h.01M10.5 12h.01M15 10.5v3"/><path d="M7 20h10"/>',
 "virtualization": '<path d="M12 3 3 7.5l9 4.5 9-4.5z"/><path d="m3 12 9 4.5 9-4.5"/><path d="m3 16.5 9 4.5 9-4.5"/>',
 "backups": '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v4.5h4.5"/><path d="M12 7.5V12l3 2"/>',
 "maker-diy": '<path d="M14.5 6.5a4 4 0 0 0-5.3 5.3L4 17v3h3l5.2-5.2a4 4 0 0 0 5.3-5.3l-2.6 2.6-2.4-.6-.6-2.4z"/>',
 "ai-robotics-space": '<path d="M12 3c3 2.5 4.5 6 4.5 10l-2 3h-5l-2-3C7.5 9 9 5.5 12 3z"/><circle cx="12" cy="10" r="1.6"/><path d="M9.5 19.5 12 21l2.5-1.5"/>',
 "youtube": '<rect x="2.5" y="5.5" width="19" height="13" rx="4"/><path d="m10 9 5 3-5 3z" fill="currentColor"/>',
 "x": '<path d="M4 4l16 16M20 4 4 20"/>',
 "instagram": '<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17 7h.01"/>',
 "tiktok": '<path d="M13 4v10.5a3.5 3.5 0 1 1-3.5-3.5"/><path d="M13 4c.5 2.6 2.4 4.3 5 4.5"/>',
 "github": '<path d="m8.5 7-5 5 5 5"/><path d="m15.5 7 5 5-5 5"/>',
 "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
 "play": '<path d="M8 5.5v13l11-6.5z" fill="currentColor" stroke="none"/>',
}
SOCIAL_ICON = {"YouTube": "youtube", "X": "x", "Instagram": "instagram", "TikTok": "tiktok", "GitHub": "github"}
SPRITE = '<svg width="0" height="0" style="position:absolute" aria-hidden="true">' + "".join(
    f'<symbol id="i-{k}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{v}</symbol>'
    for k, v in ICONS.items()) + "</svg>"
def icon(name, cls="ico"):
    return f'<svg class="{cls}" aria-hidden="true" focusable="false"><use href="#i-{name}"/></svg>'

# ---- partials

# Thumbnail URLs carry a content hash, so browsers load a refreshed thumbnail right away.
_THUMB_V = {}
def thumb_url(name):
    if name not in _THUMB_V:
        p = os.path.join(ROOT, "assets", "thumbs", name)
        _THUMB_V[name] = hashlib.sha256(open(p, "rb").read()).hexdigest()[:8] if os.path.exists(p) else "0"
    return f"/assets/thumbs/{name}?v={_THUMB_V[name]}"

def srcset(i):
    i = E(i)
    return (f'src="{thumb_url(i + "-640.webp")}" srcset="{thumb_url(i + "-640.webp")} 640w, {thumb_url(i + ".webp")} 960w"')

def facade(i, sizes, eager=False):
    t = E(BY_ID[i]["title"])
    load = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return (f'<a class="facade" href="{watch(E(i))}" aria-label="Play: {t}" data-id="{E(i)}" data-title="{t}">'
            f'<img {srcset(i)} sizes="{sizes}" width="640" height="360" alt="" {load} decoding="async">'
            f'<span class="play" aria-hidden="true">{icon("play")}</span></a>')

def video_card(i, summary=False, feature=False):
    t, s, l = REG[i]
    sizes = "(min-width: 1000px) 700px, 92vw" if feature else "(min-width: 1000px) 400px, (min-width: 640px) 45vw, 92vw"
    summ = f'<p>{qt(i, s)}</p>' if summary and s else ""
    chip = f'<span class="chip" aria-hidden="true">{E(l)}</span>' if l else ""
    return (f'<li class="vcard{" feature" if feature else ""} reveal">{facade(i, sizes)}'
            f'<div class="vbody">{chip}'
            f'<h3><a href="/videos/{vslug(i)}/">{qt(i, t)}</a></h3>{summ}</div></li>')

def short_card(i, summary=False):
    t, s, l = SHORT[i]
    summ = f'<p>{qt(i, s)}</p>' if summary and s else ""
    chip = f'<span class="chip" aria-hidden="true">{E(l)}</span>' if l else ""
    return (f'<li class="scard reveal"><a class="phone" href="{shorts(E(i))}" aria-label="{E(t)}">'
            f'<img src="{thumb_url(E(i) + ".webp")}" width="540" height="960" alt="" loading="lazy" decoding="async">'
            f'<span class="play" aria-hidden="true">{icon("play")}</span>{chip}</a>'
            f'<h3><a href="/videos/{vslug(i)}/">{qt(i, t)}</a></h3>{summ}</li>')

def steps(items):
    out = []
    for n, (i, d) in enumerate(items, 1):
        out.append(f'<li class="step reveal"><span class="node" aria-hidden="true">0{n}</span>'
                   f'<a class="step-thumb" href="/videos/{vslug(i)}/" tabindex="-1" aria-hidden="true"><img {srcset(i)} sizes="(min-width: 1000px) 360px, 92vw" width="640" height="360" alt="" loading="lazy" decoding="async"></a>'
                   f'<h3><a href="/videos/{vslug(i)}/">{q(REG[i][0])}</a></h3>' + (f'<p>{q(d)}</p>' if d else "") + '</li>')
    return '<ol class="steps">' + "".join(out) + "</ol>"

def topic_cards():
    out = []
    for slug, title, line in TOPICS:
        listed = [x[0] for x in TOPIC_PAGES[slug]["vids"] or []]
        empty = not listed and not any(slug in v.get("topics", []) for v in VIDEOS)
        soon = '<span class="soon">Coming soon</span>' if empty else ""
        out.append(f'<li class="tcard glow reveal">{icon(slug, "ico big")}<h3><a href="/topics/{slug}/">{q(title)}</a></h3>{soon}'
                   f'<p>{q(line)}</p><span class="path" aria-hidden="true">/topics/{slug}/</span>{icon("arrow", "ico go")}</li>')
    return '<ul class="bento">' + "".join(out) + "</ul>"

def social_tiles(with_desc=None, items=SOCIAL):
    out = []
    for n, u in items:
        d = f'<span class="desc">{q(with_desc[n])}</span>' if with_desc else ""
        out.append(f'<li><a class="stile glow" href="{u}">{icon(SOCIAL_ICON[n], "ico big")}<strong>{n}</strong>{d}{icon("arrow", "ico go")}</a></li>')
    return '<ul class="stiles">' + "".join(out) + "</ul>"

def sec_head(n, h2, intro="", more=None):
    m = f'<a class="more" href="{more[1]}">{more[0]} {icon("arrow")}</a>' if more else ""
    i = f'<p class="intro">{intro}</p>' if intro else ""
    return f'<div class="sec-head reveal"><div><span class="eyebrow" aria-hidden="true">{n}</span><h2>{h2}</h2>{i}</div>{m}</div>'

def page(path, title, desc, body, current=None, noindex=False, image=None, image_size=(1200, 630), image_alt="Wanna Know Tech logo", ld=""):
    canon = SITE + path
    nav = "".join(
        f'<li><a href="{h}"' + (' aria-current="page"' if current == h else '') + f'>{n}</a></li>'
        for h, n in NAV
    )
    robots = '\n<meta name="robots" content="noindex">' if noindex else ""
    foot_links = "".join(f'<li><a href="{h}">{n}</a></li>' for h, n in [("/videos/", "Videos"), ("/topics/", "Topics"), ("/about/", "About"), ("/links/", "Links")])
    foot_social = "".join(f'<li><a href="{u}" aria-label="{n}">{icon(SOCIAL_ICON[n])}</a></li>' for n, u in SOCIAL)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">{robots}
<link rel="canonical" href="{canon}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="{q(BRAND["name"])}">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{canon}">
<meta property="og:image" content="{image or SITE + "/assets/og-image.png"}">
<meta property="og:image:width" content="{image_size[0]}">
<meta property="og:image:height" content="{image_size[1]}">
<meta property="og:image:alt" content="{image_alt}">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:image" content="{image or SITE + "/assets/og-image.png"}">
<meta name="theme-color" content="#00061C">
<link rel="icon" href="/assets/favicon-32.png?v={LOGO_V}" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png?v={LOGO_V}">
<link rel="preload" href="/assets/fonts/space-grotesk.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="/assets/site.css?v={CSS_V}">
<meta http-equiv="Content-Security-Policy" content="{CSP}">
<script src="/assets/js-flag.js"></script>
<script src="/assets/site.js?v={JS_V}" defer></script>{ld}
</head>
<body>
{SPRITE}
<a class="skip" href="#main">Skip to content</a>
<header class="site-head"><div class="wrap">
<a class="brand" href="/"><img src="/assets/logo-96.png?v={LOGO_V}" width="40" height="40" alt="Wanna Know Tech logo"><span>Wanna Know Tech</span></a>
<nav aria-label="Main"><ul>{nav}</ul></nav>
</div></header>
<main id="main">
{body}
</main>
<footer class="site-foot">
<div class="wrap foot-grid">
<div class="foot-brand"><img src="/assets/logo-96.png?v={LOGO_V}" width="44" height="44" alt="" loading="lazy"><div><strong>{q(BRAND["name"])}</strong><p>{q(BRAND["footer_tagline"])}</p></div></div>
<nav aria-label="Footer"><ul class="foot-links">{foot_links}</ul><ul class="foot-social">{foot_social}</ul></nav>
</div>
<div class="wrap"><p class="wordmark" aria-hidden="true">Wanna Know Tech</p><p class="copy">{q("© 2026 Wanna Know Tech")}</p></div>
</footer>
</body>
</html>
"""

def hero(h1, sub, buttons="", path=None, extra=""):
    p = f'<span class="path" aria-hidden="true">{path}</span>' if path else ""
    return (f'<section class="phero"><div class="grid-bg" aria-hidden="true"></div><div class="wrap">{p}'
            f'<h1>{h1}</h1><p class="sub">{sub}</p>{buttons}{extra}</div></section>')

pages = {}

# ---- Topic pages
def tvid(i, short=False, note=""):
    return (i, short, note)

TOPIC_PAGES = {
 "home-labs": dict(title="Home Labs & Self-Hosting Explained | Wanna Know Tech",
   desc="What a home lab is, how client-and-server apps work, and a simple weekend plan to start self-hosting, explained plainly.",
   h1="Home Labs & Self-Hosting", sub="Your own small computer, doing jobs you'd otherwise rent.",
   body=["A home lab is a small, quiet computer at home running useful apps for you: photo storage, a password vault, media, and more. No blinking basement server room required.",
         "Self-hosting is the habit behind it. Instead of paying monthly rent for every app, you run the software yourself and keep your stuff close. It comes with homework, and we'll cover that too, starting with backups."],
   vids=[tvid("nbRw9xsCVmY"), tvid("gpNwP8ROpwk"), tvid("XUuZyE2uRKU", short=True)],
   nxt=("Once you know what a home lab is, pick the box.", "Mini PCs & Hardware", "/topics/mini-pcs/")),
 "mini-pcs": dict(title="Mini PCs & Cheap Home Server Hardware | Wanna Know Tech",
   desc="Old laptop, single-board computer or retired office mini PC? How to pick a cheap, quiet first home server and the specs that matter.",
   h1="Mini PCs & Hardware", sub="You probably don't need to buy anything new.",
   body=["A first home server can be an old laptop, a small single-board computer like a Raspberry Pi, or a retired office mini PC. Each has trade-offs, and none of them needs a server rack.",
         "The specs that matter most are simple: enough RAM, an SSD, and wired Ethernet. Get those right and the rest is details."],
   vids=[tvid("gpNwP8ROpwk"), tvid("FmRiYB3d-IY", short=True)],
   nxt=("Got the box? Now make it act like several.", "Virtualization", "/topics/virtualization/")),
 "virtualization": dict(title="Virtualization Explained: Hypervisors, VMs & Containers | Wanna Know Tech",
   desc="How one mini PC runs several separate computers. Hypervisors, virtual machines vs Linux containers, explained plainly.",
   h1="Virtualization", sub="One computer, many computers.",
   body=["A hypervisor is software that splits one physical machine's CPU, RAM and storage so several separate computers can run on it at the same time. Platforms like Proxmox or VirtualBox are examples of the idea.",
         "Those separate computers come in two flavors. A virtual machine is like a standalone house with its own operating system. A container is like an apartment that shares the host, so it starts fast and uses less memory."],
   vids=[tvid("rfV18WAyigo"), tvid("_8Q221w3Roc", short=True), tvid("GsjmenB4mXc", short=True)],
   nxt=("Running more things means more to lose.", "Backups", "/topics/backups/")),
 "backups": dict(title="Backups for Home Labs: Snapshots Aren't Backups | Wanna Know Tech",
   desc="A snapshot is an undo button, not a backup. Learn the difference and why a real backup lives off the machine.",
   h1="Backups", sub="The boring part that saves the day.",
   body=["A snapshot is an instant undo button. Handy, but it lives on the same drive as the thing it protects. If that drive dies, the snapshot goes with it.",
         "A real backup lives somewhere else, off the machine. Once you start trusting a home lab with real data, this is the rule to get right first."],
   vids=[tvid("AL-qT3UPum0", short=True), tvid("rfV18WAyigo", note="(covers snapshots and real backups)")],
   nxt=None),
 "maker-diy": dict(title="Maker & DIY: 3D Printing, Small Boards & Electronics | Wanna Know Tech",
   desc="Hands-on tech explained: 3D printing, small single-board computers, electronics and coding projects.",
   h1="Maker & DIY", sub="Hands-on builds, explained plainly.",
   body=["3D printing, small single-board computers, electronics and a bit of code. The projects where you learn how something works by building it."],
   vids=None, nxt=None),
 "ai-robotics-space": dict(title="AI, Robotics & Space Explained | Wanna Know Tech",
   desc="AI, robotics and space launches explained plainly, without the hype.",
   h1="AI, Robotics & Space", sub="What's new, explained without the hype.",
   body=["How AI tools actually work, what robots can and can't do yet, and what's launching and why. Big topics, plain explanations."],
   vids=None, nxt=None),
}

def topic_video(i, short, note):
    if short:
        t, _, l = SHORT[i]
        img = f'<img src="{thumb_url(E(i) + ".webp")}" width="540" height="960" alt="" loading="lazy" decoding="async">'
        url, kind = shorts(E(i)), '<span class="kind">· Short</span>'
    else:
        t, _, l = REG[i]
        img = f'<img src="{thumb_url(E(i) + "-640.webp")}" width="640" height="360" alt="" loading="lazy" decoding="async">'
        url, kind = watch(E(i)), ""
    n = f' <span class="note">{q(note)}</span>' if note else ""
    chip = f'<span class="chip" aria-hidden="true">{E(l)}</span>' if l else ""
    return (f'<li class="tv{" is-short" if short else ""} glow"><a class="tv-thumb" href="{url}" tabindex="-1" aria-hidden="true">{img}<span class="play">{icon("play")}</span></a>'
            f'<div>{chip}<h3><a href="/videos/{vslug(i)}/">{qt(i, t)}</a>{kind}{n}</h3></div></li>')

q("· Short")
# Interactive explainers (self-contained pages under /explainers/, embedded per topic)
EXPLAINERS = {
 "home-labs": '<section class="sec wrap explainer reveal"><iframe src="/explainers/home-lab/" title="What\'s a home lab? Interactive explainer" loading="lazy"></iframe></section>',
}

for slug, t in TOPIC_PAGES.items():
    prose = "".join(f"<p>{q(p)}</p>" for p in t["body"])
    # curated list first, then newer videos that the keyword map assigned to this topic
    listed = [x[0] for x in t["vids"] or []]
    vids = (t["vids"] or []) + [tvid(v["id"], v["short"]) for v in VIDEOS if slug in v.get("topics", []) and v["id"] not in listed]
    if not vids:
        side = (f'<div class="empty glow reveal">{icon(slug, "ico huge")}<p class="placeholder">{q(PLACEHOLDER)}</p>'
                f'<a class="btn primary" href="{YT}">{icon("youtube")}{q("See the channel")}</a></div>')
    else:
        side = (f'<div class="tvids reveal"><h2>{q("Videos on this topic")}</h2><ul>' +
                "".join(topic_video(*v) for v in vids) + "</ul></div>")
    nxt = ""
    if t["nxt"]:
        line, name, href = t["nxt"]
        nxt = f'<a class="bigcta glow reveal" href="{href}"><span class="nl">{q(line)}</span><strong>{q(name)}</strong>{icon("arrow", "ico go")}</a>'
    b = hero(q(t["h1"]), q(t["sub"]) + ("" if vids else ' <span class="soon">Coming soon</span>'), path=f"/topics/{slug}/", extra=icon(slug, "ico hero-ico")) + \
        f'<section class="sec wrap topic-layout"><div class="prose reveal">{prose}</div>{side}</section>' + \
        (EXPLAINERS.get(slug, "")) + \
        (f'<section class="sec wrap">{nxt}</section>' if nxt else "")
    pages[f"topics/{slug}/index.html"] = page(f"/topics/{slug}/", q(t["title"]), q(t["desc"]), b, current="/topics/")


# ---- Home
H1 = "Tech explained. Plainly."
q(H1)
h1 = 'Tech explained. <span class="grad">Plainly.</span><span class="cursor" aria-hidden="true"></span>'
lead = LATEST[0]
ticker_items = "".join(f'<li><a href="/topics/{s}/" tabindex="-1">{q(t)}</a></li>' for s, t, _ in TOPICS)
home = f"""
<section class="hero">
<div class="grid-bg" aria-hidden="true"></div>
<svg class="traces" viewBox="0 0 1440 700" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
<path d="M0 520 H260 L320 460 H520"/><path d="M1440 140 H1180 L1120 200 H980 L940 240"/><path d="M1440 600 H1240 L1190 550 H1060"/><path d="M0 180 H120 L170 230 H300"/>
<circle cx="520" cy="460" r="4"/><circle cx="940" cy="240" r="4"/><circle cx="1060" cy="550" r="4"/><circle cx="300" cy="230" r="4"/>
</svg>
<div class="wrap hero-grid">
<div class="hero-copy">
<h1>{h1}</h1>
<p class="sub">{q("The technology behind things that make you curious, one idea at a time. Short videos, no jargon.")}</p>
<p class="cta"><a class="btn primary" href="{YT}">{icon("youtube")}{q("Watch on YouTube")}</a><a class="btn ghost" href="/videos/#start-here">{q("Start here")} {icon("arrow")}</a></p>
</div>
<div class="hero-visual">
<div class="window">
<div class="titlebar" aria-hidden="true"><i></i><i></i><i></i><span>{q("wannaknowtech.com")}</span></div>
{facade(lead, "(min-width: 1000px) 620px, 92vw", eager=True)}
<div class="window-foot">{f'<span class="chip" aria-hidden="true">{REG[lead][2]}</span>' if REG[lead][2] else ""}<a href="/videos/{vslug(lead)}/">{qt(lead, REG[lead][0])}</a></div>
</div>
<img class="badge" src="/assets/logo-96.png?v={LOGO_V}" width="88" height="88" alt="" aria-hidden="true">
</div>
</div>
<div class="ticker" aria-hidden="true"><ul>{ticker_items}{ticker_items}</ul></div>
</section>

<section class="sec wrap">
{sec_head("01", q("Latest videos"), q("Fresh from the channel."), (q("See all videos"), "/videos/"))}
<ul class="vgrid home-latest">{video_card(FULL[1], feature=True)}{"".join(video_card(i) for i in FULL[2:4])}</ul>
</section>

<section class="sec wrap">
{sec_head("02", q("Shorts"), q("The quick version. Under a minute each."), (q("More Shorts"), YT + "/shorts"))}
<ul class="sgrid stagger">{"".join(short_card(i) for i in SHORTS_HOME)}</ul>
</section>

<section class="sec wrap">
{sec_head("03", q("New to home labs? Start here."), q(HOME_INTRO_NOTE))}
{steps(START)}
</section>

<section class="sec wrap">
{sec_head("04", q("Browse by topic"))}
{topic_cards()}
</section>

<section class="sec wrap">
<div class="band reveal">
<div class="band-copy"><span class="eyebrow" aria-hidden="true">05</span><h2>{q("Find Wanna Know Tech everywhere")}</h2>
<p>{q("Short clips and quick tips land on the socials. The full videos live on YouTube.")}</p>
<a class="more" href="/links/">{q("All links")} {icon("arrow")}</a></div>
{social_tiles()}
</div>
</section>
"""
pages["index.html"] = page("/", q(BRAND["home_title"]),
    q(BRAND["home_description"]), home, current="/")

# ---- Videos
videos = hero(q("All the videos"), q("Full explainers and quick Shorts. New ones go up on YouTube first."),
    f'<p class="cta"><a class="btn primary" href="{YT}?sub_confirmation=1">{icon("youtube")}{q("Subscribe on YouTube")}</a></p>', path="/videos/") + f"""
<section class="sec wrap">{sec_head("01", q("Full videos"))}<ul class="vgrid">{"".join(video_card(i, summary=True) for i in FULL)}</ul></section>
<section class="sec wrap">{sec_head("02", q("Shorts"))}<ul class="sgrid five">{"".join(short_card(i, summary=True) for i in SHORTS_ALL)}</ul></section>
<section class="sec wrap" id="start-here">{sec_head("03", q("Start here"), q(VIDEOS_START_NOTE))}{steps(START)}</section>
<section class="sec wrap"><a class="bigcta glow reveal" href="{YT}">{icon("youtube", "ico big")}<span>{q("Watch everything on YouTube")}</span>{icon("arrow", "ico go")}</a></section>
"""
pages["videos/index.html"] = page("/videos/", q("Videos | Wanna Know Tech"),
    q("Every Wanna Know Tech video and Short in one place: how interesting tech works, from home labs and mini PCs to maker projects, AI, robotics and space."), videos, current="/videos/")

# ---- Topics index
pages["topics/index.html"] = page("/topics/", q("Topics | Wanna Know Tech"),
    q("Browse Wanna Know Tech by topic, from home labs and mini PCs to maker projects, AI, robotics and space."),
    hero(q("Pick a topic"), q("Each page collects the videos on one subject, so you can go deep without digging."), path="/topics/") +
    f'<section class="sec wrap">{topic_cards()}</section>', current="/topics/")


# ---- About
about = hero(q("About Wanna Know Tech"), q("Curious first. Jargon optional."), path="/about/") + f"""<section class="sec wrap about-layout">
<div class="prose reveal">
<p class="lede">{q("Wanna Know Tech breaks down the technology behind things that make you curious. Each video focuses on one idea, from home labs and networking to the engineering inside a rocket engine, explained plainly without the textbook tone.")}</p>
<p>{q("No jargon for its own sake, and no gatekeeping. Just how it works, the real trade-offs, and why it's built that way.")}</p>
<p>{q("From home labs and mini PCs to maker projects, AI, robotics, and space, if it's interesting tech, it's fair game.")}</p>
<p class="cta"><a class="btn primary" href="{YT}">{icon("youtube")}{q("Watch on YouTube")}</a><a class="btn ghost" href="/links/">{q("Follow along")} {icon("arrow")}</a></p>
</div>
<div class="about-art reveal" aria-hidden="true"><div class="orbit"></div><img src="/assets/logo-512.png?v={LOGO_V}" width="320" height="320" alt="" loading="lazy"></div>
</section>"""
pages["about/index.html"] = page("/about/", q("About | Wanna Know Tech"),
    q("Wanna Know Tech breaks down how interesting tech actually works. One idea per video, no jargon."), about, current="/about/")

# ---- Links
DESC = {"YouTube": "Full videos and Shorts", "X": "Quick tips and tech talk", "Instagram": "Short clips and explainers", "TikTok": "Short clips and explainers",
        "GitHub": "How this site is built, checked and published"}
links = f"""<section class="phero links-hero"><div class="grid-bg" aria-hidden="true"></div><div class="wrap">
<div class="logo-glow"><img src="/assets/logo-512.png?v={LOGO_V}" width="200" height="200" alt="Wanna Know Tech logo" fetchpriority="high"></div>
<h1>{q("Wanna Know Tech, everywhere")}</h1><p class="sub">{q("Full videos on YouTube. Short clips and quick tips on the socials.")}</p>
{social_tiles(DESC, SOCIAL + [GITHUB])}
<p class="small">{q("wannaknowtech.com")}</p></div></section>"""
pages["links/index.html"] = page("/links/", q("Links | Wanna Know Tech"),
    q("Find Wanna Know Tech on YouTube, X, Instagram, TikTok and GitHub."), links, current="/links/")

# ---- 404 (no SEO title/description in the kit)
nf = f"""<section class="phero notfound"><div class="grid-bg" aria-hidden="true"></div><div class="wrap">
<p class="big404" aria-hidden="true">404</p>
<h1>{q("Nothing here.")}</h1><p class="sub">{q("That page wandered off. The videos didn't.")}</p>
<p class="cta"><a class="btn primary" href="/">{q("Back to home")}</a><a class="btn ghost" href="/videos/">{q("See all videos")} {icon("arrow")}</a></p></div></section>"""
pages["404.html"] = page("/404.html", q("Page not found | Wanna Know Tech"), q("That page wandered off. Head back to Wanna Know Tech for short, jargon-free tech explainers."), nf, noindex=True)

# ---- One page per video: /videos/<slug>/, plus a redirect from the old /videos/<id>/
# "More at https://wannaknowtech.com" sends viewers on other platforms to this site, so it is
# dropped when a description is shown here. Stored descriptions (and YouTube) stay unchanged.
SITE_LINK = r"(?:https?://)?(?:www\.)?wannaknowtech\.com/?"
SELF_LINK = re.compile(r"(?im)^[ \t]*(?:(?:more|visit|find out more|learn more)(?:[ \t]+(?:at|us at|on))?[ \t]*:?[ \t]*(?:\n[ \t]*)?)?"
                       + SITE_LINK + r"[ \t]*[.!]?[ \t]*$")

def strip_self_links(text):
    text = SELF_LINK.sub("", text or "")
    return re.sub(r"\n[ \t]*(?:\n[ \t]*)+", "\n\n", text).strip()

CHAPTER = re.compile(r"^\s*(?:\d+:)?\d{1,2}:\d{2}\s+\S")
HASHTAGS = re.compile(r"^(?:#\w+\s*)+$")
VOICE_NOTE = re.compile(r"(?i)^the narration in this video uses an ai-generated voice\.?$")

def seconds(stamp):
    n = 0
    for part in stamp.split(":"):
        n = n * 60 + int(part)
    return n

def iso_duration(length):
    """'2:38' -> 'PT2M38S', '1:02:03' -> 'PT1H2M3S'; '' when there is no length."""
    if not re.fullmatch(r"\d+(?::\d{2}){1,2}", length or ""):
        return ""
    parts = [int(x) for x in length.split(":")]
    h, m, sec = parts if len(parts) == 3 else [0] + parts
    return "PT" + (f"{h}H" if h else "") + (f"{m}M" if m else "") + (f"{sec}S" if sec or not (h or m) else "")

def desc_html(text, video_id=None):
    """Description paragraphs; with a video id, chapter lines become links that seek the player,
    hashtag-only lines become tag pills, and the AI-voice note is set off as a muted line."""
    out = []
    for p in re.split(r"\n\s*\n", text or ""):
        buf, chapters, tags = [], [], []
        def flush():
            if buf:
                out.append("<p>" + "<br>".join(buf) + "</p>"); buf.clear()
            if chapters:
                out.append('<ol class="chapters">' + "".join(chapters) + "</ol>"); chapters.clear()
            if tags:
                out.append('<ul class="tags" aria-label="Tags">' + "".join(tags) + "</ul>"); tags.clear()
        for line in (l.strip() for l in p.strip().splitlines()):
            if not line:
                continue
            if video_id and CHAPTER.match(line):
                if buf or tags: flush()
                stamp, label = line.split(None, 1)
                sec = seconds(stamp)
                chapters.append(f'<li><a class="chapter" href="{watch(video_id)}&amp;t={sec}s" data-seconds="{sec}">'
                                f'<span class="t">{E(stamp)}</span><span>{E(label)}</span></a></li>')
            elif video_id and HASHTAGS.match(line):
                if buf or chapters: flush()
                tags += [f"<li>{E(t)}</li>" for t in line.split()]
            elif video_id and VOICE_NOTE.match(line):
                flush()
                out.append(f'<p class="voice-note">{E(line)}</p>')
            else:
                if chapters or tags: flush()
                buf.append(E(line))
        flush()
    return "".join(out)

for v in VIDEOS:
    i, short = v["id"], v["short"]
    s = vslug(i)
    path = f"/videos/{s}/"
    title = qt(i, v["title"])
    yt = shorts(i) if short else watch(i)
    day = datetime.fromisoformat(v["published"])
    date = f"{day:%b} {day.day}, {day.year}"
    if short:
        player = (f'<div class="player short"><a class="phone facade" href="{yt}" aria-label="Play: {title}" data-id="{i}" data-title="{title}">'
                  f'<img src="{thumb_url(i + ".webp")}" width="540" height="960" alt="" fetchpriority="high" decoding="async">'
                  f'<span class="play" aria-hidden="true">{icon("play")}</span></a></div>')
    else:
        player = f'<div class="player">{facade(i, "(min-width: 1000px) 900px, 92vw", eager=True)}</div>'
    # topics: curated placement on the topic pages, plus keyword-map topics for newer videos
    topics = [slug for slug, t in TOPIC_PAGES.items() if i in [x[0] for x in t["vids"] or []]]
    topics += [slug for slug in v.get("topics", []) if slug not in topics and slug in TOPIC_PAGES]
    names = {slug: name for slug, name, _ in TOPICS}
    topic_links = "".join(f'<a class="btn ghost" href="/topics/{slug}/">{q(names[slug])} {icon("arrow")}</a>' for slug in topics)
    desc = strip_self_links(v.get("description", ""))
    body = hero(title, f'<time datetime="{E(v["published"])}">{date}</time>', path=path) + f"""
<section class="sec wrap watch">
{player}
<div class="prose reveal">{desc_html(desc, i)}</div>
<p class="cta reveal"><a class="btn primary" href="{yt}">{icon("youtube")}{q("Watch on YouTube")}</a>{topic_links}<a class="btn ghost" href="/videos/">{q("See all videos")} {icon("arrow")}</a></p>
</section>
"""
    meta = E(" ".join(desc.split())[:155]) or title
    thumb = SITE + thumb_url(f"{i}.webp")
    size = (540, 960) if short else (960, 540)
    video = {"@context": "https://schema.org", "@type": "VideoObject", "name": v["title"],
             "description": " ".join(desc.split()) or v["title"], "thumbnailUrl": [thumb],
             "uploadDate": v["published"], "embedUrl": f"https://www.youtube-nocookie.com/embed/{i}", "contentUrl": yt}
    if iso_duration(v.get("length", "")):
        video["duration"] = iso_duration(v["length"])
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Home", "item": SITE + "/"},
        {"@type": "ListItem", "position": 2, "name": "Videos", "item": SITE + "/videos/"},
        {"@type": "ListItem", "position": 3, "name": v["title"], "item": SITE + path}]}
    ld = "".join('<script type="application/ld+json">' + json.dumps(d, ensure_ascii=False).replace("<", "\\u003c") + "</" + "script>"
                 for d in (video, crumbs))
    pages[f"videos/{s}/index.html"] = page(path, f"{title} | Wanna Know Tech", meta, body, current="/videos/",
                                          image=thumb, image_size=size, image_alt=title, ld=ld)
    if s != i:  # old address: send visitors and search engines on to the permanent page
        pages[f"videos/{i}/index.html"] = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} | {q(BRAND["name"])}</title>
<meta name="robots" content="noindex">
<link rel="canonical" href="{SITE}{path}">
<meta http-equiv="refresh" content="0; url={path}">
<link rel="stylesheet" href="/assets/site.css?v={CSS_V}">
</head>
<body>
<main class="wrap"><p>This video has moved to <a href="{path}">{path}</a>.</p></main>
</body>
</html>
"""

for rel, doc in pages.items():
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    open(p, "w", encoding="utf-8").write(doc)

urls = ["/", "/videos/", "/topics/"] + [f"/videos/{vslug(v['id'])}/" for v in VIDEOS] + [f"/topics/{s}/" for s in TOPIC_PAGES] + ["/about/", "/links/"]
open(os.path.join(ROOT, "sitemap.xml"), "w").write(
    '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
    "".join(f"  <url><loc>{SITE}{u}</loc></url>\n" for u in urls) + "</urlset>\n")
open(os.path.join(ROOT, "robots.txt"), "w").write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
print(f"built {len(pages)} pages")
