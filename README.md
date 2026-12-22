# Wanna Know Tech ([wannaknowtech.com](https://wannaknowtech.com))

The public website for **Wanna Know Tech**: "Tech explained. Plainly." Short, jargon-free explainers on how interesting technology actually works, from home labs, networking, and mini PCs to maker projects, AI, robotics, and space.

Source for the site: <https://github.com/thechrisvasquez/wkt-web>

## How it's built

It is a lightweight static site: plain HTML, CSS, and vanilla JavaScript, with no third-party tracking scripts. YouTube embeds load only after a visitor clicks play. Every page ships a strict Content Security Policy as a `<meta>` tag, so scripts, styles, fonts, and images load only from the site itself (plus YouTube's privacy-enhanced player and thumbnail images).

- **Copy:** `content/content.md` holds the curated site copy, and `content/brand.json` holds the site name, tagline, footer line, and homepage title and description. `build.py` fails the build if any curated copy it uses is not in `content/content.md` word for word.
- **Videos:** `content/videos.json` lists every video. Each one gets a page at `/videos/<slug>/` and a spot on `/videos/` and its topic pages.
- **Generator:** `build.py` reads those files and writes the `.html` pages, `sitemap.xml`, and `robots.txt`. No dependencies.
- **Checks:** `scripts/check.py` runs the build, checks every internal link and anchor, checks brand copy for consistency, and scans the repo for leaked secrets or personal data.
- **Publishing:** `main` holds only the source files. On every push to `main`, GitHub Actions runs `scripts/check.py`, which builds the pages and assembles them into `_site/`, then deploys `_site/` to GitHub Pages, served on `wannaknowtech.com`. The generated pages are not committed.

## How it updates

- New uploads on the [Wanna Know Tech YouTube channel](https://www.youtube.com/@WannaKnowTech) sync automatically every hour from the channel's public uploads list (no API key), and thumbnails are refreshed when they change on YouTube, via `.github/workflows/youtube-sync.yml`.
- Emails and external links (outside YouTube and `wannaknowtech.com`) are stripped automatically from synced video descriptions.

## Build and check locally

```
python3 build.py          # generate the pages
python3 scripts/check.py  # build, run every check, assemble _site/
python3 -m http.server 8765 -d _site
```

Then open http://localhost:8765/. Both scripts need only Python 3.

## Layout

| Path | What it is |
|---|---|
| `content/` | Site copy, brand copy, and video data |
| `build.py` | Static site generator |
| `scripts/` | Checks and the YouTube sync |
| `assets/` | CSS, JavaScript, fonts, logo, thumbnails |
| `.github/workflows/` | Pages deploy and hourly YouTube sync |

The `CNAME` file is kept for reference; the custom domain is set in the repository's Pages settings.
