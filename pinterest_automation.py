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


def render_pin_image(product: Dict[str, Any], out_path: Path) -> Path:
    """Renders a modern, high-converting 1000x1500 (2:3) Pinterest Poster Ad."""
    W, H = 1000, 1500
    theme = get_theme(product.get("board", "Kids"))

    bg = make_vertical_gradient(W, H, theme["top_bg"], theme["bot_bg"]).convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    odraw.ellipse([-140, -120, 360, 380], fill=theme["blob1"])
    odraw.ellipse([680, 980, 1180, 1480], fill=theme["blob2"])
    bg = Image.alpha_composite(bg, overlay)
    draw = ImageDraw.Draw(bg)

    font_badge = get_font(25, bold=True)
    badge_text = theme["badge_label"]
    bw = int(draw.textlength(badge_text, font=font_badge)) + 68
    bx0 = (W - bw) // 2
    draw.rounded_rectangle([bx0, 44, bx0 + bw, 98], radius=27, fill=theme["accent"])
    draw.text((W // 2, 71), badge_text, fill=(255, 255, 255), font=font_badge, anchor="mm")

    hook = (product.get("hook") or product.get("title", "Smart Daily Find")).upper()
    font_hook = get_font(56, bold=True)
    wrapped_hook = textwrap.wrap(hook, width=20)[:2]
    hy = 158 if len(wrapped_hook) == 2 else 188
    for line in wrapped_hook:
        draw.text((W // 2, hy), line, fill=theme["dark_text"], font=font_hook, anchor="mm")
        hy += 66

    card_box = [76, 286, 924, 976]
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    sdraw.rounded_rectangle([card_box[0], card_box[1] + 14, card_box[2], card_box[3] + 14], radius=42, fill=(0, 0, 0, 42))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=20))
    bg = Image.alpha_composite(bg, shadow)
    draw = ImageDraw.Draw(bg)
    draw.rounded_rectangle(card_box, radius=42, fill=(255, 255, 255, 255), outline=(255, 255, 255, 255), width=2)

    img_path = ROOT / product.get("image_file", "")
    if img_path.exists() and img_path.is_file():
        prod_img = Image.open(img_path).convert("RGBA")
        prod_img.thumbnail((770, 620), Image.Resampling.LANCZOS)
        px = (W - prod_img.width) // 2
        py = card_box[1] + (card_box[3] - card_box[1] - prod_img.height) // 2
        mask = Image.new("L", prod_img.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, prod_img.width, prod_img.height], radius=24, fill=255)
        bg.paste(prod_img, (px, py), mask)
    else:
        font_ph = get_font(32, bold=True)
        draw.text((W // 2, 630), f"Add Image:\n{product.get('image_file')}", fill=(140, 140, 140), font=font_ph, anchor="mm", align="center")

    font_title = get_font(30, bold=True)
    title_lines = textwrap.wrap(product.get("title", ""), width=40)[:2]
    ty = 1026
    for line in title_lines:
        draw.text((W // 2, ty), line, fill=theme["dark_text"], font=font_title, anchor="mm")
        ty += 40

    features = product.get("features") or ["Smart Everyday Essential", "Parent & Pet Approved", "Great Gift Idea"]
    font_feat = get_font(25, bold=True)
    fy = 1130
    for feat in features[:3]:
        pill_text = f"+  {feat}"
        pw = min(820, int(draw.textlength(pill_text, font=font_feat)) + 56)
        px0 = (W - pw) // 2
        draw.rounded_rectangle([px0, fy - 24, px0 + pw, fy + 24], radius=24, fill=(255, 255, 255, 235), outline=theme["accent"], width=2)
        draw.text((W // 2, fy), pill_text, fill=theme["pill_text"], font=font_feat, anchor="mm")
        fy += 60

    cta_box = [200, 1326, 800, 1418]
    cta_shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(cta_shadow).rounded_rectangle([cta_box[0], cta_box[1] + 8, cta_box[2], cta_box[3] + 8], radius=46, fill=(0, 0, 0, 50))
    cta_shadow = cta_shadow.filter(ImageFilter.GaussianBlur(radius=10))
    bg = Image.alpha_composite(bg, cta_shadow)
    draw = ImageDraw.Draw(bg)
    draw.rounded_rectangle(cta_box, radius=46, fill=theme["accent"])
    font_cta = get_font(36, bold=True)
    draw.text((W // 2, 1372), "SHOP ON AMAZON   ->", fill=(255, 255, 255), font=font_cta, anchor="mm")

    font_foot = get_font(20, bold=False)
    draw.text((W // 2, 1458), "Tap Pin link to view current details on Amazon  •  #ad #affiliate", fill=theme["sub_text"], font=font_foot, anchor="mm")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    bg.convert("RGB").save(out_path, format="PNG", optimize=True)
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
