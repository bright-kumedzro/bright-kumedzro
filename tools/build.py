import base64, io, os, re, sys
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
# Inputs (fonts, icons, BK mark) are not stored in the repo; see tools/README.txt
W = os.environ.get("BK_INPUTS", os.path.join(HERE, "inputs")).replace(os.sep, "/").rstrip("/") + "/"
MARK = os.path.join(W, "bk-mark.png")
OUT = os.path.join(HERE, "..", "assets").replace(os.sep, "/") + "/"
os.makedirs(OUT, exist_ok=True)

FONTS = {}
def font(name):
    if name not in FONTS:
        path = W + name + ".ttf"
        data = open(path, "rb").read()
        face = hb.Face(data)
        FONTS[name] = (hb.Font(face), TTFont(path), face.upem)
    return FONTS[name]

def f2(v):
    s = ("%.1f" % v).rstrip("0").rstrip(".")
    return s if s != "-0" else "0"

def shape(fname, text, size, track=0.0):
    """returns list of (d, x_start, advance) per glyph and total width; y=0 baseline, y down."""
    hbf, tt, upem = font(fname)
    buf = hb.Buffer(); buf.add_str(text); buf.guess_segment_properties()
    hb.shape(hbf, buf, {"kern": True, "liga": False})
    gs = tt.getGlyphSet(); order = tt.getGlyphOrder()
    sc = size / upem
    x = 0.0; glyphs = []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        name = order[info.codepoint]
        pen = SVGPathPen(gs, ntos=lambda v: f2(v))
        tp = TransformPen(pen, (sc, 0, 0, -sc, x + pos.x_offset * sc, -pos.y_offset * sc))
        gs[name].draw(tp)
        d = pen.getCommands()
        glyphs.append((d, x, pos.x_advance * sc))
        x += pos.x_advance * sc + track * size
        if name == "space": x += 0.07 * size
    return glyphs, x - track * size

def text_d(fname, text, size, x=0, y=0, track=0.0, anchor="start"):
    glyphs, w = shape(fname, text, size, track)
    if anchor == "middle": x -= w / 2
    elif anchor == "end": x -= w
    return glyphs, w, x, y

def glyph_paths(glyphs, ox, oy):
    """list of (d, translate)"""
    return [(d, ox, oy) for d, gx, adv in glyphs if d]

def merged(fname, text, size, x, y, track=0.0, anchor="start"):
    glyphs, w, ox, oy = text_d(fname, text, size, x, y, track, anchor)
    return " ".join(d for d, _, _ in glyphs if d), w, ox, oy

def width(fname, text, size, track=0.0):
    return shape(fname, text, size, track)[1]

def tpath(fname, text, size, x, y, fill, track=0.0, anchor="start", extra=""):
    d, w, ox, oy = merged(fname, text, size, x, y, track, anchor)
    return '<path transform="translate(%s %s)" fill="%s" %s d="%s"/>' % (f2(ox), f2(oy), fill, extra, d), w

THEMES = {
    "dark": dict(bg="#0c0c0c", ink="#f4f4f5", soft="#8d8d8d", faint="#555555", line="#262626", surface="#161616",
                 accent="#33adff", grain="#ffffff", gop=".5", pill_bg="#1b1b1b", pill_ink="#f4f4f5", prim_bg="#f1f1ef", prim_ink="#141414", glow=".17"),
    "light": dict(bg="#f7f7f5", ink="#161616", soft="#7d7d7d", faint="#b9b9b9", line="#e3e3df", surface="#ffffff",
                  accent="#0099ff", grain="#000000", gop=".4", pill_bg="#ffffff", pill_ink="#161616", prim_bg="#161616", prim_ink="#f4f4f4", glow=".07"),
}

def mark_uri(color):
    im = Image.open(MARK).convert("RGBA")
    a = im.split()[-1]
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    out = Image.new("RGBA", im.size, (r, g, b, 0)); out.putalpha(a)
    buf = io.BytesIO(); out.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

def grain(t, w, h, rx):
    # subtle film grain: alpha noise tinted ink-opposite
    return ('<filter id="gr" x="0" y="0" width="100%%" height="100%%"><feTurbulence type="fractalNoise" baseFrequency=".85" numOctaves="2" seed="7" stitchTiles="stitch"/>'
            '<feColorMatrix type="matrix" values="0 0 0 0 %s  0 0 0 0 %s  0 0 0 0 %s  0 0 0 1.6 -.62"/></filter>'
            % tuple("1" if t["grain"] == "#ffffff" else "0" for _ in range(3)))

def card_bg(t, w, h, rx=26, glow=True):
    s = '<defs>' + grain(t, w, h, rx)
    s += ('<radialGradient id="gl" cx="86%%" cy="8%%" r="70%%"><stop offset="0" stop-color="%s" stop-opacity="%s"/><stop offset="1" stop-color="%s" stop-opacity="0"/></radialGradient>' % (t["accent"], t["glow"], t["accent"]))
    s += '<clipPath id="cc"><rect width="%d" height="%d" rx="%d"/></clipPath></defs>' % (w, h, rx)
    s += '<g clip-path="url(#cc)"><rect width="%d" height="%d" fill="%s"/>' % (w, h, t["bg"])
    if glow: s += '<rect width="%d" height="%d" fill="url(#gl)"/>' % (w, h)
    s += '<rect width="%d" height="%d" filter="url(#gr)" opacity="%s"/></g>' % (w, h, ".16" if t["grain"] == "#ffffff" else ".07")
    s += '<rect x=".5" y=".5" width="%d" height="%d" rx="%d" fill="none" stroke="%s"/>' % (w - 1, h - 1, rx - .5, t["line"])
    return s

def svg(w, h, body, title, css=""):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" aria-label="%s">'
            '<title>%s</title><style>%s@media (prefers-reduced-motion: reduce){*{animation:none!important}}</style>%s</svg>'
            % (w, h, w, h, title, title, css, body))

def layout(segs, fname, size, maxw, track=0.0, lh=1.2):
    """segs: [(text,color)] -> lines of [(word,color,x)]"""
    words = []
    for text, col in segs:
        for wd in text.split(" "):
            if wd: words.append((wd, col))
    sp = width(fname, " ", size, track) + track * size + 0.07 * size
    lines = [[]]; x = 0
    for wd, col in words:
        ww = width(fname, wd, size, track)
        if lines[-1] and x + ww > maxw:
            lines.append([]); x = 0
        lines[-1].append((wd, col, x)); x += ww + sp
    return lines

def wrap_plain(text, fname, size, maxw, track=0.0):
    return [" ".join(w for w, _, _ in ln) for ln in layout([(text, "")], fname, size, maxw, track)]

CSS_RISE = ".r{animation:rise .8s cubic-bezier(.2,.7,.2,1) backwards}@keyframes rise{from{opacity:0;transform:translateY(10px)}}"

# ---------------------------------------------------------------- HERO
def hero(tn):
    t = THEMES[tn]; w, h = 1280, 400
    body = card_bg(t, w, h)
    # big faint mark
    uri = mark_uri(t["ink"])
    body += '<image href="%s" x="880" y="30" width="340" height="340" opacity="%s"/>' % (uri, ".05" if tn == "dark" else ".045")
    # mark + eyebrow
    body += '<g class="r" style="animation-delay:0s"><image href="%s" x="80" y="58" width="40" height="40"/>' % mark_uri(t["ink"])
    p, ew = tpath("pj600", "ACCRA, GHANA", 15, 140, 84, t["soft"], track=0.2)
    body += p
    body += '<circle cx="%s" cy="79.5" r="3.5" fill="%s"/></g>' % (f2(140 + ew + 18), t["accent"])
    lines = [("Bright Kumedzro.", t["ink"]), ("Product designer & manager.", t["ink"]),
             ("I shape products in Figma", t["soft"]), ("and ship them in code.", t["soft"])]
    size, lh, y0 = 54, 64, 176
    css = CSS_RISE + (".t{fill-opacity:1;stroke-opacity:0;stroke-dashoffset:0;stroke-dasharray:1 1;stroke-width:1.1;stroke-linejoin:round;"
                      "animation:draw 1.15s cubic-bezier(.4,0,.2,1) backwards}"
                      "@keyframes draw{0%{stroke-dashoffset:1;fill-opacity:0;stroke-opacity:1}58%{stroke-dashoffset:0;fill-opacity:0;stroke-opacity:1}100%{fill-opacity:1;stroke-opacity:0}}")
    for li, (txt, col) in enumerate(lines):
        glyphs, tw = shape("pj600", txt, size, -0.025)
        y = y0 + li * lh
        n = 0
        for d, gx, adv in glyphs:
            if not d: continue
            delay = 0.3 + li * 0.3 + n * 0.022
            n += 1
            body += '<path class="t" pathLength="1" fill="%s" stroke="%s" style="animation-delay:%.2fs" transform="translate(%s %s)" d="%s"/>' % (col, col, delay, f2(80), f2(y), shift(d, gx))
    return svg(w, h, body, "Bright Kumedzro. Product designer and manager in Accra, Ghana. I shape products in Figma and ship them in code.", css)

def shift(d, dx):
    return d  # glyph coordinates already include x offset

# ---------------------------------------------------------------- Section header (generic)
def section(tn, eyebrow, segs, name, title, size=36, maxw=1000):
    t = THEMES[tn]
    lines = layout(segs, "pj600", size, maxw, -0.02)
    lh = size * 1.28
    h = int(56 + 28 + len(lines) * lh + 20)
    w = 1280
    body = ""
    p, _ = tpath("pj600", eyebrow, 14, 16, 14, t["soft"], track=0.2)
    body += '<g class="r">' + p + '<circle cx="3" cy="9.5" r="3" fill="%s"/></g>' % t["accent"]
    body = '<g transform="translate(2 24)">' + body
    for i, ln in enumerate(lines):
        for wd, col, x in ln:
            p, _ = tpath("pj600", wd, size, x, 58 + i * lh + 0, t["ink"] if col == "ink" else t["soft"], track=-0.02)
            body += p
    body += "</g>"
    return svg(w, h, body, title, CSS_RISE), h

# ---------------------------------------------------------------- Process strip
STEPS = [
    ("01", "Discover", "Talk to the people who'll use it and who'll pay for it. Collect what hurts and what's been tried."),
    ("02", "Define", "One problem worth solving, a way to measure it, and what's out of scope."),
    ("03", "Design", "Sketch, prototype and test the riskiest part first."),
    ("04", "Deliver", "Ship a complete cycle, measure it, and keep improving what's live."),
]
def process(tn):
    t = THEMES[tn]; w = 1280
    colw = (w - 160) / 4
    nmax = max(len(wrap_plain(d, "pj500", 17, colw - 28)) for _, _, d in STEPS)
    h = int(250 + 126 + (nmax - 1) * 25 + 72)
    body = card_bg(t, w, h, glow=False)
    p, _ = tpath("pj600", "HOW I WORK", 14, 80, 74, t["soft"], track=0.2)
    body += '<circle cx="66" cy="69.5" r="3" fill="%s"/>' % t["accent"] + p
    segs = [("A first draft is meant to be wrong.", "ink"), ("So I start cheap and test the risky part first.", "soft")]
    for i, ln in enumerate(layout(segs, "pj600", 38, 1000, -0.02)):
        for wd, col, x in ln:
            q, _ = tpath("pj600", wd, 38, 80 + x, 130 + i * 48, t["ink"] if col == "ink" else t["soft"], track=-0.02)
            body += q
    colw = (w - 160) / 4
    ly = 250
    body += '<line x1="80" y1="%d" x2="%d" y2="%d" stroke="%s"/>' % (ly, w - 80, ly, t["line"])
    for i, (n, title, desc) in enumerate(STEPS):
        x = 80 + i * colw
        dl = "animation-delay:%.2fs" % (0.15 + i * 0.18)
        g = '<g class="r" style="%s">' % dl
        g += '<circle cx="%s" cy="%d" r="5" fill="%s"/>' % (f2(x + 5), ly, t["accent"] if i == 0 else t["bg"])
        if i: g += '<circle cx="%s" cy="%d" r="4.5" fill="none" stroke="%s" stroke-width="1.5"/>' % (f2(x + 5), ly, t["accent"])
        q, _ = tpath("cav600", n, 34, x, ly + 52, t["accent"]); g += q
        q, _ = tpath("pj600", title, 24, x, ly + 92, t["ink"], track=-0.01); g += q
        for j, line in enumerate(wrap_plain(desc, "pj500", 17, colw - 28)):
            q, _ = tpath("pj500", line, 17, x, ly + 126 + j * 25, t["soft"]); g += q
        g += "</g>"; body += g
    return svg(w, h, body, "How I work: 01 Discover, 02 Define, 03 Design, 04 Deliver. " + " ".join("%s %s." % (a[1], a[2]) for a in STEPS), CSS_RISE)


# ---------------------------------------------------------------- Languages
import json
LANG_ICONS = {"JavaScript": "javascript", "TypeScript": "typescript", "HTML": "html5", "CSS": "css3", "Python": "python"}
LANG_COL = {
    "dark": ["#33adff", "#1f78b8", "#9fb3c8", "#5d6b7a", "#d9e2ec", "#444c55"],
    "light": ["#0099ff", "#0b5c99", "#93a3b3", "#5f6c79", "#b4bfca", "#cfd5db"],
}
def lang_data():
    d = json.load(open(os.path.join(HERE, "languages.json"), encoding="utf-8"))
    tot = d["totals"]; allb = sum(tot.values())
    main = [(k, v) for k, v in tot.items() if k in LANG_ICONS]
    other = [(k, v) for k, v in tot.items() if k not in LANG_ICONS]
    rows = [(k, v, None) for k, v in main]
    rows.append(("Other", sum(v for _, v in other), ", ".join(k for k, _ in other)))
    return rows, allb, len(d["public"]) + len(d["private"])

def languages(tn):
    t = THEMES[tn]; w = 1280
    rows, allb, nproj = lang_data()
    cols = LANG_COL[tn]
    pcts = [100.0 * v / allb for _, v, _ in rows]
    h = 582
    body = card_bg(t, w, h, glow=False)
    p, _ = tpath("pj600", "LANGUAGES", 14, 80, 74, t["soft"], track=0.2)
    body += '<circle cx="66" cy="69.5" r="3" fill="%s"/>' % t["accent"] + p
    segs = [("What I build in.", "ink"), ("Mostly JavaScript and TypeScript, for the web.", "soft")]
    for i, ln in enumerate(layout(segs, "pj600", 38, 820, -0.02)):
        for wd, col, x in ln:
            q, _ = tpath("pj600", wd, 38, 80 + x, 130 + i * 48, t["ink"] if col == "ink" else t["soft"], track=-0.02)
            body += q
    # stacked bar
    bx, by, bw, bh, gap = 80, 232, 1120, 22, 3
    usable = bw - gap * (len(rows) - 1)
    body += '<defs><clipPath id="bar"><rect x="%d" y="%d" width="%d" height="%d" rx="%d"/></clipPath></defs><g clip-path="url(#bar)">' % (bx, by, bw, bh, 8)
    widths = [max(pc / 100.0 * usable, 5) for pc in pcts]
    scale = usable / sum(widths); widths = [x * scale for x in widths]
    x = bx
    for i, wd in enumerate(widths):
        body += '<rect class="g" style="animation-delay:%.2fs" x="%s" y="%d" width="%s" height="%d" fill="%s"/>' % (0.1 + i * 0.12, f2(x), by, f2(wd), bh, cols[i])
        x += wd + gap
    body += "</g>"
    # legend: two columns of three
    colw = 540; mx = max(pcts)
    for i, (name, val, sub) in enumerate(rows):
        cx = 80 + (i // 3) * (colw + 40); cy = 322 + (i % 3) * 66
        g = '<g class="r" style="animation-delay:%.2fs">' % (0.2 + i * 0.08)
        if name in LANG_ICONS:
            d = re.search(r' d="([^"]+)"', open(W + LANG_ICONS[name] + ".svg").read()).group(1)
            g += '<path transform="translate(%s %s) scale(.9167)" fill="%s" d="%s"/>' % (cx, cy - 18, cols[i], d)
        else:
            for k in range(3):
                g += '<circle cx="%s" cy="%s" r="2.4" fill="%s"/>' % (cx + 4 + k * 7, cy - 7, cols[i])
        q, nw = tpath("pj600", name, 20, cx + 36, cy, t["ink"]); g += q
        if sub:
            q, _ = tpath("pj500", sub, 15, cx + 36 + nw + 12, cy, t["soft"]); g += q
        q, _ = tpath("pj600", "%.1f%%" % pcts[i], 20, cx + colw, cy, t["ink"] if i == 0 else t["soft"], anchor="end"); g += q
        g += '<rect x="%d" y="%d" width="%d" height="4" rx="2" fill="%s"/>' % (cx, cy + 16, colw, t["line"])
        g += '<rect class="g" style="animation-delay:%.2fs" x="%d" y="%d" width="%s" height="4" rx="2" fill="%s"/>' % (0.3 + i * 0.1, cx, cy + 16, f2(max(colw * pcts[i] / mx, 4)), cols[i])
        body += g + "</g>"
    q, _ = tpath("pj500", "By code size across %d projects in 2026, including my private portfolio." % nproj, 15, 80, h - 52, t["soft"]); body += q
    css = CSS_RISE + ".g{transform-box:fill-box;transform-origin:left center;animation:grow 1s cubic-bezier(.2,.7,.2,1) backwards}@keyframes grow{from{transform:scaleX(0)}}"
    title = "Languages by code size across %d projects in 2026: " % nproj + ", ".join("%s %.1f%%" % (r[0], p) for r, p in zip(rows, pcts))
    return svg(w, h, body, title, css)

# ---------------------------------------------------------------- Toolbox
TOOLS = [("figma", "Figma"), ("nextdotjs", "Next.js"), ("typescript", "TypeScript"), ("react", "React"),
         ("webgl", "WebGL"), ("sanity", "Sanity"), ("vercel", "Vercel"), ("claude", "Claude Code")]
def toolbox(tn):
    t = THEMES[tn]; w, h = 1280, 190
    body = ""
    p, _ = tpath("pj600", "TOOLBOX", 14, 18, 38, t["soft"], track=0.2)
    body += '<circle cx="5" cy="33.5" r="3" fill="%s"/>' % t["accent"] + p
    body += '<line x1="0" y1="64" x2="%d" y2="64" stroke="%s"/>' % (w, t["line"])
    cw = w / len(TOOLS)
    for i, (slug, label) in enumerate(TOOLS):
        d = re.search(r' d="([^"]+)"', open(W + slug + ".svg").read()).group(1)
        cx = cw * (i + .5)
        s = 34 / 24; ty = 92
        if slug == "webgl": s = 2.0; ty = 85
        body += '<g class="r" style="animation-delay:%.2fs"><path transform="translate(%s %s) scale(%s)" fill="%s" d="%s"/>' % (0.1 + i * 0.06, f2(cx - 12 * s), ty, f2(s), t["ink"], d)
        q, _ = tpath("pj500", label, 16, cx, 158, t["soft"], anchor="middle"); body += q + "</g>"
    return svg(w, h, body, "Toolbox: " + ", ".join(l for _, l in TOOLS), CSS_RISE)

# ---------------------------------------------------------------- Pills
def pill(tn, label, kind):
    t = THEMES[tn]
    size = 16; tw = width("pj600", label, size)
    pad = 28; dot = 22 if kind == "talk" else 0
    arrow = 0 if kind == "talk" else 22
    w = int(pad * 2 + tw + dot + arrow); h = 52
    if kind == "talk":
        bg, ink, stroke = t["prim_bg"], t["prim_ink"], "none"
    else:
        bg, ink, stroke = t["pill_bg"], t["pill_ink"], t["line"] if tn == "light" else "#2b2b2b"
    body = '<rect x=".5" y=".5" width="%d" height="%d" rx="25.5" fill="%s" stroke="%s"/>' % (w - 1, h - 1, bg, stroke)
    x = pad
    if kind == "talk":
        body += '<circle cx="%d" cy="26" r="4" fill="%s"/>' % (pad + 4, t["accent"]); x += dot
    q, _ = tpath("pj600", label, size, x, 31.5, ink); body += q
    if kind != "talk":
        ax = x + tw + 8; ay = 21.5
        body += ('<path d="M%s %s h7.5 v7.5 M%s %s l7.5 -7.5" transform="translate(0 0)" fill="none" stroke="%s" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" opacity=".6"/>'
                 % (f2(ax), f2(ay), f2(ax), f2(ay + 7.5), ink))
    return svg(w, h, body, label), w, h

# ---------------------------------------------------------------- Project frames
def frame(name, alt):
    im = Image.open(OUT + "covers/cover-%s.jpg" % name)
    uri = "data:image/jpeg;base64," + base64.b64encode(open(OUT + "covers/cover-%s.jpg" % name, "rb").read()).decode()
    w, h = im.size
    body = ('<defs><clipPath id="c"><rect width="%d" height="%d" rx="22"/></clipPath></defs><g clip-path="url(#c)"><image href="%s" width="%d" height="%d"/></g>'
            '<rect x="1" y="1" width="%d" height="%d" rx="21" fill="none" stroke="#808080" stroke-opacity=".28" stroke-width="2"/>' % (w, h, uri, w, h, w - 2, h - 2))
    return svg(w, h, body, alt)

def write(name, content):
    open(OUT + name, "w", encoding="utf-8").write(content)

if __name__ == "__main__":
    for tn in ("dark", "light"):
        write("hero-%s.svg" % tn, hero(tn))
        s, h = section(tn, "SIDE PROJECTS", [("Things I've shipped on the side.", "ink"),
                       ("Open-source packages, small games, and tools for people without a design team.", "soft")],
                       "", "Side projects: open-source packages, small games, and tools for people without a design team.")
        write("projects-%s.svg" % tn, s)
        write("process-%s.svg" % tn, process(tn))
        write("toolbox-%s.svg" % tn, toolbox(tn))
        write("languages-%s.svg" % tn, languages(tn))
        for key, label, kind in (("portfolio", "Portfolio", "link"), ("linkedin", "LinkedIn", "link"), ("talk", "Let\u2019s talk", "talk")):
            s, w, h = pill(tn, label, kind); write("pill-%s-%s.svg" % (key, tn), s)
    for n in ("reveal", "skills", "fonts", "ragebait", "holeshot", "zuri"):
        write("card-%s.svg" % n, frame(n, n + " cover"))
    print("ok")
