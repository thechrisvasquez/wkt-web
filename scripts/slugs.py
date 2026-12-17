"""Clean, permanent URL slugs for video pages (/videos/<slug>/)."""
import re, unicodedata

MAX = 60  # longest slug, cut on a word boundary

def slug_base(title):
    """Lowercase ASCII words joined by '-': apostrophes dropped, other symbols become '-'."""
    t = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode("ascii").lower()
    t = re.sub(r"['\u2019\u2018`]", "", t)
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")

def cut(slug, limit=MAX):
    """Shorten to limit characters on a word boundary."""
    if len(slug) <= limit:
        return slug
    head = slug[:limit + 1].rsplit("-", 1)[0] if "-" in slug[:limit + 1] else slug[:limit]
    return head.strip("-")

def slugify(title, used):
    """Slug for a title that is not in `used`. A '? ' or ': ' subtitle is dropped when the
    main part is already a clear title (3+ words). Collisions get -2, -3, ..."""
    full = cut(slug_base(title))
    parts = re.split(r"[?:]", title or "", maxsplit=1)
    head = cut(slug_base(parts[0]))
    slug = head if len(parts) > 1 and slug_base(parts[1]) and head.count("-") >= 2 else full
    slug = slug or "video"
    base, n = slug, 2
    while slug in used:
        suffix = f"-{n}"
        slug = cut(base, MAX - len(suffix)) + suffix
        n += 1
    return slug
