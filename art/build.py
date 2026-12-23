# /// script
# dependencies = ["uharfbuzz", "fonttools", "numpy", "pillow"]
# ///
"""Draw the profile pictures.

Run:  uv run art/build.py path/to/Inter[opsz,wght].ttf
Font: https://github.com/google/fonts/tree/main/ofl/inter

GitHub shows SVG files without outside fonts, so all text is turned into outlines.
Reduced motion needs its own still files: the media query inside an SVG image did not
take effect on GitHub in Chrome, but <source media> in the README does.
"""
import base64, io, sys
from pathlib import Path

import numpy as np
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

OUT = Path(__file__).parent
FACE = hb.Face(hb.Blob.from_file_path(sys.argv[1]))
PLAN_INK, BLUE, LOOK, HALL = "#17172b", "#2b4dff", "#ff3366", "#f4f3fb"
ORANGE, PINK, GREEN, YELLOW, VIOLET = "#ff9a7a", "#ff9fd6", "#6fdcae", "#ffd65c", "#a99dff"
SWATCHES = {"space-twin": ORANGE, "dmms": PINK, "empeo": GREEN, "thaimart": YELLOW, "edusight": VIOLET}
THEMES = {
    "light": dict(ink="#0b0b0f", soft="#45455a", glow=1.0),
    "dark": dict(ink="#f5f5f7", soft="#b8b8c8", glow=0.85),
}


def text(s, x, y, size, weight=400, fill=PLAN_INK, track=0.0, anchor="start"):
    font = hb.Font(FACE)
    font.set_variations({"wght": weight, "opsz": min(32, max(14, size))})
    buf = hb.Buffer()
    buf.add_str(s)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"kern": True})
    k = size / FACE.upem
    width = sum(p.x_advance * k + track * size for p in buf.glyph_positions) - track * size
    x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        at = TransformPen(pen, (k, 0, 0, -k, x + pos.x_offset * k, y))
        font.draw_glyph_with_pen(info.codepoint, at)
        x += pos.x_advance * k + track * size
    text.width = width
    return f'<path fill="{fill}" d="{pen.getCommands()}"/>'


def rect(x0, y0, x1, y1, **a):
    attrs = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in a.items())
    return f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}"{attrs}/>'


def webp(img, quality):
    b = io.BytesIO()
    img.save(b, "WEBP", quality=quality, alpha_quality=80, method=6)
    return "data:image/webp;base64," + base64.b64encode(b.getvalue()).decode()


def ramp(v, a, b):
    t = np.clip((v - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def hex3(c):
    return np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], float)


def glow(L, strength, scale=1.5):
    """Orange, pink and violet with fine grain. Fades to nothing, so any page colour works."""
    W, H = L["size"]
    px0, py0, px1, py1 = L["paper"]
    h, w = int(H * scale), int(W * scale)
    y, x = np.mgrid[0:h, 0:w] / scale
    rgb = np.ones((h, w, 3)) * hex3("#f3cfee")
    mid = (py0 + py1) / 2
    for c, cx, cy, rx, ry in [
        ("#ffb27a", 0.04 * W, mid + 70, 0.42 * W, 360),
        ("#86b4ff", 0.97 * W, py1 + 10, 0.36 * W, 230),
        ("#a396ff", 0.96 * W, mid + 30, 0.42 * W, 340),
    ]:
        d = np.hypot((x - cx) / rx, (y - cy) / ry)
        a = (1 - ramp(d, 0.2, 1))[..., None]
        rgb = rgb * (1 - a) + hex3(c) * a
    noise = np.clip(np.random.default_rng(7).normal(0.5, 0.2, (h, w)), 0, 1)[..., None]
    base = rgb / 255
    over = np.where(base < 0.5, 2 * base * noise, 1 - 2 * (1 - base) * (1 - noise))
    rgb = 255 * (base * 0.55 + over * 0.45)
    top = py0 - 60
    d = (np.abs(x / W * 2 - 1) ** 5 + np.abs((y - top) / (H - top) * 2 - 1) ** 5) ** (1 / 5)
    alpha = (1 - ramp(d, L["fade"], 1)) * ramp(y, py0 - 40, py0 + 110)
    return Image.fromarray(np.dstack([rgb, 255 * alpha * strength]).clip(0, 255).astype("uint8"), "RGBA")


def paper(L, scale=1.5):
    x0, y0, x1, y1 = L["paper"]
    h, w = int((y1 - y0) * scale), int((x1 - x0) * scale)
    rng = np.random.default_rng(3)
    fine = rng.normal(0, 7, (h, w))
    big = Image.fromarray(rng.normal(128, 60, (h // 12 + 2, w // 12 + 2)).clip(0, 255).astype("uint8"))
    big = (np.asarray(big.resize((w, h), Image.BICUBIC), float) - 128) / 34
    v = (226 + fine + big).clip(0, 255).astype("uint8")
    return Image.fromarray(v, "L").convert("RGB")


def glass(L, bg):
    """A frosted panel: blur what is really behind it, then tint it."""
    W, H = L["size"]
    x0, y0, x1, y1 = L["panel"]
    s = bg.width / W
    scene = Image.new("RGBA", bg.size, "white")
    scene.alpha_composite(bg)
    p = [int(v * s) for v in L["paper"]]
    scene.paste("#e2e2e4", p)
    d = ImageDraw.Draw(scene)
    a, b, c, e = L["walls"]
    d.rectangle([v * s for v in (a, b, c, e)], fill=HALL, outline=PLAN_INK, width=int(5 * s))
    for r in L["rooms"]:
        d.rectangle([v * s for v in r["box"]], fill=r["fill"], outline=PLAN_INK, width=int(5 * s))
    scene = scene.convert("RGB").filter(ImageFilter.GaussianBlur(20 * s))
    scene = ImageEnhance.Color(scene).enhance(1.8).crop([int(v * s) for v in (x0, y0, x1, y1)])
    tint = Image.new("RGB", scene.size, "#fbfaff")
    return Image.blend(scene, tint, 0.66).resize(((x1 - x0) // 2, (y1 - y0) // 2))


WIDE = dict(
    size=(846, 716), fade=0.74, paper=(58, 226, 788, 606), walls=(76, 244, 770, 588),
    head=(["I make scattered work", "easy to act on."], 76, 72), sub=(["Floor plans, reports, workflows and field teams in one reliable product."], 19, 190),
    hall=(410, 454), start=224, name=21, note=15, chamfer=34, label_y=432,
    rooms=[
        dict(name="Space Twin", note="Rent checks", fill=ORANGE, box=(76, 244, 350, 410)),
        dict(name="DMMS", note="Operations board", fill=PINK, box=(350, 244, 540, 410)),
        dict(name="empeo", note="360° reviews", fill=GREEN, box=(76, 454, 236, 588)),
        dict(name="ThaiMart", note="Marketplace", fill=YELLOW, box=(236, 454, 414, 588)),
        dict(name="EduSight", note="Coding classes", fill=VIOLET, box=(414, 454, 580, 588)),
        dict(name="Open", note="to new roles", fill="#ffffff", box=(580, 454, 770, 588), empty=True),
    ],
    doors=[120, 445, 660, 156, 325, 497], panel=(568, 206, 828, 438),
    cursor=[(430, 409), (222, 368), (348, 368), (372, 409)],
)
NARROW = dict(
    size=(360, 740), fade=0.86, paper=(6, 226, 354, 604), walls=(18, 238, 342, 592),
    head=(["I make", "scattered work", "easy to act on."], 52, 49), sub=(["Floor plans, reports, workflows and", "field teams in one reliable product."], 17.5, 184),
    hall=(364, 408), start=146, name=20, note=15, chamfer=26, label_y=386,
    rooms=[
        dict(name="Space Twin", note="Rent checks", fill=ORANGE, box=(18, 238, 210, 364)),
        dict(name="DMMS", note="Operations", fill=PINK, box=(210, 238, 342, 364)),
        dict(name="empeo", note="360° reviews", fill=GREEN, box=(18, 408, 180, 500)),
        dict(name="ThaiMart", note="Marketplace", fill=YELLOW, box=(180, 408, 342, 500)),
        dict(name="EduSight", note="Coding classes", fill=VIOLET, box=(18, 500, 180, 592)),
        dict(name="Open", note="to new roles", fill="#ffffff", box=(180, 500, 342, 592), empty=True),
    ],
    doors=[40, 276, 99, 261], panel=(12, 620, 348, 704),
    cursor=[(176, 366), (144, 334), (208, 334), (222, 366)],
)

ARROW = "M0 0 L22 8.6 L12.4 12.6 L8.4 22 Z"


def motion(L):
    """One edit: reach the wall, press, pull it, let go. Finished state is the base style."""
    end = L["rooms"][0]["box"][2]
    dx = L["start"] - end
    left = L["rooms"][0]["box"][0]
    r = (L["start"] - left) / (end - left)
    a, b, c, d = L["cursor"]
    rel = lambda p: f"translate({p[0] - d[0]}px,{p[1] - d[1]}px)"
    drag = "cubic-bezier(.45,.05,.2,1)"
    return f"""<style>
.grow{{transform-origin:{left}px 0;animation:grow 1.1s {drag} 1.8s both}}
.edge{{animation:edge 1.1s {drag} 1.8s both}}
.mid{{animation:mid 1.1s {drag} 1.8s both}}
.cur{{animation:cur 3.4s both}}
.tap{{transform-origin:{d[0]}px {d[1]}px;animation:tap 3.4s both}}
@keyframes grow{{from{{transform:scaleX({r:.4f})}}}}
@keyframes edge{{from{{transform:translateX({dx}px)}}}}
@keyframes mid{{from{{transform:translateX({dx / 2}px)}}}}
@keyframes cur{{0%,20.6%{{transform:{rel(a)};animation-timing-function:cubic-bezier(.3,.9,.3,1)}}44%,52.9%{{transform:{rel(b)};animation-timing-function:{drag}}}85.3%,89%{{transform:{rel(c)};animation-timing-function:ease-out}}100%{{transform:none}}}}
@keyframes tap{{0%,46%{{transform:none}}51%,86%{{transform:scale(.8)}}90%,100%{{transform:none}}}}
</style>"""


def draw(L, theme, moving):
    t = THEMES[theme]
    W, H = L["size"]
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">']
    if moving:
        o.append(motion(L))
    bg = glow(L, t["glow"])
    px0, py0, px1, py1 = L["paper"]
    qx0, qy0, qx1, qy1 = L["panel"]
    o.append(f'<defs><clipPath id="p">{rect(px0, py0, px1, py1, rx=14)}</clipPath><clipPath id="g">{rect(qx0, qy0, qx1, qy1, rx=22)}</clipPath>'
             '<filter id="s" x="-20%" y="-20%" width="140%" height="150%"><feGaussianBlur stdDeviation="13"/></filter></defs>')
    o.append(f'<image href="{webp(bg, 62)}" width="{W}" height="{H}"/>')

    lines, size, y = L["head"]
    for i, line in enumerate(lines):
        o.append(text(line, W / 2, y + i * size * 0.98, size, 600, t["ink"], -0.045, "middle"))
        assert text.width < W - 4, (line, text.width)
    lines, size, y = L["sub"]
    for i, line in enumerate(lines):
        o.append(text(line, W / 2, y + i * size * 1.4, size, 400, t["soft"], 0, "middle"))
        assert text.width < W - 4, (line, text.width)

    o.append(rect(px0 + 10, py0 + 22, px1 - 10, py1 + 12, rx=14, fill="#3a2a78", opacity=0.26, filter="url(#s)"))
    o.append(f'<image href="{webp(paper(L), 55)}" x="{px0}" y="{py0}" width="{px1 - px0}" height="{py1 - py0}" clip-path="url(#p)"/>')

    wx0, wy0, wx1, wy1 = L["walls"]
    ch = L["chamfer"]
    outer = f"M{wx0} {wy0}H{wx1}V{wy1 - ch}L{wx1 - ch} {wy1}H{wx0}Z"
    wall = f'stroke="{PLAN_INK}" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"'
    o.append(f'<path d="{outer}" fill="{HALL}"/>')
    main, *others = L["rooms"]
    for r in others:
        x0, y0, x1, y1 = r["box"]
        shape = f"M{x0} {y0}H{x1}V{y1 - ch}L{x1 - ch} {y1}H{x0}Z" if r.get("empty") else f"M{x0} {y0}H{x1}V{y1}H{x0}Z"
        o.append(f'<path d="{shape}" fill="{r["fill"]}" {wall}/>')
        if r.get("empty"):
            g = 9
            o.append(f'<path d="M{x0 + g} {y0 + g}H{x1 - g}V{y1 - ch - 4}L{x1 - ch - 4} {y1 - g}H{x0 + g}Z" fill="none" stroke="{PLAN_INK}" stroke-width="2" stroke-dasharray="7 5"/>')
    x0, y0, x1, y1 = main["box"]
    o.append(rect(x0, y0, x1, y1, fill=main["fill"], **{"class": "grow"}))
    h0, h1 = L["hall"]
    o.append(f'<path d="{outer}M{wx0} {h0}H{wx1}M{wx0} {h1}H{wx1}" fill="none" {wall}/>')
    n = len(L["doors"]) // 2
    for i, x in enumerate(L["doors"]):
        o.append(f'<path d="M{x} {h0 if i < n else h1}h16" stroke="#fff" stroke-width="2"/>')

    for r in L["rooms"]:
        a, b, c, d = r["box"]
        cx, cy = (a + c) / 2, (b + d) / 2
        g = text(r["name"], cx, cy - 1, L["name"], 600, track=-0.02, anchor="middle")
        g += text(r["note"], cx, cy + L["note"] * 1.4, L["note"], 500, anchor="middle")
        assert text.width < c - a - 12, (r["note"], text.width)
        o.append(f'<g class="mid">{g}</g>' if r is main else g)

    sel = f'stroke="{BLUE}" stroke-width="4"'
    o.append(f'<path class="grow" d="M{x0} {y0}H{x1}M{x0} {y1}H{x1}" {sel}/><path d="M{x0} {y0}V{y1}" {sel}/>')
    knob = lambda x, y: rect(x - 6, y - 6, x + 6, y + 6, fill="#fff", stroke=BLUE, stroke_width=3)
    o.append(knob(x0, y0) + knob(x0, y1))
    my = L["cursor"][1][1] - 2
    grip = rect(x1 - 5, my - 14, x1 + 5, my + 14, rx=5, fill="#fff", stroke=BLUE, stroke_width=3)
    o.append(f'<g class="edge"><path d="M{x1} {y0}V{y1}" {sel}/>{knob(x1, y0)}{knob(x1, y1)}{grip}</g>')
    ly, cx = L["label_y"], (x0 + x1) / 2
    label = text("Start here", cx, ly + 5.5, 15.5, 600, "#fff", anchor="middle")
    hw = text.width / 2 + 9
    o.append(f'<g class="mid">{rect(round(cx - hw, 1), ly - 13, round(cx + hw, 1), ly + 13, rx=5, fill=BLUE)}{label}</g>')

    o.append(rect(qx0 + 8, qy0 + 16, qx1 - 8, qy1 + 10, rx=22, fill="#2a1a68", opacity=0.24, filter="url(#s)"))
    o.append(f'<image href="{webp(glass(L, bg), 85)}" x="{qx0}" y="{qy0}" width="{qx1 - qx0}" height="{qy1 - qy0}" preserveAspectRatio="none" clip-path="url(#g)"/>')
    o.append(rect(qx0 + .75, qy0 + .75, qx1 - .75, qy1 - .75, rx=21.5, fill="none", stroke="#fff", stroke_width=1.5, stroke_opacity=0.9))
    if L is WIDE:
        tx = qx0 + 20
        o.append(text("Space Twin", tx, qy0 + 36, 20, 650, track=-0.02))
        for i, line in enumerate(["Measures every shop on a", "scanned mall plan, then checks", "it against what you bill."]):
            o.append(text(line, tx, qy0 + 64 + i * 21, 15, 400, "#45455f"))
            assert text.width < qx1 - qx0 - 36, (line, text.width)
        o.append(rect(tx, qy0 + 126, qx1 - 20, qy0 + 170, rx=13, fill=BLUE))
        o.append(text("Visit Space Twin", (qx0 + qx1) / 2, qy0 + 153.5, 15.5, 600, "#fff", anchor="middle"))
        for i, line in enumerate(["A prototype. The mall and", "its tenants are invented."]):
            o.append(text(line, (qx0 + qx1) / 2, qy0 + 192 + i * 18, 14, 400, "#45455f", anchor="middle"))
    else:
        o.append(text("Space Twin", qx0 + 18, qy0 + 36, 20, 650, track=-0.02))
        o.append(text("A prototype, invented mall", qx0 + 18, qy0 + 60, 15, 400, "#45455f"))
        o.append(rect(qx1 - 94, qy0 + 19, qx1 - 16, qy1 - 19, rx=13, fill=BLUE))
        o.append(text("Visit", qx1 - 55, (qy0 + qy1) / 2 + 5.5, 16, 600, "#fff", anchor="middle"))

    cx, cy = L["cursor"][3]
    tag = text("Pakawat", cx + 28, cy + 36, 15, 650, "#22000b")
    tw = text.width
    o.append(f'<g class="cur"><path d="M{cx + 22} {cy + 19}h{tw + 1:.1f}a11 11 0 0 1 11 11v4a11 11 0 0 1-11 11h-{tw - 10:.1f}a11 11 0 0 1-11-11v-13a2 2 0 0 1 2-2z" fill="{LOOK}"/>{tag}'
             f'<g class="tap"><path d="{ARROW}" transform="translate({cx} {cy})" fill="{LOOK}" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></g></g>')
    return "".join(o) + "</svg>\n"


for layout, L in (("wide", WIDE), ("narrow", NARROW)):
    for theme in THEMES:
        for moving in (True, False):
            f = OUT / f"plan-{layout}-{theme}{'' if moving else '-still'}.svg"
            f.write_text(draw(L, theme, moving))
            print(f.name, f.stat().st_size // 1024, "KB")
for name, fill in SWATCHES.items():
    (OUT / f"room-{name}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 22 16" width="22" height="16">'
        f'<rect x="1.5" y="1.5" width="13" height="13" rx="1" fill="{fill}" stroke="{PLAN_INK}" stroke-width="2.4"/></svg>\n')
