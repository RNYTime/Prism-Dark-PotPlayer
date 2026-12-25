import argparse
import io
import math
import os
import re
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_REG = r"C:\Windows\Fonts\segoeui.ttf"
FONT_CN = r"C:\Windows\Fonts\msyhbd.ttc"
FONT_CN_REG = r"C:\Windows\Fonts\msyh.ttc"

DEFAULT_DSF_CANDIDATES = [
    r"C:\Program Files\DAUM\PotPlayer\Skins\Default.dsf",
    r"D:\Program Files\PotPlayer\Skins\Default.dsf",
    r"C:\Program Files (x86)\DAUM\PotPlayer\Skins\Default.dsf",
]

# Prism Dark Palette (Sky Blue #00AEEC accent on deep slate dark)
BLUE_MAIN = (0, 174, 236)       # #00AEEC (progress bar, volume & active icons)
BLUE_LIGHT = (44, 196, 250)     # #2CC4FA
BLUE_PRESS = (0, 144, 200)      # #0090C8
TEXT_LIGHT = (241, 242, 243)    # #F1F2F3
TEXT_MENU = (236, 238, 242)     # #ECEEF2
TEXT_SUB = (159, 164, 174)      # #9FA4AE
ICON_NORM = (221, 225, 232)     # #DDE1E8
ICON_DIM = (90, 94, 102)        # #5A5E66
TEXT_DIM = (108, 113, 122)      # #6C717A
TRACK_EMPTY = (62, 66, 76)      # #3E424C
DIVIDER = (52, 55, 64, 255)
CARD_BG = (24, 26, 31, 240)     # #181A1F translucent dark card
CARD_BORDER = (54, 58, 70, 255) # #363A46
MENU_BG = (28, 30, 36, 255)     # #1C1E24
MENU_SEL = (43, 47, 58, 255)    # #2B2F3A
MENU_LINE = (49, 53, 64, 255)   # #313540

RECOLOR_IMAGES = {
    "Main.png",
    "PlayList.png",
    "Slider.png",
    "Window.png",
    "Control.png",
    "TouchMain.png",
    "TouchPlaylist.png",
    "TouchControl.png",
    "BRTool.png",
    "Chat.png",
    "ScrollBarPL.bmp",
    "ScrollBar.bmp",
    "ScrollBarCH_Dark.bmp",
}


def find_default_dsf() -> str:
    for path in DEFAULT_DSF_CANDIDATES:
        if os.path.isfile(path):
            return path
    raise FileNotFoundError(
        "Could not auto-detect PotPlayer's Default.dsf. Pass --default-dsf <path>."
    )


def recolor_image(im: Image.Image, yellow_target=BLUE_MAIN) -> Image.Image:
    orig_mode = im.mode
    rgba = im.convert("RGBA")
    arr = np.array(rgba, dtype=np.float32)
    r, g, b, a = arr[..., 0], arr[..., 1], arr[..., 2], arr[..., 3]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    df = mx - mn

    h = np.zeros_like(mx)
    nz = df > 0
    mr = nz & (mx == r)
    mg = nz & (mx == g) & ~mr
    mb = nz & ~mr & ~mg
    h[mr] = (60.0 * ((g[mr] - b[mr]) / df[mr]) + 360.0) % 360.0
    h[mg] = (60.0 * ((b[mg] - r[mg]) / df[mg]) + 120.0) % 360.0
    h[mb] = (60.0 * ((r[mb] - g[mb]) / df[mb]) + 240.0) % 360.0

    s = np.where(mx == 0, 0.0, df / np.maximum(mx, 1e-6))
    v = mx / 255.0

    out_r, out_g, out_b = r.copy(), g.copy(), b.copy()
    opaque = a > 0

    ym = opaque & (h >= 25.0) & (h <= 72.0) & (s > 0.20) & (v > 0.12)
    if np.any(ym):
        t = np.clip((s[ym] - 0.20) / 0.35, 0.0, 1.0)
        vy = v[ym]
        out_r[ym] = r[ym] + (np.clip(yellow_target[0] * vy, 0, 255) - r[ym]) * t
        out_g[ym] = g[ym] + (np.clip(yellow_target[1] * vy, 0, 255) - g[ym]) * t
        out_b[ym] = b[ym] + (np.clip(yellow_target[2] * vy, 0, 255) - b[ym]) * t

    bm = opaque & (h >= 195.0) & (h <= 240.0) & (s > 0.22) & (v > 0.15)
    if np.any(bm):
        t = np.clip((s[bm] - 0.22) / 0.30, 0.0, 1.0)
        vb = v[bm]
        out_r[bm] = r[bm] + (np.clip(BLUE_MAIN[0] * vb, 0, 255) - r[bm]) * t
        out_g[bm] = g[bm] + (np.clip(BLUE_MAIN[1] * vb, 0, 255) - g[bm]) * t
        out_b[bm] = b[bm] + (np.clip(BLUE_MAIN[2] * vb, 0, 255) - b[bm]) * t

    nm = opaque & (s < 0.12) & (mx >= 12.0) & (mx <= 95.0)
    if np.any(nm):
        hi = mx[nm] >= 20.0
        out_r[nm] = np.clip(r[nm] + np.where(hi, 1.0, 0.0), 0, 255)
        out_g[nm] = np.clip(g[nm] + np.where(hi, 2.0, 1.0), 0, 255)
        out_b[nm] = np.clip(b[nm] + np.where(hi, 6.0, 4.0), 0, 255)

    out = np.stack([out_r, out_g, out_b, a], axis=-1).round().clip(0, 255).astype(np.uint8)
    res = Image.fromarray(out, mode="RGBA")
    return res.convert("RGB") if orig_mode == "RGB" else res


def draw_prism_logo(draw: ImageDraw.ImageDraw, cx, cy, size, color, highlight_color, fill_bg=None):
    """Original geometric cinema-aperture play prism (rounded squircle + faceted play triangle)."""
    half = size / 2.0
    x0, y0, x1, y1 = cx - half, cy - half, cx + half, cy + half
    radius = size * 0.28
    stroke = max(1, round(size * (0.065 if fill_bg is not None else 0.10)))

    if fill_bg is not None:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=fill_bg, outline=color, width=stroke)
        pad = stroke * 1.4
        draw.arc(
            [x0 + pad, y0 + pad, x1 - pad, y1 - pad],
            start=198,
            end=258,
            fill=highlight_color,
            width=max(1, round(stroke * 0.45)),
        )
    else:
        draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, outline=color, width=stroke)

    tri_h = size * 0.44
    tri_w = tri_h * 0.86
    tx = cx + tri_w * 0.08
    top_pt = (tx - tri_w * 0.46, cy - tri_h * 0.50)
    tip_pt = (tx + tri_w * 0.54, cy)
    bot_pt = (tx - tri_w * 0.46, cy + tri_h * 0.50)
    draw.polygon([top_pt, tip_pt, bot_pt], fill=color)
    draw.line([top_pt, tip_pt, bot_pt, top_pt], fill=color, width=max(1, round(tri_h * 0.10)), joint="curve")
    if fill_bg is not None:
        mid_left = (tx - tri_w * 0.46, cy)
        draw.polygon([top_pt, tip_pt, mid_left], fill=highlight_color)
        draw.line([top_pt, tip_pt, mid_left, top_pt], fill=highlight_color, width=max(1, round(tri_h * 0.06)), joint="curve")


def build_brand_button(main: Image.Image, brand_preview_path=None):
    S = 4
    w, h = 89, 30
    states = [
        (None, BLUE_MAIN, TEXT_LIGHT, (185, 190, 198)),
        ((40, 42, 50, 255), BLUE_LIGHT, BLUE_MAIN, BLUE_MAIN),
        ((30, 32, 38, 255), BLUE_PRESS, BLUE_LIGHT, BLUE_PRESS),
        (None, TEXT_DIM, TEXT_DIM, TEXT_DIM),
    ]
    font = ImageFont.truetype(FONT_REG, round(12.2 * S))
    font_active = ImageFont.truetype(FONT_BOLD, round(11.6 * S))

    for i, (bg, icon_col, txt_col, chv_col) in enumerate(states):
        x0 = i * 89
        main.paste(Image.new("RGBA", (w, h), (0, 0, 0, 0)), (x0, 43))
        canvas = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        if bg is not None:
            d.rectangle([0, 0, 86 * S, h * S - 1], fill=bg)
        draw_prism_logo(d, 16.5 * S, 15.0 * S, 15.0 * S, (*icon_col, 255), (*BLUE_LIGHT, 255), fill_bg=None)
        d.text((29.0 * S, 15.0 * S), "Prism", font=font_active if i in (1, 2) else font, fill=(*txt_col, 255), anchor="lm")
        cx, cy = 76 * S, 15 * S
        d.line(
            [(cx - 3.2 * S, cy - 1.5 * S), (cx, cy + 1.8 * S), (cx + 3.2 * S, cy - 1.5 * S)],
            fill=(*chv_col, 255),
            width=max(1, round(1.25 * S)),
            joint="curve",
        )
        tile = canvas.resize((w, h), Image.Resampling.LANCZOS)
        ImageDraw.Draw(tile).line([(87, 0), (87, h - 1)], fill=DIVIDER, width=1)
        main.paste(tile, (x0, 43), tile)

    if brand_preview_path:
        crop = main.crop((0, 43, 356, 73))
        bg_prev = Image.new("RGBA", (356, 30), (20, 21, 24, 255))
        bg_prev.alpha_composite(crop, (0, 0))
        bg_prev.resize((356 * 3, 30 * 3), Image.NEAREST).convert("RGB").save(brand_preview_path)


def customize_main_menu_sprites(main: Image.Image):
    """Repaint CustomPopupMenuDef / Alt frames, check/radio icons, and color swatches at (770..792, 280..286)."""
    d = ImageDraw.Draw(main)
    S = 4

    swatches = [
        (770, 280, (*TEXT_MENU, 255)),  # (771, 281) TextColor #ECEEF2
        (774, 280, (*BLUE_MAIN, 255)),  # (775, 281) SelTextColor #00AEEC
        (778, 280, MENU_SEL),           # (779, 281) SelColor hover fill #2B2F3A
        (782, 280, (*TEXT_DIM, 255)),   # (783, 281) DimTextColor #6C717A
        (786, 280, MENU_LINE),          # (787, 281) LineColor #313540
    ]
    for sx, sy, col in swatches:
        d.rectangle([sx, sy, sx + 2, sy + 2], fill=col)

    for fy in (307, 341):
        d.rectangle([689, fy, 689 + 55, fy + 23], fill=MENU_BG, outline=CARD_BORDER, width=1)

    for cy0 in (313, 347):
        main.paste(Image.new("RGBA", (14, 14), (0, 0, 0, 0)), (644, cy0))
        canvas = Image.new("RGBA", (14 * S, 14 * S), (0, 0, 0, 0))
        cd = ImageDraw.Draw(canvas)
        cd.rounded_rectangle([1 * S, 1 * S, 13 * S, 13 * S], radius=3 * S, fill=(*BLUE_MAIN, 255))
        cd.line(
            [(3.6 * S, 7.2 * S), (6.0 * S, 9.8 * S), (10.5 * S, 4.4 * S)],
            fill=(255, 255, 255, 255),
            width=round(1.8 * S),
            joint="curve",
        )
        main.paste(canvas.resize((14, 14), Image.Resampling.LANCZOS), (644, cy0))

    for ry0 in (313, 347):
        main.paste(Image.new("RGBA", (12, 12), (0, 0, 0, 0)), (667, ry0))
        canvas = Image.new("RGBA", (12 * S, 12 * S), (0, 0, 0, 0))
        rd = ImageDraw.Draw(canvas)
        rd.ellipse([1 * S, 1 * S, 11 * S, 11 * S], outline=(*BLUE_MAIN, 200), width=round(1.2 * S))
        rd.ellipse([3.2 * S, 3.2 * S, 8.8 * S, 8.8 * S], fill=(*BLUE_MAIN, 255))
        main.paste(canvas.resize((12, 12), Image.Resampling.LANCZOS), (667, ry0))


def draw_slider_bar(img: Image.Image, x, y, w, h, rgba, top_hi_rgba=None):
    img.paste(Image.new("RGBA", (w, h), (0, 0, 0, 0)), (x, y))
    d = ImageDraw.Draw(img)
    y_top = y + (h - 4) // 2
    y_bot = y_top + 3
    d.rectangle([x, y_top, x + w - 1, y_bot], fill=rgba)
    if top_hi_rgba is not None:
        d.line([(x, y_top), (x + w - 1, y_top)], fill=top_hi_rgba, width=1)


def draw_vert_slider_bar(img: Image.Image, x, y, w, h, rgba, bar_w=3, hi_rgba=None):
    img.paste(Image.new("RGBA", (w, h), (0, 0, 0, 0)), (x, y))
    d = ImageDraw.Draw(img)
    x_left = x + (w - bar_w) // 2
    x_right = x_left + bar_w - 1
    d.rectangle([x_left, y, x_right, y + h - 1], fill=rgba)
    if hi_rgba is not None:
        d.line([(x_left, y), (x_left, y + h - 1)], fill=hi_rgba, width=1)


def build_thumbs_main(main: Image.Image, start_x, y, is_volume=False):
    S = 4
    w, h = 10, 10
    if is_volume:
        specs = [
            (4.0, (255, 255, 255), 1.8, BLUE_MAIN),
            (4.6, BLUE_LIGHT, 2.0, (255, 255, 255)),
            (4.3, BLUE_PRESS, 1.8, (255, 255, 255)),
            (3.8, TEXT_DIM, 1.5, (140, 145, 154)),
        ]
    else:
        specs = [
            (4.2, BLUE_MAIN, 1.8, (255, 255, 255)),
            (4.7, BLUE_LIGHT, 2.1, (255, 255, 255)),
            (4.4, BLUE_PRESS, 1.9, (255, 255, 255)),
            (3.8, TEXT_DIM, 1.5, (140, 145, 154)),
        ]
    for i, (orad, ocol, irad, icol) in enumerate(specs):
        x0 = start_x + i * 11
        main.paste(Image.new("RGBA", (w, h), (0, 0, 0, 0)), (x0, y))
        canvas = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        cx, cy = (w * S) / 2.0, (h * S) / 2.0
        d.ellipse([cx - orad * S, cy - orad * S, cx + orad * S, cy + orad * S], fill=(*ocol, 255))
        d.ellipse([cx - irad * S, cy - irad * S, cx + irad * S, cy + irad * S], fill=(*icol, 255))
        main.paste(canvas.resize((w, h), Image.Resampling.LANCZOS), (x0, y))


def draw_icon_play(d, cx, cy, col, S):
    h = 15.0 * S
    w = 13.0 * S
    ox = cx + 1.0 * S
    pts = [(ox - w * 0.45, cy - h * 0.50), (ox + w * 0.55, cy), (ox - w * 0.45, cy + h * 0.50)]
    d.polygon(pts, fill=col)
    d.line(pts + [pts[0]], fill=col, width=round(1.8 * S), joint="curve")


def draw_icon_pause(d, cx, cy, col, S):
    bh = 15.0 * S
    bw = 3.6 * S
    gap = 4.6 * S
    d.rounded_rectangle([cx - gap / 2 - bw, cy - bh / 2, cx - gap / 2, cy + bh / 2], radius=1.2 * S, fill=col)
    d.rounded_rectangle([cx + gap / 2, cy - bh / 2, cx + gap / 2 + bw, cy + bh / 2], radius=1.2 * S, fill=col)


def draw_icon_next(d, cx, cy, col, S):
    h = 12.6 * S
    w = 9.5 * S
    tx = cx - 1.6 * S
    pts = [(tx - w * 0.50, cy - h * 0.50), (tx + w * 0.55, cy), (tx - w * 0.50, cy + h * 0.50)]
    d.polygon(pts, fill=col)
    d.line(pts + [pts[0]], fill=col, width=round(1.3 * S), joint="curve")
    bx = cx + 5.2 * S
    d.rounded_rectangle([bx - 1.2 * S, cy - h * 0.52, bx + 1.2 * S, cy + h * 0.52], radius=0.9 * S, fill=col)


def draw_icon_prev(d, cx, cy, col, S):
    h = 12.6 * S
    w = 9.5 * S
    bx = cx - 5.2 * S
    d.rounded_rectangle([bx - 1.2 * S, cy - h * 0.52, bx + 1.2 * S, cy + h * 0.52], radius=0.9 * S, fill=col)
    tx = cx + 1.6 * S
    pts = [(tx + w * 0.50, cy - h * 0.50), (tx - w * 0.55, cy), (tx + w * 0.50, cy + h * 0.50)]
    d.polygon(pts, fill=col)
    d.line(pts + [pts[0]], fill=col, width=round(1.3 * S), joint="curve")


def draw_icon_speaker(d, cx, cy, col, S):
    pts = [
        (cx - 7.5 * S, cy - 2.8 * S),
        (cx - 3.8 * S, cy - 2.8 * S),
        (cx + 0.6 * S, cy - 6.6 * S),
        (cx + 0.6 * S, cy + 6.6 * S),
        (cx - 3.8 * S, cy + 2.8 * S),
        (cx - 7.5 * S, cy + 2.8 * S),
    ]
    d.polygon(pts, fill=col)
    d.line(pts + [pts[0]], fill=col, width=round(0.8 * S), joint="curve")
    sw = round(1.65 * S)
    d.arc([cx - 2.6 * S, cy - 4.2 * S, cx + 4.4 * S, cy + 4.2 * S], start=-52, end=52, fill=col, width=sw)
    d.arc([cx - 2.6 * S, cy - 7.4 * S, cx + 8.0 * S, cy + 7.4 * S], start=-50, end=50, fill=col, width=sw)


def draw_icon_gear(d, cx, cy, col, S):
    outer_r = 8.0 * S
    inner_r = 6.0 * S
    teeth = 6
    pts = []
    for i in range(teeth * 2):
        base = i * (360.0 / (teeth * 2)) - 90.0
        rad = outer_r if (i % 2 == 0) else inner_r
        half_ang = 12.5 if (i % 2 == 0) else 15.0
        for off in (-half_ang, half_ang):
            a = math.radians(base + off)
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    d.polygon(pts, fill=col)
    hr = 2.9 * S
    d.ellipse([cx - hr, cy - hr, cx + hr, cy + hr], fill=(0, 0, 0, 0))


def draw_icon_pip(d, cx, cy, col, S):
    sw = round(1.65 * S)
    d.rounded_rectangle([cx - 8.2 * S, cy - 6.3 * S, cx + 8.2 * S, cy + 6.3 * S], radius=1.8 * S, outline=col, width=sw)
    d.rounded_rectangle([cx + 1.0 * S, cy + 0.5 * S, cx + 6.2 * S, cy + 4.4 * S], radius=0.9 * S, fill=col)


def draw_icon_wide(d, cx, cy, col, S):
    sw = round(1.65 * S)
    d.rounded_rectangle([cx - 8.6 * S, cy - 6.0 * S, cx + 8.6 * S, cy + 6.0 * S], radius=1.8 * S, outline=col, width=sw)
    aw = round(1.5 * S)
    d.line([(cx - 2.3 * S, cy - 2.7 * S), (cx - 4.9 * S, cy), (cx - 2.3 * S, cy + 2.7 * S)], fill=col, width=aw, joint="curve")
    d.line([(cx + 2.3 * S, cy - 2.7 * S), (cx + 4.9 * S, cy), (cx + 2.3 * S, cy + 2.7 * S)], fill=col, width=aw, joint="curve")


def draw_icon_fullscreen(d, cx, cy, col, S):
    sw = round(1.85 * S)
    lx, rx = cx - 7.4 * S, cx + 7.4 * S
    ty, by = cy - 6.4 * S, cy + 6.4 * S
    arm = 4.2 * S
    d.line([(lx, ty + arm), (lx, ty), (lx + arm, ty)], fill=col, width=sw, joint="curve")
    d.line([(rx - arm, ty), (rx, ty), (rx, ty + arm)], fill=col, width=sw, joint="curve")
    d.line([(lx, by - arm), (lx, by), (lx + arm, by)], fill=col, width=sw, joint="curve")
    d.line([(rx - arm, by), (rx, by), (rx, by - arm)], fill=col, width=sw, joint="curve")
    d.rounded_rectangle([cx - 2.8 * S, cy - 2.3 * S, cx + 2.8 * S, cy + 2.3 * S], radius=0.8 * S, fill=col)


def draw_card(sheet: Image.Image, x, y, w, h, radius=6, S=4):
    canvas = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=radius * S, fill=CARD_BG, outline=CARD_BORDER, width=S)
    sheet.paste(canvas.resize((w, h), Image.Resampling.LANCZOS), (x, y))


def draw_pill_badge(w, h, bg_rgba, text, font_path=FONT_CN, font_size=10.0, text_rgba=(255, 255, 255, 255), S=4):
    canvas = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle([0, 0, w * S - 1, h * S - 1], radius=(h * S) / 2.0, fill=bg_rgba)
    f = ImageFont.truetype(font_path, round(font_size * S))
    d.text(((w * S) / 2.0, (h * S) / 2.0 - 0.5 * S), text, font=f, fill=text_rgba, anchor="mm")
    return canvas.resize((w, h), Image.Resampling.LANCZOS)


def build_prismbar() -> Image.Image:
    W, H = 800, 810
    S = 4
    sheet = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheet)

    # Color swatches
    sd.rectangle([580, 0, 584, 8], fill=(*TEXT_LIGHT, 255))   # (582, 4) bright white text
    sd.rectangle([584, 0, 588, 8], fill=(*TEXT_SUB, 255))     # (586, 4) muted gray text
    sd.rectangle([588, 0, 592, 8], fill=(*BLUE_MAIN, 255))    # (590, 4) Sky Blue hover/active
    sd.rectangle([592, 0, 596, 8], fill=(*BLUE_LIGHT, 255))   # (594, 4) Light Blue accent
    sd.rectangle([596, 0, 600, 8], fill=(255, 255, 255, 255)) # (598, 4) pure white
    sd.rectangle([600, 0, 604, 8], fill=(*TEXT_DIM, 255))     # (602, 4) dim gray text

    # Progress Row Normal (0, 0, 200x18)
    sd.rectangle([0, 0, 199, 17], fill=(20, 21, 24, 255))
    sd.line([(0, 0), (199, 0)], fill=(38, 40, 47, 255), width=1)

    # Progress Row OSC Overlay (200, 0, 200x18)
    for row in range(18):
        a = int(round(122.0 * row / 17.0))
        sd.line([(200, row), (399, row)], fill=(0, 0, 0, a), width=1)

    # Control Row Normal (0, 20, 200x42)
    sd.rectangle([0, 20, 199, 61], fill=(20, 21, 24, 255))

    # Control Row OSC Overlay (200, 20, 200x42)
    for row in range(42):
        a = int(round(122.0 + (218.0 - 122.0) * row / 41.0))
        sd.line([(200, 20 + row), (399, 20 + row)], fill=(0, 0, 0, a), width=1)

    # Horizontal Progress bar tracks (w=120, h=14) - opaque #00AEEC / #3F434D / #7E838F
    draw_slider_bar(sheet, 0, 70, 120, 14, (*BLUE_MAIN, 255), (*BLUE_LIGHT, 255))
    draw_slider_bar(sheet, 0, 86, 120, 14, (63, 67, 77, 255))
    draw_slider_bar(sheet, 0, 102, 120, 14, (126, 131, 143, 255))

    # Timebar thumb (130, 70, 4 x 14x14)
    time_thumb_specs = [
        (4.8, BLUE_MAIN, 2.0, (255, 255, 255)),
        (6.0, BLUE_LIGHT, 2.4, (255, 255, 255)),
        (5.4, BLUE_PRESS, 2.1, (255, 255, 255)),
        (4.2, ICON_DIM, 1.6, (150, 155, 165)),
    ]
    for i, (orad, ocol, irad, icol) in enumerate(time_thumb_specs):
        canvas = Image.new("RGBA", (14 * S, 14 * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        cx, cy = 7 * S, 7 * S
        d.ellipse([cx - orad * S, cy - orad * S, cx + orad * S, cy + orad * S], fill=(*ocol, 255))
        d.ellipse([cx - irad * S, cy - irad * S, cx + irad * S, cy + irad * S], fill=(*icol, 255))
        sheet.paste(canvas.resize((14, 14), Image.Resampling.LANCZOS), (130 + i * 14, 70))

    # Chapter/bookmark/repeat ticks at (200..260, 70, h=14)
    for ox, col in [
        (200, (*BLUE_LIGHT, 230)),
        (210, (*BLUE_LIGHT, 230)),
        (222, (255, 255, 255, 200)),
        (234, (255, 255, 255, 180)),
        (246, (255, 255, 255, 120)),
    ]:
        sd.rectangle([ox + 2, 74, ox + 3, 79], fill=col)

    # Legacy horizontal volume slider tracks
    draw_slider_bar(sheet, 0, 120, 56, 14, (*BLUE_MAIN, 255), (*BLUE_LIGHT, 255))
    draw_slider_bar(sheet, 0, 136, 56, 14, (63, 67, 77, 255))

    vol_thumb_specs = [
        (4.2, (255, 255, 255), 1.7, BLUE_MAIN),
        (5.0, BLUE_LIGHT, 2.1, (255, 255, 255)),
        (4.6, BLUE_PRESS, 1.9, (255, 255, 255)),
        (3.8, ICON_DIM, 1.5, (150, 155, 165)),
    ]
    for i, (orad, ocol, irad, icol) in enumerate(vol_thumb_specs):
        canvas = Image.new("RGBA", (12 * S, 14 * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        cx, cy = 6 * S, 7 * S
        d.ellipse([cx - orad * S, cy - orad * S, cx + orad * S, cy + orad * S], fill=(*ocol, 255))
        d.ellipse([cx - irad * S, cy - irad * S, cx + irad * S, cy + irad * S], fill=(*icol, 255))
        sheet.paste(canvas.resize((12, 14), Image.Resampling.LANCZOS), (130 + i * 12, 90))

    # Flat vector icon rows (4 states horizontally)
    state_colors = [
        (*ICON_NORM, 255),
        (*BLUE_MAIN, 255),
        (*BLUE_PRESS, 255),
        (*ICON_DIM, 255),
    ]

    def paint_icon_row(start_x, start_y, w, h, fn):
        for i, col in enumerate(state_colors):
            canvas = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
            d = ImageDraw.Draw(canvas)
            fn(d, (w * S) / 2.0, (h * S) / 2.0, col, S)
            sheet.paste(canvas.resize((w, h), Image.Resampling.LANCZOS), (start_x + i * w, start_y))

    paint_icon_row(0, 156, 34, 36, draw_icon_play)
    paint_icon_row(0, 194, 34, 36, draw_icon_pause)
    paint_icon_row(0, 232, 32, 36, draw_icon_next)
    paint_icon_row(0, 270, 28, 36, draw_icon_speaker)
    paint_icon_row(0, 308, 32, 36, draw_icon_gear)

    paint_icon_row(200, 156, 32, 36, draw_icon_pip)
    paint_icon_row(200, 194, 32, 36, draw_icon_wide)
    paint_icon_row(200, 232, 32, 36, draw_icon_fullscreen)
    paint_icon_row(400, 156, 32, 36, draw_icon_prev)

    # Pill frame sprite (400, 200, 44x18 x 4 horizontal)
    pill_specs = [
        ((38, 41, 49, 210), (69, 74, 88, 255)),
        ((0, 174, 236, 42), (*BLUE_MAIN, 255)),
        ((0, 144, 200, 62), (*BLUE_PRESS, 255)),
        ((32, 35, 42, 180), (54, 58, 70, 200)),
    ]
    for i, (fill_c, out_c) in enumerate(pill_specs):
        canvas = Image.new("RGBA", (44 * S, 18 * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        d.rounded_rectangle([0, 0, 44 * S - 1, 18 * S - 1], radius=4 * S, fill=fill_c, outline=out_c, width=S)
        sheet.paste(canvas.resize((44, 18), Image.Resampling.LANCZOS), (400 + i * 44, 200))

    # Clean CJK text buttons: 倍速, 字幕, 画质 (42x36 x 4 states)
    f_btn_cn = ImageFont.truetype(FONT_CN_REG, round(13.0 * S))
    f_btn_cn_b = ImageFont.truetype(FONT_CN, round(13.0 * S))

    def paint_text_row(start_x, start_y, w, h, label):
        for i, col in enumerate(state_colors):
            canvas = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
            d = ImageDraw.Draw(canvas)
            f_use = f_btn_cn_b if i in (1, 2) else f_btn_cn
            d.text(((w * S) / 2.0, (h * S) / 2.0 - 0.5 * S), label, font=f_use, fill=col, anchor="mm")
            sheet.paste(canvas.resize((w, h), Image.Resampling.LANCZOS), (start_x + i * w, start_y))

    paint_text_row(200, 270, 42, 36, "倍速")
    paint_text_row(200, 308, 42, 36, "字幕")
    paint_text_row(400, 270, 42, 36, "画质")

    # Vertical Volume Slider tracks (610, 10 filled; 626, 10 empty; 14x90 opaque)
    draw_vert_slider_bar(sheet, 610, 10, 14, 90, (*BLUE_MAIN, 255), bar_w=4, hi_rgba=(*BLUE_LIGHT, 255))
    draw_vert_slider_bar(sheet, 626, 10, 14, 90, (232, 234, 238, 255), bar_w=4)

    vvol_specs = [
        (5.4, BLUE_MAIN),
        (6.2, BLUE_LIGHT),
        (5.8, BLUE_PRESS),
        (4.8, ICON_DIM),
    ]
    for i, (rad, col) in enumerate(vvol_specs):
        canvas = Image.new("RGBA", (14 * S, 14 * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        cx, cy = 7 * S, 7 * S
        d.ellipse([cx - rad * S, cy - rad * S, cx + rad * S, cy + rad * S], fill=(*col, 255))
        sheet.paste(canvas.resize((14, 14), Image.Resampling.LANCZOS), (610 + i * 14, 110))

    # Vertical Speed Slider tracks (650, 10 filled; 666, 10 empty; 14x120 opaque)
    draw_vert_slider_bar(sheet, 650, 10, 14, 120, (*BLUE_MAIN, 255), bar_w=4, hi_rgba=(*BLUE_LIGHT, 255))
    draw_vert_slider_bar(sheet, 666, 10, 14, 120, (78, 83, 95, 255), bar_w=4)

    vspd_specs = [
        (4.8, BLUE_MAIN, 2.0, (255, 255, 255)),
        (5.5, BLUE_LIGHT, 2.3, (255, 255, 255)),
        (5.1, BLUE_PRESS, 2.1, (255, 255, 255)),
        (4.4, ICON_DIM, 1.7, (150, 155, 165)),
    ]
    for i, (orad, ocol, irad, icol) in enumerate(vspd_specs):
        canvas = Image.new("RGBA", (12 * S, 12 * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        cx, cy = 6 * S, 6 * S
        d.ellipse([cx - orad * S, cy - orad * S, cx + orad * S, cy + orad * S], fill=(*ocol, 255))
        d.ellipse([cx - irad * S, cy - irad * S, cx + irad * S, cy + irad * S], fill=(*icol, 255))
        sheet.paste(canvas.resize((12, 12), Image.Resampling.LANCZOS), (610 + i * 12, 130))

    # Blue HDR pill badge (610, 154, 36x16)
    hdr_pill = draw_pill_badge(36, 16, (*BLUE_MAIN, 255), "HDR", font_path=FONT_BOLD, font_size=9.5, S=S)
    sheet.paste(hdr_pill, (610, 154), hdr_pill)

    # === 5 Prism Dark Floating Popup Cards (y=368..596) ===
    # 1. Volume Card (0, 368, 38x132)
    draw_card(sheet, 0, 368, 38, 132, radius=6, S=S)

    # 2. Speed Card (46, 368, 90x196)
    draw_card(sheet, 46, 368, 90, 196, radius=6, S=S)
    sc_overlay = Image.new("RGBA", (90 * S, 196 * S), (0, 0, 0, 0))
    scd = ImageDraw.Draw(sc_overlay)
    f_spd = ImageFont.truetype(FONT_REG, round(11.0 * S))
    f_spd_b = ImageFont.truetype(FONT_BOLD, round(11.0 * S))
    for val, lbl, is_norm in [
        (2000, "2.0x", False),
        (1500, "1.5x", False),
        (1250, "1.25x", False),
        (1000, "1.0x", True),
        (750, "0.75x", False),
        (500, "0.5x", False),
    ]:
        ty = 148.0 - (val - 500.0) / 1500.0 * 108.0
        col = (*BLUE_MAIN, 255) if is_norm else (*TEXT_LIGHT, 235)
        scd.line(
            [(33 * S, ty * S), (39 * S, ty * S)],
            fill=(*BLUE_MAIN, 210) if is_norm else (110, 115, 128, 190),
            width=S,
        )
        scd.text((44 * S, ty * S - 0.5 * S), lbl, font=f_spd_b if is_norm else f_spd, fill=col, anchor="lm")
    scd.line([(10 * S, 158 * S), (80 * S, 158 * S)], fill=MENU_LINE, width=S)
    sheet.alpha_composite(sc_overlay.resize((90, 196), Image.Resampling.LANCZOS), (46, 368))

    # 3. Quality Card (146, 368, 204x228) - video/quality items + inline ratio chips
    draw_card(sheet, 146, 368, 204, 228, radius=6, S=S)
    src_pill = draw_pill_badge(40, 18, (*BLUE_MAIN, 255), "原画", font_path=FONT_CN, font_size=10.0, S=S)
    sheet.alpha_composite(src_pill, (146 + 154, 368 + 11))
    sd.line([(146 + 10, 368 + 40), (146 + 194, 368 + 40)], fill=MENU_LINE, width=1)
    sd.line([(146 + 10, 368 + 166), (146 + 194, 368 + 166)], fill=MENU_LINE, width=1)

    # 4. Compact Subtitle Card (360, 368, 160x184)
    draw_card(sheet, 360, 368, 160, 184, radius=6, S=S)

    # 5. Quick Settings Card (530, 368, 204x184) - holds live DD+ / 2.0 audio info
    draw_card(sheet, 530, 368, 204, 184, radius=6, S=S)

    # Exact 1:1 4-state horizontal row button sprites (avoids PotPlayer Alignment='5' clipping)
    row_specs = [
        ((0, 0, 0, 0), (0, 0, 0, 0)),
        ((48, 52, 63, 235), (64, 69, 82, 200)),
        ((0, 174, 236, 56), (*BLUE_MAIN, 180)),
        ((0, 0, 0, 0), (0, 0, 0, 0)),
    ]

    def paint_row_btn_sprite(start_x, start_y, bw, bh):
        for i, (fill_c, out_c) in enumerate(row_specs):
            if fill_c[3] == 0:
                continue
            canvas = Image.new("RGBA", (bw * S, bh * S), (0, 0, 0, 0))
            d = ImageDraw.Draw(canvas)
            d.rounded_rectangle([0, 0, bw * S - 1, bh * S - 1], radius=4 * S, fill=fill_c, outline=out_c, width=S)
            sheet.paste(canvas.resize((bw, bh), Image.Resampling.LANCZOS), (start_x + i * bw, start_y))

    paint_row_btn_sprite(0, 640, 188, 26)   # Quality / Settings card row (752x26)
    paint_row_btn_sprite(0, 676, 144, 26)   # Subtitle card row (576x26)
    paint_row_btn_sprite(0, 712, 142, 28)   # Quality card header (568x28)

    mini_specs = [
        ((40, 43, 52, 255), (69, 74, 88, 255)),
        ((0, 174, 236, 48), (*BLUE_MAIN, 255)),
        ((0, 144, 200, 72), (*BLUE_LIGHT, 255)),
        ((30, 32, 38, 180), (54, 58, 70, 200)),
    ]

    def paint_chip_sprite(start_x, start_y, cw, ch):
        for i, (fill_c, out_c) in enumerate(mini_specs):
            canvas = Image.new("RGBA", (cw * S, ch * S), (0, 0, 0, 0))
            d = ImageDraw.Draw(canvas)
            d.rounded_rectangle([0, 0, cw * S - 1, ch * S - 1], radius=4 * S, fill=fill_c, outline=out_c, width=S)
            sheet.paste(canvas.resize((cw, ch), Image.Resampling.LANCZOS), (start_x + i * cw, start_y))

    paint_chip_sprite(580, 676, 26, 22)     # Speed mini buttons (104x22)
    paint_chip_sprite(0, 752, 42, 22)       # Ratio chips: 源, 4:3 (168x22)
    paint_chip_sprite(180, 752, 46, 22)     # Ratio chips: 16:9, 2.35 (184x22)
    paint_row_btn_sprite(0, 780, 188, 22)   # Compact ratio header row (752x22)

    return sheet


def build_bottom_video_xml() -> bytes:
    xml = """\t\t\t<Static Align='Bottom' Height='42' LeftMargin='10' RightMargin='10' TopMargin='0' BottomMargin='0' Image='PrismBar.png' AlphaMode='1' ImageLeft='0' ImageTop='20' ImageWidth='200' ImageHeight='42' AltImageLeft='200' AltImageTop='20' >
\t\t\t\t<Layout Align='Left' Width='6' />
\t\t\t\t<Button Align='Left' Tooltip='上一集 (右键后退5秒)' CmdID='ID_PROCESS_PREV' AltCmdID='ID_PLAYBACK_5SEC_BACK' AutoEnable='1' Image='PrismBar.png' Width='32' Height='36' ImageLeft='400' ImageTop='156' ImageWidth='32' ImageHeight='36' Alignment='5' />
\t\t\t\t<Button Align='Left' Tooltip='$CMD_MEDIA_PLAY' CmdID='CMD_MEDIA_PLAY' Image='PrismBar.png' Width='34' Height='36' ImageLeft='0' ImageTop='156' ImageWidth='34' ImageHeight='36' Alignment='5' />
\t\t\t\t<Button Align='Left' Tooltip='$CMD_MEDIA_PAUSE' CmdID='CMD_MEDIA_PAUSE' Image='PrismBar.png' Width='34' Height='36' ImageLeft='0' ImageTop='194' ImageWidth='34' ImageHeight='36' Alignment='5' />
\t\t\t\t<Button Align='Left' Tooltip='下一集 (右键前进5秒)' CmdID='ID_PROCESS_NEXT' AltCmdID='ID_PLAYBACK_5SEC_FORW' AutoEnable='1' Image='PrismBar.png' Width='32' Height='36' ImageLeft='0' ImageTop='232' ImageWidth='32' ImageHeight='36' Alignment='5' />

\t\t\t\t<Layout Align='Left' Width='8' />
\t\t\t\t<Label Align='Left' CmdID='CMD_CURRENTTIME_MESSAGE' Image='PrismBar.png' ColorX='582' ColorY='4' Width='46' AutoSize='1' FontName='Segoe UI' FontSize='12' VertAlignment='1' OffsetTop='0' Cursor='HAND' Enabled='1' />
\t\t\t\t<Layout Align='Left' Width='4' />
\t\t\t\t<Label Align='Left' CmdID='' Image='PrismBar.png' ColorX='586' ColorY='4' Width='8' AutoSize='1' FontName='Segoe UI' FontSize='12' Text='/' VertAlignment='1' OffsetTop='0' />
\t\t\t\t<Layout Align='Left' Width='4' />
\t\t\t\t<Label Align='Left' CmdID='CMD_TOTALTIME_MESSAGE' Image='PrismBar.png' ColorX='586' ColorY='4' Width='46' AutoSize='1' FontName='Segoe UI' FontSize='12' VertAlignment='1' OffsetTop='0' />

\t\t\t\t<Layout Align='Left' CmdID='CMD_DOWNLOAD_RATE_MESSAGE' Width='10' VisParentMinWidth='680' />
\t\t\t\t<Label Align='Left' CmdID='CMD_DOWNLOAD_RATE_MESSAGE' Image='PrismBar.png' ColorX='586' ColorY='4' Width='5' AutoSize='1' FontName='Segoe UI' FontSize='11' VertAlignment='1' VisParentMinWidth='680' />

\t\t\t\t<Layout Align='Right' Width='8' />
\t\t\t\t<Button Align='Right' Tooltip='全屏' CmdID='CMD_FULL_WINDOW' Image='PrismBar.png' Width='32' Height='36' ImageLeft='200' ImageTop='232' ImageWidth='32' ImageHeight='36' Alignment='5' />
\t\t\t\t<Layout Align='Right' Width='2' />
\t\t\t\t<Button Align='Right' Tooltip='展开/收起侧边栏' CmdID='CMD_ATTACH_WINDOW_OPEN' Image='PrismBar.png' Width='32' Height='36' ImageLeft='200' ImageTop='194' ImageWidth='32' ImageHeight='36' Alignment='5' VisMinLeft='260' />
\t\t\t\t<Button Align='Right' Tooltip='展开/收起侧边栏' CmdID='CMD_ATTACH_WINDOW_CLOSE' Image='PrismBar.png' Width='32' Height='36' ImageLeft='200' ImageTop='194' ImageWidth='32' ImageHeight='36' Alignment='5' VisMinLeft='260' />
\t\t\t\t<Layout Align='Right' Width='2' VisMinLeft='300' />
\t\t\t\t<Button Align='Right' Tooltip='小窗置顶切换' CmdID='ID_ETC_NEXTONTOP' Image='PrismBar.png' Width='32' Height='36' ImageLeft='200' ImageTop='156' ImageWidth='32' ImageHeight='36' Alignment='5' VisMinLeft='300' />
\t\t\t\t<Layout Align='Right' Width='2' VisMinLeft='340' />
\t\t\t\t<Button Align='Right' Tooltip='快捷设置 (右键主菜单)' CmdID='CMD_POPUP_WINDOW' AltCmdID='CMD_MAIN_MENU' PopupTag='34000' PopupPos='34000' PopupAlign='1' PopupMarginX='-86' PopupMarginY='-244' Image='PrismBar.png' Width='32' Height='36' ImageLeft='0' ImageTop='308' ImageWidth='32' ImageHeight='36' Alignment='5' VisMinLeft='340' />
\t\t\t\t<Layout Align='Right' Width='2' VisMinLeft='370' />
\t\t\t\t<Button Align='Right' Tooltip='音量滑块 (右键静音)' CmdID='CMD_POPUP_WINDOW' AltCmdID='ID_AUDIO_MUTE' PopupTag='31000' PopupPos='31000' PopupAlign='1' PopupMarginX='-5' PopupMarginY='-192' Image='PrismBar.png' Width='28' Height='36' ImageLeft='0' ImageTop='270' ImageWidth='28' ImageHeight='36' Alignment='5' VisMinLeft='370' />
\t\t\t\t<Layout Align='Right' Width='2' VisMinLeft='410' />
\t\t\t\t<Button Align='Right' Tooltip='字幕菜单 (右键直接选轨)' CmdID='CMD_POPUP_WINDOW' AltCmdID='CMD_POPUPMENU_CAPTION_LANG' PopupTag='36000' PopupPos='36000' PopupAlign='1' PopupMarginX='-59' PopupMarginY='-244' Image='PrismBar.png' Width='42' Height='36' ImageLeft='200' ImageTop='308' ImageWidth='42' ImageHeight='36' Alignment='5' VisMinLeft='410' />
\t\t\t\t<Layout Align='Right' Width='2' VisMinLeft='450' />
\t\t\t\t<Button Align='Right' Tooltip='播放倍速 (右键恢复 1.0x)' CmdID='CMD_POPUP_WINDOW' AltCmdID='ID_PLAY_SPEED_NORMAL' PopupTag='32000' PopupPos='32000' PopupAlign='1' PopupMarginX='-24' PopupMarginY='-256' Image='PrismBar.png' Width='42' Height='36' ImageLeft='200' ImageTop='270' ImageWidth='42' ImageHeight='36' Alignment='5' VisMinLeft='450' />
\t\t\t\t<Layout Align='Right' Width='2' VisMinLeft='495' />
\t\t\t\t<Button Align='Right' Tooltip='画质设置 (右键详细属性)' CmdID='CMD_POPUP_WINDOW' AltCmdID='ID_PLAYINFO_WINDOW' PopupTag='33000' PopupPos='33000' PopupAlign='1' PopupMarginX='-81' PopupMarginY='-288' Image='PrismBar.png' Width='42' Height='36' ImageLeft='400' ImageTop='270' ImageWidth='42' ImageHeight='36' Alignment='5' VisMinLeft='495' />
\t\t\t</Static>

\t\t\t<Static Align='Bottom' Height='18' LeftMargin='10' RightMargin='10' TopMargin='0' BottomMargin='0' Image='PrismBar.png' AlphaMode='1' ImageLeft='0' ImageTop='0' ImageWidth='200' ImageHeight='18' AltImageLeft='200' AltImageTop='0' >
\t\t\t\t<Layout Align='Left' Width='10' />
\t\t\t\t<Layout Align='Right' Width='10' />
\t\t\t\t<Slider Align='Client' CmdID='CMD_TIMEBAR_CTRL' Alignment='1' ImageWidth='120' ImageHeight='14' ThumbWidth='14' ThumbHeight='14' ImageLeft='0' ImageTop='70' BackImageLeft='0' BackImageTop='86' AltImageLeft='0' AltImageTop='102' ThumbImageLeft='130' ThumbImageTop='70' LeftMargin='8' RightMargin='8' RepeatAImageLeft='200' RepeatAImageTop='70' RepeatBImageLeft='210' RepeatBImageTop='70' RepeatImageWidth='6' RepeatImageHeight='14' BookmarkImageLeft='222' BookmarkImageTop='70' SeamlessImageLeft='234' SeamlessImageTop='70' AdvertImageLeft='246' AdvertImageTop='70' AdvertImageWidth='6' />
\t\t\t</Static>
"""
    return xml.replace("\n", "\r\n").encode("utf-8-sig")


def build_popup_xml() -> bytes:
    def q_row(top, cmd_id, title, msg_cmd=None, ignore_close=False, popup_menu=False):
        extra = ""
        if ignore_close:
            extra += " IgnorePopupClose='1'"
        if popup_menu:
            extra += " PopupMenuStyle='1' CorrectPopupPos='1'"
        right_el = ""
        if msg_cmd:
            right_el = f"\t\t\t\t\t<Label CmdID='{msg_cmd}' Image='PrismBar.png' Left='114' Top='0' Width='66' Height='26' ColorX='586' ColorY='4' OverColorX='590' OverColorY='4' FontName='Segoe UI' FontSize='11' HoriAlignment='2' VertAlignment='1' Ellipsis='1' />\r\n"
        return (
            f"\t\t\t\t<Button CmdID='{cmd_id}'{extra} Left='8' Top='{top}' Width='188' Height='26' Image='PrismBar.png' ImageLeft='0' ImageTop='640' ImageWidth='188' ImageHeight='26' Cursor='HAND' >\r\n"
            f"\t\t\t\t\t<Label Text='{title}' Image='PrismBar.png' Left='10' Top='0' Width='104' Height='26' ColorX='582' ColorY='4' OverColorX='590' OverColorY='4' PushColorX='590' PushColorY='4' FontName='#DEFAULT_UI_FONT' FontSize='12' HoriAlignment='0' VertAlignment='1' />\r\n"
            f"{right_el}"
            f"\t\t\t\t</Button>\r\n"
        )

    def s_row(top, cmd_id, title, popup_menu=False, ignore_close=False):
        extra = ""
        if ignore_close:
            extra += " IgnorePopupClose='1'"
        if popup_menu:
            extra += " PopupMenuStyle='1' CorrectPopupPos='1'"
        return (
            f"\t\t\t\t<Button CmdID='{cmd_id}'{extra} Left='8' Top='{top}' Width='144' Height='26' Image='PrismBar.png' ImageLeft='0' ImageTop='676' ImageWidth='144' ImageHeight='26' Cursor='HAND' >\r\n"
            f"\t\t\t\t\t<Label Text='{title}' Image='PrismBar.png' Left='10' Top='0' Width='124' Height='26' ColorX='582' ColorY='4' OverColorX='590' OverColorY='4' PushColorX='590' PushColorY='4' FontName='#DEFAULT_UI_FONT' FontSize='12' HoriAlignment='0' VertAlignment='1' />\r\n"
            f"\t\t\t\t</Button>\r\n"
        )

    xml = "\t\t\t<Static Contain='CMD_POPUP_WINDOW' LeftMargin='0' RightMargin='0' ImageLeft='860' ImageTop='804' ImageWidth='64' ImageHeight='58' Left='60' Top='62' Width='64' Height='58' PopupTag='30000' >\r\n"
    xml += "\t\t\t\t<Button CmdID='CMD_COPY_BROADCAST' Left='15' Top='10' Width='42' Height='14' ImageLeft='770' ImageTop='670'>\r\n"
    xml += "\t\t\t\t\t<Label Align='Left' Text='$CAST_SHARE' ColorX='864' ColorY='84' OverColorX='864' OverColorY='99' PushColorX='864' PushColorY='99' AutoSize='1' Width='1' FontName='#DEFAULT_UI_FONT' FontSize='12' HoriAlignment='0' VertAlignment='1' />\r\n"
    xml += "\t\t\t\t</Button>\r\n"
    xml += "\t\t\t\t<Button CmdID='CMD_BAD_BROADCAST' Left='15' Top='33' Width='42' Height='14' ImageLeft='770' ImageTop='670'>\r\n"
    xml += "\t\t\t\t\t<Label Align='Left' Text='$CAST_REPORT' ColorX='864' ColorY='84' OverColorX='864' OverColorY='99' PushColorX='864' PushColorY='99' AutoSize='1' Width='1' FontName='#DEFAULT_UI_FONT' FontSize='12' HoriAlignment='0' VertAlignment='1' />\r\n"
    xml += "\t\t\t\t</Button>\r\n"
    xml += "\t\t\t</Static>\r\n\r\n"

    # PopupTag='31000': Volume vertical card (38x132)
    xml += "\t\t\t<Static Contain='CMD_POPUP_WINDOW' Image='PrismBar.png' AlphaMode='1' LeftMargin='0' RightMargin='0' TopMargin='0' BottomMargin='0' ImageLeft='0' ImageTop='368' ImageWidth='38' ImageHeight='132' Left='0' Top='0' Width='38' Height='132' PopupTag='31000' >\r\n"
    xml += "\t\t\t\t<Label CmdID='CMD_AUDIO_VOLUME_MESSAGE' Image='PrismBar.png' Left='0' Top='8' Width='38' Height='20' ColorX='582' ColorY='4' FontName='Segoe UI' FontSize='13' FontBold='1' HoriAlignment='1' VertAlignment='1' />\r\n"
    xml += "\t\t\t\t<Slider CmdID='CMD_VOLUME_CTRL' Vert='1' Left='12' Top='32' Width='14' Height='90' ImageWidth='14' ImageHeight='90' ThumbWidth='14' ThumbHeight='14' ImageLeft='610' ImageTop='10' BackImageLeft='626' BackImageTop='10' ThumbImageLeft='610' ThumbImageTop='110' TopMargin='7' BottomMargin='7' />\r\n"
    xml += "\t\t\t</Static>\r\n\r\n"

    # PopupTag='32000': Speed vertical card (90x196)
    xml += "\t\t\t<Static Contain='CMD_POPUP_WINDOW' Image='PrismBar.png' AlphaMode='1' LeftMargin='0' RightMargin='0' TopMargin='0' BottomMargin='0' ImageLeft='46' ImageTop='368' ImageWidth='90' ImageHeight='196' Left='0' Top='0' Width='90' Height='196' PopupTag='32000' >\r\n"
    xml += "\t\t\t\t<Label CmdID='CMD_PLAY_SPEED_MESSAGE' Text='%s×' Image='PrismBar.png' Left='0' Top='8' Width='90' Height='20' ColorX='590' ColorY='4' FontName='Segoe UI' FontSize='13' FontBold='1' HoriAlignment='1' VertAlignment='1' />\r\n"
    xml += "\t\t\t\t<Slider CmdID='CMD_SPEED_CTRL' Vert='1' MinValue='500' MaxValue='2000' Left='16' Top='34' Width='14' Height='120' ImageWidth='14' ImageHeight='120' ThumbWidth='12' ThumbHeight='12' ImageLeft='650' ImageTop='10' BackImageLeft='666' BackImageTop='10' ThumbImageLeft='610' ThumbImageTop='130' TopMargin='6' BottomMargin='6' />\r\n"
    xml += "\t\t\t\t<Button CmdID='ID_PLAY_SPEED_SLOWER' IgnorePopupClose='1' Tooltip='减速' Left='4' Top='165' Width='26' Height='22' Image='PrismBar.png' ImageLeft='580' ImageTop='676' ImageWidth='26' ImageHeight='22' Cursor='HAND' >\r\n"
    xml += "\t\t\t\t\t<Label Text='-' Image='PrismBar.png' Left='0' Top='0' Width='26' Height='22' ColorX='582' ColorY='4' OverColorX='590' OverColorY='4' FontName='Segoe UI' FontSize='14' FontBold='1' HoriAlignment='1' VertAlignment='1' />\r\n"
    xml += "\t\t\t\t</Button>\r\n"
    xml += "\t\t\t\t<Button CmdID='ID_PLAY_SPEED_NORMAL' IgnorePopupClose='1' Tooltip='恢复 1.0x' Left='32' Top='165' Width='26' Height='22' Image='PrismBar.png' ImageLeft='580' ImageTop='676' ImageWidth='26' ImageHeight='22' Cursor='HAND' >\r\n"
    xml += "\t\t\t\t\t<Label Text='1.0' Image='PrismBar.png' Left='0' Top='0' Width='26' Height='22' ColorX='590' ColorY='4' OverColorX='598' OverColorY='4' FontName='Segoe UI' FontSize='11' FontBold='1' HoriAlignment='1' VertAlignment='1' />\r\n"
    xml += "\t\t\t\t</Button>\r\n"
    xml += "\t\t\t\t<Button CmdID='ID_PLAY_SPEED_FASTER' IgnorePopupClose='1' Tooltip='加速' Left='60' Top='165' Width='26' Height='22' Image='PrismBar.png' ImageLeft='580' ImageTop='676' ImageWidth='26' ImageHeight='22' Cursor='HAND' >\r\n"
    xml += "\t\t\t\t\t<Label Text='+' Image='PrismBar.png' Left='0' Top='0' Width='26' Height='22' ColorX='582' ColorY='4' OverColorX='590' OverColorY='4' FontName='Segoe UI' FontSize='14' FontBold='1' HoriAlignment='1' VertAlignment='1' />\r\n"
    xml += "\t\t\t\t</Button>\r\n"
    xml += "\t\t\t</Static>\r\n\r\n"

    # PopupTag='33000': Quality Card (204x228, inline ratio chips)
    xml += "\t\t\t<Static Contain='CMD_POPUP_WINDOW' Image='PrismBar.png' AlphaMode='1' LeftMargin='0' RightMargin='0' TopMargin='0' BottomMargin='0' ImageLeft='146' ImageTop='368' ImageWidth='204' ImageHeight='228' Left='0' Top='0' Width='204' Height='228' PopupTag='33000' >\r\n"
    xml += "\t\t\t\t<Button CmdID='ID_PLAYINFO_WINDOW' Tooltip='点击查看详细媒体信息' Left='8' Top='6' Width='142' Height='28' Image='PrismBar.png' ImageLeft='0' ImageTop='712' ImageWidth='142' ImageHeight='28' Cursor='HAND' >\r\n"
    xml += "\t\t\t\t\t<Label CmdID='CMD_VIDEO_CODEC_SIZE_MESSAGE' Text='画质信息' Image='PrismBar.png' Left='8' Top='0' Width='126' Height='28' ColorX='590' ColorY='4' OverColorX='598' OverColorY='4' FontName='#DEFAULT_UI_FONT' FontSize='13' FontBold='1' HoriAlignment='0' VertAlignment='1' Ellipsis='1' />\r\n"
    xml += "\t\t\t\t</Button>\r\n"
    xml += q_row(48,  "CMD_POPUPMENU_VIDEO_STREAM",  "视频编码", "CMD_VIDEO_CODEC_FOURCC_MESSAGE", popup_menu=True)
    xml += q_row(77,  "CMD_POPUPMENU_VIDEO_SHADER",  "像素着色器", popup_menu=True)
    xml += q_row(106, "CMD_VIDEO_OUT_HW_SW_MESSAGE", "硬件解码", "CMD_VIDEO_OUT_HW_SW_MESSAGE", ignore_close=True)
    xml += q_row(135, "ID_VIDEO_PS_SMPTE_2084",      "HDR 模式", ignore_close=True)
    xml += "\t\t\t\t<Image Image='PrismBar.png' Left='158' Top='140' Width='36' Height='16' ImageLeft='610' ImageTop='154' ImageWidth='36' ImageHeight='16' />\r\n"
    xml += "\t\t\t\t<Button CmdID='ID_NEXT_RATIO' AltCmdID='ID_AUTO_RATIO' IgnorePopupClose='1' Tooltip='点击切换下一比例 (右键自动)' Left='8' Top='170' Width='188' Height='22' Image='PrismBar.png' ImageLeft='0' ImageTop='780' ImageWidth='188' ImageHeight='22' Cursor='HAND' >\r\n"
    xml += "\t\t\t\t\t<Label Text='画面比例' Image='PrismBar.png' Left='10' Top='0' Width='88' Height='22' ColorX='582' ColorY='4' OverColorX='590' OverColorY='4' FontName='#DEFAULT_UI_FONT' FontSize='12' HoriAlignment='0' VertAlignment='1' />\r\n"
    xml += "\t\t\t\t\t<Label CmdID='CMD_SCREEN_RATIO_MESSAGE' Image='PrismBar.png' Left='100' Top='0' Width='80' Height='22' ColorX='590' ColorY='4' OverColorX='598' OverColorY='4' FontName='#DEFAULT_UI_FONT' FontSize='11' HoriAlignment='2' VertAlignment='1' Ellipsis='1' />\r\n"
    xml += "\t\t\t\t</Button>\r\n"
    for cx, cw, img_x, cmd_id, lbl, tip, fname in [
        (8,   42, 0,   "ID_SOURCE_RATIO", "源",    "原始比例", "#DEFAULT_UI_FONT"),
        (54,  46, 180, "ID_16_9_RATIO",   "16:9",  "16:9",     "Segoe UI"),
        (104, 42, 0,   "ID_4_3_RATIO",    "4:3",   "4:3",      "Segoe UI"),
        (150, 46, 180, "ID_235_1_RATIO",  "2.35",  "2.35:1",   "Segoe UI"),
    ]:
        xml += f"\t\t\t\t<Button CmdID='{cmd_id}' IgnorePopupClose='1' Tooltip='{tip}' Left='{cx}' Top='196' Width='{cw}' Height='22' Image='PrismBar.png' ImageLeft='{img_x}' ImageTop='752' ImageWidth='{cw}' ImageHeight='22' Cursor='HAND' >\r\n"
        xml += f"\t\t\t\t\t<Label Text='{lbl}' Image='PrismBar.png' Left='0' Top='0' Width='{cw}' Height='22' ColorX='582' ColorY='4' OverColorX='590' OverColorY='4' FontName='{fname}' FontSize='11' HoriAlignment='1' VertAlignment='1' />\r\n"
        xml += "\t\t\t\t</Button>\r\n"
    xml += "\t\t\t</Static>\r\n\r\n"

    # PopupTag='34000': Quick Settings Card (204x184) with live DD+ / 2.0 audio info
    xml += "\t\t\t<Static Contain='CMD_POPUP_WINDOW' Image='PrismBar.png' AlphaMode='1' LeftMargin='0' RightMargin='0' TopMargin='0' BottomMargin='0' ImageLeft='530' ImageTop='368' ImageWidth='204' ImageHeight='184' Left='0' Top='0' Width='204' Height='184' PopupTag='34000' >\r\n"
    xml += q_row(10,  "CMD_POPUPMENU_PLAY_REPEAT",   "循环 / 播放模式", popup_menu=True)
    xml += q_row(38,  "CMD_POPUPMENU_AUDIO",         "音频与均衡器", "CMD_AUDIO_CODEC_TYPE_MESSAGE", popup_menu=True)
    xml += q_row(66,  "CMD_POPUPMENU_AUDIO_CHANNEL", "声道输出", "CMD_AUDIO_OUT_NUM_CHANNEL_MESSAGE", popup_menu=True)
    xml += q_row(94,  "CMD_POPUPMENU_VIDEO",         "视频渲染与画面", popup_menu=True)
    xml += q_row(122, "ID_CONTROL_BOX_WINDOW",       "控制面板 (F7)")
    xml += q_row(150, "ID_OPTION_WINDOW",            "参数选项 (F5)")
    xml += "\t\t\t</Static>\r\n\r\n"

    # PopupTag='36000': Compact Subtitle Card (160x184)
    xml += "\t\t\t<Static Contain='CMD_POPUP_WINDOW' Image='PrismBar.png' AlphaMode='1' LeftMargin='0' RightMargin='0' TopMargin='0' BottomMargin='0' ImageLeft='360' ImageTop='368' ImageWidth='160' ImageHeight='184' Left='0' Top='0' Width='160' Height='184' PopupTag='36000' >\r\n"
    xml += s_row(10,  "ID_CAPTION_VISIBLE",             "显示 / 隐藏字幕", ignore_close=True)
    xml += s_row(38,  "CMD_POPUPMENU_CAPTION_LANG",     "选择字幕轨 ›", popup_menu=True)
    xml += s_row(66,  "CMD_POPUPMENU_CAPTION_LANG_SEC", "次字幕选择 ›", popup_menu=True)
    xml += s_row(94,  "CMD_POPUPMENU_CAPTION_STYLE",    "字幕样式 ›", popup_menu=True)
    xml += s_row(122, "CMD_POPUPMENU_CAPTION_SYNC",     "字幕同步 ›", popup_menu=True)
    xml += s_row(150, "ID_CAPTION_OPEN",                "打开 / 添加字幕...")
    xml += "\t\t\t</Static>\r\n"
    return xml.encode("utf-8-sig")


def build_logo_xml(orig_bytes: bytes) -> bytes:
    txt = orig_bytes.decode("utf-8-sig")
    prism_sub_menu = (
        "\t\t\t<UserMenu Name='PrismSubMenu' Style='1' >\r\n"
        "\t\t\t\t<MenuItem CmdID='ID_CAPTION_VISIBLE' />\r\n"
        "\t\t\t\t<MenuItem CmdID='' />\r\n"
        "\t\t\t\t<MenuItem CmdID='CMD_POPUPMENU_CAPTION_LANG' />\r\n"
        "\t\t\t\t<MenuItem CmdID='' />\r\n"
        "\t\t\t\t<MenuItem CmdID='CMD_POPUPMENU_CAPTION_STYLE' />\r\n"
        "\t\t\t\t<MenuItem CmdID='CMD_POPUPMENU_CAPTION_SYNC' />\r\n"
        "\t\t\t\t<MenuItem CmdID='CMD_POPUPMENU_STREAM_SELECT' />\r\n"
        "\t\t\t</UserMenu>\r\n"
    )
    txt = txt.replace("\t\t\t#if<SkinName==DvdSkin>", prism_sub_menu + "\r\n\t\t\t#if<SkinName==DvdSkin>", 1)

    new_menus = (
        "\t\t<CustomPopupMenuDef FrameX='689' FrameY='307' FrameW='56' FrameH='24' "
        "SelTextColorX='775' SelTextColorY='281' TextColorX='771' TextColorY='281' SelColorX='779' SelColorY='281'\r\n"
        "\t\t\tDimTextColorX='783' DimTextColorY='281' LineColorX='787' LineColorY='281' "
        "CheckX='644' CheckY='313' CheckW='14' CheckH='14' RadioX='667' RadioY='313' RadioW='12' RadioH='12' ScrollbarIndex='1' />\r\n"
        "\t\t<CustomPopupMenuAlt FrameX='689' FrameY='341' FrameW='56' FrameH='24' "
        "SelTextColorX='775' SelTextColorY='281' TextColorX='771' TextColorY='281' SelColorX='779' SelColorY='281'\r\n"
        "\t\t\tDimTextColorX='783' DimTextColorY='281' LineColorX='787' LineColorY='281' "
        "CheckX='644' CheckY='347' CheckW='14' CheckH='14' RadioX='667' RadioY='347' RadioW='12' RadioH='12' ScrollbarIndex='2' />"
    )
    txt = re.sub(r"\t*<CustomPopupMenuDef[\s\S]*?<CustomPopupMenuAlt[\s\S]*?/>", new_menus, txt)
    return txt.encode("utf-8-sig")


def build_idle_logo(bg_rgb):
    W, H = 596, 443
    S = 4
    canvas = Image.new("RGB", (W * S, H * S), bg_rgb)
    d = ImageDraw.Draw(canvas)
    draw_prism_logo(d, (W * S) / 2.0, (H * S) * 0.44, 132 * S, BLUE_MAIN, BLUE_LIGHT, fill_bg=(28, 31, 38))
    font_title = ImageFont.truetype(FONT_BOLD, 28 * S)
    font_sub = ImageFont.truetype(FONT_REG, 13 * S)
    d.text(((W * S) / 2.0, (H * S) * 0.675), "Prism", font=font_title, fill=BLUE_MAIN, anchor="mm")
    d.text(((W * S) / 2.0, (H * S) * 0.745), "Minimal Dark  ·  Player", font=font_sub, fill=(138, 144, 156), anchor="mm")
    dot_y = (H * S) * 0.795
    dot_r = 3 * S
    d.ellipse([(W * S) / 2.0 - 12 * S - dot_r, dot_y - dot_r, (W * S) / 2.0 - 12 * S + dot_r, dot_y + dot_r], fill=BLUE_MAIN)
    d.ellipse([(W * S) / 2.0 + 12 * S - dot_r, dot_y - dot_r, (W * S) / 2.0 + 12 * S + dot_r, dot_y + dot_r], fill=BLUE_LIGHT)
    return canvas.resize((W, H), Image.Resampling.LANCZOS)


def build_loading_spinner():
    FW, FH, N = 74, 74, 12
    S = 4
    sheet = Image.new("RGBA", (FW, FH * N), (0, 0, 0, 0))
    for f in range(N):
        canvas = Image.new("RGBA", (FW * S, FH * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(canvas)
        cx, cy = (FW * S) / 2.0, (FH * S) / 2.0
        r = 25 * S
        sw = 5.0 * S
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(62, 66, 76, 110), width=round(sw * 0.75))
        base_deg = (f * 360.0 / N) - 90.0
        segs = 56
        arc_span = 265.0
        for s_i in range(segs):
            t = s_i / (segs - 1)
            ang = math.radians(base_deg + t * arc_span)
            px = cx + r * math.cos(ang)
            py = cy + r * math.sin(ang)
            cr = int(BLUE_PRESS[0] + (BLUE_LIGHT[0] - BLUE_PRESS[0]) * t)
            cg = int(BLUE_PRESS[1] + (BLUE_LIGHT[1] - BLUE_PRESS[1]) * t)
            cb = int(BLUE_PRESS[2] + (BLUE_LIGHT[2] - BLUE_PRESS[2]) * t)
            ca = int(55 + 200 * (t ** 0.85))
            dr = sw * 0.50
            d.ellipse([px - dr, py - dr, px + dr, py + dr], fill=(cr, cg, cb, ca))
        sheet.paste(canvas.resize((FW, FH), Image.Resampling.LANCZOS), (0, f * FH))
    return sheet


def build_overview_preview(prismbar: Image.Image, out_path: str):
    """Render 1160x490 showcase featuring ALL 5 floating cards + ultra-minimal bottom bar."""
    W, H = 1160, 490
    prev = Image.new("RGBA", (W, H), (22, 24, 29, 255))
    d = ImageDraw.Draw(prev)
    f_title = ImageFont.truetype(FONT_BOLD, 14)
    f_time = ImageFont.truetype(FONT_REG, 12)
    f_cn = ImageFont.truetype(FONT_CN_REG, 12)
    f_cn_b = ImageFont.truetype(FONT_CN, 13)
    f_sm = ImageFont.truetype(FONT_REG, 11)
    f_sm_b = ImageFont.truetype(FONT_BOLD, 12)

    # Top title bar (y=0..42)
    d.rectangle([0, 0, W, 42], fill=(20, 21, 24, 255))
    d.line([(0, 42), (W, 42)], fill=(38, 40, 47, 255), width=1)
    icon_canvas = Image.new("RGBA", (88, 88), (0, 0, 0, 0))
    draw_prism_logo(ImageDraw.Draw(icon_canvas), 44, 44, 68, (*BLUE_MAIN, 255), (*BLUE_LIGHT, 255), fill_bg=None)
    prev.alpha_composite(icon_canvas.resize((22, 22), Image.Resampling.LANCZOS), (18, 10))
    d.text((48, 21), "Prism Dark  ·  PotPlayer Skin", font=f_title, fill=TEXT_LIGHT, anchor="lm")
    d.text((W - 20, 21), "#00AEEC  ·  Minimal Dark", font=f_sm, fill=TEXT_SUB, anchor="rm")

    # Smooth slate-blue radial gradient backdrop (y=43..430)
    y_coords = np.linspace(0.0, 1.0, 387)[:, None]
    x_coords = np.linspace(0.0, 1.0, W)[None, :]
    glow = np.exp(-((x_coords - 0.50) ** 2 / 0.16 + (y_coords - 0.42) ** 2 / 0.28))
    bg_r = np.clip(22 + 12 * glow + 4 * np.sin(x_coords * 5.0), 0, 255)
    bg_g = np.clip(26 + 24 * glow + 6 * (1.0 - y_coords), 0, 255)
    bg_b = np.clip(35 + 38 * glow + 8 * (1.0 - y_coords), 0, 255)
    bg_a = np.full_like(bg_r, 255)
    grad = Image.fromarray(np.stack([bg_r, bg_g, bg_b, bg_a], axis=-1).round().astype(np.uint8), mode="RGBA")
    prev.alpha_composite(grad, (0, 43))

    # Bottom bar at y=430..490 (18px progress + 42px controls)
    prog_bg = prismbar.crop((200, 0, 400, 18)).resize((W, 18), Image.NEAREST)
    ctrl_bg = prismbar.crop((200, 20, 400, 62)).resize((W, 42), Image.NEAREST)
    prev.alpha_composite(prog_bg, (0, 430))
    prev.alpha_composite(ctrl_bg, (0, 448))

    px0, pw = 10, W - 20
    prev.alpha_composite(prismbar.crop((0, 86, 120, 100)).resize((pw, 14), Image.NEAREST), (px0, 432))
    prev.alpha_composite(prismbar.crop((0, 102, 120, 116)).resize((int(pw * 0.62), 14), Image.NEAREST), (px0, 432))
    prev.alpha_composite(prismbar.crop((0, 70, 120, 84)).resize((int(pw * 0.31), 14), Image.NEAREST), (px0, 432))
    prev.alpha_composite(prismbar.crop((144, 70, 158, 84)), (px0 + int(pw * 0.31) - 7, 432))

    # Left icons: Prev |<, Play, Next >|, Time, Live Download Rate
    prev.alpha_composite(prismbar.crop((400, 156, 432, 192)), (16, 451))
    prev.alpha_composite(prismbar.crop((0, 156, 34, 192)), (48, 451))
    prev.alpha_composite(prismbar.crop((0, 232, 32, 268)), (82, 451))
    d.text((122, 469), "00:07", font=f_time, fill=TEXT_LIGHT, anchor="lm")
    d.text((156, 469), "/", font=f_time, fill=TEXT_SUB, anchor="lm")
    d.text((165, 469), "31:29", font=f_time, fill=TEXT_SUB, anchor="lm")
    d.text((212, 469), "6.93MB/s", font=f_sm, fill=TEXT_SUB, anchor="lm")

    # Right icons
    rx = W - 18

    def place_r(box, gap=2, state=0):
        nonlocal rx
        cw, ch = box[2] - box[0], box[3] - box[1]
        c = prismbar.crop((box[0] + state * cw, box[1], box[2] + state * cw, box[3]))
        rx -= cw
        prev.alpha_composite(c, (rx, 448 + (42 - ch) // 2))
        rx -= gap

    place_r((200, 232, 232, 268), 2, 0)  # Fullscreen
    place_r((200, 194, 232, 230), 2, 0)  # Sidebar
    place_r((200, 156, 232, 192), 2, 0)  # PiP
    place_r((0, 308, 32, 344), 2, 1)     # Gear
    place_r((0, 270, 28, 306), 2, 1)     # Speaker
    place_r((200, 308, 242, 344), 2, 1)  # 字幕
    place_r((200, 270, 242, 306), 2, 1)  # 倍速
    place_r((400, 270, 442, 306), 2, 1)  # 画质

    # 1. Quick Settings Card (204x184) at x=176..380, y=232..416
    gx, gy = 176, 232
    prev.alpha_composite(prismbar.crop((530, 368, 734, 552)), (gx, gy))
    g_items = [
        ("循环 / 播放模式", ""),
        ("音频与均衡器", "DD+"),
        ("声道输出", "2.0"),
        ("视频渲染与画面", ""),
        ("控制面板 (F7)", ""),
        ("参数选项 (F5)", ""),
    ]
    for i, (slbl, sval) in enumerate(g_items):
        if i == 0:
            prev.alpha_composite(prismbar.crop((188, 640, 376, 666)), (gx + 8, gy + 10 + i * 28))
        d.text((gx + 18, gy + 23 + i * 28), slbl, font=f_cn, fill=BLUE_MAIN if i == 0 else TEXT_LIGHT, anchor="lm")
        if sval:
            d.text((gx + 188, gy + 23 + i * 28), sval, font=f_sm, fill=TEXT_SUB, anchor="rm")

    # 2. Quality Card (204x228) at x=408..612, y=188..416
    qx, qy = 408, 188
    prev.alpha_composite(prismbar.crop((146, 368, 350, 596)), (qx, qy))
    d.text((qx + 16, qy + 20), "1920 × 1080", font=f_cn_b, fill=BLUE_MAIN, anchor="lm")
    q_rows = [
        (48, "视频编码", "HEVC"),
        (77, "像素着色器", ""),
        (106, "硬件解码", "D3D11"),
        (135, "HDR 模式", "__HDR__"),
    ]
    for ry, rlbl, rval in q_rows:
        if ry == 48:
            prev.alpha_composite(prismbar.crop((188, 640, 376, 666)), (qx + 8, qy + ry))
        d.text((qx + 18, qy + ry + 13), rlbl, font=f_cn, fill=BLUE_MAIN if ry == 48 else TEXT_LIGHT, anchor="lm")
        if rval == "__HDR__":
            prev.alpha_composite(prismbar.crop((610, 154, 646, 170)), (qx + 158, qy + ry + 5))
        elif rval:
            d.text((qx + 188, qy + ry + 13), rval, font=f_sm, fill=TEXT_SUB, anchor="rm")
    d.text((qx + 18, qy + 181), "画面比例", font=f_cn, fill=TEXT_LIGHT, anchor="lm")
    d.text((qx + 188, qy + 181), "源比例", font=f_cn, fill=BLUE_MAIN, anchor="rm")
    for cx, cw, img_x, clbl, cfnt, active in [
        (8, 42, 0, "源", f_cn, True),
        (54, 46, 180, "16:9", f_sm, False),
        (104, 42, 0, "4:3", f_sm, False),
        (150, 46, 180, "2.35", f_sm, False),
    ]:
        state_off = cw if active else 0
        prev.alpha_composite(prismbar.crop((img_x + state_off, 752, img_x + state_off + cw, 774)), (qx + cx, qy + 196))
        d.text((qx + cx + cw // 2, qy + 207), clbl, font=cfnt, fill=BLUE_MAIN if active else TEXT_LIGHT, anchor="mm")

    # 3. Speed Card (90x196) at x=640..730, y=220..416
    sx, sy = 640, 220
    prev.alpha_composite(prismbar.crop((46, 368, 136, 564)), (sx, sy))
    d.text((sx + 45, sy + 18), "1.0×", font=f_sm_b, fill=BLUE_MAIN, anchor="mm")
    prev.alpha_composite(prismbar.crop((666, 10, 680, 130)), (sx + 16, sy + 34))
    prev.alpha_composite(prismbar.crop((650, 88, 664, 130)), (sx + 16, sy + 112))
    prev.alpha_composite(prismbar.crop((610, 130, 622, 142)), (sx + 17, sy + 106))
    for lx, ltxt, lcol in [(sx + 5, "-", TEXT_LIGHT), (sx + 32, "1.0", BLUE_MAIN), (sx + 60, "+", TEXT_LIGHT)]:
        prev.alpha_composite(prismbar.crop((580, 676, 606, 698)), (lx, sy + 165))
        d.text((lx + 13, sy + 176), ltxt, font=f_sm_b, fill=lcol, anchor="mm")

    # 4. Compact Subtitle Card (160x184) at x=758..918, y=232..416
    tx, ty = 758, 232
    prev.alpha_composite(prismbar.crop((360, 368, 520, 552)), (tx, ty))
    sub_items = [
        "显示 / 隐藏字幕",
        "选择字幕轨 ›",
        "次字幕选择 ›",
        "字幕样式 ›",
        "字幕同步 ›",
        "打开 / 添加字幕...",
    ]
    for i, slbl in enumerate(sub_items):
        if i == 1:
            prev.alpha_composite(prismbar.crop((144, 676, 288, 702)), (tx + 8, ty + 10 + i * 28))
        d.text((tx + 18, ty + 23 + i * 28), slbl, font=f_cn, fill=BLUE_MAIN if i == 1 else TEXT_LIGHT, anchor="lm")

    # 5. Volume Card (38x132) at x=946..984, y=284..416
    vx, vy = 946, 284
    prev.alpha_composite(prismbar.crop((0, 368, 38, 500)), (vx, vy))
    d.text((vx + 19, vy + 18), "90", font=f_sm_b, fill=TEXT_LIGHT, anchor="mm")
    prev.alpha_composite(prismbar.crop((626, 10, 640, 100)), (vx + 12, vy + 32))
    prev.alpha_composite(prismbar.crop((610, 10, 624, 90)), (vx + 12, vy + 42))
    prev.alpha_composite(prismbar.crop((610, 110, 624, 124)), (vx + 12, vy + 37))

    # Card captions
    d.text((gx + 102, gy - 14), "快捷设置", font=f_cn, fill=TEXT_LIGHT, anchor="mm")
    d.text((qx + 102, qy - 14), "画质", font=f_cn, fill=TEXT_LIGHT, anchor="mm")
    d.text((sx + 45, sy - 14), "倍速", font=f_cn, fill=TEXT_LIGHT, anchor="mm")
    d.text((tx + 80, ty - 14), "字幕", font=f_cn, fill=TEXT_LIGHT, anchor="mm")
    d.text((vx + 19, vy - 14), "音量", font=f_cn, fill=TEXT_LIGHT, anchor="mm")

    prev.convert("RGB").save(out_path)


def parse_args():
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    parser = argparse.ArgumentParser(description="Build the Prism Dark skin (.dsf) for PotPlayer.")
    parser.add_argument(
        "--default-dsf",
        default=None,
        help="Path to PotPlayer's original Default.dsf (auto-detected if omitted).",
    )
    parser.add_argument(
        "--output",
        default=os.path.join(repo_root, "Prism_Dark.dsf"),
        help="Output .dsf file path (default: <repo_root>/Prism_Dark.dsf).",
    )
    parser.add_argument(
        "--preview-dir",
        default=None,
        help="Optional directory to export preview-overview.png, preview-brand.png, and preview-idle.png.",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    default_dsf = args.default_dsf or find_default_dsf()
    out_dsf = os.path.abspath(args.output)
    out_dir = os.path.dirname(out_dsf)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    brand_preview_path = None
    if args.preview_dir:
        os.makedirs(args.preview_dir, exist_ok=True)
        brand_preview_path = os.path.join(args.preview_dir, "preview-brand.png")

    with zipfile.ZipFile(default_dsf, "r") as zin:
        names = zin.namelist()
        raw_map = {n: zin.read(n) for n in names}

    out_images = {}
    for name in sorted(RECOLOR_IMAGES):
        if name not in raw_map:
            continue
        im = Image.open(io.BytesIO(raw_map[name]))
        out_images[name] = recolor_image(im, yellow_target=BLUE_MAIN)

    main_im = out_images["Main.png"].convert("RGBA")
    build_brand_button(main_im, brand_preview_path=brand_preview_path)
    customize_main_menu_sprites(main_im)
    draw_slider_bar(main_im, 0, 179, 95, 10, (*BLUE_MAIN, 255), (*BLUE_LIGHT, 255))
    draw_slider_bar(main_im, 0, 193, 95, 10, (*TRACK_EMPTY, 255))
    draw_slider_bar(main_im, 0, 207, 95, 10, (255, 255, 255, 118))
    draw_slider_bar(main_im, 175, 194, 70, 10, (*BLUE_MAIN, 255), (*BLUE_LIGHT, 255))
    draw_slider_bar(main_im, 175, 207, 70, 10, (*TRACK_EMPTY, 255))
    build_thumbs_main(main_im, 1, 239, is_volume=False)
    build_thumbs_main(main_im, 85, 239, is_volume=True)
    out_images["Main.png"] = main_im

    bg_rgb = main_im.getpixel((50, 600))[:3]
    idle_logo = build_idle_logo(bg_rgb)
    out_images["PotPlayerEng.png"] = idle_logo
    out_images["PotPlayer.png"] = idle_logo
    out_images["Loding.png"] = build_loading_spinner()

    prismbar = build_prismbar()
    out_images["PrismBar.png"] = prismbar
    custom_bottom_video = build_bottom_video_xml()
    custom_popup = build_popup_xml()
    custom_logo = build_logo_xml(raw_map["Logo.txt"])

    if args.preview_dir:
        overview_path = os.path.join(args.preview_dir, "preview-overview.png")
        idle_path = os.path.join(args.preview_dir, "preview-idle.png")
        build_overview_preview(prismbar, overview_path)
        idle_logo.save(idle_path)
        print(f"Saved previews to: {args.preview_dir}")

    all_names = list(names)
    if "PrismBar.png" not in all_names:
        all_names.append("PrismBar.png")

    with zipfile.ZipFile(out_dsf, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name in all_names:
            if name == "BottomVideo.txt":
                zout.writestr(name, custom_bottom_video)
            elif name == "Popup.txt":
                zout.writestr(name, custom_popup)
            elif name == "Logo.txt":
                zout.writestr(name, custom_logo)
            elif name in out_images:
                buf = io.BytesIO()
                ext = os.path.splitext(name)[1].lower()
                fmt = "BMP" if ext == ".bmp" else "PNG"
                im = out_images[name].convert("RGB") if fmt == "BMP" else out_images[name]
                im.save(buf, format=fmt)
                zout.writestr(name, buf.getvalue())
            else:
                zout.writestr(name, raw_map[name])

    print(f"Packaged: {out_dsf} ({os.path.getsize(out_dsf)} bytes), {len(all_names)} files")


if __name__ == "__main__":
    main()
