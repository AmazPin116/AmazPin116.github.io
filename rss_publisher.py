#!/usr/bin/env python3
"""
TopFindsUS - GitHub Pages + Pinterest RSS Auto-Publish Engine
- Uses modern 1000x1500 Poster-Ad rendering & 3-Scene Logical LTX Video Ads from pinterest_automation.py
- Publishes static product landing pages (p/<pin_uid>.html) with Amazon Affiliate button + #ad #affiliate disclosure
- Updates feed_kids.xml & feed_pets.xml (valid RSS 2.0 + Media RSS for Pinterest Auto-Publish)
- Updates index.html preserving Pinterest domain verification meta tag
- Anti-bot schedule: 1 random Mon-Fri off-day/week + 1 to 3 random daily pins
"""

import argparse
import datetime as dt
import email.utils
import html
import json
import os
import random
from pathlib import Path
from typing import Any, Dict, List

import pinterest_automation as pa

ROOT = Path(__file__).resolve().parent
SITE_URL = "https://amazpin116.github.io"
PINTEREST_VERIFY_CODE = "b649fa74236e7bfa617d0930c5808686"
PRODUCTS_FILE = ROOT / "products.json"
STATE_FILE = ROOT / "state.json"
PINS_DIR = ROOT / "pins"
PAGES_DIR = ROOT / "p"
VIDEO_OUT_DIR = ROOT / "video_out"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
AFFILIATE_DISCLOSURE = "#ad #affiliate — As an Amazon Associate, I earn from qualifying purchases."


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def render_product_page(prod: Dict[str, Any], pin_uid: str, poster_rel: str) -> Path:
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    page_path = PAGES_DIR / f"{pin_uid}.html"
    accent = "#e84a27" if prod.get("board") == "Kids" else "#127452"
    bg_soft = "#fff7f2" if prod.get("board") == "Kids" else "#f2fbf7"
    feats_html = "".join(f"<li>{html.escape(f)}</li>" for f in (prod.get("features") or []))
    title_esc = html.escape(prod["title"])
    hook_esc = html.escape(prod.get("hook", prod["title"]))
    desc_esc = html.escape(prod["description"])
    aff_url = html.escape(prod["affiliate_url"])
    img_url = f"{SITE_URL}/{poster_rel}"

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="p:domain_verify" content="{PINTEREST_VERIFY_CODE}"/>
  <title>{title_esc} — TopFindsUS</title>
  <meta name="description" content="{desc_esc}" />
  <meta property="og:title" content="{title_esc}" />
  <meta property="og:description" content="{desc_esc}" />
  <meta property="og:image" content="{img_url}" />
  <meta property="og:type" content="product" />
  <style>
    body {{ margin:0; font-family: system-ui, -apple-system, sans-serif; background:{bg_soft}; color:#1f2937; }}
    .wrap {{ max-width:680px; margin:28px auto; padding:24px; background:#fff; border-radius:20px; box-shadow:0 12px 32px rgba(0,0,0,0.08); }}
    .badge {{ display:inline-block; background:{accent}; color:#fff; padding:6px 14px; border-radius:999px; font-size:13px; font-weight:700; letter-spacing:0.4px; }}
    h1 {{ font-size:26px; margin:14px 0 8px; line-height:1.25; }}
    .hook {{ color:{accent}; font-weight:700; font-size:18px; margin:0 0 16px; }}
    .poster {{ width:100%; max-width:460px; display:block; margin:18px auto; border-radius:16px; box-shadow:0 8px 24px rgba(0,0,0,0.12); }}
    ul {{ padding-left:20px; line-height:1.7; font-weight:500; }}
    .cta {{ display:block; text-align:center; background:{accent}; color:#fff; text-decoration:none; font-weight:800; font-size:19px; padding:16px 24px; border-radius:999px; margin:22px 0 14px; }}
    .cta:hover {{ opacity:0.92; }}
    .disc {{ font-size:12px; color:#6b7280; text-align:center; margin-top:14px; }}
    .back {{ display:inline-block; margin-top:16px; color:{accent}; text-decoration:none; font-weight:600; font-size:14px; }}
  </style>
</head>
<body>
  <div class="wrap">
    <span class="badge">TOPFINDSUS &bull; {html.escape(prod.get("board", "Finds").upper())}</span>
    <h1>{title_esc}</h1>
    <p class="hook">{hook_esc}</p>
    <img class="poster" src="../{poster_rel}" alt="{title_esc}" />
    <p>{desc_esc}</p>
    <ul>{feats_html}</ul>
    <a class="cta" href="{aff_url}" target="_blank" rel="nofollow sponsored noopener">Shop on Amazon &rarr;</a>
    <p class="disc">{html.escape(AFFILIATE_DISCLOSURE)}</p>
    <a class="back" href="../index.html">&larr; Browse More Smart Finds</a>
  </div>
</body>
</html>
"""
    page_path.write_text(doc, encoding="utf-8")
    return page_path


def write_rss_feed(board: str, items: List[Dict[str, Any]], out_file: Path) -> None:
    board_title = f"TopFindsUS — {board}"
    feed_url = f"{SITE_URL}/{out_file.name}"
    now_rfc = email.utils.format_datetime(dt.datetime.now(dt.timezone.utc))

    item_blocks = []
    for it in items[:30]:
        title_xml = html.escape(it["title"][:100])
        desc_xml = html.escape(it["description"][:500])
        link_xml = html.escape(it["page_url"])
        img_xml = html.escape(it["image_url"])
        img_bytes = int(it.get("image_bytes", 150000))
        pub_rfc = it["pub_date_rfc"]
        item_blocks.append(
            f"""    <item>
      <title>{title_xml}</title>
      <link>{link_xml}</link>
      <guid isPermaLink="true">{link_xml}</guid>
      <pubDate>{pub_rfc}</pubDate>
      <description>{desc_xml}</description>
      <enclosure url="{img_xml}" length="{img_bytes}" type="image/png" />
      <media:content url="{img_xml}" medium="image" type="image/png" width="1000" height="1500" />
    </item>"""
        )

    rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{html.escape(board_title)}</title>
    <link>{SITE_URL}/</link>
    <atom:link href="{feed_url}" rel="self" type="application/rss+xml" />
    <description>Curated {html.escape(board)} essentials and smart everyday finds from TopFindsUS. #ad #affiliate</description>
    <language>en-us</language>
    <lastBuildDate>{now_rfc}</lastBuildDate>
{chr(10).join(item_blocks)}
  </channel>
</rss>
"""
    out_file.write_text(rss_xml, encoding="utf-8")


def write_index_html(rss_items: Dict[str, List[Dict[str, Any]]]) -> None:
    boards = sorted([b for b, lst in rss_items.items() if lst])
    all_items = []
    for b in boards:
        all_items.extend(rss_items.get(b, [])[:24])
    all_items.sort(key=lambda x: x.get("created_iso", ""), reverse=True)

    # Dynamic category tabs (All + every active board like Kids, Pets, Home, etc.)
    tabs = [f'    <button class="tab active" data-cat="all">All Finds ({len(all_items)})</button>']
    for b in boards:
        cnt = len(rss_items.get(b, [])[:24])
        tabs.append(f'    <button class="tab" data-cat="{html.escape(b.lower())}">{html.escape(b)} ({cnt})</button>')

    cards = []
    for it in all_items[:48]:
        rel_img = it["image_rel"]
        rel_page = it["page_rel"]
        b_name = it.get("board", "Finds")
        badge_bg = "#e84a27" if b_name == "Kids" else ("#127452" if b_name == "Pets" else "#2563eb")
        cards.append(
            f"""      <a class="card" data-cat="{html.escape(b_name.lower())}" href="{rel_page}">
        <img src="{rel_img}" alt="{html.escape(it['title'])}" loading="lazy" />
        <div class="meta">
          <span class="tag" style="background:{badge_bg}">{html.escape(b_name)}</span>
          <h3>{html.escape(it['title'])}</h3>
        </div>
      </a>"""
        )

    index_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="p:domain_verify" content="{PINTEREST_VERIFY_CODE}"/>
  <title>TopFindsUS — Kids &amp; Pets Essentials</title>
  <meta name="description" content="Curated everyday Amazon finds for Kids and Pets by TopFindsUS." />
  <style>
    body {{ margin:0; font-family: system-ui, -apple-system, sans-serif; background:#faf7f4; color:#1f2937; }}
    header {{ background:linear-gradient(135deg, #e84a27, #127452); color:#fff; padding:38px 20px 30px; text-align:center; }}
    header h1 {{ margin:0 0 8px; font-size:32px; }}
    header p {{ margin:0; opacity:0.95; font-size:16px; }}
    .tabs {{ display:flex; flex-wrap:wrap; justify-content:center; gap:10px; max-width:1120px; margin:24px auto 0; padding:0 20px; }}
    .tab {{ border:2px solid #e5e7eb; background:#fff; color:#374151; font-size:14px; font-weight:700; padding:10px 22px; border-radius:999px; cursor:pointer; transition:all 0.15s ease; }}
    .tab:hover {{ border-color:#e84a27; color:#e84a27; }}
    .tab.active {{ background:#111827; border-color:#111827; color:#fff; }}
    .grid {{ max-width:1120px; margin:26px auto 36px; padding:0 20px; display:grid; grid-template-columns:repeat(auto-fill, minmax(240px, 1fr)); gap:22px; }}
    .card {{ background:#fff; border-radius:16px; overflow:hidden; text-decoration:none; color:inherit; box-shadow:0 6px 18px rgba(0,0,0,0.06); transition:transform 0.15s ease; }}
    .card:hover {{ transform:translateY(-4px); }}
    .card.hidden {{ display:none; }}
    .card img {{ width:100%; aspect-ratio:2/3; object-fit:cover; display:block; }}
    .meta {{ padding:14px; }}
    .tag {{ display:inline-block; color:#fff; font-size:11px; font-weight:700; padding:3px 10px; border-radius:999px; text-transform:uppercase; }}
    .meta h3 {{ margin:8px 0 0; font-size:15px; line-height:1.35; }}
    footer {{ text-align:center; padding:30px 20px; font-size:13px; color:#6b7280; }}
    footer a {{ color:#e84a27; text-decoration:none; }}
  </style>
</head>
<body>
  <header>
    <h1>TopFindsUS</h1>
    <p>Curated, Parent &amp; Pet Approved Everyday Essentials</p>
  </header>
  <nav class="tabs" aria-label="Product Categories">
{chr(10).join(tabs)}
  </nav>
  <main class="grid" id="product-grid">
{chr(10).join(cards)}
  </main>
  <footer>
    <p>{html.escape(AFFILIATE_DISCLOSURE)}</p>
    <p><a href="privacy.html">Privacy Policy &amp; Disclosure</a> &bull; <a href="feed_kids.xml">Kids RSS</a> &bull; <a href="feed_pets.xml">Pets RSS</a></p>
  </footer>
  <script>
    const tabs = document.querySelectorAll('.tab');
    const cards = document.querySelectorAll('#product-grid .card');
    tabs.forEach(btn => {{
      btn.addEventListener('click', () => {{
        tabs.forEach(t => t.classList.remove('active'));
        btn.classList.add('active');
        const cat = btn.dataset.cat;
        cards.forEach(c => {{
          if (cat === 'all' || c.dataset.cat === cat) {{
            c.classList.remove('hidden');
          }} else {{
            c.classList.add('hidden');
          }}
        }});
      }});
    }});
  </script>
</body>
</html>
"""
    (ROOT / "index.html").write_text(index_doc, encoding="utf-8")


def publish_product(prod: Dict[str, Any], state: Dict[str, Any], today_str: str, idx: int, make_video: bool = False) -> None:
    PINS_DIR.mkdir(parents=True, exist_ok=True)
    pin_uid = f"{today_str}_{prod['id']}_{idx}"
    poster_path = PINS_DIR / f"{pin_uid}.png"
    pa.render_pin_image(prod, poster_path)

    poster_rel = f"pins/{pin_uid}.png"
    page_path = render_product_page(prod, pin_uid, poster_rel)
    page_rel = f"p/{page_path.name}"

    if make_video:
        VIDEO_OUT_DIR.mkdir(parents=True, exist_ok=True)
        vid_path = VIDEO_OUT_DIR / f"{pin_uid}_ad.mp4"
        try:
            pa.render_logical_video_ad(prod, poster_path, vid_path)
            print(f"[Video] Generated 3-scene logical video ad: {vid_path.name}")
        except Exception as e:
            print(f"[Video] Skipped video ad due to error: {e}")

    now_utc = dt.datetime.now(dt.timezone.utc)
    item = {
        "pin_uid": pin_uid,
        "product_id": prod["id"],
        "board": prod["board"],
        "title": prod["title"][:100],
        "description": pa.build_policy_description(prod),
        "page_rel": page_rel,
        "page_url": f"{SITE_URL}/{page_rel}",
        "image_rel": poster_rel,
        "image_url": f"{SITE_URL}/{poster_rel}",
        "image_bytes": poster_path.stat().st_size,
        "pub_date_rfc": email.utils.format_datetime(now_utc),
        "created_iso": now_utc.isoformat(),
    }

    board = prod["board"]
    state.setdefault("rss_items", {}).setdefault(board, []).insert(0, item)
    state["rss_items"][board] = state["rss_items"][board][:30]
    state.setdefault("posted_ids", []).append(prod["id"])
    print(f"[RSS] Added {pin_uid} to {board} feed ({item['page_url']})")


def repair_existing(products: List[Dict[str, Any]], state: Dict[str, Any]) -> None:
    """Re-renders all existing pin images, landing pages, URLs, RSS feeds, and index.html."""
    prod_map = {p["id"]: p for p in products}
    rss_items = state.get("rss_items", {})
    repaired = 0
    for board, items in rss_items.items():
        for it in items:
            pid = it.get("product_id")
            prod = prod_map.get(pid)
            if not prod:
                continue
            pin_uid = it["pin_uid"]
            poster_path = PINS_DIR / f"{pin_uid}.png"
            pa.render_pin_image(prod, poster_path)
            poster_rel = f"pins/{pin_uid}.png"
            page_path = render_product_page(prod, pin_uid, poster_rel)
            page_rel = f"p/{page_path.name}"

            it["title"] = prod["title"][:100]
            it["description"] = pa.build_policy_description(prod)
            it["page_rel"] = page_rel
            it["page_url"] = f"{SITE_URL}/{page_rel}"
            it["image_rel"] = poster_rel
            it["image_url"] = f"{SITE_URL}/{poster_rel}"
            it["image_bytes"] = poster_path.stat().st_size
            repaired += 1
    print(f"[Repair] Re-rendered {repaired} existing pin(s) & updated all URLs to {SITE_URL}")


def main() -> None:
    parser = argparse.ArgumentParser(description="TopFindsUS RSS Auto-Publisher")
    parser.add_argument("--mode", choices=["init", "daily", "force", "repair"], default="daily")
    args = parser.parse_args()

    products = load_json(PRODUCTS_FILE, [])
    if not products:
        raise RuntimeError("products.json is empty.")

    state = load_json(STATE_FILE, {"posted_ids": [], "rss_items": {"Kids": [], "Pets": []}, "weekly_off_days": {}})
    now_ist = dt.datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")

    if args.mode == "repair":
        repair_existing(products, state)
    elif args.mode == "init":
        kids_p = next(p for p in products if p["board"] == "Kids")
        pets_p = next(p for p in products if p["board"] == "Pets")
        publish_product(kids_p, state, today_str, 1, make_video=False)
        publish_product(pets_p, state, today_str, 2, make_video=False)
    else:
        iso_week = now_ist.strftime("%Y-W%W")
        off_days = state.setdefault("weekly_off_days", {})
        if iso_week not in off_days:
            off_days[iso_week] = random.randint(0, 4)  # Mon=0..Fri=4
        if args.mode == "daily" and now_ist.weekday() == off_days[iso_week]:
            print(f"[RSS] Today ({today_str}) is the random weekly off-day. Skipping publish.")
            save_json(STATE_FILE, state)
            return

        posted = set(state.get("posted_ids", []))
        available = [p for p in products if p["id"] not in posted]
        if len(available) < 3:
            state["posted_ids"] = []
            available = list(products)

        count = random.randint(1, 3)
        chosen = random.sample(available, k=min(count, len(available)))
        ltx_on = (os.getenv("LTX_ENABLED") or "true").strip().lower() == "true"

        for idx, prod in enumerate(chosen, start=1):
            publish_product(prod, state, today_str, idx, make_video=(idx == 1 and ltx_on))

    write_rss_feed("Kids", state["rss_items"].get("Kids", []), ROOT / "feed_kids.xml")
    write_rss_feed("Pets", state["rss_items"].get("Pets", []), ROOT / "feed_pets.xml")
    write_index_html(state["rss_items"])
    state["last_run_date"] = today_str
    save_json(STATE_FILE, state)
    print("[RSS] Updated feed_kids.xml, feed_pets.xml, and index.html successfully.")


if __name__ == "__main__":
    main()
