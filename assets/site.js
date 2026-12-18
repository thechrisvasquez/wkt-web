// Click-to-load YouTube (privacy-enhanced), chapter seek, scroll reveal, card glow. No dependencies.
const YT_ID = /^[A-Za-z0-9_-]{11}$/;

function embed(a, start) {
  const id = a.dataset.id || "";
  if (!YT_ID.test(id)) return null;  // invalid id: leave the plain YouTube link alone
  const f = document.createElement("iframe");
  f.src = "https://www.youtube-nocookie.com/embed/" + id + "?autoplay=1" + (start ? "&start=" + start : "");
  f.title = a.dataset.title || "";
  f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
  f.referrerPolicy = "strict-origin-when-cross-origin";
  a.replaceWith(f);
  return f;
}

document.addEventListener("click", (e) => {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
  const chapter = e.target.closest("a.chapter");
  if (chapter) {
    const player = document.querySelector(".watch .player");
    const sec = parseInt(chapter.dataset.seconds, 10);
    if (!player || !(sec >= 0)) return;
    const facade = player.querySelector("a.facade");
    let f = player.querySelector("iframe");
    if (facade) {
      f = embed(facade, sec);
    } else if (f) {
      const m = /\/embed\/([A-Za-z0-9_-]{11})/.exec(f.getAttribute("src") || "");
      if (m) f.src = "https://www.youtube-nocookie.com/embed/" + m[1] + "?autoplay=1&start=" + sec;
    }
    if (!f) return;
    e.preventDefault();
    f.focus();
    player.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
    return;
  }
  const a = e.target.closest("a.facade");
  if (!a) return;
  const f = embed(a, 0);
  if (!f) return;
  e.preventDefault();
  f.focus();
});

const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
const items = document.querySelectorAll(".reveal");
if (still || !("IntersectionObserver" in window)) {
  items.forEach((el) => el.classList.add("in"));
} else {
  const io = new IntersectionObserver((entries) => {
    entries.forEach((en) => { if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); } });
  }, { rootMargin: "0px 0px -8% 0px" });
  items.forEach((el, i) => { el.style.transitionDelay = (i % 4) * 70 + "ms"; io.observe(el); });
}

document.addEventListener("pointermove", (e) => {
  const c = e.target.closest && e.target.closest(".glow");
  if (!c) return;
  const r = c.getBoundingClientRect();
  c.style.setProperty("--x", e.clientX - r.left + "px");
  c.style.setProperty("--y", e.clientY - r.top + "px");
});
