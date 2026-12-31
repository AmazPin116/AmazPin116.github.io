#!/usr/bin/env python3
"""
Daily Smart Finds USA - Upgraded Pinterest Poster-Ad & 3-Scene Logical LTX Video Pipeline
Features:
- Modern 1000x1500 Poster-Ad Image Pins (multi-tone gradient, soft shadow hero card, 3 real feature pills, bold typography)
- 3-Scene Logical Video Ads (1080x1920 MP4):
    Scene 1 (2.5s): Relatable Problem Hook card
    Scene 2 (5.0s): Exact Product In-Use via LTX ZeroGPU (HF_TOKENS rotation + physically accurate product prompt) with FFmpeg Ken Burns fallback
    Scene 3 (3.0s): Crisp Modern Product Poster Reveal + Shop CTA (zero AI text glitches)
- Strict Amazon Associates & Pinterest Policy Compliance (#ad #affiliate disclosure, no hardcoded prices/ratings)
- Automatic PINTEREST_API_BASE fallback (https://api.pinterest.com/v5) & Bearer token cleanup
- Anti-bot scheduling: 1 random Mon-Fri off-day/week + 11 PM - 4 AM IST (US peak hours)
"""

import argparse
import base64
import csv
import datetime as dt
import json
import os
import random
import shutil
import subprocess
import tempfile
import textwrap
from pathlib import Path
from typing import Any, Dict, List, Tuple

import requests
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent
PRODUCTS_FILE = ROOT / "products.json"
STATE_FILE = ROOT / "state.json"
QUEUE_PENDING = ROOT / "queue" / "pending"
QUEUE_POSTED = ROOT / "queue" / "posted"
PREVIEW_DIR = ROOT / "preview"

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
DEFAULT_API_BASE = "https://api.pinterest.com/v5"
AFFILIATE_DISCLOSURE = "#ad #affiliate — As an Amazon Associate, I earn from qualifying purchases."


def get_api_base() -> str:
    val = (os.getenv("PINTEREST_API_BASE") or "").strip().rstrip("/")
    return val if val.startswith("http") else DEFAULT_API_BASE


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def parse_hf_tokens() -> List[str]:
    raw = (os.getenv("HF_TOKENS") or "").strip()
    if not raw:
        return []
    if raw.startswith("["):
        try:
            arr = json.loads(raw)
            return [str(x).strip() for x in arr if str(x).strip()]
        except Exception:
            pass
    parts = [p.strip() for p in raw.replace("\n", ",").split(",")]
    return [p for p in parts if p]


def get_access_token() -> str:
    app_id = (os.getenv("PINTEREST_APP_ID") or "").strip()
    app_secret = (os.getenv("PINTEREST_APP_SECRET") or "").strip()
    refresh_token = (os.getenv("PINTEREST_REFRESH_TOKEN") or "").strip()

    if app_id and app_secret and refresh_token:
        api_base = get_api_base()
        basic = base64.b64encode(f"{app_id}:{app_secret}".encode("utf-8")).decode("utf-8")
        resp = requests.post(
            f"{api_base}/oauth/token",
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
            },
            timeout=30,
        )
        resp.raise_for_status()
        token = resp.json().get("access_token", "").strip()
        if not token:
            raise RuntimeError("OAuth refresh succeeded but returned empty access_token.")
        return token

    direct = (os.getenv("PINTEREST_ACCESS_TOKEN") or "").strip()
    if direct.lower().startswith("bearer "):
        direct = direct[7:].strip()
    if direct:
        return direct

    raise RuntimeError(
        "No Pinterest credentials found. Set either (PINTEREST_APP_ID + PINTEREST_APP_SECRET + "
        "PINTEREST_REFRESH_TOKEN) or PINTEREST_ACCESS_TOKEN."
    )


def get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/lato/Lato-Heavy.ttf" if bold else "/usr/share/fonts/truetype/lato/Lato-Medium.ttf",
        "/usr/share/fonts/truetype/lato/Lato-Bold.ttf" if bold else "/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size=size)
    return ImageFont.load_default()


def make_vertical_gradient(w: int, h: int, top_rgb: Tuple[int, int, int], bot_rgb: Tuple[int, int, int]) -> Image.Image:
    grad = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(top_rgb[0] * (1 - t) + bot_rgb[0] * t)
        g = int(top_rgb[1] * (1 - t) + bot_rgb[1] * t)
        b = int(top_rgb[2] * (1 - t) + bot_rgb[2] * t)
        grad.putpixel((0, y), (r, g, b))
    return grad.resize((w, h), Image.Resampling.BILINEAR)


def get_theme(board: str) -> Dict[str, Any]:
    if board == "Kids":
        return {
            "top_bg": (255, 245, 236),
            "bot_bg": (253, 231, 214),
            "blob1": (255, 214, 180, 110),
            "blob2": (255, 193, 150, 90),
            "accent": (232, 74, 39),
            "accent_dark": (185, 48, 20),
            "pill_bg": (255, 241, 232),
            "pill_text": (175, 48, 18),
            "dark_text": (28, 25, 23),
            "sub_text": (82, 74, 68),
            "badge_label": "DAILY SMART FINDS  •  KIDS MUST-HAVE",
        }
    return {
        "top_bg": (236, 247, 242),
        "bot_bg": (214, 238, 227),
        "blob1": (167, 222, 198, 110),
        "blob2": (140, 206, 178, 90),
        "accent": (18, 116, 82),
        "accent_dark": (12, 84, 59),
        "pill_bg": (232, 246, 239),
        "pill_text": (14, 88, 62),
        "dark_text": (20, 31, 27),
        "sub_text": (65, 82, 75),
        "badge_label": "DAILY SMART FINDS  •  PET ESSENTIALS",
    }


# ==============================================================================
# UPGRADED VIRAL COMMERCIAL POSTER-AD ENGINE (4 AGENCY STYLES + AUTO CUTOUT)
# ==============================================================================
import math
from collections import deque

try:
    import numpy as np
except ImportError:
    np = None

COMMERCIAL_PALETTES = {
    "Kids": [
        # Terracotta & Warm Cream (Split Editorial / Cookies vibe)
        {"dark": (188, 75, 42), "light": (253, 245, 234), "mid": (224, 108, 67), "accent": (188, 75, 42), "glow": (255, 190, 140), "text_on_light": (52, 28, 18), "text_on_dark": (255, 248, 240)},
        # Espresso Coral & Sand (Curved Studio / Iced Coffee vibe)
        {"dark": (72, 42, 34), "light": (244, 233, 220), "mid": (228, 92, 54), "accent": (214, 76, 44), "glow": (255, 175, 130), "text_on_light": (58, 34, 26), "text_on_dark": (252, 242, 230)},
        # Royal Cobalt & Sunshine Cream (Radial Glow)
        {"dark": (24, 52, 112), "light": (244, 247, 255), "mid": (46, 106, 214), "accent": (245, 128, 42), "glow": (120, 180, 255), "text_on_light": (22, 38, 76), "text_on_dark": (255, 255, 255)},
        # Berry Plum & Soft Blush (Dark Luxe)
        {"dark": (78, 28, 66), "light": (252, 240, 246), "mid": (156, 52, 118), "accent": (226, 78, 112), "glow": (245, 152, 200), "text_on_light": (64, 22, 52), "text_on_dark": (255, 246, 252)},
    ],
    "Pets": [
        # Deep Forest & Fresh Mint (Radial Glow / Mojito vibe)
        {"dark": (16, 74, 52), "light": (240, 250, 244), "mid": (38, 148, 98), "accent": (18, 116, 82), "glow": (122, 235, 168), "text_on_light": (16, 58, 42), "text_on_dark": (244, 255, 248)},
        # Warm Espresso & Oat Sand (Curved Studio / Coffee vibe)
        {"dark": (66, 44, 34), "light": (242, 234, 222), "mid": (132, 88, 62), "accent": (66, 44, 34), "glow": (235, 198, 154), "text_on_light": (52, 34, 26), "text_on_dark": (252, 246, 238)},
        # Deep Teal & Ivory (Split Editorial)
        {"dark": (18, 86, 98), "light": (242, 249, 250), "mid": (34, 140, 154), "accent": (18, 86, 98), "glow": (126, 222, 232), "text_on_light": (16, 56, 66), "text_on_dark": (245, 253, 255)},
        # Charcoal Olive & Warm Linen (Dark Luxe)
        {"dark": (38, 52, 40), "light": (246, 245, 236), "mid": (92, 128, 86), "accent": (212, 116, 42), "glow": (175, 212, 152), "text_on_light": (34, 46, 36), "text_on_dark": (252, 250, 244)},
    ],
}


def smart_shorten(text: str, max_chars: int) -> str:
    """Shortens text cleanly at word boundaries without cutting words in half."""
    text = " ".join(text.strip().split())
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars].rsplit(" ", 1)[0].rstrip(" -•,:")
    return cut if cut else text[:max_chars]


def extract_product_cutout(img_path: Path, max_w: int, max_h: int) -> Tuple[Image.Image, bool]:
    """
    Precision floating cutout for Amazon studio photos (NO white box):
    - Uses strict pure-white flood-fill from image borders (min_ch >= 245, sat <= 10)
      so white-bodied products (like ChomChom Roller) stay intact and never get eaten.
    - Applies gentle edge cleanup (MaxFilter + MinFilter) to heal tiny edge nicks.
    - Only falls back to a sleek rounded editorial frame for non-white lifestyle photos.
    """
    im = Image.open(img_path).convert("RGBA")
    if np is not None:
        arr = np.array(im)
        h, w, _ = arr.shape
        rgb = arr[:, :, :3].astype(np.int16)
        corners = np.array([rgb[2, 2], rgb[2, w - 3], rgb[h - 3, 2], rgb[h - 3, w - 3]])
        is_white_studio = float(corners.mean()) > 238.0 and float(corners.min()) > 225.0

        if is_white_studio:
            # Strict pure studio white only — protects light-grey/white product bodies!
            max_ch = rgb.max(axis=2)
            min_ch = rgb.min(axis=2)
            sat = max_ch - min_ch
            bg_cand = (min_ch >= 245) & (sat <= 10)

            visited = np.zeros((h, w), dtype=bool)
            q = deque()
            for x in range(w):
                if bg_cand[0, x]:
                    visited[0, x] = True
                    q.append((0, x))
                if bg_cand[h - 1, x]:
                    visited[h - 1, x] = True
                    q.append((h - 1, x))
            for y in range(h):
                if bg_cand[y, 0] and not visited[y, 0]:
                    visited[y, 0] = True
                    q.append((y, 0))
                if bg_cand[y, w - 1] and not visited[y, w - 1]:
                    visited[y, w - 1] = True
                    q.append((y, w - 1))

            while q:
                cy, cx = q.popleft()
                for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
                    if 0 <= ny < h and 0 <= nx < w and not visited[ny, nx] and bg_cand[ny, nx]:
                        visited[ny, nx] = True
                        q.append((ny, nx))

            alpha = np.where(visited, 0, 255).astype(np.uint8)
            # Morphological close on foreground mask to heal any tiny nicks on white edges
            alpha_img = Image.fromarray(alpha, mode="L")
            alpha_img = alpha_img.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
            alpha_img = alpha_img.filter(ImageFilter.GaussianBlur(radius=0.8))
            arr[:, :, 3] = np.array(alpha_img)

            cutout = Image.fromarray(arr, mode="RGBA")
            bbox = cutout.getbbox()
            if bbox:
                cutout = cutout.crop(bbox)
            cutout.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
            return cutout, True

    # Lifestyle photo fallback (only when corners are not white)
    im.thumbnail((max_w - 24, max_h - 24), Image.Resampling.LANCZOS)
    framed = Image.new("RGBA", (im.width + 16, im.height + 16), (0, 0, 0, 0))
    fdraw = ImageDraw.Draw(framed)
    fdraw.rounded_rectangle([0, 0, framed.width - 1, framed.height - 1], radius=32, fill=(255, 255, 255, 245))
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, im.width, im.height], radius=24, fill=255)
    framed.paste(im, (8, 8), mask)
    return framed, False


def paste_floating_product(canvas: Image.Image, prod: Image.Image, cx: int, cy: int, add_ground_shadow: bool = True) -> None:
    """Pastes a floating studio product card with realistic 3D contact shadow + soft ambient shadow."""
    W, H = canvas.size
    pw, ph = prod.size
    px = cx - pw // 2
    py = cy - ph // 2

    if add_ground_shadow:
        g_shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(g_shadow)
        sw = int(pw * 0.84)
        sh = max(36, int(ph * 0.08))
        gx0 = cx - sw // 2
        gy0 = py + ph - int(sh * 0.25)
        gdraw.ellipse([gx0, gy0, gx0 + sw, gy0 + sh], fill=(0, 0, 0, 95))
        g_shadow = g_shadow.filter(ImageFilter.GaussianBlur(radius=22))
        canvas.alpha_composite(g_shadow)

    alpha_ch = prod.split()[3]
    sil = Image.new("RGBA", prod.size, (0, 0, 0, 75))
    sil.putalpha(alpha_ch.point(lambda p: int(p * 0.34)))
    drop_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    drop_layer.paste(sil, (px + 8, py + 20), sil)
    drop_layer = drop_layer.filter(ImageFilter.GaussianBlur(radius=18))
    canvas.alpha_composite(drop_layer)

    canvas.alpha_composite(prod, (px, py))


def make_radial_glow_bg(W: int, H: int, center_rgb: Tuple[int, int, int], edge_rgb: Tuple[int, int, int], cy_ratio: float = 0.48) -> Image.Image:
    if np is not None:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        cx, cy = W * 0.5, H * cy_ratio
        dist = np.sqrt(((xx - cx) / (W * 0.65)) ** 2 + ((yy - cy) / (H * 0.52)) ** 2)
        t = np.clip(dist, 0.0, 1.0) ** 1.35
        c0 = np.array(center_rgb, dtype=np.float32)
        c1 = np.array(edge_rgb, dtype=np.float32)
        img_arr = (c0 * (1.0 - t[:, :, None]) + c1 * t[:, :, None]).astype(np.uint8)
        return Image.fromarray(img_arr, mode="RGB").convert("RGBA")
    return make_vertical_gradient(W, H, center_rgb, edge_rgb).convert("RGBA")


def draw_studio_sparkles(canvas: Image.Image, color: Tuple[int, int, int], seed: int, count: int = 24) -> None:
    """Adds subtle floating bokeh circles and crisp light specks like commercial studio ads."""
    W, H = canvas.size
    rng = random.Random(seed)
    bokeh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bdraw = ImageDraw.Draw(bokeh)
    for _ in range(count // 2):
        r = rng.randint(14, 58)
        x = rng.randint(40, W - 40)
        y = rng.randint(240, H - 320)
        a = rng.randint(22, 62)
        bdraw.ellipse([x - r, y - r, x + r, y + r], fill=(color[0], color[1], color[2], a))
    bokeh = bokeh.filter(ImageFilter.GaussianBlur(radius=14))
    canvas.alpha_composite(bokeh)

    specks = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(specks)
    for _ in range(count):
        r = rng.randint(3, 8)
        x = rng.randint(60, W - 60)
        y = rng.randint(260, H - 340)
        a = rng.randint(90, 190)
        sdraw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, a))
    canvas.alpha_composite(specks)


def draw_cta_pill(canvas: Image.Image, box: List[int], bg_rgb: Tuple[int, int, int], text_rgb: Tuple[int, int, int], label: str = "SHOP ON AMAZON  ->") -> None:
    W, H = canvas.size
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([box[0], box[1] + 8, box[2], box[3] + 8], radius=44, fill=(0, 0, 0, 68))
    sh = sh.filter(ImageFilter.GaussianBlur(radius=12))
    canvas.alpha_composite(sh)
    draw = ImageDraw.Draw(canvas)
    rad = (box[3] - box[1]) // 2
    draw.rounded_rectangle(box, radius=rad, fill=bg_rgb)
    f = get_font(32, bold=True)
    draw.text(((box[0] + box[2]) // 2, (box[1] + box[3]) // 2), label, fill=text_rgb, font=f, anchor="mm")


def draw_footer_pill(canvas: Image.Image, text: str) -> None:
    """Draws a crisp, high-contrast disclosure pill at the bottom so text is always 100% readable."""
    W, H = canvas.size
    pill_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(pill_layer)
    f = get_font(20, bold=False)
    tw = int(pdraw.textlength(text, font=f))
    pw = min(W - 80, tw + 44)
    pdraw.rounded_rectangle([(W - pw) // 2, 1424, (W + pw) // 2, 1468], radius=22, fill=(0, 0, 0, 140))
    canvas.alpha_composite(pill_layer)
    draw = ImageDraw.Draw(canvas)
    draw.text((W // 2, 1446), text, fill=(255, 255, 255), font=f, anchor="mm")


def fit_font(draw: ImageDraw.ImageDraw, text: str, max_w: int, start_size: int, min_size: int = 18, bold: bool = True) -> ImageFont.FreeTypeFont:
    size = start_size
    f = get_font(size, bold=bold)
    while draw.textlength(text, font=f) > max_w and size > min_size:
        size -= 2
        f = get_font(size, bold=bold)
    return f


def render_pin_image(product: Dict[str, Any], out_path: Path) -> Path:
    """
    Renders a crisp, agency-grade 1000x1500 (2:3) Commercial Product Poster Ad.
    - Supports optional custom AI/Photoshop poster override at assets/posters/<id>.png
    - Uses zero-artifact Studio Floating Product Card + 3D shadow
    - Rotates across 4 clean layouts: SPLIT_EDITORIAL, CURVED_STUDIO, RADIAL_GLOW, DARK_LUXE
    - Zero mid-word text clipping and 100% readable #ad #affiliate disclosure pill
    """
    custom_poster = ROOT / "assets" / "posters" / f"{product.get('id', '')}.png"
    if custom_poster.exists() and custom_poster.is_file():
        im = Image.open(custom_poster).convert("RGB")
        if im.size != (1000, 1500):
            im = im.resize((1000, 1500), Image.Resampling.LANCZOS)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        im.save(out_path, format="PNG", optimize=True)
        return out_path

    W, H = 1000, 1500
    board = product.get("board", "Kids")
    pid = product.get("id", "kids_01")
    seed_num = sum(ord(c) for c in pid)
    palettes = COMMERCIAL_PALETTES.get(board, COMMERCIAL_PALETTES["Kids"])
    pal = palettes[seed_num % len(palettes)]
    style_idx = seed_num % 4

    img_path = ROOT / product.get("image_file", "")
    prod_card = None
    if img_path.exists() and img_path.is_file():
        prod_card, _ = extract_product_cutout(img_path, max_w=780, max_h=670)

    hook = (product.get("hook") or product.get("title", "Smart Daily Find")).upper().strip("!")
    features = product.get("features") or ["Parent & Pet Approved", "Daily Smart Essential", "Great Gift Idea"]
    short_title = product.get("title", "")

    if style_idx == 0:
        # ------------------------------------------------------------------
        # STYLE 0: SPLIT_EDITORIAL (50/50 vertical split + inverted giant headline)
        # ------------------------------------------------------------------
        canvas = Image.new("RGBA", (W, H), pal["light"] + (255,))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([0, 0, W // 2, H], fill=pal["dark"] + (255,))

        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([120, -180, 880, 420], fill=(255, 255, 255, 42))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=60))
        canvas.alpha_composite(glow)
        draw = ImageDraw.Draw(canvas)

        fk = get_font(22, bold=True)
        draw.text((48, 52), "DAILY SMART FINDS", fill=pal["text_on_dark"], font=fk, anchor="lm")
        draw.text((W - 48, 52), f"{board.upper()} MUST-HAVE", fill=pal["dark"], font=fk, anchor="rm")

        words = hook.split()
        mid_w = max(1, len(words) // 2)
        left_txt = " ".join(words[:mid_w])
        right_txt = " ".join(words[mid_w:]) or "MUST HAVE"
        f_l = fit_font(draw, left_txt, 430, 82, 42, bold=True)
        f_r = fit_font(draw, right_txt, 430, 82, 42, bold=True)
        f_big = get_font(min(f_l.size, f_r.size), bold=True)
        draw.text((W // 4, 174), left_txt, fill=pal["light"], font=f_big, anchor="mm")
        draw.text((3 * W // 4, 174), right_txt, fill=pal["dark"], font=f_big, anchor="mm")

        sub_l = features[0].upper()
        sub_r = (features[1] if len(features) > 1 else "AMAZON FIND").upper()
        f_sl = fit_font(draw, sub_l, 430, 23, 16, bold=True)
        f_sr = fit_font(draw, sub_r, 430, 23, 16, bold=True)
        f_sub = get_font(min(f_sl.size, f_sr.size), bold=True)
        draw.text((W // 4, 252), sub_l, fill=(255, 240, 228), font=f_sub, anchor="mm")
        draw.text((3 * W // 4, 252), sub_r, fill=pal["dark"], font=f_sub, anchor="mm")

        if prod_card is not None:
            paste_floating_product(canvas, prod_card, W // 2, 680, add_ground_shadow=True)

        strip = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(strip).rounded_rectangle([64, 1068, W - 64, 1254], radius=28, fill=(255, 255, 255, 242))
        canvas.alpha_composite(strip)
        draw = ImageDraw.Draw(canvas)
        f_t = get_font(31, bold=True)
        t_lines = textwrap.wrap(short_title, width=42)[:2]
        ty = 1118 if len(t_lines) == 2 else 1138
        for ln in t_lines:
            draw.text((W // 2, ty), ln, fill=pal["text_on_light"], font=f_t, anchor="mm")
            ty += 38

        bullet_str = "  •  ".join(features[:2])
        f_b = fit_font(draw, bullet_str, 810, 23, 17, bold=False)
        draw.text((W // 2, 1216), bullet_str, fill=pal["dark"], font=f_b, anchor="mm")

        draw_cta_pill(canvas, [490, 1292, 936, 1382], pal["dark"], (255, 255, 255), "SHOP ON AMAZON  ->")
        draw = ImageDraw.Draw(canvas)
        draw.text((64, 1337), "@dailysmartfindsusahub", fill=pal["light"], font=get_font(24, bold=True), anchor="lm")
        draw_footer_pill(canvas, "Tap Pin link to view on Amazon  •  #ad #affiliate")

    elif style_idx == 1:
        # ------------------------------------------------------------------
        # STYLE 1: CURVED_STUDIO (Organic sweeping two-tone curve + layered bold type)
        # ------------------------------------------------------------------
        canvas = Image.new("RGBA", (W, H), pal["light"] + (255,))
        draw = ImageDraw.Draw(canvas)
        draw.ellipse([-520, -180, 620, 1680], fill=pal["dark"] + (255,))
        draw_studio_sparkles(canvas, pal["glow"], seed_num + 11, count=18)

        draw = ImageDraw.Draw(canvas)
        draw.rounded_rectangle([W - 320, 48, W - 48, 102], radius=27, fill=pal["dark"])
        draw.text((W - 184, 75), f"DAILY SMART • {board.upper()}", fill=(255, 255, 255), font=get_font(20, bold=True), anchor="mm")

        hook_lines = textwrap.wrap(hook, width=12)[:2]
        f_stack = get_font(88, bold=True)
        while any(draw.textlength(ln, font=f_stack) > 540 for ln in hook_lines) and f_stack.size > 48:
            f_stack = get_font(f_stack.size - 4, bold=True)
        sy = 165
        for ln in hook_lines:
            draw.text((62, sy), ln, fill=pal["light"], font=f_stack, anchor="lm")
            sy += int(f_stack.size * 1.08)

        if prod_card is not None:
            p_sized = prod_card.copy()
            p_sized.thumbnail((720, 660), Image.Resampling.LANCZOS)
            paste_floating_product(canvas, p_sized, W // 2, 690, add_ground_shadow=True)

        draw = ImageDraw.Draw(canvas)
        fy = 1105
        f_ft = get_font(24, bold=True)
        for feat in features[:3]:
            txt = f"✓  {feat}"
            f_cur = fit_font(draw, txt, 800, 24, 18, bold=True)
            pw = int(draw.textlength(txt, font=f_cur)) + 48
            draw.rounded_rectangle([62, fy - 22, 62 + pw, fy + 22], radius=22, fill=(255, 255, 255, 242))
            draw.text((86, fy), txt, fill=pal["dark"], font=f_cur, anchor="lm")
            fy += 54

        draw_cta_pill(canvas, [490, 1292, 938, 1382], pal["dark"], (255, 255, 255), "SHOP ON AMAZON  ->")
        draw = ImageDraw.Draw(canvas)
        draw.text((62, 1337), "amazpin116.github.io", fill=pal["light"], font=get_font(23, bold=True), anchor="lm")
        draw_footer_pill(canvas, "Amazon Associate Find  •  #ad #affiliate")

    elif style_idx == 2:
        # ------------------------------------------------------------------
        # STYLE 2: RADIAL_GLOW (Vibrant spotlight glow + studio sparkles)
        # ------------------------------------------------------------------
        canvas = make_radial_glow_bg(W, H, pal["glow"], pal["dark"], cy_ratio=0.45)
        draw_studio_sparkles(canvas, (255, 255, 255), seed_num + 23, count=28)

        halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(halo).ellipse([170, 320, 830, 980], fill=(255, 255, 255, 85))
        halo = halo.filter(ImageFilter.GaussianBlur(radius=55))
        canvas.alpha_composite(halo)

        draw = ImageDraw.Draw(canvas)
        badge = f"DAILY SMART FINDS  •  {board.upper()} FAVORITE"
        fb = get_font(23, bold=True)
        bw = int(draw.textlength(badge, font=fb)) + 56
        draw.rounded_rectangle([(W - bw) // 2, 46, (W + bw) // 2, 98], radius=26, fill=(0, 0, 0, 95))
        draw.text((W // 2, 72), badge, fill=(255, 255, 255), font=fb, anchor="mm")

        h_lines = textwrap.wrap(hook, width=18)[:2]
        f_h = get_font(66, bold=True)
        while any(draw.textlength(ln, font=f_h) > 880 for ln in h_lines) and f_h.size > 44:
            f_h = get_font(f_h.size - 4, bold=True)
        hy = 165 if len(h_lines) == 2 else 198
        for ln in h_lines:
            draw.text((W // 2 + 3, hy + 4), ln, fill=(0, 0, 0, 95), font=f_h, anchor="mm")
            draw.text((W // 2, hy), ln, fill=(255, 255, 255), font=f_h, anchor="mm")
            hy += 76

        if prod_card is not None:
            paste_floating_product(canvas, prod_card, W // 2, 665, add_ground_shadow=True)

        glass = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(glass).rounded_rectangle([68, 1040, W - 68, 1272], radius=32, fill=(14, 18, 22, 165), outline=(255, 255, 255, 70), width=2)
        canvas.alpha_composite(glass)
        draw = ImageDraw.Draw(canvas)
        t_lines = textwrap.wrap(short_title, width=40)[:2]
        ty = 1090 if len(t_lines) == 2 else 1106
        for ln in t_lines:
            draw.text((W // 2, ty), ln, fill=(255, 255, 255), font=get_font(30, bold=True), anchor="mm")
            ty += 38
        fy = 1178
        for feat in features[:2]:
            f_cur = fit_font(draw, f"★  {feat}", 800, 25, 19, bold=True)
            draw.text((W // 2, fy), f"★  {feat}", fill=pal["glow"], font=f_cur, anchor="mm")
            fy += 40

        draw_cta_pill(canvas, [180, 1300, 820, 1392], (255, 255, 255), pal["dark"], "SHOP ON AMAZON  ->")
        draw_footer_pill(canvas, "Tap Pin link to view on Amazon  •  #ad #affiliate")

    else:
        # ------------------------------------------------------------------
        # STYLE 3: DARK_LUXE (Deep studio vignette + giant watermark + warm glow)
        # ------------------------------------------------------------------
        deep_edge = tuple(max(10, int(c * 0.48)) for c in pal["dark"])
        canvas = make_radial_glow_bg(W, H, pal["mid"], deep_edge, cy_ratio=0.46)
        draw_studio_sparkles(canvas, pal["glow"], seed_num + 37, count=22)

        wm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        wdraw = ImageDraw.Draw(wm)
        wm_word = (hook.split()[0] if hook.split() else "SMART")[:9]
        wdraw.text((W // 2, 560), wm_word, fill=(255, 255, 255, 26), font=get_font(195, bold=True), anchor="mm")
        canvas.alpha_composite(wm)

        draw = ImageDraw.Draw(canvas)
        draw.text((W // 2, 68), f"CURATED {board.upper()} ESSENTIAL", fill=pal["glow"], font=get_font(24, bold=True), anchor="mm")

        h_lines = textwrap.wrap(hook, width=18)[:2]
        f_h = get_font(66, bold=True)
        while any(draw.textlength(ln, font=f_h) > 880 for ln in h_lines) and f_h.size > 44:
            f_h = get_font(f_h.size - 4, bold=True)
        hy = 148 if len(h_lines) == 2 else 182
        for ln in h_lines:
            draw.text((W // 2, hy), ln, fill=(255, 255, 255), font=f_h, anchor="mm")
            hy += 74

        ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse([190, 355, 810, 975], outline=(pal["glow"][0], pal["glow"][1], pal["glow"][2], 95), width=4)
        canvas.alpha_composite(ring)

        if prod_card is not None:
            paste_floating_product(canvas, prod_card, W // 2, 665, add_ground_shadow=True)

        draw = ImageDraw.Draw(canvas)
        t_lines = textwrap.wrap(short_title, width=42)[:2]
        ty = 1068
        for ln in t_lines:
            draw.text((W // 2, ty), ln, fill=(255, 255, 255), font=get_font(30, bold=True), anchor="mm")
            ty += 38

        fy = 1170
        for feat in features[:2]:
            txt = f"+  {feat}"
            f_cur = fit_font(draw, txt, 780, 24, 18, bold=True)
            pw = int(draw.textlength(txt, font=f_cur)) + 52
            draw.rounded_rectangle([(W - pw) // 2, fy - 22, (W + pw) // 2, fy + 22], radius=22, fill=(255, 255, 255, 32), outline=pal["glow"], width=2)
            draw.text((W // 2, fy), txt, fill=(255, 255, 255), font=f_cur, anchor="mm")
            fy += 56

        draw_cta_pill(canvas, [180, 1298, 820, 1390], pal["glow"], deep_edge, "SHOP ON AMAZON  ->")
        draw_footer_pill(canvas, "@dailysmartfindsusahub  •  #ad #affiliate")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, format="PNG", optimize=True)
    return out_path


def render_problem_scene_frame(product: Dict[str, Any], out_path: Path) -> Path:
    W, H = 1080, 1920
    theme = get_theme(product.get("board", "Kids"))
    bg = make_vertical_gradient(W, H, theme["accent"], theme["accent_dark"]).convert("RGB")
    draw = ImageDraw.Draw(bg)

    font_tag = get_font(36, bold=True)
    draw.rounded_rectangle([320, 520, 760, 595], radius=36, fill=(255, 255, 255))
    draw.text((W // 2, 558), "WAIT A SECOND...", fill=theme["accent_dark"], font=font_tag, anchor="mm")

    prob = product.get("problem_hook") or f"Still struggling without {product.get('title', 'this')}?"
    font_prob = get_font(74, bold=True)
    lines = textwrap.wrap(prob, width=16)[:4]
    y = 760
    for line in lines:
        draw.text((W // 2, y), line, fill=(255, 255, 255), font=font_prob, anchor="mm")
        y += 96

    font_sub = get_font(42, bold=True)
    draw.text((W // 2, 1340), "Here is the smarter fix ->", fill=(255, 235, 210), font=font_sub, anchor="mm")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bg.save(out_path, format="PNG")
    return out_path


def ffmpeg_clip_from_image(image_path: Path, out_mp4: Path, duration: float, zoom_in: bool = True) -> Path:
    frames = max(30, int(duration * 30))
    if zoom_in:
        zp = f"zoompan=z='min(zoom+0.0010,1.10)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30"
    else:
        zp = f"zoompan=z='1.04':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1080x1920:fps=30"
    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", str(image_path),
        "-vf", f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,{zp},format=yuv420p",
        "-t", f"{duration:.2f}",
        "-r", "30", "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-an",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_mp4


def normalize_video_clip(src_mp4: Path, out_mp4: Path, max_duration: float = 5.5) -> Path:
    cmd = [
        "ffmpeg", "-y",
        "-i", str(src_mp4),
        "-t", f"{max_duration:.2f}",
        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30,format=yuv420p",
        "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-an",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_mp4


def try_render_ltx_scene(product: Dict[str, Any], fallback_in_use: Path, out_scene_mp4: Path) -> Path:
    ltx_enabled = (os.getenv("LTX_ENABLED") or "false").strip().lower() == "true"
    space_id = (os.getenv("LTX_SPACE_ID") or "Lightricks/ltx-video-distilled").strip()
    tokens = parse_hf_tokens()

    if ltx_enabled and tokens and fallback_in_use.exists():
        try:
            from gradio_client import Client, handle_file
            random.shuffle(tokens)
            prompt = product.get("ltx_prompt") or (
                f"Realistic commercial video of {product.get('title')} being used naturally, "
                "physically accurate motion, soft daylight, no distortion, sharp focus"
            )
            for tok in tokens[:5]:
                try:
                    client = Client(space_id, hf_token=tok)
                    result = client.predict(
                        prompt=prompt,
                        image=handle_file(str(fallback_in_use)),
                        api_name="/image_to_video",
                    )
                    video_path = result[0] if isinstance(result, (list, tuple)) else result
                    if isinstance(video_path, dict):
                        video_path = video_path.get("video") or video_path.get("path")
                    if video_path and os.path.exists(str(video_path)):
                        normalize_video_clip(Path(str(video_path)), out_scene_mp4, max_duration=5.5)
                        print(f"[LTX] Scene 2 generated via {space_id}")
                        return out_scene_mp4
                except Exception as e:
                    print(f"[LTX] Token attempt failed ({e}), trying next...")
        except Exception as e:
            print(f"[LTX] Client error ({e}), using FFmpeg fallback for Scene 2.")

    print("[Video] Scene 2 using FFmpeg Ken Burns on real in-use product photo.")
    return ffmpeg_clip_from_image(fallback_in_use, out_scene_mp4, duration=5.0, zoom_in=True)


def render_logical_video_ad(product: Dict[str, Any], poster_image: Path, out_video: Path) -> Path:
    out_video.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        s1_img = render_problem_scene_frame(product, tmp_dir / "s1.png")
        s1_mp4 = ffmpeg_clip_from_image(s1_img, tmp_dir / "s1.mp4", duration=2.5, zoom_in=True)

        in_use_path = ROOT / product.get("in_use_file", "")
        scene2_src = in_use_path if in_use_path.exists() else poster_image
        s2_mp4 = try_render_ltx_scene(product, scene2_src, tmp_dir / "s2.mp4")

        s3_canvas = Image.new("RGB", (1080, 1920), get_theme(product.get("board", "Kids"))["bot_bg"])
        p_im = Image.open(poster_image).convert("RGB")
        p_im.thumbnail((1040, 1840), Image.Resampling.LANCZOS)
        s3_canvas.paste(p_im, ((1080 - p_im.width) // 2, (1920 - p_im.height) // 2))
        s3_img = tmp_dir / "s3.png"
        s3_canvas.save(s3_img, format="PNG")
        s3_mp4 = ffmpeg_clip_from_image(s3_img, tmp_dir / "s3.mp4", duration=3.0, zoom_in=False)

        concat_list = tmp_dir / "concat.txt"
        concat_list.write_text(
            f"file '{s1_mp4}'\nfile '{s2_mp4}'\nfile '{s3_mp4}'\n",
            encoding="utf-8",
        )
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(out_video),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out_video


def build_policy_description(product: Dict[str, Any]) -> str:
    base = f"{product['description']}\n\n{AFFILIATE_DISCLOSURE}\n{product['hashtags']}"
    return base[:500]


def run_preflight(_args: argparse.Namespace) -> None:
    print("=== Preflight Audit ===")
    print(f"API Base: {get_api_base()}")
    print(f"PINTEREST_APP_ID set: {bool(os.getenv('PINTEREST_APP_ID'))}")
    print(f"PINTEREST_APP_SECRET set: {bool(os.getenv('PINTEREST_APP_SECRET'))}")
    print(f"PINTEREST_REFRESH_TOKEN set: {bool(os.getenv('PINTEREST_REFRESH_TOKEN'))}")
    print(f"PINTEREST_ACCESS_TOKEN set: {bool(os.getenv('PINTEREST_ACCESS_TOKEN'))}")
    print(f"PINTEREST_BOARD_IDS_JSON set: {bool(os.getenv('PINTEREST_BOARD_IDS_JSON'))}")
    print(f"HF_TOKENS count: {len(parse_hf_tokens())}")
    print(f"LTX_ENABLED: {os.getenv('LTX_ENABLED', 'false')}")
    print(f"ENABLE_AUTO_UPLOAD: {os.getenv('ENABLE_AUTO_UPLOAD', 'false')}")
    products = load_json(PRODUCTS_FILE, [])
    existing_imgs = sum(1 for p in products if (ROOT / p.get("image_file", "")).exists())
    existing_use = sum(1 for p in products if (ROOT / p.get("in_use_file", "")).exists())
    print(f"Products: {len(products)} | Main images: {existing_imgs}/{len(products)} | In-use images: {existing_use}/{len(products)}")


def run_list_boards(_args: argparse.Namespace) -> None:
    api_base = get_api_base()
    token = get_access_token()
    resp = requests.get(
        f"{api_base}/boards",
        headers={"Authorization": f"Bearer {token}"},
        params={"page_size": 50},
        timeout=30,
    )
    resp.raise_for_status()
    items = resp.json().get("items", [])
    print(f"Found {len(items)} board(s):")
    mapping: Dict[str, str] = {}
    for b in items:
        name = b.get("name", "")
        bid = b.get("id", "")
        print(f"  - {name} -> {bid}")
        lname = name.lower()
        if "kid" in lname:
            mapping["Kids"] = bid
        elif "pet" in lname:
            mapping["Pets"] = bid
        else:
            mapping[name] = bid

    print("\nReady-to-paste PINTEREST_BOARD_IDS_JSON Secret:")
    print(json.dumps(mapping))


def run_demo(_args: argparse.Namespace) -> None:
    products = load_json(PRODUCTS_FILE, [])
    if not products:
        raise RuntimeError("products.json is empty.")
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    kids_sample = next((p for p in products if p.get("board") == "Kids"), products[0])
    pets_sample = next((p for p in products if p.get("board") == "Pets"), products[-1])

    k_img = PREVIEW_DIR / f"demo_{kids_sample['id']}.png"
    render_pin_image(kids_sample, k_img)
    print(f"[Demo] Rendered Kids poster pin: {k_img}")

    p_img = PREVIEW_DIR / f"demo_{pets_sample['id']}.png"
    render_pin_image(pets_sample, p_img)
    print(f"[Demo] Rendered Pets poster pin: {p_img}")

    vid_out = PREVIEW_DIR / f"demo_{kids_sample['id']}_ad.mp4"
    render_logical_video_ad(kids_sample, k_img, vid_out)
    print(f"[Demo] Rendered 3-scene logical video ad: {vid_out}")


def run_plan_build(args: argparse.Namespace) -> None:
    now_ist = dt.datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")
    state = load_json(STATE_FILE, {"posted_ids": [], "last_plan_date": None, "weekly_off_days": {}})

    iso_week = now_ist.strftime("%Y-W%W")
    off_days = state.setdefault("weekly_off_days", {})
    if iso_week not in off_days:
        off_days[iso_week] = random.randint(0, 4)
    if now_ist.weekday() == off_days[iso_week] and not args.force:
        print(f"[Plan] Today ({today_str}) is the scheduled random weekly off-day. Skipping build.")
        save_json(STATE_FILE, state)
        return

    products = load_json(PRODUCTS_FILE, [])
    posted = set(state.get("posted_ids", []))
    available = [p for p in products if p["id"] not in posted]
    if len(available) < 2:
        state["posted_ids"] = []
        available = list(products)

    batch_size = random.randint(2, 3)
    chosen = random.sample(available, k=min(batch_size, len(available)))

    QUEUE_PENDING.mkdir(parents=True, exist_ok=True)
    base_slots = [23, 0, 1, 2, 3]
    selected_hours = sorted(random.sample(base_slots, k=len(chosen)))

    manifest_rows = []
    for idx, (prod, hr) in enumerate(zip(chosen, selected_hours)):
        minute = random.randint(5, 50)
        slot_date = now_ist.date() if hr >= 23 else (now_ist.date() + dt.timedelta(days=1))
        sched_ist = dt.datetime(slot_date.year, slot_date.month, slot_date.day, hr, minute, tzinfo=IST)

        pin_uid = f"{today_str}_{prod['id']}_{idx+1}"
        img_file = QUEUE_PENDING / f"{pin_uid}.png"
        render_pin_image(prod, img_file)

        pin_type = "video" if idx == 0 and (os.getenv("LTX_ENABLED", "false").lower() == "true") else "image"
        media_file = img_file
        if pin_type == "video":
            vid_file = QUEUE_PENDING / f"{pin_uid}.mp4"
            render_logical_video_ad(prod, img_file, vid_file)
            media_file = vid_file

        meta = {
            "pin_uid": pin_uid,
            "product_id": prod["id"],
            "board": prod["board"],
            "title": prod["title"][:100],
            "description": build_policy_description(prod),
            "link": prod["affiliate_url"],
            "pin_type": pin_type,
            "media_file": str(media_file.relative_to(ROOT)),
            "cover_image": str(img_file.relative_to(ROOT)),
            "scheduled_ist": sched_ist.isoformat(),
            "scheduled_utc": sched_ist.astimezone(dt.timezone.utc).isoformat(),
            "status": "pending",
        }
        save_json(QUEUE_PENDING / f"{pin_uid}.json", meta)
        manifest_rows.append(meta)
        print(f"[Plan] Queued {pin_uid} ({pin_type}) for {sched_ist.strftime('%Y-%m-%d %H:%M IST')}")

    csv_path = QUEUE_PENDING / f"manifest_{today_str}.csv"
    if manifest_rows:
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()))
            writer.writeheader()
            writer.writerows(manifest_rows)

    state["last_plan_date"] = today_str
    save_json(STATE_FILE, state)


def publish_image_pin(api_base: str, token: str, board_id: str, meta: Dict[str, Any]) -> Dict[str, Any]:
    img_path = ROOT / meta["cover_image"]
    b64_data = base64.b64encode(img_path.read_bytes()).decode("utf-8")
    payload = {
        "board_id": board_id,
        "title": meta["title"],
        "description": meta["description"],
        "link": meta["link"],
        "media_source": {
            "source_type": "image_base64",
            "content_type": "image/png",
            "data": b64_data,
        },
    }
    resp = requests.post(
        f"{api_base}/pins",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()


def run_publish(args: argparse.Namespace) -> None:
    auto_upload = (os.getenv("ENABLE_AUTO_UPLOAD") or "false").strip().lower() == "true"
    if not auto_upload and not args.force:
        print("[Publish] ENABLE_AUTO_UPLOAD is false. Skipping live upload.")
        return

    board_ids = json.loads(os.getenv("PINTEREST_BOARD_IDS_JSON") or "{}")
    if not board_ids:
        raise RuntimeError("PINTEREST_BOARD_IDS_JSON secret is empty.")

    api_base = get_api_base()
    token = get_access_token()
    now_utc = dt.datetime.now(dt.timezone.utc)
    state = load_json(STATE_FILE, {"posted_ids": []})

    QUEUE_POSTED.mkdir(parents=True, exist_ok=True)
    pending_files = sorted(QUEUE_PENDING.glob("*.json"))
    published_count = 0

    for meta_path in pending_files:
        meta = load_json(meta_path, {})
        if meta.get("status") != "pending":
            continue
        sched_utc = dt.datetime.fromisoformat(meta["scheduled_utc"])
        if now_utc < sched_utc and not args.force:
            continue

        board_name = meta["board"]
        board_id = board_ids.get(board_name)
        if not board_id:
            print(f"[Publish] Missing board_id for '{board_name}', skipping {meta['pin_uid']}")
            continue

        res = publish_image_pin(api_base, token, board_id, meta)
        meta["status"] = "posted"
        meta["pinterest_pin_id"] = res.get("id")
        meta["posted_utc"] = now_utc.isoformat()

        save_json(QUEUE_POSTED / meta_path.name, meta)
        meta_path.unlink(missing_ok=True)
        for rel in (meta.get("media_file"), meta.get("cover_image")):
            if rel:
                p = ROOT / rel
                if p.exists():
                    shutil.move(str(p), str(QUEUE_POSTED / p.name))

        state.setdefault("posted_ids", []).append(meta["product_id"])
        state["last_publish_utc"] = now_utc.isoformat()
        published_count += 1
        print(f"[Publish] Posted {meta['pin_uid']} -> Pin ID {res.get('id')}")

    save_json(STATE_FILE, state)
    print(f"[Publish] Done. Published {published_count} pin(s).")


def run_mark_posted(args: argparse.Namespace) -> None:
    if not args.pin_uid:
        print("Provide --pin-uid to mark a queued item as posted.")
        return
    meta_path = QUEUE_PENDING / f"{args.pin_uid}.json"
    if not meta_path.exists():
        print(f"Not found: {meta_path}")
        return
    meta = load_json(meta_path, {})
    meta["status"] = "posted_manual"
    QUEUE_POSTED.mkdir(parents=True, exist_ok=True)
    save_json(QUEUE_POSTED / meta_path.name, meta)
    meta_path.unlink(missing_ok=True)
    state = load_json(STATE_FILE, {"posted_ids": []})
    state.setdefault("posted_ids", []).append(meta.get("product_id"))
    save_json(STATE_FILE, state)
    print(f"Marked {args.pin_uid} as posted.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily Smart Finds USA Pinterest Automation")
    parser.add_argument(
        "--mode",
        required=True,
        choices=["preflight", "list-boards", "demo", "plan-build", "publish", "mark-posted"],
    )
    parser.add_argument("--force", action="store_true", help="Ignore off-day / schedule checks")
    parser.add_argument("--pin-uid", default="", help="Pin UID for mark-posted mode")
    args = parser.parse_args()

    dispatch = {
        "preflight": run_preflight,
        "list-boards": run_list_boards,
        "demo": run_demo,
        "plan-build": run_plan_build,
        "publish": run_publish,
        "mark-posted": run_mark_posted,
    }
    dispatch[args.mode](args)


if __name__ == "__main__":
    main()
