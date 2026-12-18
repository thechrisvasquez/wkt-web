# Wanna Know Tech ([wannaknowtech.com](https://wannaknowtech.com))

The public website for **Wanna Know Tech**, with short, jargon-free explainers on how interesting technology actually works, from home labs, networking, and mini PCs to maker projects, AI, robotics, and space.

Built as a lightweight static site (plain HTML, CSS, and vanilla JavaScript) with no third-party tracking scripts. YouTube embeds only load after a visitor clicks play.

## How it updates
- New uploads on the [Wanna Know Tech YouTube channel](https://www.youtube.com/@WannaKnowTech) sync automatically every hour via the channel's public RSS feed (no API key).
- Each video gets its own page at `/videos/<slug>/`, thumbnails in `assets/thumbs/`, and a spot on `/videos/` and matching topic pages.
- Emails and external links (outside YouTube and `wannaknowtech.com`) are stripped automatically from synced video descriptions.

## Local build & preview
```
python3 scripts/check.py
python3 -m http.server 8765 -d _site
```
`scripts/check.py` runs `build.py`, validates internal links and anchors, scans the repo for leaked secrets or personal data (keys, tokens, private IPs, unexpected emails), and assembles the deployable `_site/` folder.

## Maintenance notes
- **Copy source:** `build.py` checks that all curated site copy matches `content/content.md` verbatim.
- **Deployment (`.github/workflows/pages.yml`):** Builds, checks, and deploys `_site/` to GitHub Pages on every push to `main` (and on manual runs).
- **YouTube sync (`.github/workflows/youtube-sync.yml`):** Runs hourly at minute 17, commits synced updates, and triggers the Pages deploy workflow.
- **Custom domain:** Served at the root of `wannaknowtech.com` via GitHub Pages **Settings > Pages > Custom domain** with HTTPS enforced. (The `CNAME` file is kept in the repo for reference; `INCLUDE_CNAME = False` leaves it out of `_site/` because GitHub Actions Pages deploys ignore it.)
