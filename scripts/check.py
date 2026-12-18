#!/usr/bin/env python3
"""Build the site and check it. Same checks run locally and in CI. No dependencies.
  python3 scripts/check.py
Steps: build (build.py fails if any copy is not verbatim in content/content.md),
internal link check, secret/PII scan, then assemble _site/ for deployment."""
import os, re, shutil, subprocess, sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE_DIR = os.path.join(ROOT, "_site")
KIT = os.path.join(ROOT, "content", "content.md")
INCLUDE_CNAME = False  # custom domain toggle: set True only after the owner approves pointing wannaknowtech.com
# (GitHub Pages ignores CNAME when publishing from Actions; the domain is set in repo Settings > Pages > Custom domain.)
DEPLOY = ["404.html", "index.html", "robots.txt", "sitemap.xml", "about", "assets", "explainers", "links", "topics", "videos"]
TEXT_EXT = (".html", ".css", ".js", ".txt", ".xml", ".md", ".py", ".yml", ".yaml", ".json", "")
problems = []

def fail(msg):
    problems.append(msg)

# 1. build (includes the copy-matches-kit check)
print("== build")
r = subprocess.run([sys.executable, "-W", "ignore", "build.py"], cwd=ROOT, capture_output=True, text=True)
print(r.stdout.strip(), r.stderr.strip())
if r.returncode:
    sys.exit("FAIL: build.py")

# 2. internal links
print("== internal links")
class P(HTMLParser):
    def __init__(s):
        super().__init__(); s.links = []; s.ids = set(); s.ended = False
    def handle_endtag(s, tag):
        if tag == "html": s.ended = True
    def handle_starttag(s, tag, attrs):
        a = dict(attrs)
        if "id" in a: s.ids.add(a["id"])
        for k in ("href", "src"):
            if a.get(k): s.links.append(a[k])
        if a.get("srcset"): s.links += [x.strip().split()[0] for x in a["srcset"].split(",")]

def pages():
    out = []
    for d in DEPLOY:
        p = os.path.join(ROOT, d)
        if os.path.isfile(p) and p.endswith(".html"): out.append(p)
        for base, _, files in os.walk(p) if os.path.isdir(p) else []:
            out += [os.path.join(base, f) for f in files if f.endswith(".html")]
    return sorted(out)

parsed = {}
def parse(path):
    if path not in parsed:
        src = open(path, encoding="utf-8").read()
        # blank out inline script bodies so the parser can't get stuck in script mode
        src = re.sub(r"(<script[^>]*>)(.*?)(</script>)", lambda m: m.group(1) + m.group(3), src, flags=re.S)
        p = P(); p.feed(src); p.close(); parsed[path] = p
        if not p.ended:
            fail(f"parser did not reach </html> in {os.path.relpath(path, ROOT)} (links may be unchecked)")
    return parsed[path]

refs = 0
html_pages = pages()
for f in html_pages:
    for link in parse(f).links:
        if re.match(r"^(https?:|mailto:|tel:|data:|//)", link): continue
        refs += 1
        path, _, frag = link.partition("#")
        path = path.partition("?")[0]
        if path == "":
            t = f
        else:
            t = os.path.normpath(os.path.join(ROOT if path.startswith("/") else os.path.dirname(f), path.lstrip("/")))
            if path.endswith("/") or os.path.isdir(t): t = os.path.join(t, "index.html")
        if not os.path.isfile(t):
            fail(f"broken link {link} in {os.path.relpath(f, ROOT)}"); continue
        if frag and t.endswith(".html") and frag not in parse(t).ids:
            fail(f"missing anchor {link} in {os.path.relpath(f, ROOT)}")
print(f"{len(html_pages)} pages, {refs} internal references")

# 2b. brand consistency: content/brand.json is the one source for site-wide brand copy
print("== brand")
import html as _html, json
brand = json.load(open(os.path.join(ROOT, "content", "brand.json"), encoding="utf-8"))
for key in ("name", "tagline", "footer_tagline", "home_title", "home_description", "mission_summary"):
    if not isinstance(brand.get(key), str) or not brand[key].strip():
        fail(f"content/brand.json: missing {key}")
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
# each brand field must sit on its own labeled line in the kit, not just appear anywhere in it
KIT_LINES = {"home_title": "**SEO title:** {}", "home_description": "**Meta description:** {}",
             "tagline": "**Headline:** {}", "footer_tagline": "Line: {}", "name": "Left: logo (small) + **{}**"}
kit_text = open(KIT, encoding="utf-8").read()
for key in ("name", "tagline", "footer_tagline", "home_title", "home_description", "mission_summary"):
    if brand.get(key) and brand[key] not in kit_text:
        fail(f"content/content.md does not contain brand {key}: {brand[key]!r}")
for key, fmt in KIT_LINES.items():
    if brand.get(key) and fmt.format(brand[key]) not in kit_text.splitlines():
        fail(f"content/content.md line for {key} does not match content/brand.json: expected {fmt.format(brand[key])!r}")
if brand.get("mission_summary") and brand["mission_summary"] not in kit_text:
    fail("content/content.md does not contain brand mission_summary")
for key in ("name", "tagline"):
    if brand.get(key) and brand[key] not in readme:
        fail(f"README.md does not contain brand {key}: {brand[key]!r}")
esc = lambda v: _html.escape(v, quote=True)
foot_pages = 0
for f in html_pages:
    src = open(f, encoding="utf-8").read()
    rel = os.path.relpath(f, ROOT)
    low = _html.unescape(src).lower()
    if 'class="foot-brand"' in src:
        foot_pages += 1
        want = f'<strong>{esc(brand["name"])}</strong><p>{esc(brand["footer_tagline"])}</p>'
        if want not in src:
            fail(f"{rel}: footer does not use name/footer_tagline from content/brand.json")
    if 'property="og:site_name"' in src and f'<meta property="og:site_name" content="{esc(brand["name"])}">' not in src:
        fail(f"{rel}: og:site_name does not match brand name")
    for phrase in brand.get("banned_sitewide_phrases", []):
        if phrase.lower() in low:
            fail(f"{rel}: banned phrase {phrase!r}")
    for phrase in brand.get("banned_brand_phrases", []):
        if phrase.lower() in low:
            fail(f"{rel}: old site-wide brand phrase {phrase!r}")
home = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
if f'<title>{esc(brand["home_title"])}</title>' not in home:
    fail("index.html: <title> does not match brand home_title")
if f'<meta name="description" content="{esc(brand["home_description"])}">' not in home:
    fail("index.html: meta description does not match brand home_description")
for phrase in brand.get("banned_sitewide_phrases", []) + brand.get("banned_brand_phrases", []):
    for name, text in (("README.md", readme), ("content/content.md", kit_text)):
        if phrase.lower() in text.lower():
            fail(f"{name}: banned phrase {phrase!r}")
print(f"{foot_pages} pages checked against content/brand.json")

# 2c. video descriptions on the site must not repeat the "More at wannaknowtech.com" self-link
print("== video descriptions")
import glob
checked = 0
for f in sorted(glob.glob(os.path.join(ROOT, "videos", "*", "index.html"))):
    src = open(f, encoding="utf-8").read()
    m = re.search(r'<div class="prose[^"]*">(.*?)</div>', src, flags=re.S)
    if not m: continue
    checked += 1
    text = _html.unescape(re.sub(r"<br>", "\n", m.group(1)))
    if re.search(r"(?i)more at\s*:?\s*(?:https?://)?(?:www\.)?wannaknowtech\.com", text) or \
       re.search(r"(?im)^\s*(?:https?://)?(?:www\.)?wannaknowtech\.com/?\s*$", text):
        fail(f"{os.path.relpath(f, ROOT)}: description still has the self-link to wannaknowtech.com")
print(f"{checked} video descriptions checked")

# 3. secret / PII scan
print("== secret/PII scan")
kit = open(KIT, encoding="utf-8").read()
PATTERNS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "GitHub token": r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "Google API key": r"\bAIza[0-9A-Za-z_-]{35}\b",
    "Slack token": r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
    "OpenAI-style key": r"\bsk-[A-Za-z0-9_-]{20,}",
    "assigned secret": r"(?i)\b(api[_-]?key|secret|token|password|passwd)\b\s*[:=]\s*['\"][^'\"\s]{6,}",
    "private IP": r"\b(10\.\d{1,3}\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|127\.\d{1,3}\.\d{1,3}\.\d{1,3})\b",
    "private IPv6": r"(?i)(?<![0-9a-f:])(f[cd][0-9a-f]{2}:[0-9a-f:]+|fe80:[0-9a-f:]+)",
    "email": r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}",
}
SKIP_DIRS = {".git", "_site", "node_modules"}
scanned = 0
for base, dirs, files in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
    for name in files:
        p = os.path.join(base, name)
        if not name.endswith(TEXT_EXT): continue
        try: text = open(p, encoding="utf-8").read()
        except UnicodeDecodeError: continue
        scanned += 1
        for label, rx in PATTERNS.items():
            for m in re.finditer(rx, text):
                hit = m.group(0)
                if label == "email" and (hit in kit or hit == "noreply@wannaknowtech.com"): continue  # kit emails, plus the site's own commit address
                line = text.count("\n", 0, m.start()) + 1
                fail(f"{label} in {os.path.relpath(p, ROOT)}:{line}: {hit[:12]}...")
print(f"{scanned} text files scanned")

if problems:
    print("\n".join("FAIL: " + x for x in problems)); sys.exit(1)

# 4. assemble _site
if os.path.isdir(SITE_DIR): shutil.rmtree(SITE_DIR)
os.makedirs(SITE_DIR)
for d in DEPLOY:
    src = os.path.join(ROOT, d)
    (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, os.path.join(SITE_DIR, d))
if INCLUDE_CNAME:
    shutil.copy2(os.path.join(ROOT, "CNAME"), SITE_DIR)
open(os.path.join(SITE_DIR, ".nojekyll"), "w").close()
# Serving from a subpath (e.g. a github.io project page): prefix root-relative links. Empty when on its own domain.
BASE = os.environ.get("BASE_PATH", "").rstrip("/")
if BASE:
    for dp, _, fs in os.walk(SITE_DIR):
        for fn in fs:
            if not fn.endswith((".html", ".css")): continue
            fp = os.path.join(dp, fn); t = open(fp, encoding="utf-8").read()
            t = re.sub(r'((?:href|src|srcset)=")/(?!/)', rf"\1{BASE}/", t)
            t = re.sub(r'(,\s*)/(?=assets/)', rf"\1{BASE}/", t)  # later srcset entries
            t = re.sub(r"url\(/(?!/)", f"url({BASE}/", t)
            open(fp, "w", encoding="utf-8").write(t)
    print(f"== links prefixed with {BASE}/")
print(f"== _site ready (CNAME {'included' if INCLUDE_CNAME else 'left out'})")
print("PASS")
