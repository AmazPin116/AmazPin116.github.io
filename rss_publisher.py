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


ALLOWED_IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def get_product_gallery(prod: Dict[str, Any]) -> List[str]:
    """
    Returns UNLIMITED, strictly isolated relative image paths belonging ONLY to this product.
    Zero cross-product mixing guaranteed!
    Automatically checks (in order, deduplicated):
      1. prod["image_file"] (main product photo)
      2. prod["in_use_file"] (in-use / lifestyle photo)
      3. prod["gallery_images"] (optional explicit list in products.json)
      4. assets/gallery/<product_id>/* (dedicated per-product folder — unlimited photos)
      5. assets/<board>/<product_id>/* (e.g., assets/kids/kids_01/* — unlimited photos)
      6. Same folder as image_file where filename starts strictly with "<product_id>_" or "<product_id>-"
         (strict delimiter ensures kids_01 never matches kids_010 or kids_02)
    """
    pid = str(prod.get("id", "")).strip()
    board_slug = str(prod.get("board", "")).strip().lower()
    found: List[str] = []
    seen = set()

    def _add(rel_str: str) -> None:
        rel_clean = str(rel_str or "").strip().replace("\\", "/").lstrip("/")
        if not rel_clean or rel_clean in seen:
            return
        full = ROOT / rel_clean
        if full.exists() and full.is_file() and full.suffix.lower() in ALLOWED_IMG_EXTS:
            seen.add(rel_clean)
            found.append(rel_clean)

    _add(prod.get("image_file", ""))
    _add(prod.get("in_use_file", ""))
    for extra in (prod.get("gallery_images") or []):
        _add(extra)

    safe_pid = bool(pid and "/" not in pid and "\\" not in pid and ".." not in pid)
    if safe_pid:
        # 4 & 5: Dedicated per-product folders (unlimited images)
        candidate_dirs = [ROOT / "assets" / "gallery" / pid]
        if board_slug and "/" not in board_slug and ".." not in board_slug:
            candidate_dirs.append(ROOT / "assets" / board_slug / pid)

        for gal_dir in candidate_dirs:
            if gal_dir.exists() and gal_dir.is_dir():
                for fp in sorted(gal_dir.iterdir(), key=lambda p: p.name.lower()):
                    if fp.is_file() and fp.suffix.lower() in ALLOWED_IMG_EXTS:
                        _add(str(fp.relative_to(ROOT)))

        # 6: Strictly prefixed files in the same folder as image_file (e.g., kids_01_2.jpg, kids_01_3.png)
        img_rel = str(prod.get("image_file", "")).strip()
        if img_rel:
            parent_dir = (ROOT / img_rel).parent
            if parent_dir.exists() and parent_dir.is_dir():
                pid_low = pid.lower()
                for fp in sorted(parent_dir.iterdir(), key=lambda p: p.name.lower()):
                    if fp.is_file() and fp.suffix.lower() in ALLOWED_IMG_EXTS:
                        stem_low = fp.stem.lower()
                        if stem_low == pid_low or stem_low.startswith(pid_low + "_") or stem_low.startswith(pid_low + "-"):
                            _add(str(fp.relative_to(ROOT)))

    return found


def render_product_page(prod: Dict[str, Any], pin_uid: str, poster_rel: str) -> Path:
    PAGES_DIR.mkdir(parents=True, exist_ok=True)
    page_path = PAGES_DIR / f"{pin_uid}.html"
    board = prod.get("board", "Finds")
    accent = "#ea580c" if board == "Kids" else "#0f766e"
    badge_bg = "#ffedd5" if board == "Kids" else "#ccfbf1"
    badge_fg = "#9a3412" if board == "Kids" else "#115e59"
    feats_html = "".join(f"<li>{html.escape(f)}</li>" for f in (prod.get("features") or []))
    title_esc = html.escape(prod["title"])
    hook_esc = html.escape(prod.get("hook", prod["title"]))
    desc_esc = html.escape(prod["description"])
    aff_url = html.escape(prod["affiliate_url"])
    img_url = f"{SITE_URL}/{poster_rel}"

    # Build strictly isolated UNLIMITED gallery: Generated Poster + ALL of this product's own images
    gallery_rels: List[str] = [poster_rel]
    for rel in get_product_gallery(prod):
        if rel not in gallery_rels:
            gallery_rels.append(rel)

    total_imgs = len(gallery_rels)
    thumbs_html = ""
    nav_arrows_html = ""
    counter_html = ""
    if total_imgs > 1:
        thumb_btns = []
        for idx, rel in enumerate(gallery_rels):
            active_cls = " active" if idx == 0 else ""
            label = "Poster" if idx == 0 else f"Photo {idx}"
            thumb_btns.append(
                f'          <button type="button" class="thumb{active_cls}" data-idx="{idx}" data-src="../{html.escape(rel)}" aria-label="View {label}">'
                f'<img src="../{html.escape(rel)}" alt="{title_esc} — {label}" loading="lazy" /></button>'
            )
        thumbs_html = f"""        <div class="gallery-meta">
          <span>{total_imgs} Product Photos</span>
          <span class="zoom-hint">Click photo to zoom</span>
        </div>
        <div class="thumb-strip" role="tablist" aria-label="Product Images">
{chr(10).join(thumb_btns)}
        </div>"""
        nav_arrows_html = """          <button type="button" class="nav-arrow prev" id="gal-prev" aria-label="Previous photo">&#8249;</button>
          <button type="button" class="nav-arrow next" id="gal-next" aria-label="Next photo">&#8250;</button>"""
        counter_html = f'          <span class="img-counter" id="img-counter">1 / {total_imgs}</span>'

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
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family: Inter, system-ui, -apple-system, sans-serif; background:#f1f5f9; color:#0f172a; }}
    .topbar {{ position:sticky; top:0; z-index:40; background:#0f172a; color:#fff; padding:14px 20px; border-bottom:1px solid rgba(255,255,255,0.08); }}
    .topbar-inner {{ max-width:1080px; margin:0 auto; display:flex; align-items:center; justify-content:space-between; gap:16px; }}
    .brand {{ display:flex; align-items:center; gap:8px; text-decoration:none; color:#fff; font-weight:800; font-size:20px; letter-spacing:-0.3px; }}
    .brand span {{ color:#fb923c; }}
    .back-btn {{ color:#e2e8f0; text-decoration:none; font-size:14px; font-weight:600; background:rgba(255,255,255,0.1); padding:8px 16px; border-radius:999px; transition:background 0.15s; }}
    .back-btn:hover {{ background:rgba(255,255,255,0.2); }}
    .container {{ max-width:1080px; margin:28px auto 48px; padding:0 18px; }}
    .crumb {{ font-size:13px; color:#64748b; margin-bottom:16px; }}
    .crumb a {{ color:#475569; text-decoration:none; font-weight:600; }}
    .product-shell {{ display:grid; grid-template-columns: minmax(300px, 450px) 1fr; gap:34px; background:#fff; border-radius:20px; padding:28px; box-shadow:0 10px 30px rgba(15,23,42,0.07); border:1px solid #e2e8f0; }}
    .media-col {{ display:flex; flex-direction:column; align-items:center; gap:12px; }}
    .stage {{ position:relative; width:100%; max-width:440px; background:#f8fafc; border-radius:16px; border:1px solid #e2e8f0; overflow:hidden; display:flex; align-items:center; justify-content:center; min-height:380px; }}
    .poster {{ width:100%; max-height:580px; object-fit:contain; display:block; cursor:zoom-in; transition:opacity 0.15s ease; }}
    .nav-arrow {{ position:absolute; top:50%; transform:translateY(-50%); width:40px; height:40px; border-radius:999px; border:none; background:rgba(15,23,42,0.72); color:#fff; font-size:26px; line-height:1; cursor:pointer; display:flex; align-items:center; justify-content:center; transition:background 0.15s, transform 0.15s; z-index:4; }}
    .nav-arrow:hover {{ background:rgba(249,115,22,0.95); transform:translateY(-50%) scale(1.06); }}
    .nav-arrow.prev {{ left:10px; }}
    .nav-arrow.next {{ right:10px; }}
    .img-counter {{ position:absolute; bottom:10px; right:10px; background:rgba(15,23,42,0.78); color:#fff; font-size:12px; font-weight:700; padding:4px 11px; border-radius:999px; z-index:4; }}
    .gallery-meta {{ width:100%; max-width:440px; display:flex; justify-content:space-between; align-items:center; font-size:12.5px; color:#64748b; font-weight:600; padding:0 2px; }}
    .zoom-hint {{ color:#94a3b8; font-weight:500; }}
    .thumb-strip {{ width:100%; max-width:440px; display:grid; grid-template-columns:repeat(auto-fill, minmax(64px, 1fr)); gap:8px; max-height:220px; overflow-y:auto; padding:4px 2px; }}
    .thumb {{ aspect-ratio:1/1; padding:2px; border:2px solid #e2e8f0; border-radius:10px; background:#fff; cursor:pointer; overflow:hidden; transition:border-color 0.15s, transform 0.15s; }}
    .thumb:hover {{ border-color:#fb923c; transform:translateY(-1px); }}
    .thumb.active {{ border-color:#f97316; box-shadow:0 0 0 2px rgba(249,115,22,0.22); }}
    .thumb img {{ width:100%; height:100%; object-fit:cover; border-radius:7px; display:block; }}
    /* Fullscreen Lightbox */
    .lightbox {{ position:fixed; inset:0; background:rgba(15,23,42,0.92); display:none; align-items:center; justify-content:center; z-index:100; padding:24px; cursor:zoom-out; }}
    .lightbox.open {{ display:flex; }}
    .lightbox img {{ max-width:94vw; max-height:90vh; object-fit:contain; border-radius:12px; box-shadow:0 20px 50px rgba(0,0,0,0.5); }}
    .info-col {{ display:flex; flex-direction:column; justify-content:center; }}
    .cat-pill {{ display:inline-block; align-self:flex-start; background:{badge_bg}; color:{badge_fg}; padding:6px 14px; border-radius:999px; font-size:12px; font-weight:800; letter-spacing:0.5px; text-transform:uppercase; }}
    h1 {{ font-size:28px; line-height:1.25; margin:14px 0 10px; color:#0f172a; }}
    .hook {{ color:{accent}; font-weight:700; font-size:17px; margin:0 0 16px; }}
    .desc {{ font-size:15px; line-height:1.65; color:#334155; margin:0 0 20px; }}
    .highlights {{ background:#f8fafc; border:1px solid #e2e8f0; border-radius:14px; padding:18px 20px; margin-bottom:24px; }}
    .highlights h2 {{ font-size:14px; text-transform:uppercase; letter-spacing:0.5px; color:#475569; margin:0 0 10px; }}
    .highlights ul {{ margin:0; padding-left:20px; line-height:1.8; color:#1e293b; font-weight:500; font-size:15px; }}
    .cta {{ display:flex; align-items:center; justify-content:center; gap:8px; background:linear-gradient(135deg, #f97316, #ea580c); color:#fff; text-decoration:none; font-weight:800; font-size:18px; padding:17px 26px; border-radius:14px; box-shadow:0 8px 20px rgba(234,88,12,0.28); transition:transform 0.15s, box-shadow 0.15s; }}
    .cta:hover {{ transform:translateY(-2px); box-shadow:0 12px 24px rgba(234,88,12,0.36); }}
    .trust-note {{ display:flex; flex-wrap:wrap; gap:14px; margin-top:16px; font-size:12.5px; color:#64748b; }}
    .disc {{ margin-top:20px; padding-top:16px; border-top:1px solid #e2e8f0; font-size:12px; color:#64748b; line-height:1.5; }}
    footer {{ text-align:center; padding:26px 20px; background:#0f172a; color:#94a3b8; font-size:13px; }}
    footer a {{ color:#fb923c; text-decoration:none; }}
    @media (max-width: 780px) {{
      .product-shell {{ grid-template-columns: 1fr; padding:20px; gap:22px; }}
      h1 {{ font-size:23px; }}
    }}
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="../index.html">TopFinds<span>US</span></a>
      <a class="back-btn" href="../index.html">&larr; All Finds</a>
    </div>
  </header>
  <main class="container">
    <div class="crumb"><a href="../index.html">Home</a> &rsaquo; {html.escape(board)} &rsaquo; Product Details</div>
    <article class="product-shell">
      <div class="media-col">
        <div class="stage">
{nav_arrows_html}
          <img id="main-gallery-img" class="poster" src="../{poster_rel}" alt="{title_esc}" />
{counter_html}
        </div>
{thumbs_html}
      </div>
      <div class="info-col">
        <span class="cat-pill">TopFindsUS &bull; {html.escape(board)} Pick</span>
        <h1>{title_esc}</h1>
        <p class="hook">{hook_esc}</p>
        <p class="desc">{desc_esc}</p>
        <div class="highlights">
          <h2>Why Shoppers Love It</h2>
          <ul>{feats_html}</ul>
        </div>
        <a class="cta" href="{aff_url}" target="_blank" rel="nofollow sponsored noopener">Check Price &amp; Shop on Amazon &rarr;</a>
        <div class="trust-note">
          <span>&#10003; Opens directly on Amazon.com</span>
          <span>&#10003; Curated everyday essential</span>
        </div>
        <p class="disc">{html.escape(AFFILIATE_DISCLOSURE)}</p>
      </div>
    </article>
  </main>
  <div class="lightbox" id="lightbox" aria-hidden="true">
    <img id="lightbox-img" src="../{poster_rel}" alt="{title_esc}" />
  </div>
  <footer>
    <p>&copy; TopFindsUS &bull; <a href="../privacy.html">Privacy Policy &amp; Disclosure</a> &bull; <a href="../index.html">Browse Storefront</a></p>
  </footer>
  <script>
    const mainImg = document.getElementById('main-gallery-img');
    const thumbs = Array.from(document.querySelectorAll('.thumb'));
    const counter = document.getElementById('img-counter');
    const prevBtn = document.getElementById('gal-prev');
    const nextBtn = document.getElementById('gal-next');
    const lightbox = document.getElementById('lightbox');
    const lightboxImg = document.getElementById('lightbox-img');
    let curIdx = 0;

    function showIdx(idx) {{
      if (!thumbs.length) return;
      curIdx = (idx + thumbs.length) % thumbs.length;
      thumbs.forEach((t, i) => t.classList.toggle('active', i === curIdx));
      const src = thumbs[curIdx].dataset.src;
      mainImg.src = src;
      if (counter) counter.textContent = (curIdx + 1) + ' / ' + thumbs.length;
    }}

    thumbs.forEach((btn, i) => btn.addEventListener('click', () => showIdx(i)));
    if (prevBtn) prevBtn.addEventListener('click', () => showIdx(curIdx - 1));
    if (nextBtn) nextBtn.addEventListener('click', () => showIdx(curIdx + 1));

    document.addEventListener('keydown', (e) => {{
      if (e.key === 'ArrowLeft') showIdx(curIdx - 1);
      if (e.key === 'ArrowRight') showIdx(curIdx + 1);
      if (e.key === 'Escape') lightbox.classList.remove('open');
    }});

    mainImg.addEventListener('click', () => {{
      lightboxImg.src = mainImg.src;
      lightbox.classList.add('open');
    }});
    lightbox.addEventListener('click', () => lightbox.classList.remove('open'));
  </script>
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

    # Dynamic category buttons (All + every active board like Kids, Pets, Home, etc.)
    tabs = [f'      <button class="tab active" data-cat="all">All Finds <span class="cnt">{len(all_items)}</span></button>']
    for b in boards:
        cnt = len(rss_items.get(b, [])[:24])
        tabs.append(f'      <button class="tab" data-cat="{html.escape(b.lower())}">{html.escape(b)} <span class="cnt">{cnt}</span></button>')

    cards = []
    for it in all_items[:48]:
        rel_img = it["image_rel"]
        rel_page = it["page_rel"]
        b_name = it.get("board", "Finds")
        badge_bg = "#ea580c" if b_name == "Kids" else ("#0f766e" if b_name == "Pets" else "#2563eb")
        title_clean = html.escape(it["title"])
        search_key = html.escape(f"{it['title']} {b_name}".lower())
        cards.append(
            f"""      <a class="card" data-cat="{html.escape(b_name.lower())}" data-search="{search_key}" href="{rel_page}">
        <div class="img-wrap">
          <img src="{rel_img}" alt="{title_clean}" loading="lazy" />
          <span class="badge-float" style="background:{badge_bg}">{html.escape(b_name)}</span>
        </div>
        <div class="meta">
          <h3>{title_clean}</h3>
          <div class="card-foot">
            <span class="shop-link">View &amp; Shop on Amazon &rarr;</span>
          </div>
        </div>
      </a>"""
        )

    index_doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <meta name="p:domain_verify" content="{PINTEREST_VERIFY_CODE}"/>
  <title>TopFindsUS — Curated Everyday Amazon Finds</title>
  <meta name="description" content="Shop curated, practical everyday Amazon finds for Kids, Pets, and Home by TopFindsUS." />
  <style>
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family: Inter, system-ui, -apple-system, sans-serif; background:#f1f5f9; color:#0f172a; }}
    /* Sticky Modern Storefront Navbar */
    .navbar {{ position:sticky; top:0; z-index:50; background:#0f172a; color:#fff; box-shadow:0 4px 16px rgba(15,23,42,0.18); }}
    .nav-main {{ max-width:1240px; margin:0 auto; padding:12px 20px; display:flex; align-items:center; gap:18px; flex-wrap:wrap; }}
    .logo {{ text-decoration:none; color:#fff; font-weight:900; font-size:23px; letter-spacing:-0.5px; display:flex; align-items:center; gap:6px; white-space:nowrap; }}
    .logo .accent {{ color:#fb923c; }}
    .logo .sub {{ font-size:11px; font-weight:700; background:rgba(251,146,60,0.18); color:#fdba74; padding:2px 8px; border-radius:999px; margin-left:4px; }}
    .search-box {{ flex:1; min-width:220px; display:flex; align-items:center; background:#fff; border-radius:10px; overflow:hidden; border:2px solid transparent; transition:border-color 0.15s; }}
    .search-box:focus-within {{ border-color:#fb923c; }}
    .search-box input {{ flex:1; border:none; outline:none; padding:11px 14px; font-size:14.5px; color:#0f172a; background:transparent; }}
    .search-box .s-icon {{ padding:0 14px; background:#f97316; color:#fff; font-weight:700; font-size:14px; height:42px; display:flex; align-items:center; }}
    .nav-catbar {{ background:#1e293b; border-top:1px solid rgba(255,255,255,0.06); }}
    .tabs {{ max-width:1240px; margin:0 auto; padding:10px 20px; display:flex; align-items:center; gap:10px; overflow-x:auto; }}
    .tab {{ border:1px solid rgba(255,255,255,0.14); background:transparent; color:#e2e8f0; font-size:13.5px; font-weight:700; padding:7px 16px; border-radius:999px; cursor:pointer; white-space:nowrap; transition:all 0.15s ease; display:flex; align-items:center; gap:6px; }}
    .tab:hover {{ border-color:#fb923c; color:#fff; }}
    .tab.active {{ background:#f97316; border-color:#f97316; color:#fff; }}
    .tab .cnt {{ font-size:11.5px; background:rgba(0,0,0,0.22); padding:2px 7px; border-radius:999px; }}
    /* Compact Storefront Hero */
    .hero {{ background:linear-gradient(120deg, #0f172a 0%, #1e293b 52%, #0f766e 100%); color:#fff; padding:30px 20px; }}
    .hero-inner {{ max-width:1240px; margin:0 auto; display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:18px; }}
    .hero h1 {{ margin:0 0 6px; font-size:28px; letter-spacing:-0.4px; }}
    .hero p {{ margin:0; color:#cbd5e1; font-size:15px; max-width:620px; }}
    .trust-row {{ display:flex; flex-wrap:wrap; gap:10px; }}
    .trust-pill {{ background:rgba(255,255,255,0.1); border:1px solid rgba(255,255,255,0.14); padding:8px 14px; border-radius:10px; font-size:12.5px; font-weight:600; color:#f8fafc; }}
    /* Product Grid */
    .section-bar {{ max-width:1240px; margin:24px auto 0; padding:0 20px; display:flex; align-items:center; justify-content:space-between; }}
    .section-bar h2 {{ margin:0; font-size:19px; color:#0f172a; }}
    .result-count {{ font-size:13px; color:#64748b; font-weight:600; }}
    .grid {{ max-width:1240px; margin:16px auto 48px; padding:0 20px; display:grid; grid-template-columns:repeat(auto-fill, minmax(260px, 1fr)); gap:22px; }}
    .card {{ background:#fff; border-radius:16px; overflow:hidden; text-decoration:none; color:inherit; border:1px solid #e2e8f0; box-shadow:0 4px 14px rgba(15,23,42,0.05); display:flex; flex-direction:column; transition:transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease; }}
    .card:hover {{ transform:translateY(-4px); box-shadow:0 14px 28px rgba(15,23,42,0.11); border-color:#cbd5e1; }}
    .card.hidden {{ display:none; }}
    .img-wrap {{ position:relative; width:100%; background:#f8fafc; overflow:hidden; }}
    .img-wrap img {{ width:100%; aspect-ratio:2/3; object-fit:cover; display:block; }}
    .badge-float {{ position:absolute; top:12px; left:12px; color:#fff; font-size:11px; font-weight:800; padding:4px 11px; border-radius:999px; text-transform:uppercase; letter-spacing:0.4px; box-shadow:0 4px 10px rgba(0,0,0,0.2); }}
    .meta {{ padding:16px; display:flex; flex-direction:column; flex:1; justify-content:space-between; gap:12px; }}
    .meta h3 {{ margin:0; font-size:15.5px; line-height:1.4; color:#0f172a; font-weight:700; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }}
    .card-foot {{ padding-top:10px; border-top:1px solid #f1f5f9; }}
    .shop-link {{ display:block; text-align:center; background:#fff7ed; color:#c2410c; border:1px solid #fed7aa; font-size:13.5px; font-weight:800; padding:9px 12px; border-radius:10px; transition:all 0.15s; }}
    .card:hover .shop-link {{ background:#f97316; color:#fff; border-color:#f97316; }}
    .empty-state {{ display:none; text-align:center; padding:48px 20px; color:#64748b; font-size:16px; }}
    /* Dark Storefront Footer */
    footer {{ background:#0f172a; color:#94a3b8; padding:36px 20px; text-align:center; font-size:13px; }}
    .foot-inner {{ max-width:960px; margin:0 auto; }}
    .foot-brand {{ color:#fff; font-weight:900; font-size:18px; margin-bottom:10px; }}
    .foot-brand span {{ color:#fb923c; }}
    .foot-links {{ margin:12px 0; display:flex; justify-content:center; flex-wrap:wrap; gap:16px; }}
    footer a {{ color:#fb923c; text-decoration:none; font-weight:600; }}
    footer a:hover {{ text-decoration:underline; }}
    .disc-text {{ font-size:12px; color:#64748b; margin-top:12px; }}
  </style>
</head>
<body>
  <header class="navbar">
    <div class="nav-main">
      <a class="logo" href="index.html">TopFinds<span class="accent">US</span><span class="sub">CURATED</span></a>
      <div class="search-box">
        <input type="search" id="search-input" placeholder="Search kids essentials, pet gear, travel finds..." aria-label="Search products" />
        <span class="s-icon">Search</span>
      </div>
    </div>
    <nav class="nav-catbar" aria-label="Product Categories">
      <div class="tabs">
{chr(10).join(tabs)}
      </div>
    </nav>
  </header>

  <section class="hero">
    <div class="hero-inner">
      <div>
        <h1>Smart Everyday Finds, Curated for Real Life</h1>
        <p>Handpicked parent-approved and pet-friendly essentials — tap any find to view full highlights and shop directly on Amazon.</p>
      </div>
      <div class="trust-row">
        <div class="trust-pill">&#10003; Curated US Finds</div>
        <div class="trust-pill">&#10003; Direct Amazon Links</div>
        <div class="trust-pill">&#10003; Updated Daily</div>
      </div>
    </div>
  </section>

  <div class="section-bar">
    <h2 id="section-title">Featured Finds</h2>
    <span class="result-count" id="result-count">Showing {len(all_items[:48])} items</span>
  </div>

  <main class="grid" id="product-grid">
{chr(10).join(cards)}
  </main>
  <div class="empty-state" id="empty-state">No matching finds yet. Try another keyword or switch category.</div>

  <footer>
    <div class="foot-inner">
      <div class="foot-brand">TopFinds<span>US</span></div>
      <div class="foot-links">
        <a href="privacy.html">Privacy Policy &amp; Disclosure</a>
        <a href="feed_kids.xml">Kids RSS Feed</a>
        <a href="feed_pets.xml">Pets RSS Feed</a>
      </div>
      <p class="disc-text">{html.escape(AFFILIATE_DISCLOSURE)}</p>
    </div>
  </footer>

  <script>
    const tabs = document.querySelectorAll('.tab');
    const cards = Array.from(document.querySelectorAll('#product-grid .card'));
    const searchInput = document.getElementById('search-input');
    const resultCount = document.getElementById('result-count');
    const sectionTitle = document.getElementById('section-title');
    const emptyState = document.getElementById('empty-state');
    let activeCat = 'all';

    function applyFilter() {{
      const q = (searchInput.value || '').trim().toLowerCase();
      let visible = 0;
      cards.forEach(c => {{
        const matchCat = (activeCat === 'all' || c.dataset.cat === activeCat);
        const matchSearch = (!q || (c.dataset.search || '').includes(q));
        if (matchCat && matchSearch) {{
          c.classList.remove('hidden');
          visible++;
        }} else {{
          c.classList.add('hidden');
        }}
      }});
      resultCount.textContent = 'Showing ' + visible + (visible === 1 ? ' item' : ' items');
      emptyState.style.display = visible === 0 ? 'block' : 'none';
    }}

    tabs.forEach(btn => {{
      btn.addEventListener('click', () => {{
        tabs.forEach(t => t.classList.remove('active'));
        btn.classList.add('active');
        activeCat = btn.dataset.cat;
        sectionTitle.textContent = activeCat === 'all' ? 'Featured Finds' : (activeCat.charAt(0).toUpperCase() + activeCat.slice(1) + ' Essentials');
        applyFilter();
      }});
    }});

    searchInput.addEventListener('input', applyFilter);
  </script>
</body>
</html>
"""
    (ROOT / "index.html").write_text(index_doc, encoding="utf-8")


def publish_product(prod: Dict[str, Any], state: Dict[str, Any], today_str: str, idx: int, make_video: bool = False) -> None:
    PINS_DIR.mkdir(parents=True, exist_ok=True)
    pin_uid = f"{today_str}_{prod['id']}_{idx}"
    poster_path = PINS_DIR / f"{pin_uid}.png"

    # Fresh Pin safe image rotation: strictly from THIS product's own gallery only
    pin_counts = state.setdefault("product_pin_counts", {})
    prev_count = int(pin_counts.get(prod["id"], 0))
    own_gallery = get_product_gallery(prod)
    chosen_src = own_gallery[prev_count % len(own_gallery)] if own_gallery else prod.get("image_file", "")
    pin_counts[prod["id"]] = prev_count + 1

    pa.render_pin_image(prod, poster_path, source_image_override=chosen_src)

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
        "source_image_used": chosen_src,
        "image_bytes": poster_path.stat().st_size,
        "pub_date_rfc": email.utils.format_datetime(now_utc),
        "created_iso": now_utc.isoformat(),
    }

    board = prod["board"]
    state.setdefault("rss_items", {}).setdefault(board, []).insert(0, item)
    state["rss_items"][board] = state["rss_items"][board][:30]
    state.setdefault("posted_ids", []).append(prod["id"])
    print(f"[RSS] Added {pin_uid} to {board} feed using {chosen_src} ({item['page_url']})")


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
            own_gal = get_product_gallery(prod)
            saved_src = it.get("source_image_used")
            use_src = saved_src if (saved_src and saved_src in own_gal) else prod.get("image_file", "")
            pa.render_pin_image(prod, poster_path, source_image_override=use_src)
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
