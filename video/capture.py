"""Record the demo walkthrough as screencast frames, one folder per scene.

Usage: python3 capture.py durations.json
durations.json: {"s1": 9.5, ...} seconds each scene should last (narration + pause).
Frames: frames/<scene>/NNNNN.jpg with times in frames/<scene>/times.json.
"""
import base64, json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8779/"  # the demo served locally by serve.py (seeking needs range requests); see video/README.md
OUT = Path("frames")
DUR = json.load(open(sys.argv[1]))
W, H, SCALE = 1280, 720, 1.5  # 1920x1080 output

CURSOR_JS = """
(() => {
  if (document.getElementById('fake-cursor')) return;
  const c = document.createElement('div');
  c.id = 'fake-cursor';
  c.innerHTML = '<svg width="22" height="22" viewBox="0 0 24 24"><path d="M4 2l16 9-7 2-3 7z" fill="#18201f" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
  Object.assign(c.style, {position:'fixed', left:'640px', top:'420px', zIndex:99999, pointerEvents:'none',
    transition:'left .55s cubic-bezier(.4,0,.2,1), top .55s cubic-bezier(.4,0,.2,1)', filter:'drop-shadow(0 1px 2px rgba(0,0,0,.3))'});
  document.body.appendChild(c);
  const ring = document.createElement('div'); ring.id = 'fake-ring';
  Object.assign(ring.style, {position:'fixed', width:'34px', height:'34px', marginLeft:'-15px', marginTop:'-15px', borderRadius:'50%',
    border:'3px solid #1f5f5b', opacity:0, zIndex:99998, pointerEvents:'none', transition:'opacity .25s, transform .4s', transform:'scale(.4)'});
  document.body.appendChild(ring);
  window.__cursorAt = (x, y) => { c.style.left = x + 'px'; c.style.top = y + 'px'; };
  window.__pulse = (x, y) => { ring.style.left = x + 'px'; ring.style.top = y + 'px'; ring.style.opacity = 1; ring.style.transform = 'scale(1)';
    setTimeout(() => { ring.style.opacity = 0; ring.style.transform = 'scale(.4)'; }, 450); };
  window.__scrollTo = (y, ms) => new Promise((res) => {
    const y0 = window.scrollY, t0 = performance.now();
    const step = (t) => { const k = Math.min(1, (t - t0) / ms), e = k < .5 ? 2*k*k : 1 - Math.pow(-2*k + 2, 2) / 2;
      window.scrollTo(0, y0 + (y - y0) * e); if (k < 1) requestAnimationFrame(step); else res(); };
    requestAnimationFrame(step); });
  window.__scrollEl = (el, y, ms) => new Promise((res) => {
    const y0 = el.scrollTop, t0 = performance.now();
    const step = (t) => { const k = Math.min(1, (t - t0) / ms), e = k < .5 ? 2*k*k : 1 - Math.pow(-2*k + 2, 2) / 2;
      el.scrollTop = y0 + (y - y0) * e; if (k < 1) requestAnimationFrame(step); else res(); };
    requestAnimationFrame(step); });
})();
"""


class Recorder:
    def __init__(self, page):
        self.page = page
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.on("Page.screencastFrame", self._frame)
        self.dir = None
        self.times = []

    def _frame(self, ev):
        self.cdp.send("Page.screencastFrameAck", {"sessionId": ev["sessionId"]})
        if self.dir is None:
            return
        n = len(self.times)
        (self.dir / f"{n:05d}.jpg").write_bytes(base64.b64decode(ev["data"]))
        self.times.append(time.monotonic())

    def start(self, scene):
        self.dir = OUT / scene
        self.dir.mkdir(parents=True, exist_ok=True)
        for p in self.dir.glob("*"):
            p.unlink()
        self.times = []
        self.t0 = time.monotonic()
        self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92,
                                               "maxWidth": int(W * SCALE), "maxHeight": int(H * SCALE)})
        # nudge a repaint so the first frame arrives at once
        self.page.evaluate("document.body.style.outline='0px solid transparent'")

    def stop(self, scene):
        t1 = time.monotonic()
        self.cdp.send("Page.stopScreencast")
        json.dump({"t0": self.t0, "t1": t1, "times": self.times}, open(self.dir / "times.json", "w"))
        self.dir = None


def wait_until(rec, scene_t0, seconds):
    """Keep the page alive (small repaints) until the scene has lasted `seconds`."""
    page = rec.page
    while time.monotonic() - scene_t0 < seconds:
        page.evaluate("document.body.style.outlineWidth = (Math.random() < .5 ? '0px' : '0.01px')")
        page.wait_for_timeout(40)


def cursor_to(page, el_or_xy, then_click=False, settle=950):
    if isinstance(el_or_xy, tuple):
        x, y = el_or_xy
    else:
        b = el_or_xy.bounding_box()
        x, y = b["x"] + min(b["width"] / 2, 60), b["y"] + b["height"] / 2
    page.evaluate(f"__cursorAt({x}, {y})")
    page.wait_for_timeout(settle)
    if then_click:
        page.evaluate(f"__pulse({x}, {y})")
        page.mouse.click(x, y)
        page.mouse.move(1270, 715)  # park the real mouse: its hover must not highlight what the drawn cursor is not on
    return x, y


def goto(page, hash_):
    page.goto(BASE + hash_)
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)
    page.evaluate(CURSOR_JS)


def card_page(page, html):
    page.set_content(html)
    page.wait_for_timeout(400)


def run(only=None):
    cards = Path("cards")
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--autoplay-policy=no-user-gesture-required", "--hide-scrollbars"])
        ctx = b.new_context(viewport={"width": W, "height": H}, device_scale_factor=SCALE)
        page = ctx.new_page()
        rec = Recorder(page)

        def scene(name, setup, act):
            if only and name not in only:
                return
            setup()
            rec.start(name)
            t0 = rec.t0
            act()
            wait_until(rec, t0, DUR[name])
            rec.stop(name)
            print(name, "frames", len(json.load(open(OUT / name / "times.json"))["times"]), flush=True)

        # s1: title card
        # title shown in full from the first frame (it is the video's preview image on GitHub)
        scene("s1", lambda: (card_page(page, (cards / "title.html").read_text()),
                             page.evaluate("document.body.classList.add('go')"), page.wait_for_timeout(1500)),
              lambda: None)

        # s2: overview, the problem
        scene("s2", lambda: goto(page, "#/"), lambda: (page.wait_for_timeout(1200), cursor_to(page, (900, 200))))

        # s3: scroll to "where the team loses points" and the check queue
        def s3():
            page.evaluate("__scrollTo(330, 2200)"); page.wait_for_timeout(2600)
            cursor_to(page, page.locator(".bars"))
            page.wait_for_timeout(2500)
            cursor_to(page, page.locator("text=Calls a person should check"))
        scene("s3", lambda: None, s3)

        def at(sid, word):
            """Seconds from scene start to where `word` is spoken (narration starts LEAD s after the cut)."""
            al = json.load(open(f"{sid}.align.json"))
            text = "".join(al["characters"])
            return al["character_start_times_seconds"][text.index(word)] + 0.35

        def wait_scene(t):
            while time.monotonic() - rec.t0 < t:
                page.wait_for_timeout(30)

        # s4: open a call, click a quote exactly when the narration says "Click"; the player jumps to 00:19
        def s4_setup():
            goto(page, "#/call/C0065")
            page.evaluate("Element.prototype.scrollIntoView = function () {}")  # keep the player and the line in view
            page.evaluate("(() => { const t = document.getElementById('en-toggle'); if (t && t.checked) t.click(); })()")  # shorter transcript: player and the 00:19 line fit on one screen
            page.evaluate("window.scrollTo(0, 0)"); page.wait_for_timeout(200)  # a hash change keeps the old scroll; start at the call header
        def s4():
            page.wait_for_timeout(1000)  # the call header first
            page.evaluate("__scrollTo(220, 1100)"); page.wait_for_timeout(1250)
            q = page.locator("#panel .quote").nth(2)
            cursor_to(page, q, settle=700)
            wait_scene(at("s4", "Click") - 0.1)
            cursor_to(page, q, then_click=True, settle=250)
            page.wait_for_timeout(1600)
            cursor_to(page, page.locator("#player"))
        scene("s4", s4_setup, s4)

        # s5: the missed must-say (item 11), then back up to the "for human check" badge
        def s5():
            page.evaluate("document.querySelector('audio') && document.querySelector('audio').pause()")
            item = page.locator("#panel .item").nth(10)
            y = page.evaluate("(el) => el.getBoundingClientRect().top + window.scrollY - 260", item.element_handle())
            page.evaluate(f"__scrollTo({y}, 1800)"); page.wait_for_timeout(2000)
            cursor_to(page, item.locator(".item-name"), settle=800)
            wait_scene(at("s5", "every red flag") - 1.2)
            page.evaluate("__scrollTo(0, 1100)"); page.wait_for_timeout(1200)
            cursor_to(page, page.locator(".chip", has_text="For human check").first, settle=800)
        scene("s5", lambda: None, s5)

        # s6: CRM update on this call, then a call with a dispute and its log
        def s6():
            cursor_to(page, page.locator("#tabs button[data-tab=crm]"), then_click=True, settle=600)
            wait_scene(at("s6", "Sellers") - 0.3)
            goto(page, "#/call/C0001")
            cursor_to(page, page.locator("#tabs button[data-tab=review]"), then_click=True, settle=700)
        scene("s6", lambda: None, s6)

        # s7: seller coaching card, then open the practice scenario it suggests
        def s7():
            page.wait_for_timeout(500)
            cursor_to(page, page.locator(".card").filter(has_text="Practise next").locator(".quote").first)
            wait_scene(at("s7", "a phrase to try") - 0.5)
            cursor_to(page, page.locator(".card").filter(has_text="Practise next").locator(".say").first, settle=800)
            cursor_to(page, page.locator("a.btn", has_text="Practise:").first, then_click=True, settle=500)
        scene("s7", lambda: goto(page, "#/seller/S03"), s7)

        # s8: practice: choose at each of the five moments, then the score
        def s8_setup():
            goto(page, "#/practice/careful-pensioner")
            page.evaluate("Element.prototype.scrollIntoView = function () {}")
        def s8():
            # five quick choices: the score must be on screen when the narration says "This one"
            page.evaluate("(() => { const c = document.getElementById('fake-cursor'); c.style.transition = 'left .38s cubic-bezier(.4,0,.2,1), top .38s cubic-bezier(.4,0,.2,1)'; })()")
            pick = [1, 0, 1, 0, 0]
            for k in range(5):
                ch = page.locator("#ch")
                if not ch.count():
                    break
                y = page.evaluate("() => { const r = document.getElementById('ch').getBoundingClientRect(); return r.top + window.scrollY - 180; }")
                page.evaluate("(() => { const r = document.getElementById('fake-ring'); r.style.transition = 'none'; r.style.opacity = 0; r.offsetHeight; r.style.transition = 'opacity .25s, transform .4s'; })()")  # no leftover click ring while the page scrolls
                page.evaluate(f"__scrollTo({y}, 340)")  # resolves when the scroll ends
                opts = page.locator("#ch .opt")
                opt = opts.nth(min(pick[k], opts.count() - 1))
                cursor_to(page, opt, then_click=True, settle=420)
                page.wait_for_timeout(150)
            # the score card is sticky beside the conversation, so no scroll back to the top
            page.evaluate("(() => { const c = document.getElementById('fake-cursor'); c.style.transition = 'left .55s cubic-bezier(.4,0,.2,1), top .55s cubic-bezier(.4,0,.2,1)'; })()")
            cursor_to(page, page.locator("#side h2").first, settle=700)  # beside the ring, so the number stays readable
        scene("s8", s8_setup, s8)

        # s9: AI quality numbers, with the two rows the narration quotes highlighted
        def s9():
            page.wait_for_timeout(500)
            page.evaluate("""() => { for (const tr of document.querySelectorAll('tr')) {
                const t = (tr.cells[0] || {}).textContent || '';
                if (/^Red flags caught/.test(t) || /^Model cost per call/.test(t)) {
                  tr.style.transition = 'background .6s'; tr.style.background = '#fbf0dc'; } } }""")
            y = page.evaluate("() => { const tr = [...document.querySelectorAll('tr')].find(r => /^Red flags caught/.test((r.cells[0]||{}).textContent||'')); return tr ? tr.getBoundingClientRect().top + window.scrollY - 260 : 260; }")
            page.evaluate(f"__scrollTo({y}, 1800)"); page.wait_for_timeout(2000)
            row = page.locator("tr", has_text="Red flags caught").first
            cursor_to(page, row.locator("td").nth(1))
            wait_scene(at("s9", "The model costs") - 0.6)
            cursor_to(page, page.locator("tr", has_text="Model cost per call").first.locator("td").nth(1))
        scene("s9", lambda: goto(page, "#/quality"), s9)

        # s10: end card
        scene("s10", lambda: card_page(page, (cards / "end.html").read_text()),
              lambda: page.evaluate("document.body.classList.add('go')"))
        b.close()


if __name__ == "__main__":
    run(set(sys.argv[2:]) or None)
