#!/usr/bin/env python3
"""a3xelte-twrp-m3.py TWRP_ORIG_IMG OUT_IMG - TWRP 3.2.3-0-a3x2 for the SM-A310F. Host only.

Starts from the original twrp-3.2.3-0-a3xelte-adbfix image and applies, in the ramdisk only:
  a3x1  etc/recovery.fstab: settings on /cache, no /data (tools/a3xelte-twrp-settings-on-cache.py)
  a3x2  a Material 3 theme in /twres: tonal palettes from 8 accent seeds, dark or pure-black
        background, rounded controls, a Theme page (Settings > Screen > Theme) and an About
        page (Advanced > About); the version reads 3.2.3-0-a3x2.

TWRP 3.2.3 parses theme colours when the theme loads, before it reads its settings file, so the
choice is not a TWRP setting. ui.xml includes /twres/m3_accent.xml and /twres/m3_bg.xml (rootfs
copies of /twres/m3/a_<name>.xml and b_<name>.xml). Picking a colour copies the file to /twres and
/cache/TWRP and reloads the theme; on start the main page copies the /cache files back (if they are
complete XML) and reloads once. The binary, kernel and every other file are unchanged.
"""
import colorsys
import gzip
import importlib.util
import io
import math
import pathlib
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
VERSION = "3.2.3-0-a3x2"
SS = 4  # supersampling for anti-aliased shapes

_spec = importlib.util.spec_from_file_location("cache", ROOT / "tools/a3xelte-twrp-settings-on-cache.py")
cache = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cache)

ACCENTS = [  # name, label, LCh hue of the seed
    ("violet", "Violet", 305), ("blue", "Blue", 262), ("teal", "Teal", 200), ("green", "Green", 140),
    ("yellow", "Yellow", 88), ("orange", "Orange", 55), ("red", "Red", 28), ("pink", "Pink", 350),
]
DEFAULT_ACCENT, DEFAULT_BG = "violet", "dark"


# ---------------------------------------------------------------- colour (CIELAB LCh -> sRGB)
def _lab_to_rgb(L, a, b):
    fy = (L + 16) / 116
    fx, fz = fy + a / 500, fy - b / 200
    inv = lambda t: t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116) / 7.787
    X, Y, Z = 0.95047 * inv(fx), 1.0 * inv(fy), 1.08883 * inv(fz)
    r = 3.2404542 * X - 1.5371385 * Y - 0.4985314 * Z
    g = -0.9692660 * X + 1.8760108 * Y + 0.0415560 * Z
    bb = 0.0556434 * X - 0.2040259 * Y + 1.0572252 * Z
    enc = lambda c: 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    return [enc(c) for c in (r, g, bb)]


def tone(hue, chroma, L):
    """Colour at CIELAB lightness L (~ M3 tone) and hue, chroma reduced until it is in gamut."""
    c = chroma
    while True:
        rgb = _lab_to_rgb(L, c * math.cos(math.radians(hue)), c * math.sin(math.radians(hue)))
        if all(-0.001 <= x <= 1.001 for x in rgb) or c <= 0:
            return tuple(max(0, min(255, round(x * 255))) for x in rgb)
        c -= 1


def hx(rgb, alpha=None):
    s = "#%02X%02X%02X" % rgb[:3]
    return s + ("%02X" % alpha if alpha is not None else "")


def palette(hue):
    p = {
        "primary": tone(hue, 48, 80), "on_primary": tone(hue, 48, 20),
        "primary_container": tone(hue, 48, 30), "on_primary_container": tone(hue, 48, 90),
        "secondary_container": tone(hue, 16, 30), "on_secondary_container": tone(hue, 16, 90),
        "surface": tone(hue, 4, 6), "surface_container": tone(hue, 4, 12),
        "surface_container_high": tone(hue, 4, 17), "surface_container_highest": tone(hue, 4, 22),
        "on_surface": tone(hue, 4, 90), "on_surface_variant": tone(hue, 8, 80),
        "outline": tone(hue, 8, 60), "outline_variant": tone(hue, 8, 30),
    }
    return p


ERROR = (0xF2, 0xB8, 0xB5)
SUCCESS = tone(140, 48, 80)
WARNING = tone(88, 48, 85)


# ---------------------------------------------------------------- drawing helpers
def canvas(w, h):
    return Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))


def done(im):
    return im.resize((im.width // SS, im.height // SS), Image.LANCZOS)


def rrect(size, box, r, fill=None, outline=None, width=0):
    im = canvas(*size)
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = box
    d.rounded_rectangle([x0 * SS, y0 * SS, x1 * SS - 1, y1 * SS - 1], radius=r * SS, fill=fill,
                        outline=outline, width=width * SS)
    return done(im)


def mask_recolor(src, rgb, select=None):
    """Recolour an icon: keep its alpha (optionally only pixels passing select(r,g,b))."""
    src = src.convert("RGBA")
    out = Image.new("RGBA", src.size, (0, 0, 0, 0))
    px, po = src.load(), out.load()
    for y in range(src.height):
        for x in range(src.width):
            r, g, b, a = px[x, y]
            if a and (select is None or select(r, g, b)):
                po[x, y] = rgb + (a,)
    return out


def light(r, g, b):
    return min(r, g, b) > 180


def png(im):
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def accent_images(p, orig):
    """Every image whose colour follows the accent. Sizes and margins match the originals."""
    pr, onp = p["primary"], p["on_primary"]
    pc, onpc = p["primary_container"], p["on_primary_container"]
    sc = p["secondary_container"]
    osv, ov = p["on_surface_variant"], p["outline_variant"]
    img = {}
    img["main_button"] = rrect((504, 288), (36, 32, 468, 256), 44, fill=sc)
    img["main_button_half_height"] = rrect((504, 192), (36, 32, 468, 160), 64, fill=sc)
    img["main_button_half_height_full_width"] = rrect((1008, 192), (36, 32, 972, 160), 64, fill=sc)
    img["tab_3"] = rrect((312, 128), (6, 32, 306, 96), 32, fill=sc)
    img["tab_4"] = rrect((225, 128), (6, 32, 219, 96), 32, fill=sc)

    # checkbox / radio: 72x96, 54x54 box at (0,21)
    img["checkbox_true"] = rrect((72, 96), (3, 24, 51, 72), 8, fill=pr)
    d = ImageDraw.Draw(c := canvas(72, 96))
    d.line([(14 * SS, 48 * SS), (23 * SS, 58 * SS), (41 * SS, 37 * SS)], fill=onp, width=6 * SS, joint="curve")
    img["checkbox_true"] = Image.alpha_composite(img["checkbox_true"], done(c))
    c = canvas(72, 96)
    d = ImageDraw.Draw(c)
    d.ellipse([3 * SS, 24 * SS, 51 * SS, 72 * SS], outline=pr, width=6 * SS)
    d.ellipse([15 * SS, 36 * SS, 39 * SS, 60 * SS], fill=pr)
    img["radio_true"] = done(c)

    # progress: thin rounded bar centred in 1008x64; indeterminate: a sliding segment
    bar = (0, 24, 1008, 40)
    img["progress_fill"] = rrect((1008, 64), bar, 8, fill=pr)
    img["progress_empty"] = rrect((1008, 64), bar, 8, fill=sc)
    for i in range(12):
        c = canvas(1008, 64)
        d = ImageDraw.Draw(c)
        d.rounded_rectangle([0, 24 * SS, 1008 * SS - 1, 40 * SS - 1], radius=8 * SS, fill=sc)
        x = -300 + i * (1008 + 300) // 12
        d.rounded_rectangle([max(0, x) * SS, 24 * SS, min(1008, x + 360) * SS - 1, 40 * SS - 1],
                            radius=8 * SS, fill=pr)
        img["indeterminate%03d" % (i + 1)] = done(c)

    # swipe slider: 936x192 track, content rows 32..160
    img["slider"] = rrect((936, 192), (0, 32, 936, 160), 64, fill=sc)
    img["slider_used"] = rrect((936, 192), (0, 32, 936, 160), 64, fill=pc)
    c = canvas(288, 192)
    d = ImageDraw.Draw(c)
    d.rounded_rectangle([0, 32 * SS, 288 * SS - 1, 160 * SS - 1], radius=64 * SS, fill=pr)
    for k in range(3):  # three chevrons
        x = 92 + k * 40
        d.line([((x) * SS, 76 * SS), ((x + 22) * SS, 96 * SS), ((x) * SS, 116 * SS)], fill=onp,
               width=8 * SS, joint="curve")
    img["slider_touch"] = done(c)
    c = canvas(72, 108)
    ImageDraw.Draw(c).ellipse([6 * SS, 24 * SS, 66 * SS, 84 * SS], fill=pr)
    img["handle"] = done(c)

    # icons that carry the accent
    img["fab_selectfolder"] = Image.alpha_composite(
        rrect((216, 192), (36, 32, 180, 160), 36, fill=pc),
        mask_recolor(orig["fab_selectfolder"], onpc, light))
    img["enter"] = Image.alpha_composite(rrect((162, 161), (27, 26, 135, 135), 36, fill=pr),
                                         mask_recolor(orig["enter"], onp, light))
    img["folder"] = mask_recolor(orig["folder"], pr)
    img["file"] = mask_recolor(orig["file"], osv)
    img["logo"] = mask_recolor(orig["logo"], pr)
    return img


def shared_images(orig, neutral):
    """Neutral icons: same shape, M3 on-surface-variant colour."""
    out = {}
    for n in ("back", "home", "console", "kb_hide", "kb_show", "backspace", "shift", "shift_fill",
              "kb_arrow_left", "kb_arrow_right", "kb_arrow_up", "kb_arrow_down", "sort_asc",
              "sort_desc", "unlock_icon"):
        out[n] = mask_recolor(orig[n], neutral)
    out["checkbox_false"] = rrect((72, 96), (3, 24, 51, 72), 8, outline=neutral, width=5)
    c = canvas(72, 96)
    ImageDraw.Draw(c).ellipse([3 * SS, 24 * SS, 51 * SS, 72 * SS], outline=neutral, width=5 * SS)
    out["radio_false"] = done(c)
    out["space"] = rrect((540, 161), (24, 50, 516, 111), 30, fill=(0x44, 0x42, 0x48))
    return out


def swatch(rgb, ring=None):
    c = canvas(176, 176)
    d = ImageDraw.Draw(c)
    if ring:
        d.ellipse([2 * SS, 2 * SS, 174 * SS, 174 * SS], outline=ring, width=8 * SS)
    else:
        d.ellipse([22 * SS, 22 * SS, 154 * SS, 154 * SS], fill=rgb)
    return done(c)


# ---------------------------------------------------------------- XML
ACCENT_RES = {  # resource name -> attributes kept from the original ui.xml
    "logo": ' retainaspect="1"', "main_button": "", "main_button_half_height": "",
    "main_button_half_height_full_width": "", "fab_selectfolder": ' retainaspect="1"',
    "tab_3": "", "tab_4": "", "file": ' retainaspect="1"', "folder": ' retainaspect="1"',
    "checkbox_true": ' retainaspect="1"', "radio_true": ' retainaspect="1"',
    "progress_empty": "", "progress_full": "", "slider": "", "slider_used": "", "slider_touch": "",
    "handle": "", "enter": ' retainaspect="1"',
}
FILE_OF = {"progress_full": "progress_fill"}


def accent_xml(name, p):
    res = "\n".join('\t\t<image name="%s" filename="m3/%s/%s"%s/>' % (r, name, FILE_OF.get(r, r), a)
                    for r, a in ACCENT_RES.items())
    res += '\n\t\t<animation name="progress" filename="m3/%s/indeterminate"/>' % name
    v = {
        "m3_accent_name": name,
        "m3_surface": hx(p["surface"]), "m3_surface_container": hx(p["surface_container"]),
        "m3_surface_container_high": hx(p["surface_container_high"]),
        "accent_color": hx(p["primary"]), "accent_color_semitransparent": hx(p["primary"], 0x30),
        "highlight": hx(p["primary"]),
        "text_color": hx(p["on_surface"]), "text_button_color": hx(p["on_secondary_container"]),
        "button_text_color": hx(p["on_primary_container"]),
        "text_success_color": hx(SUCCESS), "text_fail_color": hx(ERROR), "error": hx(ERROR),
        "warning": hx(WARNING),
        "highlight_color": hx(p["on_surface"], 0x1F), "caps_highlight_color": hx(p["on_surface"], 0x1F),
        "fileselector_linecolor": hx(p["outline_variant"]),
        "fileselector_highlight_color": hx(p["secondary_container"]),
        "fileselector_highlight_font_color": hx(p["on_secondary_container"]),
        "m3_kb_key": hx(p["surface_container_highest"]), "m3_kb_text": hx(p["on_surface"]),
        "m3_kb_other": hx(p["on_surface_variant"]), "m3_kb_ctrl": hx(p["primary"], 0x80),
        "m3_subtle": hx(p["on_surface_variant"]),
    }
    vs = "\n".join('\t\t<variable name="%s" value="%s"/>' % kv for kv in v.items())
    return ('<?xml version="1.0"?>\n<recovery>\n\t<resources>\n%s\n\t</resources>\n'
            '\t<variables>\n%s\n\t</variables>\n</recovery>\n' % (res, vs))


def bg_xml(name):
    black = name == "black"
    v = {
        "m3_bg_name": name,
        "background_color": "#000000" if black else "%m3_surface%",
        "m3_header_color": "#000000" if black else "%m3_surface_container%",
        "m3_navbar_color": "#000000" if black else "%m3_surface_container%",
        "m3_kb_bg": "#000000" if black else "%m3_surface_container%",
    }
    vs = "\n".join('\t\t<variable name="%s" value="%s"/>' % kv for kv in v.items())
    return '<?xml version="1.0"?>\n<recovery>\n\t<variables>\n%s\n\t</variables>\n</recovery>\n' % vs


def sub1(s, old, new):
    if s.count(old) != 1:
        sys.exit("expected one %r, found %d" % (old[:70], s.count(old)))
    return s.replace(old, new)


def edit_ui(s):
    # accent-specific resources move to m3_accent.xml
    for r in ACCENT_RES:
        s, n = re.subn(r'\n\t\t<image name="%s" filename="[^"]*"( retainaspect="1")?/>' % r, "", s)
        if n != 1:
            sys.exit("ui.xml: resource %s not found once" % r)
    s, n = re.subn(r'\n\t\t<animation name="progress" filename="indeterminate"/>', "", s)
    assert n == 1
    # colour variables now come from the m3 files
    for var in ("background_color", "accent_color", "accent_color_semitransparent", "text_color",
                "text_button_color", "text_success_color", "text_fail_color", "highlight_color",
                "caps_highlight_color", "warning", "error", "highlight", "fileselector_linecolor",
                "fileselector_highlight_color"):
        s, n = re.subn(r'\n\t\t<variable name="%s" value="[^"]*"/>' % var, "", s)
        if n != 1:
            sys.exit("ui.xml: variable %s not found once" % var)
    s = sub1(s, '<xmlfile name="portrait.xml"/>',
             '<xmlfile name="m3_accent.xml"/>\n\t\t<xmlfile name="m3_bg.xml"/>\n\t\t<xmlfile name="portrait.xml"/>')
    s = sub1(s, "<title>Backup Naowz</title>", "<title>Material 3 (a3x2)</title>")
    s = sub1(s, "<description>Default basic theme</description>",
             "<description>Material 3 for the SM-A310F: tonal accents, dark or black</description>")
    # page template: M3 top app bar and navigation bar
    s = sub1(s, '<fill color="%accent_color%">\n\t\t\t\t<placement x="0" y="0" w="%screen_width%" h="%header_height%"/>',
             '<fill color="%m3_header_color%">\n\t\t\t\t<placement x="0" y="0" w="%screen_width%" h="%header_height%"/>')
    s = sub1(s, '<fill color="#000000">\n\t\t\t\t<placement x="0" y="%navbar_y%"',
             '<fill color="%m3_navbar_color%">\n\t\t\t\t<placement x="0" y="%navbar_y%"')
    s = sub1(s, '<fill color="#00000030">', '<fill color="#00000000">')
    s = sub1(s, "<text>%tw_version%</text>", "<text>" + VERSION + "</text>")
    # tab bars (backup, settings): surface container instead of a solid accent strip
    tabfill = '<fill color="%accent_color%">\n\t\t\t\t<placement x="0" y="row1_y" w="%screen_width%" h="tab_height"/>'
    if s.count(tabfill) != 2:
        sys.exit("ui.xml: tab bar fills not found")
    s = s.replace(tabfill, tabfill.replace("%accent_color%", "%m3_header_color%"))
    # keyboard (two templates)
    for _ in range(2):
        s = s.replace('<background color="#111111"/>', '<background color="%m3_kb_bg%"/>', 1)
    s = s.replace('<key-alphanumeric color="#111111" font="keylabel" textcolor="#EEEEEE"/>',
                  '<key-alphanumeric color="%m3_kb_key%" font="keylabel" textcolor="%m3_kb_text%"/>')
    s = s.replace('<key-other color="#111111" font="keylabel-small" textcolor="#5b5b5bff"/>',
                  '<key-other color="%m3_kb_key%" font="keylabel-small" textcolor="%m3_kb_other%"/>')
    s = s.replace('<longpress font="keylabel-longpress" textcolor="#5b5b5bff" x="12" y="0"/>',
                  '<longpress font="keylabel-longpress" textcolor="%m3_kb_other%" x="12" y="0"/>')
    s = s.replace('<ctrlhighlight color="#0090CA80"/>', '<ctrlhighlight color="%m3_kb_ctrl%"/>')
    if re.search(r'#111111|#5b5b5bff|#0090CA', s):
        sys.exit("ui.xml: keyboard colours left over")
    # swatch images for the Theme page
    s = sub1(s, "\t</resources>", "\n".join(
        '\t\t<image name="m3_swatch_%s" filename="m3/swatch_%s" retainaspect="1"/>' % (n, n)
        for n, _, _ in ACCENTS) + '\n\t\t<image name="m3_swatch_ring" filename="m3/swatch_ring" retainaspect="1"/>\n\t</resources>')
    return s


def theme_page():
    o = []
    cols = (135, 405, 675, 945)
    rows = (600, 920)
    for i, (n, label, _) in enumerate(ACCENTS):
        x, y = cols[i % 4], rows[i // 4]
        o.append('''
			<image>
				<condition var1="m3_accent_name" var2="%(n)s"/>
				<image resource="m3_swatch_ring"/>
				<placement x="%(x)d" y="%(y)d" placement="4"/>
			</image>

			<button>
				<placement x="%(x)d" y="%(y)d" placement="4"/>
				<image resource="m3_swatch_%(n)s"/>
				<actions>
					<action function="set">tw_m3_back=1</action>
					<action function="cmd">cp /twres/m3/a_%(n)s.xml /twres/m3_accent.xml; mkdir -p /cache/TWRP; cp /twres/m3/a_%(n)s.xml /cache/TWRP/m3_accent.xml; sync</action>
					<action function="reload"></action>
				</actions>
			</button>

			<text style="text_s">
				<placement x="%(x)d" y="%(ty)d" placement="5"/>
				<text>%(label)s</text>
			</text>''' % dict(n=n, x=x, y=y, ty=y + 96, label=label))
    for n, label, y in (("dark", "Dark", 1216), ("black", "Pure black", 1312)):
        for sel, img in (("=", "radio_true"), ("!=", "radio_false")):
            o.append('''
			<button>
				<condition var1="m3_bg_name" op="%(sel)s" var2="%(n)s"/>
				<placement x="%%indent%%" y="%(y)d" textplacement="6"/>
				<font resource="font_m" color="%%text_color%%"/>
				<text>%(label)s</text>
				<image resource="%(img)s"/>
				<actions>
					<action function="set">tw_m3_back=1</action>
					<action function="cmd">cp /twres/m3/b_%(n)s.xml /twres/m3_bg.xml; mkdir -p /cache/TWRP; cp /twres/m3/b_%(n)s.xml /cache/TWRP/m3_bg.xml; sync</action>
					<action function="reload"></action>
				</actions>
			</button>''' % dict(n=n, label=label, y=y, sel=sel, img=img))
    return '''
		<page name="m3_theme">
			<template name="page"/>

			<text style="text_l">
				<placement x="%%col1_x_header%%" y="%%row3_header_y%%"/>
				<text>{@settings_hdr=Settings}</text>
			</text>

			<text style="text_m">
				<placement x="%%col1_x_header%%" y="%%row4_header_y%%"/>
				<text>Theme</text>
			</text>

			<text style="text_m_accent">
				<placement x="%%indent%%" y="%%row2a_y%%"/>
				<text>Accent colour</text>
			</text>
%s

			<text style="text_m_accent">
				<placement x="%%indent%%" y="1120"/>
				<text>Background</text>
			</text>
%s

			<text style="text_s">
				<placement x="%%indent%%" y="1472"/>
				<text>Saved on /cache/TWRP; applied on every start.</text>
			</text>

			<action>
				<touch key="home"/>
				<action function="page">main</action>
			</action>

			<action>
				<touch key="back"/>
				<action function="page">settings_screen</action>
			</action>
		</page>
''' % ("".join(o[:len(ACCENTS)]), "".join(o[len(ACCENTS):]))


ABOUT = [
    ("text_m_accent", "TWRP " + VERSION),
    ("text_s", "Galaxy A3 2016 (SM-A310F, a3xelte)"),
    ("text_s", "Base: twrp-3.2.3-0-a3xelte-adbfix by Team Win"),
    (None, ""),
    ("text_m_accent", "Changes in this build"),
    ("text_s", "a3x1  Settings are kept on /cache/TWRP."),
    ("text_s", "a3x1  No /data entry: Wipe, Format Data and"),
    ("text_s", "      factory reset cannot touch USERDATA,"),
    ("text_s", "      which holds the iOS root."),
    ("text_s", "a3x2  Material 3 theme: 8 accent colours,"),
    ("text_s", "      dark or pure black background"),
    ("text_s", "      (Settings > Screen > Theme)."),
    ("text_s", "a3x2  This About page (replaces Fix Contexts,"),
    ("text_s", "      which only worked on /data)."),
    (None, ""),
    ("text_m_accent", "Project"),
    ("text_s", "github.com/robotarmin/ios-a3xelternn"),
    ("text_s", "TWRP: twrp.me, GPLv3"),
]


def about_page():
    o, y = [], 352
    for style, t in ABOUT:
        if style:
            o.append('''
			<text style="%s">
				<placement x="%%indent%%" y="%d"/>
				<text>%s</text>
			</text>''' % (style, y, t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")))
        y += 64 if style != "text_m_accent" else 72
    return '''
		<page name="m3_about">
			<template name="page"/>

			<text style="text_l">
				<placement x="%%col1_x_header%%" y="%%row3_header_y%%"/>
				<text>{@advanced_hdr=Advanced}</text>
			</text>

			<text style="text_m">
				<placement x="%%col1_x_header%%" y="%%row4_header_y%%"/>
				<text>About</text>
			</text>
%s

			<action>
				<touch key="home"/>
				<action function="page">main</action>
			</action>

			<action>
				<touch key="back"/>
				<action function="page">advanced</action>
			</action>
		</page>
''' % "".join(o)


MAIN_OLD = '''		<page name="main">
			<action>
				<actions>
					<action function="set">tw_clear_destination=main2</action>
					<action function="page">clear_vars</action>
				</actions>
			</action>
		</page>'''

MAIN_NEW = '''		<page name="main">
			<action>
				<condition var1="tw_m3_ready" op="!=" var2="1"/>
				<actions>
					<action function="set">tw_m3_ready=1</action>
					<action function="cmd">for f in m3_accent m3_bg; do grep -q '&lt;/recovery&gt;' /cache/TWRP/$f.xml 2&gt;/dev/null &amp;&amp; cp /cache/TWRP/$f.xml /twres/$f.xml; done; true</action>
					<action function="reload"></action>
				</actions>
			</action>

			<action>
				<conditions>
					<condition var1="tw_m3_ready" var2="1"/>
					<condition var1="tw_m3_back" var2="1"/>
				</conditions>
				<actions>
					<action function="set">tw_m3_back=0</action>
					<action function="page">m3_theme</action>
				</actions>
			</action>

			<action>
				<conditions>
					<condition var1="tw_m3_ready" var2="1"/>
					<condition var1="tw_m3_back" op="!=" var2="1"/>
				</conditions>
				<actions>
					<action function="set">tw_clear_destination=main2</action>
					<action function="page">clear_vars</action>
				</actions>
			</action>
		</page>'''


def edit_portrait(s):
    s = sub1(s, MAIN_OLD, MAIN_NEW)
    s = sub1(s, "\t\t\t\t<text>%tw_version%</text>", "\t\t\t\t<text>" + VERSION + "</text>")
    s = s.replace('<fill color="#000000">', '<fill color="%m3_navbar_color%">')
    # selected-tab indicator in the accent colour
    s, n = re.subn(r'<fill color="%text_color%">(\n\t+<placement [^>]*h="%tab_indicator_height%"/>)',
                   r'<fill color="%accent_color%">\1', s)
    if n != 10:
        sys.exit("portrait.xml: expected 10 tab indicators, found %d" % n)
    # Settings > Screen: Theme button
    anchor = '''					<action function="setbrightness">%tw_brightness%</action>
				</actions>
			</slidervalue>
'''
    s = sub1(s, anchor, anchor + '''
			<button style="main_button_half_height_full_width">
				<placement x="%indent%" y="%row15a_y%"/>
				<text>Theme</text>
				<action function="page">m3_theme</action>
			</button>
''')
    # Advanced: About replaces Fix Contexts (that button only acts on /data, which a3x1 removed;
    # tw_has_data_media is a build constant, so it stays 1 without a /data entry)
    anchor = "<text>{@fix_context_btn=Fix Contexts}</text>"
    i = s.index(anchor)
    a = s.rindex("<button", 0, i)
    b = s.index("</button>", i) + len("</button>")
    s = s[:a] + """<button style="main_button">
				<placement x="%center_x%" y="%row2a_y%"/>
				<text>About</text>
				<action function="page">m3_about</action>
			</button>""" + s[b:]
    s = sub1(s, "\t</pages>", theme_page() + about_page() + "\t</pages>")
    return s


# ---------------------------------------------------------------- cpio
def newc(name, mode, data, ino):
    f = [ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(name) + 1, 0]
    hdr = b"070701" + b"".join(b"%08X" % x for x in f)
    return cache.pad(hdr + name.encode() + b"\0") + cache.pad(data)


def build(d):
    files = {n: x for n, _, _, x in cache.entries(d)}
    orig = {n[13:-4]: Image.open(io.BytesIO(x)) for n, x in files.items()
            if n.startswith("twres/images/") and n.endswith(".png")}
    neutral = palette(305)["on_surface_variant"]
    replace = {"twres/ui.xml": edit_ui(files["twres/ui.xml"].decode()).encode(),
               "twres/portrait.xml": edit_portrait(files["twres/portrait.xml"].decode()).encode()}
    for n, im in shared_images(orig, neutral).items():
        replace["twres/images/%s.png" % n] = png(im)
    allowed = {"etc/recovery.fstab"} | set(replace)
    add = {}  # name -> (mode, data); dirs first
    add["twres/m3"] = (0o40755, b"")
    add["twres/images/m3"] = (0o40755, b"")
    for n, label, hue in ACCENTS:
        p = palette(hue)
        add["twres/images/m3/" + n] = (0o40755, b"")
        for r, im in accent_images(p, orig).items():
            add["twres/images/m3/%s/%s.png" % (n, r)] = (0o100644, png(im))
        add["twres/images/m3/swatch_%s.png" % n] = (0o100644, png(swatch(tone(hue, 48, 70))))
        add["twres/m3/a_%s.xml" % n] = (0o100644, accent_xml(n, p).encode())
    add["twres/images/m3/swatch_ring.png"] = (0o100644, png(swatch(None, ring=palette(305)["on_surface"])))
    for b in ("dark", "black"):
        add["twres/m3/b_%s.xml" % b] = (0o100644, bg_xml(b).encode())
    add["twres/m3_accent.xml"] = (0o100644, add["twres/m3/a_%s.xml" % DEFAULT_ACCENT][1])
    add["twres/m3_bg.xml"] = (0o100644, add["twres/m3/b_%s.xml" % DEFAULT_BG][1])

    out, ino = b"", max(f[0] for _, f, _, _ in cache.entries(d)) + 1
    for name, f, rawname, data in cache.entries(d):
        if name == "TRAILER!!!":
            for an, (mode, data2) in add.items():
                out += newc(an, mode, data2, ino)
                ino += 1
            hdr = b"070701" + b"".join(b"%08X" % x for x in f)
            out += cache.pad(hdr + rawname)
            break
        if name == "etc/recovery.fstab":
            data = cache.edit_fstab(data.decode()).encode()
        data = replace.pop(name, data)
        f = list(f)
        f[6] = len(data)
        hdr = b"070701" + b"".join(b"%08X" % x for x in f)
        out += cache.pad(hdr + rawname) + cache.pad(data)
    if replace:
        sys.exit("not in ramdisk: %s" % list(replace))
    out += b"\0" * (-len(out) % 512)
    # check: only the intended entries differ
    a = {n: x for n, _, _, x in cache.entries(d)}
    b = {n: x for n, _, _, x in cache.entries(out)}
    changed = sorted(n for n in a if a[n] != b.get(n))
    if set(b) - set(a) != set(add) or not set(changed) <= allowed:
        sys.exit("cpio check failed: %s" % changed)
    return out, add, changed


def main(src, dst, preview=None):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        subprocess.run([sys.executable, str(ROOT / "tools/a3xelte-unpack-bootimg.py"), "-o", str(tmp / "u"), src],
                       check=True, capture_output=True)
        d = gzip.decompress((tmp / "u/ramdisk").read_bytes())
        out, add, changed = build(d)
        if preview:
            pv = pathlib.Path(preview)
            for n, _, _, x in cache.entries(out):
                if n.startswith("twres/") and not n.startswith("twres/fonts") and not n.startswith("twres/languages"):
                    t = pv / n
                    if x or "." in n.split("/")[-1]:
                        t.parent.mkdir(parents=True, exist_ok=True)
                        t.write_bytes(x)
        (tmp / "ramdisk.gz").write_bytes(gzip.compress(out, 9))
        subprocess.run([sys.executable, str(ROOT / "tools/a3xelte-pack-probe.py"), "--ramdisk",
                        str(tmp / "ramdisk.gz"), src, str(tmp / "u/kernel"), dst], check=True)
        print("changed:", ", ".join(changed))
        print("added: %d entries" % len(add))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--preview=")]
    pv = [a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--preview=")]
    if len(args) != 2:
        sys.exit(__doc__)
    main(args[0], args[1], pv[0] if pv else None)
