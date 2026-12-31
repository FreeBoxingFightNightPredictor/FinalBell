import os
import re
import io
import json
import base64
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta, time
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components
from PIL import Image, ImageDraw

from scoring import (
    is_double_points_fight, clean_title_text, format_fight_times,
    get_tiered_date_bucket, format_round_group_label, fetch_live_boxing_odds_and_sync,
)
from media import (
    get_default_brand_logo_b64, encode_logo_to_b64, pack_league_branding,
    unpack_league_branding, get_all_sponsors, generate_qr_png_bytes,
    build_qr_flyer_pdf_bytes, build_table_tent_png_bytes, build_show_recap_png_bytes,
    build_boxer_promo_png_bytes, build_club_info_flyer_pdf_bytes,
    build_main_event_poster_png_bytes, build_launch_pack_zip_bytes, build_whatsapp_url,
    _load_font, _round_paste,
)
from auth_db import (
    supabase, clear_db_cache, send_admin_alert_email,
    pack_pin_and_recovery, generate_invite_code, get_league_roster,
    update_user_credentials_everywhere, is_system_league,
)

def _get_secret(key, default=""):
    try:
        val = st.secrets.get(key, os.environ.get(key, default))
        return str(val).strip() if val is not None else default
    except Exception:
        return str(os.environ.get(key, default)).strip()

APP_SHARE_URL = _get_secret("APP_SHARE_URL", "https://finalbell.streamlit.app").rstrip("/")
TIP_JAR_URL = _get_secret("TIP_JAR_URL", "https://ko-fi.com")
TIP_PROMOTER_URL = _get_secret("TIP_PROMOTER_URL", TIP_JAR_URL)
AMAZON_TITLE = _get_secret("AMAZON_TITLE", "🥊 Train Like a Pro — Top Rated Boxing Gear")
AMAZON_TEXT = _get_secret("AMAZON_TEXT", "Shop Top-Rated Boxing Gloves, Hand Wraps & Punch Bags on Amazon UK")
AMAZON_URL = _get_secret("AMAZON_URL", "https://link.amazon")
AMAZON_URL_GLOVES = _get_secret("AMAZON_URL_GLOVES", AMAZON_URL)
AMAZON_URL_WRAPS = _get_secret("AMAZON_URL_WRAPS", AMAZON_URL)
AMAZON_URL_GUARDS = _get_secret("AMAZON_URL_GUARDS", AMAZON_URL)
AMAZON_URL_BAGS = _get_secret("AMAZON_URL_BAGS", AMAZON_URL)

def unpack_show_state(raw_members):
    state = {"in_ring": "", "interval": "", "raffle": "", "charity_name": "", "charity_url": "", "ticket_url": "", "public_listed": True, "votes": {}, "cheers": {}, "fotn": {}, "weighin": {}, "fighters": {}}
    for tok in str(raw_members or "").split("|"):
        if tok.startswith("SHOWSTATE:"):
            try:
                d = json.loads(tok[len("SHOWSTATE:"):])
                if isinstance(d, dict):
                    state.update({k: d.get(k, v) for k, v in state.items()})
            except Exception:
                pass
    return state

def save_show_state(league_code, all_leagues, new_state):
    if not supabase or not league_code or league_code not in all_leagues:
        return
    raw_mem = str(all_leagues[league_code].get("members") or "")
    cleaned = [t for t in raw_mem.split("|") if t and not t.startswith("SHOWSTATE:")]
    blob = "SHOWSTATE:" + json.dumps(new_state, separators=(",", ":"))
    updated = ("|".join(cleaned) + "|" if cleaned else "") + blob
    supabase.table("leagues").update({"members": updated}).eq("league_name", league_code).execute()
    all_leagues[league_code]["members"] = updated
    clear_db_cache()

def extract_bout_sponsor(weight_class_str):
    s = str(weight_class_str or "")
    m = re.search(r"\[SPON:([^\]]+)\]", s, flags=re.IGNORECASE)
    spon = m.group(1).strip() if m else ""
    clean_wc = re.sub(r"\[SPON:[^\]]+\]", "", s, flags=re.IGNORECASE).strip()
    return clean_wc, spon

def build_invite_link(league_code, invite_code):
    base = APP_SHARE_URL.rstrip("/")
    return f"{base}/?{urllib.parse.urlencode({'league': league_code, 'code': invite_code})}"

def build_social_urls(share_text, share_url=APP_SHARE_URL):
    enc_txt = urllib.parse.quote_plus(share_text)
    enc_url = urllib.parse.quote_plus(share_url)
    x_url = "https://x.com" + enc_txt
    fb_url = "https://facebook.com" + enc_url + "&quote=" + enc_txt
    tg_url = "https://t.me" + enc_url + "&text=" + enc_txt
    return x_url, fb_url, tg_url
def render_social_share_grid(share_text, share_url=APP_SHARE_URL):
    sx, sfb, stg = build_social_urls(share_text, share_url)
    swa = build_whatsapp_url(share_text)
    js_text = json.dumps(share_text)
    js_url = json.dumps(share_url)

    wa_svg = "<svg width='16' height='16' viewBox='0 0 24 24' fill='#25D366'><path d='M20.52 3.48A11.86 11.86 0 0 0 12.07 0C5.5 0 .16 5.34.16 11.91c0 2.1.55 4.15 1.6 5.96L0 24l6.33-1.66a11.86 11.86 0 0 0 5.74 1.46h.01c6.57 0 11.91-5.34 11.91-11.91 0-3.18-1.24-6.17-3.47-8.41zM12.08 21.8h-.01a9.87 9.87 0 0 1-5.03-1.38l-.36-.21-3.76.98 1-3.66-.24-.38a9.86 9.86 0 0 1-1.51-5.24c0-5.46 4.44-9.9 9.9-9.9 2.64 0 5.13 1.03 7 2.9a9.84 9.84 0 0 1 2.9 7c0 5.46-4.44 9.89-9.89 9.89zm5.43-7.41c-.3-.15-1.76-.87-2.03-.97-.27-.1-.47-.15-.67.15-.2.3-.77.97-.94 1.16-.17.2-.35.22-.64.07-.3-.15-1.26-.46-2.39-1.48-.88-.79-1.48-1.76-1.65-2.06-.17-.3-.02-.46.13-.61.13-.13.3-.35.45-.52.15-.17.2-.3.3-.5.1-.2.05-.37-.02-.52-.08-.15-.67-1.61-.92-2.21-.24-.58-.49-.5-.67-.51h-.57c-.2 0-.52.07-.79.37-.27.3-1.04 1.02-1.04 2.48 0 1.46 1.07 2.88 1.21 3.07.15.2 2.1 3.2 5.08 4.49.71.31 1.26.49 1.69.63.71.23 1.36.2 1.87.12.57-.08 1.76-.72 2.01-1.41.25-.7.25-1.29.17-1.41-.07-.13-.27-.2-.57-.35z'/></svg>"
    x_svg = "<svg width='15' height='15' viewBox='0 0 24 24' fill='#ffffff'><path d='M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z'/></svg>"
    fb_svg = "<svg width='16' height='16' viewBox='0 0 24 24' fill='#1877F2'><path d='M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z'/></svg>"
    tg_svg = "<svg width='16' height='16' viewBox='0 0 24 24' fill='#26A5E4'><path d='M11.944 0A12 12 0 0 0 0 12a12 12 0 0 0 12 12 12 12 0 0 0 12-12A12 12 0 0 0 12 0a12 12 0 0 0-.056 0zm4.962 7.224c.1-.002.321.023.465.14a.506.506 0 0 1 .171.325c.016.093.036.306.02.472-.18 1.898-.962 6.502-1.36 8.627-.168.9-.499 1.201-.82 1.23-.696.065-1.225-.46-1.9-.902-1.056-.693-1.653-1.124-2.678-1.8-1.185-.78-.417-1.21.258-1.91.177-.184 3.247-2.977 3.307-3.23.007-.032.014-.15-.056-.212s-.174-.041-.249-.024c-.106.024-1.793 1.14-5.061 3.345-.48.33-.913.49-1.302.48-.428-.008-1.252-.241-1.865-.44-.752-.245-1.349-.374-1.297-.789.027-.216.325-.437.893-.663 3.498-1.524 5.83-2.529 6.998-3.014 3.332-1.386 4.025-1.627 4.476-1.635z'/></svg>"
    ig_svg = "<svg width='16' height='16' viewBox='0 0 24 24' fill='#E4405F'><path d='M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zm0-2.163c-3.259 0-3.667.014-4.947.072-4.358.2-6.78 2.618-6.98 6.98-.059 1.281-.073 1.689-.073 4.948 0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98 1.281.058 1.689.072 4.948.072 3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98-1.281-.059-1.69-.073-4.949-.073zm0 5.838c-3.403 0-6.162 2.759-6.162 6.162s2.759 6.163 6.162 6.163 6.162-2.759 6.162-6.163c0-3.403-2.759-6.162-6.162-6.162zm0 10.162c-2.209 0-4-1.79-4-4 0-2.209 1.791-4 4-4s4 1.791 4 4c0 2.21-1.791 4-4 4zm6.406-11.845c-.796 0-1.441.645-1.441 1.44s.645 1.44 1.441 1.44c.795 0 1.439-.645 1.439-1.44s-.644-1.44-1.439-1.44z'/></svg>"
    cp_svg = "<svg width='15' height='15' viewBox='0 0 24 24' fill='none' stroke='#e5c158' stroke-width='2.2' stroke-linecap='round' stroke-linejoin='round'><rect x='9' y='9' width='13' height='13' rx='2' ry='2'></rect><path d='M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1'></path></svg>"

    html_code = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <style>
      * {{ box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }}
      body {{ background: transparent; padding: 4px 0; }}
      .grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }}
      a, button {{
        display: flex; align-items: center; justify-content: center; gap: 8px;
        background: #0f172a; border: 1px solid #334155; border-radius: 10px;
        padding: 10px 10px; color: #f8fafc; font-size: 13px; font-weight: 700;
        text-decoration: none; cursor: pointer; transition: border-color 0.15s, background 0.15s;
      }}
      a:hover, button:hover {{ border-color: #d4af37; background: #1e293b; }}
    </style>
    </head>
    <body>
      <div class="grid">
        <a href="{swa}" target="_blank" rel="noopener noreferrer">{wa_svg}<span>WhatsApp</span></a>
        <a href="{sx}" target="_blank" rel="noopener noreferrer">{x_svg}<span>Post on X</span></a>
        <a href="{sfb}" target="_blank" rel="noopener noreferrer">{fb_svg}<span>Facebook</span></a>
        <a href="{stg}" target="_blank" rel="noopener noreferrer">{tg_svg}<span>Telegram</span></a>
        <button id="igBtn" type="button">{ig_svg}<span id="igLbl">Instagram</span></button>
        <button id="cpBtn" type="button">{cp_svg}<span id="cpLbl">Copy / Share</span></button>
      </div>
      <script>
        const txt = {js_text};
        const url = {js_url};
        async function copyFallback(el, doneMsg, resetMsg) {{
          try {{ await navigator.clipboard.writeText(txt); }} catch (e) {{}}
          el.textContent = doneMsg;
          setTimeout(() => {{ el.textContent = resetMsg; }}, 2400);
        }}
        document.getElementById("igBtn").addEventListener("click", async () => {{
          const lbl = document.getElementById("igLbl");
          await copyFallback(lbl, "✅ Copied for IG!", "Instagram");
          window.open("https://instagram.com", "_blank", "noopener,noreferrer");
        }});
        document.getElementById("cpBtn").addEventListener("click", async () => {{
          const lbl = document.getElementById("cpLbl");
          if (navigator.share) {{
            try {{ await navigator.share({{ title: "Final Bell Boxing", text: txt, url: url }}); return; }} catch (e) {{}}
          }}
          await copyFallback(lbl, "✅ Copied!", "Copy / Share");
        }});
      </script>
    </body>
    </html>
    """
    components.html(html_code, height=154)
def _load_mm_listings(all_leagues):
    row = all_leagues.get("MATCHMAKING_BOARD", {})
    raw = str(row.get("members") or "")
    for tok in raw.split("|"):
        if tok.startswith("MMDATA:"):
            try:
                items = json.loads(tok[len("MMDATA:"):])
                if isinstance(items, list):
                    now_ts = int(datetime.now().timestamp())
                    return [x for x in items if isinstance(x, dict) and now_ts - int(x.get("ts", now_ts)) <= 35 * 86400]
            except Exception:
                pass
    return []

def _save_mm_listings(items):
    if not supabase:
        return
    blob = "MMDATA:" + json.dumps(items[:120], separators=(",", ":"))
    existing = supabase.table("leagues").select("league_name").eq("league_name", "MATCHMAKING_BOARD").execute().data or []
    if existing:
        supabase.table("leagues").update({"members": blob}).eq("league_name", "MATCHMAKING_BOARD").execute()
    else:
        supabase.table("leagues").insert({"league_name": "MATCHMAKING_BOARD", "invite_code": "SYSTEM", "creator_username": "SYSTEM", "selected_fights": "", "prize_note": "", "members": blob}).execute()
    clear_db_cache()

def _build_mm_contact_url(contact_str, prefill_msg):
    c = str(contact_str or "").strip()
    if not c or c.lower() == "private":
        return ""
    if "@" in c and not c.startswith("@"):
        return "mailto:" + urllib.parse.quote(c) + "?subject=" + urllib.parse.quote("Boxing Matchmaking Enquiry — Final Bell") + "&body=" + urllib.parse.quote(prefill_msg)
    if c.startswith("@") or "instagram.com" in c.lower():
        handle = c.split("https://instagram.com")[-1].strip("/").lstrip("@")
        return "https://instagram.com" + handle + "/"
    digits = re.sub(r"\D", "", c)
    if digits.startswith("07") and len(digits) == 11:
        digits = "44" + digits[1:]
    if len(digits) >= 10:
        return "https://wa.me" + digits + "?text=" + urllib.parse.quote_plus(prefill_msg)
    return ""
def render_fighter_profile_page(all_leagues):
    f_id = st.query_params.get("id", "").strip()
    listings = _load_mm_listings(all_leagues)
    item = next((x for x in listings if x.get("id") == f_id), None)

    top_f1, top_f2 = st.columns([3.6, 1.4])
    top_f1.caption("🥊 **Final Bell Ringside • Official Fighter Profile**")
    if top_f2.button("← Fighter Finder", use_container_width=True):
        st.query_params.clear()
        st.session_state["top_mode_pills"] = "🥊 Boxers"
        st.rerun()

    if not item:
        st.warning("This fighter profile was not found or has been marked as matched.")
        if st.button("🥊 Browse All Fight-Ready Boxers", type="primary", use_container_width=True):
            st.query_params.clear()
            st.session_state["main_mode"] = "🥊 Fighter Finder"
            st.rerun()
        return

    avatar_b64 = item.get("photo") or get_default_brand_logo_b64()
    st_badge = (
        "<span style='background:#064e3b;color:#a7f3d0;border:1px solid #10b981;border-radius:6px;padding:2px 8px;font-size:10.5px;font-weight:900;'>🟢 FIGHT READY</span>"
        if item.get("kind") == "BOXER"
        else "<span style='background:#3b240b;color:#fde68a;border:1px solid #d4af37;border-radius:6px;padding:2px 8px;font-size:10.5px;font-weight:900;'>📢 OPEN SHOW SLOT</span>"
    )
    nick_h = f"<div style='font-size:13px;color:#fde68a;font-weight:800;margin-top:2px;'>\"{item['nick']}\"</div>" if item.get("nick") else ""

    st.markdown(
        f"<div style='background:linear-gradient(135deg,#0b0e14 0%,#1a2234 55%,#0b0e14 100%);border:2px solid #d4af37;border-radius:16px;padding:18px 16px;margin-bottom:10px;text-align:center;'>"
        f"<img src='data:image/png;base64,{avatar_b64}' style='width:116px;height:116px;object-fit:cover;border-radius:50%;border:3px solid #d4af37;box-shadow:0 0 18px rgba(212,175,55,0.35);margin-bottom:8px;'/>"
        f"<div>{st_badge}</div>"
        f"<div style='font-family:\"Bebas Neue\",Cinzel,sans-serif;font-size:36px;letter-spacing:2px;color:#fff;line-height:1.05;margin-top:6px;'>{item.get('name')}</div>"
        f"{nick_h}"
        f"<div style='font-size:13px;color:#e5c158;font-weight:800;margin-top:3px;'>🏟️ {item.get('org')} • {item.get('region')}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    st.markdown(
        f"<div style='display:grid;grid-template-columns:repeat(3,1fr);gap:6px;background:#0b0e14;border:1px solid rgba(212,175,55,0.4);border-radius:12px;padding:9px 6px;margin-bottom:10px;text-align:center;'>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>⚖️ WEIGHT</div><div style='font-size:13.5px;font-weight:900;color:#fff;margin-top:2px;'>{item.get('weight')}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>📊 RECORD / EXP</div><div style='font-size:13.5px;font-weight:900;color:#6ee7b7;margin-top:2px;'>{item.get('exp')}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>🥊 RULESET</div><div style='font-size:13.5px;font-weight:900;color:#e5c158;margin-top:2px;'>{item.get('code')}</div></div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    if item.get("notes"):
        st.markdown(
            f"<div style='background:#0f1420;border:1px solid #263046;border-radius:12px;padding:12px;margin-bottom:10px;'>"
            f"<div style='font-size:10.5px;font-weight:900;color:#e5c158;letter-spacing:0.6px;margin-bottom:4px;'>📝 FIGHTER BIO &amp; MATCHMAKING DETAILS</div>"
            f"<div style='font-size:13px;color:#e2e8f0;line-height:1.45;'>{item['notes']}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

    spon_name = item.get("sponsor", "")
    spon_url = item.get("sponsor_url", "")
    if spon_name:
        s_href = spon_url if spon_url.startswith(("http://", "https://")) else (f"https://{spon_url}" if spon_url else "")
        s_card = (
            f"<div style='background:linear-gradient(90deg,#1a150b 0%,#261d0e 100%);border:1.5px solid #d4af37;border-radius:12px;padding:10px 14px;margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;'>"
            f"<div><div style='font-size:10px;font-weight:900;color:#e5c158;'>🤝 OFFICIAL FIGHTER SPONSOR</div>"
            f"<div style='font-size:14px;font-weight:800;color:#fff;margin-top:2px;'>{spon_name}</div></div>"
            f"{'<span style=\"font-size:11px;font-weight:800;color:#fde68a;\">Visit ↗</span>' if s_href else ''}</div>"
        )
        if s_href:
            st.markdown(f"<a href='{s_href}' target='_blank' rel='noopener noreferrer' style='text-decoration:none;display:block;'>{s_card}</a>", unsafe_allow_html=True)
        else:
            st.markdown(s_card, unsafe_allow_html=True)

    char_name = item.get("charity", "")
    char_url = item.get("charity_url", "")
    if char_name or char_url:
        ch_href = char_url if char_url.startswith(("http://", "https://")) else (f"https://{char_url}" if char_url else "")
        ch_card = (
            f"<div style='background:linear-gradient(90deg,#1f1024 0%,#2b1429 100%);border:1.5px solid #ec4899;border-radius:12px;padding:10px 14px;margin-bottom:10px;display:flex;justify-content:space-between;align-items:center;'>"
            f"<div><div style='font-size:10px;font-weight:900;color:#f472b6;'>🎗️ CHARITY FUNDRAISING CAUSE</div>"
            f"<div style='font-size:14px;font-weight:800;color:#fff;margin-top:2px;'>{char_name or 'Official Event Charity'}</div></div>"
            f"{'<span style=\"background:#db2777;color:#fff;border-radius:7px;padding:4px 10px;font-size:11px;font-weight:900;\">Donate ↗</span>' if ch_href else ''}</div>"
        )
        if ch_href:
            st.markdown(f"<a href='{ch_href}' target='_blank' rel='noopener noreferrer' style='text-decoration:none;display:block;'>{ch_card}</a>", unsafe_allow_html=True)
        else:
            st.markdown(ch_card, unsafe_allow_html=True)

    social_btns = []
    if item.get("ig"):
        ig_u = f"https://instagram.com{item['ig'].lstrip('@')}/"
        social_btns.append(("📸 Instagram", ig_u))
    if item.get("tiktok"):
        tk = item["tiktok"].strip()
        tk_u = tk if tk.startswith(("http://", "https://")) else f"https://tiktok.com@{tk.lstrip('@')}"
        social_btns.append(("🎵 TikTok / Social", tk_u))
    if item.get("extra_url"):
        ex_u = item["extra_url"] if item["extra_url"].startswith(("http://", "https://")) else f"https://{item['extra_url']}"
        social_btns.append(("🔗 Website / Highlights", ex_u))

    if social_btns:
        cols = st.columns(len(social_btns))
        for idx, (lbl, url) in enumerate(social_btns):
            cols[idx].link_button(lbl, url, use_container_width=True)

    msg = f"Hi {item.get('org')}, saw {item.get('name')}'s profile on Final Bell Ringside — would love to discuss a bout!"
    c_url = _build_mm_contact_url(item.get("contact"), msg)
    if c_url:
        st.link_button(f"📲 Book / Message {item.get('org')} ({item.get('contact')})", c_url, type="primary", use_container_width=True)
    else:
        st.info(f"📞 **Matchmaking Contact:** `{item.get('contact')}`")
    with st.expander("📩 Send Private Bout Offer / Matchmaking Enquiry", expanded=(not bool(c_url))):
        st.caption(f"Send a direct bout offer or show enquiry for **{item.get('name')}** — forwarded privately without exposing personal phone numbers.")
        with st.form(f"bout_offer_form_{item['id']}"):
            oc1, oc2 = st.columns(2)
            off_name = oc1.text_input("Your Name (Coach / Promoter) *", placeholder="e.g. Coach Dave").strip()
            off_org = oc2.text_input("Your Gym / Show Name *", placeholder="e.g. Chelmsford ABC").strip()
            oc3, oc4 = st.columns(2)
            off_date = oc3.text_input("Proposed Show Date / Weight *", placeholder="e.g. Sat 14 Feb • 63.5kg").strip()
            off_contact = oc4.text_input("Your WhatsApp, Email or @IG *", placeholder="e.g. 07700900123 or @coachdave").strip()
            off_msg = st.text_area("Offer Details (Opponent record, purse/travel, rounds):", height=80, placeholder="e.g. Looking for a 3x2 novice bout, travel expenses covered.").strip()[:300]

            if st.form_submit_button("📨 Send Bout Offer Now", type="primary", use_container_width=True):
                if not off_name or not off_org or not off_contact:
                    st.error("⚠️ Please enter your Name, Gym/Show Name, and Contact details.")
                else:
                    offer_body = (
                        f"New Matchmaking Bout Offer via Final Bell Ringside!\n\n"
                        f"TARGET LISTING: {item.get('name')} ({item.get('org')} • {item.get('weight')})\n"
                        f"LISTING CONTACT: {item.get('contact')}\n\n"
                        f"FROM: {off_name} ({off_org})\n"
                        f"DATE / WEIGHT: {off_date}\n"
                        f"REPLY CONTACT: {off_contact}\n"
                        f"DETAILS: {off_msg}\n\n"
                        f"Profile Link: {APP_SHARE_URL.rstrip('/')}/?view=fighter&id={item['id']}"
                    )
                    send_admin_alert_email(f"🔔 Bout Offer for {item.get('name')} from {off_org}", offer_body)
                    priv_e = str(item.get("priv_email") or "").strip()
                    raw_c = str(item.get("contact") or "").strip()
                    target_e = priv_e if "@" in priv_e else (raw_c if ("@" in raw_c and not raw_c.startswith("@")) else "")
                    if target_e:
                        send_admin_alert_email(
                            f"🔔 New Bout Offer for {item.get('name')} from {off_org}",
                            f"Hi {item.get('org')},\n\nYou've received a new bout enquiry on Final Bell Ringside!\n\n{offer_body}",
                            to_override=target_e,
                        )
                    st.success(f"✅ Bout offer sent! {item.get('org')} / Final Bell will reply to **{off_contact}**.")

    prof_url = f"{APP_SHARE_URL.rstrip('/')}/?view=fighter&id={item['id']}"
    st.caption("🔗 **Shareable Fighter Profile Link (Add to Instagram / TikTok Bio):**")
    st.code(prof_url, language=None)
    render_social_share_grid(f"🥊 Check out {item.get('name')} ({item.get('org')}) on Final Bell Ringside:\n{prof_url}", prof_url)

def render_matchmaking_board(all_leagues):
    logo_b64 = get_default_brand_logo_b64()
    st.markdown(
        f"<div style='background:linear-gradient(135deg,#0b0e14 0%,#162033 55%,#0b0e14 100%);border:1.5px solid rgba(212,175,55,0.65);border-radius:16px;padding:16px;margin-bottom:10px;text-align:center;'>"
        f"<img src='data:image/png;base64,{logo_b64}' style='width:54px;height:54px;border-radius:12px;border:2px solid #d4af37;margin-bottom:6px;'/>"
        f"<div style='font-size:10px;font-weight:900;color:#e5c158;letter-spacing:1.3px;'>🇬🇧 UK AMATEUR, WHITE-COLLAR &amp; SEMI-PRO MATCHMAKING HUB</div>"
        f"<div style='font-family:\"Bebas Neue\",Cinzel,sans-serif;font-size:34px;letter-spacing:2px;color:#fff;line-height:1.05;margin-top:3px;'>FIGHT-READY &amp; OPPONENT FINDER</div>"
        f"<div style='font-size:12.5px;color:#cbd5e1;max-width:650px;margin:6px auto 0 auto;'>"
        f"Connect directly with UK coaches, matchmakers, and fight-ready boxers. Post available fighters or fill late show drop-outs in minutes—100% free."
        f"</div></div>",
        unsafe_allow_html=True,
    )

    listings = _load_mm_listings(all_leagues)
    boxers_list = [x for x in listings if x.get("kind") == "BOXER"]
    shows_list = [x for x in listings if x.get("kind") == "SHOW"]

    st.markdown(
        f"<div style='display:grid;grid-template-columns:repeat(3,1fr);gap:6px;background:#0b0e14;border:1px solid rgba(212,175,55,0.4);border-radius:12px;padding:7px 6px;margin-bottom:10px;text-align:center;'>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>🟢 FIGHT-READY</div><div style='font-size:17px;font-weight:900;color:#6ee7b7;'>{len(boxers_list)}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>📢 SLOTS OPEN</div><div style='font-size:17px;font-weight:900;color:#e5c158;'>{len(shows_list)}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>💷 LISTING FEE</div><div style='font-size:17px;font-weight:900;color:#fff;'>FREE</div></div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    mm_tabs = [f"🟢 Fight-Ready Boxers ({len(boxers_list)})", f"📢 Opponents Wanted ({len(shows_list)})", "➕ Post Listing / Manage"]
    sel_mm = st.pills("Matchmaking View:", mm_tabs, default=mm_tabs[0], key="mm_nav_pills", label_visibility="collapsed") or mm_tabs[0]

    if sel_mm.startswith("➕"):
        st.markdown("### 📝 Post a Fight-Ready Boxer or Open Show Slot")
        l_kind = st.segmented_control("Listing Type:", ["🟢 Boxer Looking for Bout", "📢 Show / Promoter Seeking Opponent"], default="🟢 Boxer Looking for Bout", key="mm_post_kind") or "🟢 Boxer Looking for Bout"
        is_boxer = l_kind.startswith("🟢")
        up_f_photo = st.file_uploader("📸 Fighter Photo / Gym Badge (Optional)", type=["png", "jpg", "jpeg", "webp"], key="mm_photo_up")
        with st.form("mm_create_form"):
            c1, c2 = st.columns(2)
            name_lbl = "Boxer Full Name *" if is_boxer else "Show / Promotion Name *"
            org_lbl = "Gym / ABC Club Name *" if is_boxer else "Host Club / Venue Town *"
            f_name = c1.text_input(name_lbl, placeholder="e.g. Tommy Miller" if is_boxer else "e.g. Witham ABC Home Show").strip()
            f_org = c2.text_input(org_lbl, placeholder="e.g. Witham ABC" if is_boxer else "e.g. Witham Public Hall, Essex").strip()

            c3, c4 = st.columns(2)
            f_code = c3.selectbox("Ruleset / Code *", ["Amateur (England Boxing)", "Skills Bout", "White-Collar / Charity", "Semi-Pro / Unlicensed", "Pro"])
            f_reg = c4.selectbox("UK Region *", ["Essex & Eastern Counties", "London & Home Counties", "South & South West", "Midlands", "North West & Yorkshire", "North East", "Scotland / Wales / NI"])

            c5, c6 = st.columns(2)
            f_wt = c5.text_input("Weight (kg / Division) *", placeholder="e.g. 63.5kg (Light-Welter) • 3x2").strip()
            f_exp = c6.text_input("Experience / Record *", placeholder="e.g. 6 Bouts (4W-2L)" if is_boxer else "e.g. Novice (0–3 bouts) • 14 Feb 2026").strip()

            c7, c8 = st.columns(2)
            f_contact = c7.text_input("Public Contact (Optional — leave blank if private)", placeholder="e.g. 07700900123 or @witham_abc").strip() or "Private"
            f_pin = c8.text_input("4-Digit Removal PIN *", max_chars=8, placeholder="e.g. 1234 (to remove when matched)").strip()
            f_priv_email = st.text_input("Private Email for Bout Offers (Never shown publicly)", placeholder="e.g. coach@withamabc.co.uk (auto-forwards bout offers to your inbox)").strip()[:80]
            f_notes = st.text_input("Extra Details (Age group, travel willingness, purse/expenses):", placeholder="e.g. Senior 21yo • Happy to travel 60 miles • Medical card in date").strip()[:160]

            c9, c10 = st.columns(2)
            f_nick = c9.text_input("Ring Nickname (Optional)", placeholder="e.g. The Essex Express").strip()[:35]
            f_ig = c10.text_input("Fighter Instagram Handle (Optional)", placeholder="e.g. @tommymiller_box").strip()[:40]

            c11, c12 = st.columns(2)
            f_tk = c11.text_input("TikTok / X Handle or Link (Optional)", placeholder="e.g. @tommymiller").strip()[:60]
            f_ex_url = c12.text_input("Highlights / Website Link (Optional)", placeholder="e.g. https://youtube.com...").strip()[:140]

            c13, c14 = st.columns(2)
            f_spon = c13.text_input("🤝 Personal Fighter Sponsor (Optional)", placeholder="e.g. Sponsored by Smith Scaffolding").strip()[:60]
            f_spon_url = c14.text_input("Sponsor Website / IG Link (Optional)", placeholder="e.g. https://instagram.com...").strip()[:140]

            c15, c16 = st.columns(2)
            f_charity = c15.text_input("🎗️ Supporting Charity (Optional)", placeholder="e.g. Cancer Research UK / Mind").strip()[:60]
            f_charity_url = c16.text_input("🎗️ Charity / JustGiving Link (Optional)", placeholder="e.g. https://justgiving.com...").strip()[:160]


            if st.form_submit_button("🚀 Publish to Live Matchmaking Board", type="primary", use_container_width=True):
                if not f_name or not f_org or not f_wt or not f_contact or len(f_pin) < 3:
                    st.error("⚠️ Please fill in all required fields (*) including a contact method and Removal PIN.")
                else:
                    photo_b64 = encode_logo_to_b64(up_f_photo, max_px=360) if up_f_photo else ""
                    new_item = {
                        "id": f"mm_{int(datetime.now().timestamp())}",
                        "kind": "BOXER" if is_boxer else "SHOW",
                        "name": f_name[:45],
                        "nick": f_nick,
                        "org": f_org[:45],
                        "code": f_code,
                        "region": f_reg,
                        "weight": f_wt[:35],
                        "exp": f_exp[:40],
                        "contact": f_contact[:60],
                        "priv_email": f_priv_email,
                        "ig": f_ig,
                        "tiktok": f_tk,
                        "extra_url": f_ex_url,
                        "sponsor": f_spon,
                        "sponsor_url": f_spon_url,
                        "charity": f_charity,
                        "charity_url": f_charity_url,
                        "photo": photo_b64,
                        "pin": f_pin,
                        "notes": f_notes,
                        "ts": int(datetime.now().timestamp()),
                    }
                    listings.insert(0, new_item)
                    _save_mm_listings(listings)
                    send_admin_alert_email(f"🔔 New Matchmaking Post: {f_name} ({f_wt})", f"Type: {new_item['kind']}\nName: {f_name}\nClub/Venue: {f_org}\nCode: {f_code}\nRegion: {f_reg}\nWeight: {f_wt}\nExp: {f_exp}\nContact: {f_contact}\nNotes: {f_notes}")
                    st.success("✅ Published live to the UK Matchmaking Board!")
                    st.rerun()

        if listings:
            with st.expander("🗑️ Remove / Mark Your Listing as Matched", expanded=False):
                rm_sel = st.selectbox("Select Your Listing:", listings, format_func=lambda x: f"[{'Boxer' if x.get('kind')=='BOXER' else 'Show'}] {x.get('name')} • {x.get('weight')} ({x.get('org')})", key="mm_rm_sel")
                rm_pin = st.text_input("Enter Your Removal PIN:", type="password", key="mm_rm_pin").strip()
                if st.button("✅ Mark Matched & Remove Listing", use_container_width=True):
                    if rm_pin == str(rm_sel.get("pin", "")):
                        updated_l = [x for x in listings if x.get("id") != rm_sel.get("id")]
                        _save_mm_listings(updated_l)
                        st.success("✅ Listing removed!")
                        st.rerun()
                    else:
                        st.error("🔒 Incorrect Removal PIN.")
    else:
        target_kind = "BOXER" if sel_mm.startswith("🟢") else "SHOW"
        pool = boxers_list if target_kind == "BOXER" else shows_list

        fc1, fc2, fc3 = st.columns([1.3, 1.3, 1.4])
        flt_code = fc1.selectbox("Ruleset:", ["All Codes", "Amateur (England Boxing)", "Skills Bout", "White-Collar / Charity", "Semi-Pro / Unlicensed", "Pro"], key="mm_flt_c", label_visibility="collapsed")
        flt_reg = fc2.selectbox("Region:", ["All Regions", "Essex & Eastern Counties", "London & Home Counties", "South & South West", "Midlands", "North West & Yorkshire", "North East", "Scotland / Wales / NI"], key="mm_flt_r", label_visibility="collapsed")
        flt_q = fc3.text_input("Search kg, club, name:", placeholder="🔍 Search kg, club, town...", key="mm_flt_q", label_visibility="collapsed").strip().lower()

        filtered = []
        for it in pool:
            if flt_code != "All Codes" and it.get("code") != flt_code:
                continue
            if flt_reg != "All Regions" and it.get("region") != flt_reg:
                continue
            if flt_q and flt_q not in f"{it.get('name')} {it.get('org')} {it.get('weight')} {it.get('exp')} {it.get('notes')}".lower():
                continue
            filtered.append(it)

        if not filtered:
            st.info("No listings match your filters right now — tap **➕ Post Listing / Manage** to add yours free!")
        else:
            for it in filtered:
                age_days = max(0, (int(datetime.now().timestamp()) - int(it.get("ts", 0))) // 86400)
                age_lbl = "Posted today" if age_days == 0 else f"Posted {age_days}d ago"
                bd_col = "#10b981" if target_kind == "BOXER" else "#d4af37"
                tag_h = "🟢 FIGHT READY" if target_kind == "BOXER" else "📢 OPPONENT WANTED"
                notes_h = f"<div style='font-size:11.5px;color:#cbd5e1;margin-top:5px;'>📝 {it['notes']}</div>" if it.get("notes") else ""
                av_b64 = it.get("photo") or get_default_brand_logo_b64()
                nick_tag = f" <span style='color:#fde68a;font-size:11.5px;'>\"{it['nick']}\"</span>" if it.get("nick") else ""
                spon_tag = f"<div style='font-size:10.5px;color:#e5c158;font-weight:800;margin-top:4px;'>🤝 Sponsor: {it['sponsor']}</div>" if it.get("sponsor") else ""
                char_tag = f"<div style='font-size:10.5px;color:#f472b6;font-weight:800;margin-top:3px;'>🎗️ Fundraising for: {it['charity']}</div>" if it.get("charity") else ""

                st.markdown(
                    f"<div style='background:#0a0d13;border:1.5px solid {bd_col};border-radius:12px;padding:10px 12px;margin-bottom:5px;'>"
                    f"<div style='display:flex;align-items:center;gap:10px;'>"
                    f"<img src='data:image/png;base64,{av_b64}' style='width:52px;height:52px;object-fit:cover;border-radius:50%;border:2px solid {bd_col};flex-shrink:0;'/>"
                    f"<div style='min-width:0;flex:1;'>"
                    f"<div style='display:flex;justify-content:space-between;align-items:center;gap:4px;'>"
                    f"<span style='font-size:9.5px;font-weight:900;color:{bd_col};'>{tag_h}</span>"
                    f"<span style='font-size:9.5px;color:#94a3b8;font-weight:700;'>{it.get('region')} • {age_lbl}</span></div>"
                    f"<div style='font-size:15px;font-weight:900;color:#fff;margin-top:2px;'>{it.get('name')}{nick_tag} <span style='color:#e5c158;font-weight:700;font-size:12px;'>• {it.get('org')}</span></div>"
                    f"</div></div>"
                    f"<div style='display:flex;flex-wrap:wrap;gap:6px;margin-top:7px;'>"
                    f"<span style='background:#121622;border:1px solid #2d3748;border-radius:6px;padding:2px 7px;font-size:10.5px;color:#fde68a;font-weight:800;'>⚖️ {it.get('weight')}</span>"
                    f"<span style='background:#121622;border:1px solid #2d3748;border-radius:6px;padding:2px 7px;font-size:10.5px;color:#e2e8f0;font-weight:700;'>🥊 {it.get('code')}</span>"
                    f"<span style='background:#121622;border:1px solid #2d3748;border-radius:6px;padding:2px 7px;font-size:10.5px;color:#a7f3d0;font-weight:700;'>📊 {it.get('exp')}</span>"
                    f"</div>{spon_tag}{notes_h}</div>",
                    unsafe_allow_html=True,
                )
                b_p1, b_p2 = st.columns([1.2, 2.2])
                if b_p1.button("👤 Full Profile", key=f"fp_btn_{it['id']}", use_container_width=True):
                    st.query_params["view"], st.query_params["id"] = "fighter", it["id"]
                    st.rerun()
                msg = f"Hi {it.get('org')}, saw {it.get('name')} ({it.get('weight')}) on Final Bell Ringside — would love to discuss a bout!"
                c_url = _build_mm_contact_url(it.get("contact"), msg)
                if c_url:
                    b_p2.link_button(f"📲 Contact {it.get('org')}", c_url, use_container_width=True)
                else:
                    b_p2.caption(f"📞 `{it.get('contact')}`")

def render_footer():
    st.divider()
    st.markdown(
        f"<div style='background:linear-gradient(90deg,#0f172a 0%,#1e1b18 100%);border:1px solid rgba(212,175,55,0.45);border-radius:12px;padding:12px 14px;margin-bottom:8px;text-align:center;'>"
        f"<div style='font-size:13px;font-weight:900;color:#e5c158;margin-bottom:3px;'>{AMAZON_TITLE}</div>"
        f"<div style='font-size:11.5px;color:#cbd5e1;'>{AMAZON_TEXT}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )
    g1, g2 = st.columns(2)
    g1.link_button("🥊 Gloves", AMAZON_URL_GLOVES, use_container_width=True)
    g2.link_button("🩹 Hand Wraps", AMAZON_URL_WRAPS, use_container_width=True)

    g3, g4 = st.columns(2)
    g3.link_button("🛡️ Mouth & Groin Guards", AMAZON_URL_GUARDS, use_container_width=True)
    g4.link_button("🎒 Punch Bags", AMAZON_URL_BAGS, use_container_width=True)

    f1, f2 = st.columns(2)
    f1.link_button("🛒 Browse All Boxing Gear (Amazon UK)", AMAZON_URL, use_container_width=True)
    f2.link_button("🔔 Support Final Bell", TIP_JAR_URL, use_container_width=True)

    c_mail, c_adm = st.columns([4.5, 1])
    c_mail.link_button(
        "✉️ Contact Final Bell Ringside (finalbellringside@gmail.com)",
        "mailto:finalbellringside@https://gmail.com",
        use_container_width=True,
    )
    c_adm.link_button(
        "🔐 Admin",
        f"{APP_SHARE_URL.rstrip('/')}/?view=admin",
        use_container_width=True,
    )

    st.caption("As an Amazon Associate I earn from qualifying purchases • 100% Free Skill-Based Predictor (No Real-Money Gambling)")
def generate_podium_recap_png_bytes(league_name, timeframe_lbl, df_lb, total_players, logo_b64="", spon_txt="", slogo_b64="", extra_sp=None):
    W, H = 900, 620
    img = Image.new("RGB", (W, H), (10, 13, 20))
    draw = ImageDraw.Draw(img)
    draw.rectangle([16, 16, W - 16, H - 16], outline=(212, 175, 55), width=3)
    draw.rectangle([16, 16, W - 16, 118], fill=(24, 20, 14))

    f_title = _load_font(34, bold=True)
    f_sub = _load_font(18, bold=True)
    f_row = _load_font(23, bold=True)
    f_pts = _load_font(24, bold=True)
    f_sm = _load_font(15, bold=False)

    badge_b64 = logo_b64 or get_default_brand_logo_b64()
    if badge_b64:
        try:
            lg_im = Image.open(io.BytesIO(base64.b64decode(badge_b64))).convert("RGBA").resize((76, 76))
            _round_paste(img, lg_im, (34, 28), radius=12)
        except Exception:
            pass

    title_txt = f"FINAL BELL • {league_name}" if league_name != "GLOBAL" else "FINAL BELL • MAIN PRO STANDINGS"
    draw.text((126, 32), title_txt[:34], fill=(229, 193, 88), font=f_title)
    draw.text((126, 74), f"{timeframe_lbl} • {total_players} Player(s)", fill=(203, 213, 225), font=f_sub)

    y = 142
    medals = ["1ST", "2ND", "3RD", "4TH", "5TH"]
    for idx, r in df_lb.head(5).iterrows():
        bg = (42, 32, 14) if idx == 0 else (18, 23, 36)
        bd = (212, 175, 55) if idx == 0 else (42, 52, 74)
        draw.rounded_rectangle([38, y, W - 38, y + 66], radius=12, fill=bg, outline=bd, width=2)
        draw.text((58, y + 18), medals[idx], fill=(229, 193, 88), font=f_row)
        draw.text((135, y + 18), str(r["Player"])[:22], fill=(255, 255, 255), font=f_row)
        pts_s = f"{r['Total Points']} PTS"
        draw.text((W - 210, y + 18), pts_s, fill=(229, 193, 88), font=f_pts)
        y += 78

    all_sp = get_all_sponsors(spon_txt, slogo_b64, extra_sp)
    if all_sp:
        sp = all_sp[0]
        draw.rounded_rectangle([38, H - 72, W - 38, H - 28], radius=8, fill=(22, 19, 13), outline=(180, 140, 45), width=1)
        draw.text((56, H - 59), f"OFFICIAL SPONSOR: {(sp.get('text') or league_name)[:52]}", fill=(243, 217, 139), font=f_sm)
    else:
        draw.text((38, H - 54), f"Play Free & View Live Fight Cards at {APP_SHARE_URL.replace('https://', '')}", fill=(148, 163, 184), font=f_sm)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def render_unpicked_reminder_box(league_code, invite_code, unpicked_names):
    if not unpicked_names:
        return
    inv_url = build_invite_link(league_code, invite_code)
    names_str = ", ".join(unpicked_names[:15]) + (f" (+{len(unpicked_names) - 15} more)" if len(unpicked_names) > 15 else "")
    msg = f"⏰ Reminder for {league_code} Fight Night! Still waiting on picks from: {names_str}\nLock yours in before first bell:\n{inv_url}"
    c1, c2 = st.columns([2.5, 1.3])
    c1.warning(f"⏳ **Waiting on {len(unpicked_names)} player(s):** {names_str}")
    c2.link_button("📲 Nudge on WhatsApp", build_whatsapp_url(msg), use_container_width=True)

def render_ringside_corner(league_code, all_leagues, current_user=""):
    lg = all_leagues.get(league_code, {})
    raw_mem = str(lg.get("members") or "")
    notes = [x.replace("NOTE:", "", 1).strip() for x in raw_mem.split("|") if x.startswith("NOTE:") and x.replace("NOTE:", "", 1).strip()]
    with st.expander(f"💬 Ringside Banter & Fight Night Chat ({len(notes)})", expanded=False):
        if notes:
            for n in notes[-10:]:
                st.markdown(f"<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:8px;padding:6px 10px;margin-bottom:5px;font-size:12.5px;color:#e2e8f0;'>{n}</div>", unsafe_allow_html=True)
        else:
            st.caption("No messages yet — drop a fight prediction or shoutout below!")
        if current_user and supabase:
            with st.form(f"chat_f_{league_code}", clear_on_submit=True):
                msg_in = st.text_input("Post to Ringside Chat:", placeholder="e.g. Main event ends inside 2 rounds!").strip()[:140]
                if st.form_submit_button("💬 Post", use_container_width=True) and msg_in:
                    stamp = datetime.now(ZoneInfo("Europe/London")).strftime("%H:%M")
                    entry = f"NOTE:🥊 {current_user} ({stamp}): {msg_in}"
                    updated = (raw_mem + "|" if raw_mem else "") + entry
                    supabase.table("leagues").update({"members": updated}).eq("league_name", league_code).execute()
                    clear_db_cache()
                    st.rerun()

def render_local_invite_kit(league_code, invite_code, key_suffix="", prize_note="", logo_b64="", spon_txt="", slogo_b64="", extra_sponsors=None):
    base = APP_SHARE_URL.rstrip("/")
    inv_url = build_invite_link(league_code, invite_code)
    card_url = f"{base}/?{urllib.parse.urlencode({'view': 'card', 'league': league_code})}"
    share_msg = f"🥊 Join {league_code} on Final Bell!\n📱 Live Running Order: {card_url}\n🏆 Predictor League (Code: {invite_code}): {inv_url}"

    c1, c2 = st.columns([2.3, 1])
    with c1:
        st.caption(f"🔑 **League Code:** `{league_code}` • **Invite Code:** `{invite_code}`")
        st.text_input("Predictor Invite Link:", value=inv_url, disabled=True, key=f"inv_u_{league_code}_{key_suffix}")
        pdf_bytes = build_qr_flyer_pdf_bytes(league_code, "SCAN-CARD", card_url, prize_note, logo_b64, spon_txt, slogo_b64, extra_sponsors)
        st.download_button("🖨️ A4 QR Poster (.pdf)", pdf_bytes, f"{league_code.lower()}-qr-poster.pdf", "application/pdf", key=f"pdf_{league_code}_{key_suffix}", use_container_width=True)
        tent_bytes = build_table_tent_png_bytes(league_code, "SCAN-CARD", card_url, prize_note, logo_b64, spon_txt)
        st.download_button("🪧 Download Table / Bar Card (.png)", tent_bytes, f"{league_code.lower()}-table-card.png", "image/png", key=f"tnt_{league_code}_{key_suffix}", use_container_width=True)
    with c2:
        st.image(generate_qr_png_bytes(card_url, logo_b64 or get_default_brand_logo_b64()), caption="Scan for Running Order", use_container_width=True)
    render_social_share_grid(share_msg, inv_url)

def build_share_slip_text(player_name, league_code, picks_rows, fight_lookup, invite_code=""):
    lines = [f"🥊 {player_name}'s Final Bell Picks ({league_code}):"]
    for p in picks_rows:
        f = fight_lookup.get(p["fight_id"])
        if not f:
            continue
        r_s = f" ({format_round_group_label(p['pick_round'])})" if p.get("pick_method") == "KO/TKO" and p.get("pick_round") else ""
        lines.append(f"• {f['fighter_a']} vs {f['fighter_b']} → {p['pick_winner']} ({p.get('pick_method', '')}{r_s})")
    join_u = build_invite_link(league_code, invite_code) if (league_code != "GLOBAL" and invite_code) else APP_SHARE_URL.rstrip("/")
    lines.append(f"\nLock in your picks free:\n{join_u}")
    return "\n".join(lines)

@st.dialog("✅ Picks Locked In!")
def show_confirmation_modal(player_name, league_code, picks_rows, fight_lookup, invite_code="", logo_b64=""):
    st.success(f"🥊 **{len(picks_rows)} pick(s)** locked in for **{player_name}** in **{league_code}**!")
    slip_txt = build_share_slip_text(player_name, league_code, picks_rows, fight_lookup, invite_code)
    st.code(slip_txt, language=None)
    share_u = build_invite_link(league_code, invite_code) if (league_code != "GLOBAL" and invite_code) else APP_SHARE_URL.rstrip("/")
    render_social_share_grid(slip_txt, share_u)
def render_events_directory(all_leagues, all_fights):
    st.markdown(
        "<div style='background:linear-gradient(135deg,#0b0e14 0%,#1f180c 55%,#0b0e14 100%);border:1.5px solid rgba(212,175,55,0.65);border-radius:14px;padding:14px 16px;margin-bottom:10px;'>"
        "<div style='font-size:10px;font-weight:900;color:#e5c158;letter-spacing:1.2px;text-transform:uppercase;'>🎟️ LIVE &amp; UPCOMING UK BOXING EVENTS</div>"
        "<div style='font-size:18px;font-weight:900;color:#fff;margin-top:2px;'>Find Local Shows, Buy Tickets &amp; Follow Live Running Orders</div>"
        "<div style='font-size:12px;color:#cbd5e1;margin-top:2px;'>Browse grassroots club nights, white-collar shows, and charity events near you.</div>"
        "</div>",
        unsafe_allow_html=True,
    )
    with st.expander("➕ List Your Upcoming Show & Ticket Link (Instant & Free)", expanded=False):
        st.caption("Publish your boxing event, venue, and ticket box-office link to the live directory in 30 seconds.")
        up_ev_img = st.file_uploader("🖼️ Event Poster / Club Badge (Optional)", type=["png", "jpg", "jpeg", "webp"], key="ev_pub_img")
        with st.form("public_post_event_form"):
            ec1, ec2 = st.columns(2)
            ev_title = ec1.text_input("Show / Event Title *", placeholder="e.g. Witham ABC Home Show").strip()
            ev_venue = ec2.text_input("Venue & Town *", placeholder="e.g. Witham Public Hall, Essex").strip()

            ec3, ec4 = st.columns(2)
            ev_date = ec3.date_input("Show Date *", value=datetime.now(ZoneInfo("Europe/London")).date(), format="DD/MM/YYYY")
            ev_code = ec4.selectbox("Event Type *", ["Amateur (England Boxing)", "White-Collar / Charity", "Semi-Pro / Unlicensed", "Pro", "Gym Inter-Club"])

            ec5, ec6 = st.columns(2)
            ev_reg = ec5.selectbox("UK Region *", ["Essex & Eastern Counties", "London & Home Counties", "South & South West", "Midlands", "North West & Yorkshire", "North East", "Scotland / Wales / NI"])
            ev_tix = ec6.text_input("🎟️ Ticket Box-Office Link (Optional)", placeholder="e.g. https://eventbrite.co.uk...").strip()[:160]

            ec7, ec8 = st.columns(2)
            ev_hl = ec7.text_input("Headline Bout / Doors Info (Optional)", placeholder="e.g. Doors 6:30pm • Tommy Miller vs Billy Carter").strip()[:60]
            ev_pin = ec8.text_input("4-Digit Removal PIN *", max_chars=8, placeholder="e.g. 1234 (to remove listing later)").strip()

            ec9, ec10 = st.columns(2)
            ev_contact = ec9.text_input("Organiser Contact (WhatsApp / @IG / Email — Optional)", placeholder="e.g. @witham_abc or 07700900123").strip()[:60] or "Private"
            ev_charity = ec10.text_input("🎗️ Supporting Charity (Optional)", placeholder="e.g. Cancer Research UK").strip()[:60]

            if st.form_submit_button("🚀 Publish Event to Directory Now", type="primary", use_container_width=True):
                if not ev_title or not ev_venue or len(ev_pin) < 3:
                    st.error("⚠️ Please enter the Show Title, Venue & Town, and a 4-digit Removal PIN.")
                else:
                    mm_all = _load_mm_listings(all_leagues)
                    dt_str = ev_date.strftime("%a %d %b %Y")
                    ev_item = {
                        "id": f"ev_{int(datetime.now().timestamp())}",
                        "kind": "SHOW",
                        "name": ev_title[:50],
                        "org": ev_venue[:45],
                        "code": ev_code,
                        "region": ev_reg,
                        "weight": ev_hl or "Full Fight Card",
                        "exp": dt_str,
                        "contact": ev_contact,
                        "extra_url": ev_tix,
                        "charity": ev_charity,
                        "photo": encode_logo_to_b64(up_ev_img, max_px=360) if up_ev_img else "",
                        "pin": ev_pin,
                        "notes": f"{ev_code} • {dt_str} at {ev_venue}" + (f" • {ev_hl}" if ev_hl else ""),
                        "ts": int(datetime.now().timestamp()),
                    }
                    mm_all.insert(0, ev_item)
                    _save_mm_listings(mm_all)
                    send_admin_alert_email(f"🎟️ New Public Event Listed: {ev_title}", f"Event: {ev_title}\nVenue: {ev_venue}\nDate: {dt_str}\nRegion: {ev_reg}\nTickets: {ev_tix}\nContact: {ev_contact}")
                    st.success("✅ Your event is now live on the Events directory!")
                    st.rerun()

    events = []
    # 1. Include active club/promoter shows
    for lc, lg in all_leagues.items():
        if is_system_league(lc):
            continue
        prize, logo_b64, spon, _, _, _ = unpack_league_branding(lg.get("prize_note", ""))
        st_data = unpack_show_state(lg.get("members", ""))
        if st_data.get("public_listed") is False:
            continue
        bouts = [f for f in all_fights if (f.get("league_scope") or "").upper() == lc]
        open_b = [b for b in bouts if b["status"] == "OPEN"]
        fin_b = [b for b in bouts if b["status"] == "FINISHED"]
        earliest_dt = min([str(b.get("lock_time") or "") for b in bouts if b.get("lock_time")], default="")
        dt_lbl = format_fight_times(earliest_dt) if earliest_dt else "Upcoming Show"
        me_b = next((b for b in bouts if is_double_points_fight(b)), (bouts[0] if bouts else None))
        me_txt = f"{me_b['fighter_a']} vs {me_b['fighter_b']}" if me_b else ""
        events.append({
            "kind": "SHOW_PACK",
            "code": lc,
            "title": lc,
            "venue": prize,
            "date_lbl": dt_lbl,
            "sort_dt": earliest_dt or "9999",
            "logo": logo_b64 or get_default_brand_logo_b64(),
            "me": me_txt,
            "bouts_cnt": len(bouts),
            "is_live": bool(st_data.get("in_ring") or (open_b and fin_b)),
            "tix_url": st_data.get("ticket_url", ""),
            "charity": st_data.get("charity_name", ""),
            "spon": spon,
        })

    # 2. Also include promoter-listed open show events from the Matchmaking/Events board
    for mm in _load_mm_listings(all_leagues):
        if mm.get("kind") == "SHOW":
            events.append({
                "kind": "LISTING",
                "id": mm.get("id"),
                "title": mm.get("name", ""),
                "venue": f"{mm.get('org', '')} • {mm.get('region', '')}",
                "date_lbl": mm.get("exp", "Upcoming"),
                "sort_dt": "8888",
                "logo": mm.get("photo") or get_default_brand_logo_b64(),
                "me": f"Seeking: {mm.get('weight', '')} ({mm.get('code', '')})",
                "bouts_cnt": 0,
                "is_live": False,
                "tix_url": mm.get("extra_url", "") or mm.get("sponsor_url", ""),
                "charity": mm.get("charity", ""),
                "spon": mm.get("sponsor", ""),
                "contact": mm.get("contact", ""),
            })

    q_ev = st.text_input("Search events:", placeholder="🔍 Search club, town, boxer or date...", key="ev_dir_q", label_visibility="collapsed").strip().lower()
    st.caption("💡 **Promoters:** Listing your event is 100% free above—or switch to **🎙️ Promoters** to request a free live QR running order & A4 poster pack.")
    filtered_ev = [e for e in events if not q_ev or q_ev in f"{e['title']} {e['venue']} {e['me']} {e['date_lbl']} {e['charity']}".lower()]

    if not filtered_ev:
        st.info("No public events listed yet — promoters can list their upcoming show and ticket link under the **🎙️ Promoters** tab!")
    else:
        for idx, ev in enumerate(sorted(filtered_ev, key=lambda x: (0 if x["is_live"] else 1, x["sort_dt"]))):
            badge_h = (
                "<span style='background:#991b1b;color:#fff;border:1px solid #f87171;border-radius:6px;padding:2px 7px;font-size:9.5px;font-weight:900;'>🔴 LIVE TONIGHT</span>"
                if ev["is_live"]
                else "<span style='background:#181f30;color:#e5c158;border:1px solid rgba(212,175,55,0.5);border-radius:6px;padding:2px 7px;font-size:9.5px;font-weight:800;'>📅 UPCOMING SHOW</span>"
            )
            me_h = f"<div style='font-size:12px;color:#fde68a;font-weight:800;margin-top:4px;'>🔥 {ev['me']}</div>" if ev["me"] else ""
            ch_h = f"<span style='font-size:10px;color:#f472b6;font-weight:800;margin-left:8px;'>🎗️ {ev['charity']}</span>" if ev["charity"] else ""
            st.markdown(
                f"<div style='background:#0a0d13;border:1.5px solid {'#ef4444' if ev['is_live'] else 'rgba(212,175,55,0.45)'};border-radius:12px;padding:11px 12px;margin-bottom:5px;'>"
                f"<div style='display:flex;align-items:center;gap:11px;'>"
                f"<img src='data:image/png;base64,{ev['logo']}' style='width:54px;height:54px;object-fit:contain;border-radius:10px;background:#090c12;padding:3px;border:1px solid #d4af37;flex-shrink:0;'/>"
                f"<div style='min-width:0;flex:1;'>"
                f"<div style='display:flex;align-items:center;flex-wrap:wrap;gap:4px;'>{badge_h}{ch_h}</div>"
                f"<div style='font-size:16px;font-weight:900;color:#fff;margin-top:3px;'>{ev['title']}</div>"
                f"<div style='font-size:11.5px;color:#94a3b8;margin-top:1px;'>⏰ {ev['date_lbl']} {('• ' + ev['venue']) if ev['venue'] else ''}</div>"
                f"{me_h}</div></div></div>",
                unsafe_allow_html=True,
            )
            tix_u = str(ev.get("tix_url") or "").strip()
            if tix_u and not tix_u.startswith(("http://", "https://")):
                tix_u = "https://" + tix_u

            if ev["kind"] == "SHOW_PACK":
                c_b1, c_b2 = st.columns(2 if tix_u else 1)
                if c_b1.button(f"📱 Live Running Order ({ev['bouts_cnt']} Bouts)", key=f"ev_card_{ev['code']}_{idx}", type="primary", use_container_width=True):
                    st.query_params["view"], st.query_params["league"] = "card", ev["code"]
                    st.rerun()
                if tix_u:
                    c_b2.link_button("🎟️ Buy Tickets", tix_u, use_container_width=True)
            else:
                c_b1, c_b2 = st.columns(2 if tix_u else 1)
                if c_b1.button("📋 Event Details & Contact", key=f"ev_det_{ev['id']}_{idx}", use_container_width=True):
                    st.query_params["view"], st.query_params["id"] = "fighter", ev["id"]
                    st.rerun()
                if tix_u:
                    c_b2.link_button("🎟️ Buy Tickets", tix_u, use_container_width=True)
def render_promoter_info_page(all_leagues):
    with st.expander("🎁 Everything Included in Your Free Fight Night Pack & Info Flyer", expanded=False):
        info_url = f"{APP_SHARE_URL.rstrip('/')}/?view=info"
        flyer_pdf = build_club_info_flyer_pdf_bytes(info_url)
        st.download_button(
            "📥 Download Club Info Flyer (.pdf) — Share With Committee & Coaches",
            flyer_pdf,
            "Final_Bell_Club_Free_Pack_Flyer.pdf",
            "application/pdf",
            use_container_width=True,
        )

        c1, c2 = st.columns(2)
        with c1:
            st.markdown(
                "<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:12px;padding:12px;margin-bottom:8px;'>"
                "<div style='font-size:14px;font-weight:900;color:#e5c158;'>📱 1. Live QR Running Order &amp; Ring Status</div>"
                "<div style='font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;'>Fans scan a QR code with no app download. Your <strong>Main Event stays pinned #1</strong>, <strong>🔴 IN RING NOW</strong> flashes live, and walk-in bouts or scratches update every phone in 8 seconds.</div>"
                "</div>"
                "<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:12px;padding:12px;margin-bottom:8px;'>"
                "<div style='font-size:14px;font-weight:900;color:#e5c158;'>👏 2. Crowd Voting, Cheers &amp; Fight of the Night</div>"
                "<div style='font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;'>Spectators vote <em>Back Red / Back Blue</em>, tap to cheer their gym's boxers, and cast a live vote for <strong>🏆 Crowd Fight of the Night</strong> ready for your trophy presentation.</div>"
                "</div>"
                "<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:12px;padding:12px;margin-bottom:8px;'>"
                "<div style='font-size:14px;font-weight:900;color:#e5c158;'>🎽 3. Coach &amp; Corner Live Queue + Weigh-In Checklist</div>"
                "<div style='font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;'>Coaches open the live <strong>Corner Queue</strong> on any phone to see <em>In Ring Now</em>, <em>Gloving Up</em>, and <em>Warming Up</em>—plus a private host checklist for weights, medicals &amp; gloves.</div>"
                "</div>"
                "<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:12px;padding:12px;margin-bottom:8px;'>"
                "<div style='font-size:14px;font-weight:900;color:#e5c158;'>🖨️ 4. Print-Ready A4 Posters &amp; Bar Table Cards</div>"
                "<div style='font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;'>Download custom-branded <strong>A4 QR Wall Posters (.pdf)</strong> for entrance doors and <strong>Table / Bar Cards (.png)</strong> featuring your club badge and sponsor logos.</div>"
                "</div>",
                unsafe_allow_html=True,
            )
        with c2:
            st.markdown(
                "<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:12px;padding:12px;margin-bottom:8px;'>"
                "<div style='font-size:14px;font-weight:900;color:#e5c158;'>🤝 5. Show Sponsors &amp; Individual Bout Sponsors</div>"
                "<div style='font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;'>Sell individual <strong>Bout Sponsorships</strong> (e.g. <em>\"Bout 4 Sponsored by Local Garage\"</em>) plus up to <strong>5 clickable banner sponsors</strong>—helping clubs raise £300–£500+ to cover show costs.</div>"
                "</div>"
                "<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:12px;padding:12px;margin-bottom:8px;'>"
                "<div style='font-size:14px;font-weight:900;color:#e5c158;'>📲 6. Shareable Boxer \"Fighting Tonight\" Graphics</div>"
                "<div style='font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;'>Generate 1080×1080 Instagram &amp; WhatsApp promo cards for every boxer on the card—complete with their corner, bout number, and your show's live QR code.</div>"
                "</div>"
                "<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:12px;padding:12px;margin-bottom:8px;'>"
                "<div style='font-size:14px;font-weight:900;color:#e5c158;'>📺 7. Venue Big-Screen TV &amp; Free Predictor League</div>"
                "<div style='font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;'>Put the live leaderboard on any venue TV or projector while fans compete in a free skill-based predictor on your card.</div>"
                "</div>"
                "<div style='background:#0b0e14;border:1px solid #1e2536;border-radius:12px;padding:12px;margin-bottom:8px;'>"
                "<div style='font-size:14px;font-weight:900;color:#e5c158;'>🏛️ 8. Club Season Record &amp; Morning-After Recap</div>"
                "<div style='font-size:12px;color:#cbd5e1;margin-top:4px;line-height:1.4;'>Get a permanent <strong>Club Archive Page</strong> tracking your season Win–Loss record plus a 1-tap downloadable <strong>Official Results Graphic (.png)</strong> for social media.</div>"
                "</div>",
                unsafe_allow_html=True,
            )

        st.markdown("#### ⚡ How It Works in 3 Simple Steps")
        s1, s2, s3 = st.columns(3)
        s1.info("**Step 1: Send or Paste Your Card**\nUpload a bout sheet photo, paste your matchups, or launch your own club card instantly.")
        s2.info("**Step 2: Share QR & Boxer Cards**\nPrint your A4 posters & table cards, and send boxers their custom *Fighting Tonight* promo graphics.")
        s3.info("**Step 3: Tap Results Ringside**\nControl the ring status, weigh-in checklist, and official results in 2 seconds from any phone.")

    st.markdown(
        "<div style='background:linear-gradient(90deg,#121622 0%,#26180d 100%);border:1.5px solid rgba(212,175,55,0.6);border-radius:12px;padding:12px 15px;margin:10px 0 8px 0;'>"
        "<div style='font-size:10px;font-weight:900;color:#e5c158;letter-spacing:1.2px;text-transform:uppercase;'>LIVE DEMO &amp; CLUB ONBOARDING</div>"
        "<div style='font-size:16.5px;font-weight:900;color:#ffffff;margin-top:2px;'>Interactive Running Order &amp; Free Show Pack Request</div>"
        "<div style='font-size:12px;color:#cbd5e1;margin-top:2px;'>Test the live mobile card below or submit your upcoming fight night details in 60 seconds.</div>"
        "</div>",
        unsafe_allow_html=True,
    )
    render_concierge_setup_box(all_leagues, key_prefix="info_page", show_banner=False)

def render_concierge_setup_box(all_leagues, key_prefix="top", show_banner=True):
    open_key = f"open_concierge_{key_prefix}"
    is_open = st.session_state.get(open_key, not show_banner)

    if show_banner:
        st.markdown(
            "<div style='background:linear-gradient(90deg,#121622 0%,#26180d 100%);border:1.5px solid rgba(212,175,55,0.6);border-radius:14px 14px 0 0;border-bottom:none;padding:11px 14px 8px 14px;margin-top:6px;'>"
            "<div style='font-size:10px;font-weight:900;color:#e5c158;letter-spacing:0.6px;'>🏟️ FOR BOXING GYMS, AMATEUR CLUBS & SHOW PROMOTERS</div>"
            "<div style='font-size:15px;font-weight:900;color:#fff;margin-top:2px;'>Get a Free QR Fight Night Running Order & Poster Pack</div>"
            "<div style='font-size:11.5px;color:#cbd5e1;margin-top:2px;'>Main Event pinned at the top • Live ringside results • A4 QR posters & table cards • Sponsor banners</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        b_col1, b_col2 = st.columns([1.4, 1])
        btn_lbl = "✖ Close Request Form" if is_open else "📋 Request Free QR Pack"
        if b_col1.button(btn_lbl, key=f"tog_conc_{key_prefix}", type="primary" if not is_open else "secondary", use_container_width=True):
            st.session_state[open_key] = not is_open
            st.rerun()
        b_col2.link_button("✨ Full Info & Examples", f"{APP_SHARE_URL.rstrip('/')}/?view=info", use_container_width=True)

    if is_open:
        with st.container(border=True):
            demo_open = st.session_state.get(f"show_demo_{key_prefix}", False)
            demo_lbl = "✖ Hide Interactive Demo" if demo_open else "📱 Launch Interactive Spectator Card Demo"
            if st.button(demo_lbl, key=f"demo_btn_{key_prefix}", type="secondary", use_container_width=True):
                st.session_state[f"show_demo_{key_prefix}"] = not demo_open
                st.rerun()

            if st.session_state.get(f"show_demo_{key_prefix}"):
                demo_logo = get_default_brand_logo_b64()
                sim_key = f"demo_sim_done_{key_prefix}"
                votes_key = f"demo_votes_{key_prefix}"
                cheers_key = f"demo_cheers_{key_prefix}"

                if votes_key not in st.session_state:
                    st.session_state[votes_key] = {
                        "me": {"red": 68, "blue": 44, "user": None},
                        "b2": {"red": 31, "blue": 29, "user": None},
                    }
                if cheers_key not in st.session_state:
                    st.session_state[cheers_key] = {"me_r": 47, "me_b": 38, "b2_r": 21, "b2_b": 19, "b1_r": 54, "b1_b": 26}

                f_col1, f_col2 = st.columns([1.8, 1.2])
                demo_filter = f_col1.segmented_control(
                    "Filter Bouts:", ["🔴 Live Card", "Results", "All (3)"], default="🔴 Live Card",
                    key=f"demo_flt_{key_prefix}", label_visibility="collapsed"
                ) or "🔴 Live Card"
                sim_finished = f_col2.toggle("⚡ Simulate Bout 1 Result", key=sim_key)

                q_search = st.text_input(
                    "Search boxer or gym:", placeholder="🔍 Search fighter or club (e.g. Witham, Tommy, Essex)...",
                    key=f"demo_q_{key_prefix}", label_visibility="collapsed"
                ).strip().lower()

                st.markdown(
                    f"<div style='background:#0b0e14;border:1.5px solid rgba(212,175,55,0.6);border-radius:12px 12px 0 0;border-bottom:none;padding:10px 12px;margin-top:4px;'>"
                    f"<div style='display:flex;align-items:center;gap:10px;background:linear-gradient(90deg,#121622 0%,#26180d 100%);border:1px solid rgba(212,175,55,0.45);border-radius:10px;padding:7px 10px;'>"
                    f"<img src='data:image/png;base64,{demo_logo}' style='height:38px;width:38px;border-radius:8px;border:1px solid #d4af37;background:#090c12;padding:2px;'/>"
                    f"<div style='min-width:0;flex:1;'>"
                    f"<div style='font-size:9.5px;font-weight:900;color:#e5c158;letter-spacing:0.4px;'>DOORS 6:30PM • FIRST BELL 7:30PM • LIVE QR CARD</div>"
                    f"<div style='font-size:13px;font-weight:900;color:#fff;'>🥊 YOURCLUBABC • INTERACTIVE RUNNING ORDER</div>"
                    f"</div></div></div>",
                    unsafe_allow_html=True,
                )

                b1_done = bool(sim_finished)
                demo_bouts = [
                    {
                        "id": "b1", "role": "BOUT 1", "is_me": False,
                        "red": "Alfie Cole • Witham ABC", "blue": "Harry Webb • Southend",
                        "meta": "Lightweight • 3x2 Mins",
                        "done": b1_done,
                        "st_txt": "✅ Alfie Cole (PTS)" if b1_done else "🔔 NEXT IN RING",
                        "st_bg": "#064e3b" if b1_done else "#78350f",
                        "st_fg": "#a7f3d0" if b1_done else "#fde68a",
                        "st_bd": "#10b981" if b1_done else "#f59e0b",
                    },
                    {
                        "id": "b2", "role": "BOUT 2", "is_me": False,
                        "red": "Jack Reed • Chelmsford", "blue": "Ollie Shaw • Colchester",
                        "meta": "Middleweight • 3x2 Mins",
                        "done": False,
                        "st_txt": "⏰ 8:15 PM", "st_bg": "#121621", "st_fg": "#cbd5e1", "st_bd": "#262d40",
                    },
                    {
                        "id": "me", "role": "MAIN EVENT", "is_me": True,
                        "red": "Tommy Miller • Witham ABC", "blue": "Billy Carter • Essex",
                        "meta": "Welterweight • 3x2 Mins • Championship Bout",
                        "done": False,
                        "st_txt": "⏰ 9:30 PM", "st_bg": "#121621", "st_fg": "#cbd5e1", "st_bd": "#262d40",
                    },
                ]
                shown_any = False
                for b in demo_bouts:
                    if demo_filter.startswith("🔴") and b["done"]:
                        continue
                    if demo_filter == "Results" and not b["done"]:
                        continue

                    role_h = (
                        f"<span style='background:#7f1d1d;color:#fde68a;border:1px solid #d4af37;border-radius:5px;padding:1px 6px;font-size:9.5px;font-weight:900;'>🔥 {b['role']}</span>"
                        if b["is_me"]
                        else f"<span style='font-size:9.5px;font-weight:800;color:#94a3b8;'>{b['role']}</span>"
                    )

                    crowd_html = ""
                    if not b["done"] and b["id"] in st.session_state[votes_key]:
                        vd = st.session_state[votes_key][b["id"]]
                        tot = max(1, vd["red"] + vd["blue"])
                        rp = round((vd["red"] / tot) * 100)
                        bp = 100 - rp
                        crowd_html = (
                            f"<div style='margin-top:6px;'>"
                            f"<div style='display:flex;justify-content:space-between;font-size:9px;font-weight:800;margin-bottom:2px;'>"
                            f"<span style='color:#f87171;'>🔴 {rp}% ({vd['red']})</span>"
                            f"<span style='color:#94a3b8;'>CROWD PICK ({vd['red'] + vd['blue']} votes)</span>"
                            f"<span style='color:#60a5fa;'>({vd['blue']}) {bp}% 🔵</span></div>"
                            f"<div style='display:flex;height:5px;border-radius:4px;overflow:hidden;background:#1e2536;'>"
                            f"<div style='width:{rp}%;background:#dc2626;'></div>"
                            f"<div style='width:{bp}%;background:#2563eb;'></div></div></div>"
                        )

                    r_parts = [p.strip() for p in b["red"].split("•", 1)]
                    b_parts = [p.strip() for p in b["blue"].split("•", 1)]
                    r_name, r_club = r_parts[0], (r_parts[1] if len(r_parts) > 1 else "")
                    b_name, b_club = b_parts[0], (b_parts[1] if len(b_parts) > 1 else "")
                    r_club_h = f"<div style='font-size:10px;color:#fca5a5;font-weight:700;margin-top:2px;'>{r_club}</div>" if r_club else ""
                    b_club_h = f"<div style='font-size:10px;color:#93c5fd;font-weight:700;margin-top:2px;'>{b_club}</div>" if b_club else ""

                    card_bg = "linear-gradient(135deg,#1a140a 0%,#0f131d 65%)" if b["is_me"] else "#0f131d"
                    card_bd = "1.5px solid rgba(212,175,55,0.65)" if b["is_me"] else "1px solid #1e2536"

                    st.markdown(
                        f"<div style='background:#090c12;border-left:1.5px solid rgba(212,175,55,0.6);border-right:1.5px solid rgba(212,175,55,0.6);padding:6px 12px;'>"
                        f"<div style='background:{card_bg};border:{card_bd};border-radius:12px;padding:10px 11px;'>"
                        f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:7px;'>{role_h}"
                        f"<span style='background:{b['st_bg']};color:{b['st_fg']};border:1px solid {b['st_bd']};border-radius:6px;padding:2px 8px;font-size:9.5px;font-weight:800;'>{b['st_txt']}</span></div>"
                        f"<div style='display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px;'>"
                        f"<div style='background:linear-gradient(90deg,rgba(220,38,38,0.22) 0%,rgba(220,38,38,0.06) 100%);border-left:3.5px solid #ef4444;border-radius:8px;padding:8px 10px;'>"
                        f"<div style='font-size:14.5px;font-weight:900;color:#fff;line-height:1.15;'>{r_name}</div>{r_club_h}</div>"
                        f"<div style='background:#161b26;border:1px solid rgba(212,175,55,0.45);border-radius:8px;padding:4px 7px;font-size:10px;font-weight:900;color:#e5c158;'>VS</div>"
                        f"<div style='background:linear-gradient(270deg,rgba(37,99,235,0.22) 0%,rgba(37,99,235,0.06) 100%);border-right:3.5px solid #3b82f6;border-radius:8px;padding:8px 10px;text-align:right;'>"
                        f"<div style='font-size:14.5px;font-weight:900;color:#fff;line-height:1.15;'>{b_name}</div>{b_club_h}</div>"
                        f"</div><div style='font-size:10.5px;color:#94a3b8;text-align:center;margin-top:6px;font-weight:600;'>⚖️ {b['meta']}</div>"
                        f"{crowd_html}</div></div>",
                        unsafe_allow_html=True,
                    )

                    if not b["done"] and b["id"] in st.session_state[votes_key]:
                        vd = st.session_state[votes_key][b["id"]]
                        ac1, ac2 = st.columns(2)
                        r_picked = vd["user"] == "red"
                        b_picked = vd["user"] == "blue"
                        if ac1.button(f"{'✅ ' if r_picked else '🔴 '}Back Red", key=f"dv_r_{b['id']}_{key_prefix}", use_container_width=True):
                            if vd["user"] == "blue":
                                vd["blue"] -= 1
                            if vd["user"] != "red":
                                vd["red"] += 1
                                vd["user"] = "red"
                            st.rerun()
                        if ac2.button(f"{'✅ ' if b_picked else '🔵 '}Back Blue", key=f"dv_b_{b['id']}_{key_prefix}", use_container_width=True):
                            if vd["user"] == "red":
                                vd["red"] -= 1
                            if vd["user"] != "blue":
                                vd["blue"] += 1
                                vd["user"] = "blue"
                            st.rerun()

                if not shown_any:
                    st.info("No bouts match your current filter or search.")
                st.markdown(
                    f"<div style='background:#0b0e14;border:1.5px solid rgba(212,175,55,0.6);border-top:none;border-radius:0 0 12px 12px;padding:8px 12px 10px 12px;margin-bottom:8px;'>"
                    f"<div style='display:flex;align-items:center;gap:9px;background:linear-gradient(90deg,#111622 0%,#1d170d 100%);border:1px solid rgba(212,175,55,0.45);border-radius:8px;padding:6px 9px;'>"
                    f"<img src='data:image/png;base64,{demo_logo}' style='height:26px;width:26px;border-radius:5px;'/>"
                    f"<div style='font-size:11px;color:#fff;'><span style='color:#e5c158;font-weight:800;'>🤝 OFFICIAL SHOW SPONSOR:</span> Your Local Business / Gym Sponsor Here</div>"
                    f"</div></div>",
                    unsafe_allow_html=True,
                )
                sc1, sc2 = st.columns([2.2, 1])
                sc1.info("📱 **Instant QR Scan — No Login Needed:** Spectators scan the table card or wall poster to vote on bouts, cheer fighters, see the Main Event at the top & view live results.")
                sc2.image(generate_qr_png_bytes(f"{APP_SHARE_URL}/?view=card", demo_logo), caption="Scan for Fight Order", use_container_width=True)
                sample_pdf = build_qr_flyer_pdf_bytes("YOURCLUBABC", "SCAN-CARD", f"{APP_SHARE_URL}/?view=card", "Official Show Running Order", demo_logo, "Your Local Sponsor")
                st.download_button("🖨️ Download Sample A4 Show Poster (.pdf)", sample_pdf, "sample-show-poster.pdf", "application/pdf", key=f"smp_pdf_{key_prefix}", use_container_width=True)
                st.divider()

            u1, u2 = st.columns(2)
            up_club_logo = u1.file_uploader("🖼️ Gym / Club / Show Logo (Optional)", type=["png", "jpg", "jpeg", "webp"], key=f"prm_clg_{key_prefix}")
            up_spon_logo = u2.file_uploader("🤝 Main Sponsor Logo (Optional)", type=["png", "jpg", "jpeg", "webp"], key=f"prm_slg_{key_prefix}")
            up_bout_sheet = st.file_uploader("📸 Upload Bout Sheet Photo, Poster or Running Order File (Optional)", type=["png", "jpg", "jpeg", "webp", "pdf", "csv", "txt", "xlsx", "docx"], key=f"prm_bs_{key_prefix}")

            with st.form(f"concierge_{key_prefix}"):
                c1, c2 = st.columns(2)
                c_org = c1.text_input("Gym / Club / Show Name *", placeholder="e.g. Witham ABC / White Collar Fight Night").strip()
                v_type = c2.selectbox("Event Type", ["🥊 Amateur Boxing Club Show", "🔥 White-Collar / Dinner Show", "🏋️ Gym Inter-Club / Sparring Night", "🍺 Venue Fight Night"])
                c3, c4 = st.columns(2)
                c_name = c3.text_input("Coach / Promoter Name *", placeholder="e.g. Coach Dave").strip()
                c_email = c4.text_input("Your Email Address *", placeholder="e.g. dave@withamabc.co.uk").strip()
                c5, c6 = st.columns(2)
                ev_dt_val = c5.date_input("Show Date *", value=datetime.now(ZoneInfo("Europe/London")).date(), format="DD/MM/YYYY")
                c_prize = c6.text_input("Venue / Doors Time (Optional)", placeholder="e.g. Doors 6:30pm • First Bell 7:30pm").strip()
                c_date = ev_dt_val.strftime("%a %d %b %Y")
                st.markdown(
                    "<div style='background:#121622;border:1.5px solid rgba(212,175,55,0.5);border-radius:10px;padding:9px 12px;margin:4px 0 8px 0;font-size:11.5px;color:#e2e8f0;line-height:1.45;'>"
                    "<strong style='color:#e5c158;'>🎁 What You Will Receive in Your Free Launch Pack:</strong><br/>"
                    "📱 <strong>Live Mobile QR Running Order</strong> (Main Event pinned #1, live results &amp; crowd voting)<br/>"
                    "🎛️ <strong>1-Tap Ringside Host Control Link</strong> (flash <em>IN RING NOW</em>, weigh-in checklist &amp; instant results)<br/>"
                    "🖨️ <strong>Print-Ready A4 QR Poster (.pdf) &amp; Bar Table Card (.png)</strong> with your club &amp; sponsor logos<br/>"
                    "📸 <strong>Boxer 'Fighting Tonight' Promo Cards (.png)</strong> + <strong>Post-Show Results Graphic</strong><br/>"
                    "🎽 <strong>Coach &amp; Corner Live Queue</strong>, <strong>Venue Big-Screen TV</strong> &amp; <strong>Club Season Archive</strong>"
                    "</div>",
                    unsafe_allow_html=True,
                )
                c_spon = st.text_input("Show Sponsor(s) / Shoutout (Optional)", placeholder="e.g. Smith & Co Scaffolding • The Crown Pub").strip()
                c_tix = st.text_input("🎟️ Ticket Box-Office Link (Optional — shown on public Events tab)", placeholder="e.g. https://eventbrite.co.uk...").strip()[:160]
                c_main = st.text_input("🔥 Main Event (Pinned #1 at the Top)", placeholder="e.g. Tommy Miller vs Billy Carter").strip()
                c_undercard = st.text_area(
                    "🥊 Rest of the Bout Order (One Fight Per Line — Optional)",
                    height=115,
                    placeholder="Jack Reed vs Ollie Shaw\nAlfie Cole vs Harry Webb\n\n(Or just upload a photo/PDF of your bout sheet above!)",
                ).strip()
                if st.form_submit_button("📩 Request Digital Fight Card & QR Pack", type="primary", use_container_width=True):
                    if not c_org or not c_name or "@" not in c_email:
                        st.error("⚠️ Please enter your Gym/Club/Show Name, Your Name, and a valid Email Address.")
                    else:
                        cl_b64 = encode_logo_to_b64(up_club_logo)
                        sp_b64 = encode_logo_to_b64(up_spon_logo)
                        bs_att, bs_prev_b64, bs_fname = None, "", ""
                        if up_bout_sheet is not None:
                            raw_bs = up_bout_sheet.getvalue()
                            bs_fname = up_bout_sheet.name
                            bs_att = (raw_bs, up_bout_sheet.type or "application/octet-stream", bs_fname)
                            if any(bs_fname.lower().endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".webp"]):
                                up_bout_sheet.seek(0)
                                bs_prev_b64 = encode_logo_to_b64(up_bout_sheet, max_px=700)
                        req_id = f"REQ_{int(datetime.now().timestamp())}"
                        clean_main = re.sub(r"\[2X\]", "", c_main, flags=re.I).strip()
                        bout_parts = ([f"{clean_main} [2X]"] if clean_main else []) + ([c_undercard] if c_undercard else [])
                        c_note = "\n".join(bout_parts).strip()
                        full_note = "Full Show Pack (QR Running Order, A4 Poster, Table Cards, Live Host Control & Sponsor Rotation)"
                        req_meta = json.dumps({"org": c_org, "type": v_type, "name": c_name, "email": c_email, "date": c_date, "note": full_note, "bouts": c_note, "tix": c_tix, "bs_name": bs_fname, "bs_img": bs_prev_b64})
                        brand_blob = pack_league_branding(c_prize[:80], cl_b64, c_spon[:90], sp_b64, [], req_meta)
                        if supabase:
                            supabase.table("leagues").insert({
                                "league_name": req_id, "invite_code": "PENDING", "creator_username": c_name[:40],
                                "selected_fights": "", "prize_note": brand_blob, "members": f"PRMREQ:{req_meta}",
                            }).execute()
                            clear_db_cache()
                        att_note = f"\n📎 Attached Bout Sheet File: {bs_fname}" if bs_fname else ""
                        send_admin_alert_email(f"🥊 Show Running Order Request: {c_org}", f"Show/Gym: {c_org}\nType: {v_type}\nCoach/Promoter: {c_name}\nEmail: {c_email}\nDate: {c_date}\nVenue/Doors: {c_prize}\nSponsor: {c_spon}\nOptions: {full_note}{att_note}\n\nRunning Order / Bouts:\n{c_note}", extra_attachment=bs_att)
                        send_admin_alert_email(
                            f"🔔 We've Received Your {c_org} Show Programme Request!",
                            f"Hi {c_name},\n\nThanks for requesting a Final Bell Digital Fight Card & QR Running Order Pack for {c_org} ({v_type})!\n\nWe're setting up your mobile fight programme (with the Main Event pinned at the top, full bout order below, and your 1-tap Live Ringside Control link), A4 QR wall poster, and table cards now, and will email your full launch pack to you shortly.\n\nIf you have any late bout changes or extra sponsor logos, just reply directly to this email.\n\nFinal Bell Boxing\n{APP_SHARE_URL}",
                            to_override=c_email,
                        )
                        st.success(f"✅ Show Programme Request Received! We've emailed a confirmation to **{c_email}** and will send your mobile running order link, live host control link, A4 QR poster & table cards shortly.")

            st.markdown(
                "<div style='font-size:11.5px;color:#f3d98b;text-align:center;margin:8px 0 6px 0;'>"
                "💛 <strong>Free for Grassroots Gyms &amp; Amateur Clubs</strong> — Supported by voluntary promoter &amp; sponsor tips."
                "</div>",
                unsafe_allow_html=True,
            )
            st.link_button("🔔 Support Final Bell", TIP_PROMOTER_URL, use_container_width=True)

def _fetch_espn_upcoming_bouts():
    found = []
    try:
        host = "site.api.espn." + "com"
        u = f"https://{host}/apis/site/v2/sports/boxing/scoreboard"
        with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for ev in data.get("events", []):
            ev_name = (ev.get("shortName") or ev.get("name") or "Pro Fight Night").strip()
            for comp in ev.get("competitions", []):
                st_nm = ((comp.get("status") or {}).get("type") or {}).get("name", "")
                if "FINAL" in st_nm.upper():
                    continue
                comps = comp.get("competitors") or []
                if len(comps) == 2:
                    fa = (comps[0].get("athlete", {}).get("displayName") or "").strip()
                    fb = (comps[1].get("athlete", {}).get("displayName") or "").strip()
                    dt_s = comp.get("date") or ev.get("date") or ""
                    wc = ((comp.get("notes") or [{}])[0].get("headline") or "").strip()
                    if fa and fb and dt_s:
                        found.append({"fighter_a": fa, "fighter_b": fb, "event_name": ev_name, "lock_time": dt_s, "weight_class": wc})
    except Exception:
        pass
    return found
def render_host_league_manager(league_code, active_user, all_fights, all_leagues, all_picks):
    lg = all_leagues.get(league_code, {})
    inv_code = lg.get("invite_code", "")
    prize, logo_b64, spon, slogo_b64, extra_sp, hof = unpack_league_branding(lg.get("prize_note", ""))
    show_st = unpack_show_state(lg.get("members", ""))
    st.markdown(f"### 🎛️ Ringside Show & League Control — `{league_code}`")
    host_shows = sorted([
        lc for lc, lobj in all_leagues.items()
        if not is_system_league(lc) and str(lobj.get("creator_username") or "").strip().lower() == str(active_user or "").strip().lower()
    ])
    if len(host_shows) > 1:
        picked_show = st.pills("Your Shows:", host_shows, default=league_code, key=f"hm_sw_{league_code}", label_visibility="collapsed")
        if picked_show and picked_show != league_code:
            st.session_state["active_league"] = picked_show
            st.session_state["active_invite"] = all_leagues.get(picked_show, {}).get("invite_code", "")
            st.rerun()

    with st.expander("➕ Launch New Show / Event (Carries Over Club Logo, Sponsors & Host PIN)", expanded=False):
        st.caption(f"Logged in as **{active_user}** — your club badge, sponsor rotation, and PIN carry over automatically.")
        with st.form(f"host_clone_show_{league_code}"):
            ns1, ns2 = st.columns(2)
            new_show_code = ns1.text_input("New Show / Event Code *", placeholder="e.g. WITHAMFEB27").strip().upper()
            new_show_date = ns2.date_input("Show Date *", value=datetime.now(ZoneInfo("Europe/London")).date(), format="DD/MM/YYYY")
            new_show_tag = st.text_input("Venue / Doors Tagline (Optional)", value=prize, placeholder="e.g. Doors 6:30pm • First Bell 7:30pm").strip()
            new_show_bouts = st.text_area(
                "Paste Bout Order (Optional — add [2X] on Main Event):",
                height=105,
                placeholder="Tommy Miller vs Billy Carter [2X]\nJack Reed vs Ollie Shaw\nAlfie Cole vs Harry Webb",
            ).strip()
            if st.form_submit_button("🚀 Launch New Show Now", type="primary", use_container_width=True):
                clean_sc = re.sub(r"[^A-Z0-9]", "", new_show_code)
                if len(clean_sc) < 3 or is_system_league(clean_sc) or clean_sc in all_leagues:
                    st.error("⚠️ Choose an available 3–18 character Show Code (letters & numbers only).")
                elif supabase:
                    nc_inv = generate_invite_code()
                    raw_m = str(lg.get("members") or "")
                    auth_tok = next((t for t in raw_m.split("|") if t.startswith("AUTH:")), f"AUTH:{active_user}:{pack_pin_and_recovery(st.session_state.get('active_pw', '2026'))}")
                    carried_brand = pack_league_branding(new_show_tag[:80], logo_b64, spon, slogo_b64, extra_sp, hof)
                    supabase.table("leagues").insert({
                        "league_name": clean_sc,
                        "invite_code": nc_inv,
                        "creator_username": active_user,
                        "selected_fights": "",
                        "prize_note": carried_brand,
                        "members": auth_tok,
                    }).execute()

                    b_lines = [ln.strip() for ln in new_show_bouts.splitlines() if re.search(r"\bvs\.?\b", ln, re.I)]
                    if b_lines:
                        base_dt = datetime.combine(new_show_date, time(19, 30), tzinfo=ZoneInfo("Europe/London")).astimezone(timezone.utc)
                        base_ts = int(datetime.now().timestamp())
                        ins_rows = []
                        for idx, bln in enumerate(b_lines):
                            is_2x = ("[2X]" in bln.upper()) or (idx == 0 and not any("[2X]" in x.upper() for x in b_lines))
                            cln = re.sub(r"\[2X\]|^\d+[\.\)]\s*", "", bln, flags=re.I).strip()
                            pts = re.split(r"\bvs\.?\b", cln, maxsplit=1, flags=re.I)
                            if len(pts) == 2 and pts[0].strip() and pts[1].strip():
                                ins_rows.append({
                                    "id": f"{clean_sc.lower()}_{base_ts}_{idx:02d}",
                                    "event_name": f"{clean_sc} Fight Night",
                                    "fighter_a": pts[0].strip(),
                                    "fighter_b": pts[1].strip(),
                                    "weight_class": "[2X]" if is_2x else "",
                                    "lock_time": (base_dt + timedelta(minutes=idx * 15)).isoformat(),
                                    "status": "OPEN",
                                    "league_scope": clean_sc,
                                })
                        if ins_rows:
                            supabase.table("fights").insert(ins_rows).execute()

                    clear_db_cache()
                    send_admin_alert_email(f"🔔 Host Launched New Show: {clean_sc}", f"Host: {active_user} | Previous Show: {league_code} | Bouts: {len(b_lines)}")
                    st.session_state["active_league"] = clean_sc
                    st.session_state["active_invite"] = nc_inv
                    st.rerun()


    club_bouts = sorted(
        [f for f in all_fights if (f.get("league_scope") or "").upper() == league_code],
        key=lambda x: (0 if is_double_points_fight(x) else 1, str(x.get("lock_time") or ""), str(x.get("id") or "")),
    )

    h_tabs = ["🏁 Live & Weigh-In", "✏️ Bouts & Sponsors", "📢 Banner & Brand", "📲 QR, Boxer & Recap"]
    h_sec = st.pills("Ringside Tool:", h_tabs, default=h_tabs[0], key=f"hm_nav_{league_code}", label_visibility="collapsed") or h_tabs[0]

    if h_sec == "🏁 Live & Weigh-In":
        if not club_bouts:
            st.info("No custom show bouts yet — tap **✏️ Bouts & Sponsors** to add or bulk-paste your fight card!")
        else:
            st.caption("⚡ Every update pushes to the **Spectator QR Card**, **Changing-Room Screen**, and **Venue TV** within 8 seconds.")
            open_b = [b for b in club_bouts if b["status"] == "OPEN"]
            fin_b = [b for b in club_bouts if b["status"] in ["FINISHED", "CANCELLED"]]
            if open_b:
                sf = st.selectbox(
                    "Select Bout to Control / Grade Live:",
                    open_b,
                    format_func=lambda x: f"{'🔴 IN RING: ' if show_st.get('in_ring') == x['id'] else ('🔥 MAIN EVENT: ' if is_double_points_fight(x) else '')}{x['fighter_a']} vs {x['fighter_b']}",
                    key=f"hm_gr_sel_{league_code}",
                )
                is_cur_ring = (show_st.get("in_ring") == sf["id"])
                r_col1, r_col2 = st.columns(2)
                if r_col1.button("⏹️ Clear In-Ring Badge" if is_cur_ring else "🔴 Send to Ring (LIVE NOW)", type="secondary" if is_cur_ring else "primary", use_container_width=True, key=f"hm_ring_{league_code}"):
                    show_st["in_ring"] = "" if is_cur_ring else sf["id"]
                    save_show_state(league_code, all_leagues, show_st)
                    st.rerun()
                if show_st.get("in_ring") and r_col2.button("🔕 Clear All Live Ring Tags", use_container_width=True, key=f"hm_clr_ring_{league_code}"):
                    show_st["in_ring"] = ""
                    save_show_state(league_code, all_leagues, show_st)
                    st.rerun()

                with st.form(f"hm_grade_form_{league_code}"):
                    win = st.segmented_control("Winner:", [sf["fighter_a"], sf["fighter_b"], "Draw"], default=sf["fighter_a"]) or sf["fighter_a"]
                    meth = st.segmented_control("Method:", ["KO/TKO", "Decision", "Draw"], default="Decision") or "Decision"
                    rnd = st.number_input("Stoppage Round (if KO/TKO/RSC):", min_value=1, max_value=12, value=2)
                    g1, g2 = st.columns(2)
                    if g1.form_submit_button("✅ Publish Official Result", type="primary", use_container_width=True) and supabase:
                        supabase.table("fights").update({
                            "status": "FINISHED",
                            "actual_winner": win,
                            "actual_method": meth,
                            "actual_round": int(rnd) if meth == "KO/TKO" else None,
                        }).eq("id", sf["id"]).execute()
                        if show_st.get("in_ring") == sf["id"]:
                            show_st["in_ring"] = ""
                            save_show_state(league_code, all_leagues, show_st)
                        clear_db_cache()
                        st.rerun()
                    if g2.form_submit_button("🚫 Scratch / Bout Off", use_container_width=True) and supabase:
                        supabase.table("fights").update({"status": "CANCELLED"}).eq("id", sf["id"]).execute()
                        if show_st.get("in_ring") == sf["id"]:
                            show_st["in_ring"] = ""
                            save_show_state(league_code, all_leagues, show_st)
                        clear_db_cache()
                        st.rerun()
            else:
                st.success("🏆 All bouts on this show have been graded!")

            with st.expander(f"⚖️ Private Weigh-In, Medicals & Gloves Checklist ({len(open_b)} Open)", expanded=False):
                wi_map = show_st.setdefault("weighin", {})
                with st.form(f"hm_wi_form_{league_code}"):
                    new_wi = {}
                    for b in open_b:
                        rec = wi_map.get(b["id"], {})
                        st.markdown(f"**{b['fighter_a']} vs {b['fighter_b']}**")
                        wc1, wc2, wc3 = st.columns(3)
                        w_ok = wc1.checkbox("⚖️ Weight OK", value=bool(rec.get("w")), key=f"wi_w_{b['id']}")
                        m_ok = wc2.checkbox("🩺 Medical OK", value=bool(rec.get("m")), key=f"wi_m_{b['id']}")
                        g_ok = wc3.checkbox("🧤 Gloves OK", value=bool(rec.get("g")), key=f"wi_g_{b['id']}")
                        new_wi[b["id"]] = {"w": w_ok, "m": m_ok, "g": g_ok}
                    if st.form_submit_button("💾 Save Weigh-In Checklist", use_container_width=True):
                        show_st["weighin"] = new_wi
                        save_show_state(league_code, all_leagues, show_st)
                        st.success("✅ Weigh-in & medical status saved!")

            fotn_map = show_st.get("fotn") or {}
            if fotn_map:
                b_lookup = {b["id"]: f"{b['fighter_a']} vs {b['fighter_b']}" for b in club_bouts}
                ranked_fotn = sorted([(b_lookup[bid], int(cnt)) for bid, cnt in fotn_map.items() if bid in b_lookup and int(cnt) > 0], key=lambda x: -x[1])
                if ranked_fotn:
                    st.info(f"🏆 **Live Crowd Fight of the Night Leader:** **{ranked_fotn[0][0]}** ({ranked_fotn[0][1]} votes)")

            if fin_b:
                with st.expander(f"✅ Completed / Scratched Bouts ({len(fin_b)}) — Tap to Fix / Re-Open", expanded=False):
                    rf = st.selectbox("Select Bout to Re-Open:", fin_b, format_func=lambda x: f"{x['fighter_a']} vs {x['fighter_b']} ({x['status']})", key=f"hm_reop_{league_code}")
                    if st.button("↩️ Re-Open Bout (Reset to OPEN)", use_container_width=True, key=f"hm_reop_btn_{league_code}") and supabase:
                        supabase.table("fights").update({"status": "OPEN", "actual_winner": None, "actual_method": None, "actual_round": None}).eq("id", rf["id"]).execute()
                        clear_db_cache()
                        st.rerun()
    elif h_sec == "✏️ Bouts & Sponsors":
        uk_now = datetime.now(ZoneInfo("Europe/London"))
        with st.expander("➕ Add Single Bout (With Optional Bout Sponsor)", expanded=(len(club_bouts) == 0)):
            with st.form(f"host_add_bout_{league_code}"):
                c1, c2 = st.columns(2)
                fa = c1.text_input("Red Corner Boxer (e.g. Tommy Miller • Witham ABC)").strip()
                fb = c2.text_input("Blue Corner Boxer (e.g. Billy Carter • Essex)").strip()
                w_in = st.text_input("Weight / Rounds (e.g. Welterweight • 3x2 Mins)").strip()
                bs_in = st.text_input("🤝 Individual Bout Sponsor (Optional — £30–£50 Club Earner!)", placeholder="e.g. Sponsored by Witham Tyre & Exhaust").strip()
                d_col, t_col, m_col = st.columns([1.3, 1.1, 1])
                b_dt = d_col.date_input("Show Date", value=uk_now.date(), format="DD/MM/YYYY")
                b_tm = t_col.time_input("Bell Time (UK)", value=time(20, 0))
                is_me_new = m_col.checkbox("🔥 Main Event", value=(len(club_bouts) == 0))
                if st.form_submit_button("➕ Add Bout to Running Order", type="primary", use_container_width=True) and fa and fb and supabase:
                    iso_utc = datetime.combine(b_dt, b_tm, tzinfo=ZoneInfo("Europe/London")).astimezone(timezone.utc).isoformat()
                    fid = f"{league_code.lower()}_{int(datetime.now().timestamp())}"
                    parts_wc = (["[2X]"] if is_me_new else []) + ([w_in] if w_in else []) + ([f"[SPON:{bs_in}]"] if bs_in else [])
                    supabase.table("fights").insert({"id": fid, "event_name": f"{league_code} Fight Night", "fighter_a": fa, "fighter_b": fb, "weight_class": " ".join(parts_wc).strip(), "lock_time": iso_utc, "status": "OPEN", "league_scope": league_code}).execute()
                    clear_db_cache()
                    st.rerun()

        with st.expander("📋 Bulk Paste Entire Running Order (10-Second Setup)", expanded=False):
            with st.form(f"host_bulk_bouts_{league_code}"):
                bd1, bt1 = st.columns(2)
                bk_dt = bd1.date_input("Show Date", value=uk_now.date(), format="DD/MM/YYYY", key=f"bk_d_{league_code}")
                bk_tm = bt1.time_input("First Bell (UK)", value=time(19, 30), key=f"bk_t_{league_code}")
                bk_lines = st.text_area("Paste One Bout Per Line (add [2X] on Main Event):", height=130, placeholder="Tommy Miller (Witham ABC) vs Billy Carter (Essex) [2X]\nJack Reed vs Ollie Shaw\nAlfie Cole vs Harry Webb").strip()
                if st.form_submit_button("🚀 Import All Bouts Now", type="primary", use_container_width=True) and bk_lines and supabase:
                    base_dt = datetime.combine(bk_dt, bk_tm, tzinfo=ZoneInfo("Europe/London")).astimezone(timezone.utc)
                    base_ts = int(datetime.now().timestamp())
                    ins_rows = []
                    for idx, ln in enumerate(bk_lines.splitlines()):
                        cln = ln.strip()
                        if not cln:
                            continue
                        is_2x = "[2X]" in cln.upper()
                        cln = re.sub(r"\[2X\]|^\d+[\.\)]\s*", "", cln, flags=re.I).strip()
                        pts = re.split(r"\s+(?:vs\.?|v\.?)\s+", cln, maxsplit=1, flags=re.I)
                        if len(pts) == 2 and pts[0].strip() and pts[1].strip():
                            ins_rows.append({"id": f"{league_code.lower()}_{base_ts}_{idx:02d}", "event_name": f"{league_code} Fight Night", "fighter_a": pts[0].strip(), "fighter_b": pts[1].strip(), "weight_class": "[2X]" if is_2x else "", "lock_time": (base_dt + timedelta(minutes=idx * 15)).isoformat(), "status": "OPEN", "league_scope": league_code})
                    if ins_rows:
                        supabase.table("fights").insert(ins_rows).execute()
                        clear_db_cache()
                        st.rerun()

        if club_bouts:
            ef = st.selectbox("Select Existing Bout to Edit / Sponsor / Delete:", club_bouts, format_func=lambda x: f"{'🔥 [MAIN] ' if is_double_points_fight(x) else ''}{x['fighter_a']} vs {x['fighter_b']}", key=f"hm_ed_sel_{league_code}")
            cur_me = is_double_points_fight(ef)
            if st.button("❄️ Remove Main Event Tag" if cur_me else "🔥 Set as Main Event (Pins to Top)", use_container_width=True, key=f"hm_me_tog_{league_code}") and supabase:
                raw_w = re.sub(r"\[2X\]", "", str(ef.get("weight_class") or ""), flags=re.I).strip()
                supabase.table("fights").update({"weight_class": raw_w if cur_me else f"[2X] {raw_w}".strip()}).eq("id", ef["id"]).execute()
                clear_db_cache()
                st.rerun()

            clean_w_cur, cur_bspon = extract_bout_sponsor(ef.get("weight_class"))
            clean_w_cur = re.sub(r"\[2X\]", "", clean_w_cur, flags=re.I).strip()
            f_meta = (show_st.get("fighters") or {}).get(ef["id"], {})
            with st.form(f"hm_ed_form_{league_code}"):
                ec1, ec2 = st.columns(2)
                efa = ec1.text_input("Red Corner Boxer", value=ef["fighter_a"]).strip()
                efb = ec2.text_input("Blue Corner Boxer", value=ef["fighter_b"]).strip()
                eb1, eb2 = st.columns(2)
                rbio = eb1.text_input("🟥 Red Record / Nickname (Optional)", value=f_meta.get("rbio", ""), placeholder="e.g. 6-1-0 • 'The Essex Express'").strip()[:60]
                bbio = eb2.text_input("🟦 Blue Record / Nickname (Optional)", value=f_meta.get("bbio", ""), placeholder="e.g. 4-0-0 • 'Relentless'").strip()[:60]
                ei1, ei2 = st.columns(2)
                rig = ei1.text_input("🟥 Red Instagram Handle (Optional)", value=f_meta.get("rig", ""), placeholder="e.g. @tommymiller_box").strip()[:40]
                big = ei2.text_input("🟦 Blue Instagram Handle (Optional)", value=f_meta.get("big", ""), placeholder="e.g. @billycarter_abc").strip()[:40]
                etix = st.text_input("🎟️ Buy Tickets / Support Fighter Link (Optional)", value=f_meta.get("tix", ""), placeholder="e.g. https://eventbrite.co.uk...").strip()[:160]
                ewc = st.text_input("Weight / Rounds", value=clean_w_cur).strip()
                ebs = st.text_input("🤝 Bout Sponsor (Optional)", value=cur_bspon, placeholder="e.g. Sponsored by Crown Pub").strip()
                elt = st.text_input("Bell Time (ISO UTC — controls bout order)", value=str(ef.get("lock_time") or "")).strip()
                sv_b, dl_b = st.columns(2)
                if sv_b.form_submit_button("💾 Save Bout & Fighter Profile", type="primary", use_container_width=True) and supabase:
                    parts_w = (["[2X]"] if cur_me else []) + ([ewc] if ewc else []) + ([f"[SPON:{ebs}]"] if ebs else [])
                    supabase.table("fights").update({"fighter_a": efa, "fighter_b": efb, "weight_class": " ".join(parts_w).strip(), "lock_time": elt}).eq("id", ef["id"]).execute()
                    show_st.setdefault("fighters", {})[ef["id"]] = {"rbio": rbio, "bbio": bbio, "rig": rig, "big": big, "tix": etix}
                    save_show_state(league_code, all_leagues, show_st)
                    st.rerun()
                if dl_b.form_submit_button("🗑️ Delete Bout", use_container_width=True) and supabase:
                    supabase.table("picks").delete().eq("fight_id", ef["id"]).execute()
                    supabase.table("fights").delete().eq("id", ef["id"]).execute()
                    clear_db_cache()
                    st.rerun()
    elif h_sec == "📢 Banner & Brand":
        raw_mem = str(lg.get("members") or "")
        cur_live = next((x.replace("LIVE:", "", 1) for x in reversed(raw_mem.split("|")) if x.startswith("LIVE:") and x.replace("LIVE:", "", 1).strip()), "")
        with st.form(f"hm_live_banner_{league_code}"):
            lb_txt = st.text_input("📢 Top Ringside Announcement Banner:", value=cur_live, placeholder="e.g. 🛎️ 15-MIN INTERVAL • RAFFLE TICKETS ON SALE NOW!").strip()[:120]
            iv_txt = st.text_input("🛎️ Mid-Show Interval Promo Divider:", value=show_st.get("interval", ""), placeholder="e.g. 🎟️ 50/50 RAFFLE AT THE BAR • FOLLOW @WITHAMABC").strip()[:110]
            rf_txt = st.text_input("🎟️ 50/50 Raffle Winning Ticket / Club Donate Note (Optional):", value=show_st.get("raffle", ""), placeholder="e.g. 🎟️ WINNING RAFFLE TICKET: #0482 — CLAIM AT RINGSIDE!").strip()[:110]
            ch_nm = st.text_input("🎗️ Official Event Charity Name (Optional):", value=show_st.get("charity_name", ""), placeholder="e.g. Supporting Cancer Research UK").strip()[:80]
            ch_lk = st.text_input("🎗️ Charity / JustGiving Donation Link (Optional):", value=show_st.get("charity_url", ""), placeholder="e.g. https://justgiving.com...").strip()[:160]
            tix_lk = st.text_input("🎟️ Event Ticket Box-Office Link (Optional — shown on public Events tab):", value=show_st.get("ticket_url", ""), placeholder="e.g. https://eventbrite.co.uk...").strip()[:160]
            pub_ev = st.checkbox("📢 List this show publicly on the front-page Events directory", value=show_st.get("public_listed", True))
            b_pub, b_clr = st.columns(2)
            if b_pub.form_submit_button("📢 Publish Live Banners", type="primary", use_container_width=True) and supabase:
                cleaned = [t for t in raw_mem.split("|") if t and not t.startswith(("LIVE:", "SHOWSTATE:"))]
                show_st["interval"] = iv_txt
                show_st["raffle"] = rf_txt
                show_st["charity_name"] = ch_nm
                show_st["charity_url"] = ch_lk
                show_st["ticket_url"] = tix_lk
                show_st["public_listed"] = bool(pub_ev)
                if lb_txt:
                    cleaned.append(f"LIVE:{lb_txt}")
                cleaned.append("SHOWSTATE:" + json.dumps(show_st, separators=(",", ":")))
                supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", league_code).execute()
                clear_db_cache()
                st.rerun()
            if b_clr.form_submit_button("✖ Clear Banners", use_container_width=True) and supabase:
                cleaned = [t for t in raw_mem.split("|") if t and not t.startswith(("LIVE:", "SHOWSTATE:"))]
                show_st["raffle"] = ""
                show_st["charity_name"] = ""
                show_st["charity_url"] = ""
                cleaned.append("SHOWSTATE:" + json.dumps(show_st, separators=(",", ":")))
                supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", league_code).execute()
                clear_db_cache()
                st.rerun()

        with st.expander("🤝 Add Clickable Extra Sponsor Slot (Website / Instagram)", expanded=False):
            ex_logo_up = st.file_uploader("Extra Sponsor Logo (Optional)", type=["png", "jpg", "jpeg", "webp"], key=f"h_ex_lg_{league_code}")
            with st.form(f"host_add_sp_{league_code}"):
                sp_nm = st.text_input("Sponsor Name / Offer", placeholder="e.g. Crown Pub • 10% Off Post-Fight Drinks").strip()
                sp_url = st.text_input("Sponsor Website or Instagram URL (Optional)", placeholder="e.g. https://instagram.com").strip()
                if st.form_submit_button("➕ Add Sponsor to Rotation", use_container_width=True) and (sp_nm or ex_logo_up) and supabase:
                    new_ex = list(extra_sp or [])[:4] + [{"text": sp_nm[:80], "logo": encode_logo_to_b64(ex_logo_up), "url": sp_url[:140]}]
                    new_brand = pack_league_branding(prize, logo_b64, spon, slogo_b64, new_ex, hof)
                    supabase.table("leagues").update({"prize_note": new_brand}).eq("league_name", league_code).execute()
                    clear_db_cache()
                    st.rerun()
            if extra_sp and st.button("🗑️ Clear Extra Sponsors", use_container_width=True, key=f"h_clr_ex_{league_code}") and supabase:
                new_brand = pack_league_branding(prize, logo_b64, spon, slogo_b64, [], hof)
                supabase.table("leagues").update({"prize_note": new_brand}).eq("league_name", league_code).execute()
                clear_db_cache()
                st.rerun()

        with st.expander("🎨 Edit Doors/Tagline, Main Sponsor, Logos & Hall of Fame", expanded=False):
            up_logo = st.file_uploader("Update Club / Show Logo", type=["png", "jpg", "jpeg", "webp"], key=f"h_lg_{league_code}")
            up_slogo = st.file_uploader("Update Sponsor Logo", type=["png", "jpg", "jpeg", "webp"], key=f"h_slg_{league_code}")
            with st.form(f"host_brand_{league_code}"):
                np = st.text_input("Show Tagline / Prize Note", value=prize).strip()
                ns = st.text_input("Main Sponsor Shoutout", value=spon).strip()
                nh = st.text_input("Hall of Fame / Past Winners", value=hof).strip()
                if st.form_submit_button("💾 Save Show Branding", use_container_width=True) and supabase:
                    new_brand = pack_league_branding(np[:80], encode_logo_to_b64(up_logo) or logo_b64, ns[:90], encode_logo_to_b64(up_slogo) or slogo_b64, extra_sp, nh[:140])
                    supabase.table("leagues").update({"prize_note": new_brand}).eq("league_name", league_code).execute()
                    clear_db_cache()
                    st.rerun()

    else:
        card_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'view': 'card', 'league': league_code})}"
        tv_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'view': 'tv', 'league': league_code})}"
        bs_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'view': 'backstage', 'league': league_code})}"
        cl_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'view': 'club', 'league': league_code})}"
        st.caption("📱 **Spectator QR Running Order Link:**")
        st.code(card_lnk, language=None)
        st.caption("🎽 **Changing-Room / Backstage Screen (In Ring / Gloving Up / Warming Up):**")
        st.code(bs_lnk, language=None)
        st.caption("🏛️ **Permanent Club Season Record & Results Archive Link:**")
        st.code(cl_lnk, language=None)
        st.caption("📺 **Venue Big-Screen TV Leaderboard Link:**")
        st.code(tv_lnk, language=None)

        if club_bouts:
            with st.expander("📸 Generate Boxer 'Fighting Tonight' Promo Card (.png)", expanded=False):
                b_idx_sel = st.selectbox("Select Bout:", list(range(len(club_bouts))), format_func=lambda i: f"{'MAIN EVENT' if is_double_points_fight(club_bouts[i]) else f'Bout {i+1}'}: {club_bouts[i]['fighter_a']} vs {club_bouts[i]['fighter_b']}", key=f"bx_pr_b_{league_code}")
                sel_b = club_bouts[b_idx_sel]
                c_side = st.segmented_control("Boxer Corner:", ["🟥 Red Corner", "🟦 Blue Corner"], default="🟥 Red Corner", key=f"bx_pr_c_{league_code}") or "🟥 Red Corner"
                is_r = c_side.startswith("🟥")
                f_nm = sel_b["fighter_a"] if is_r else sel_b["fighter_b"]
                o_nm = sel_b["fighter_b"] if is_r else sel_b["fighter_a"]
                b_lbl = "MAIN EVENT" if is_double_points_fight(sel_b) else f"BOUT {b_idx_sel + 1}"
                w_clean, _ = extract_bout_sponsor(sel_b.get("weight_class"))
                w_clean = re.sub(r"\[2X\]", "", w_clean, flags=re.I).strip()
                f_prof = (show_st.get("fighters") or {}).get(sel_b["id"], {})
                f_bio = f_prof.get("rbio", "") if is_r else f_prof.get("bbio", "")
                f_ig = f_prof.get("rig", "") if is_r else f_prof.get("big", "")
                bx_png = build_boxer_promo_png_bytes(league_code, b_lbl, f_nm, o_nm, "RED" if is_r else "BLUE", w_clean, card_lnk, logo_b64, spon, f_bio, f_ig)

                st.download_button(f"📲 Download {f_nm} Promo Card (.png)", bx_png, f"{re.sub(r'[^a-z0-9]', '', f_nm.lower()) or 'boxer'}-fight-night.png", "image/png", use_container_width=True)

            fotn_map = show_st.get("fotn") or {}
            b_lookup = {b["id"]: f"{b['fighter_a']} vs {b['fighter_b']}" for b in club_bouts}
            ranked_fotn = sorted([(b_lookup[bid], int(cnt)) for bid, cnt in fotn_map.items() if bid in b_lookup and int(cnt) > 0], key=lambda x: -x[1])
            fotn_top = ranked_fotn[0][0] if ranked_fotn else ""
            recap_png = build_show_recap_png_bytes(league_code, club_bouts, fotn_top, logo_b64, spon, slogo_b64, extra_sp)
            st.download_button("📸 Download Post-Show Official Results Recap (.png)", recap_png, f"{league_code.lower()}-official-results.png", "image/png", type="primary", use_container_width=True)
        render_local_invite_kit(league_code, inv_code, key_suffix="host_mgr", prize_note=prize, logo_b64=logo_b64, spon_txt=spon, slogo_b64=slogo_b64, extra_sponsors=extra_sp)
def render_full_admin_panel(all_fights, all_leagues, all_picks):
    open_cnt = sum(1 for f in all_fights if (f.get("status") or "").upper() == "OPEN")
    fin_cnt = sum(1 for f in all_fights if (f.get("status") or "").upper() == "FINISHED")
    prm_reqs = [k for k in all_leagues if k.startswith("REQ_")]
    lg_cnt = sum(1 for k in all_leagues if not is_system_league(k))

    st.markdown(
        f"<div style='display:grid;grid-template-columns:repeat(4,1fr);gap:6px;background:#0b0e14;border:1px solid rgba(212,175,55,0.45);border-radius:12px;padding:8px 6px;margin:6px 0 8px 0;text-align:center;'>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>🟢 OPEN</div><div style='font-size:17px;font-weight:900;color:#fff;'>{open_cnt}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>✅ GRADED</div><div style='font-size:17px;font-weight:900;color:#10b981;'>{fin_cnt}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>📋 PACK REQS</div><div style='font-size:17px;font-weight:900;color:#f87171;'>{len(prm_reqs)}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>🏟️ CLUBS</div><div style='font-size:17px;font-weight:900;color:#e5c158;'>{lg_cnt}</div></div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    mm_items = _load_mm_listings(all_leagues)
    adm_tabs = [
        "🏁 Grade", "➕ Add Fight", "📦 Bulk Paste", "🌐 Auto-Sync",
        "🔥 2X & Edit", "⏰ Delay Shift", f"🏟️ Packs ({len(prm_reqs)})",
        f"🥊 Matchmaking ({len(mm_items)})", "🏢 Leagues", "👥 Players", "📊 Audit & CSV",
    ]
    adm_sec = st.pills("Admin Tool:", adm_tabs, default=adm_tabs[6] if prm_reqs else adm_tabs[0], key="adm_sec_nav", label_visibility="collapsed") or adm_tabs[0]
    uk_now = datetime.now(ZoneInfo("Europe/London"))

    if adm_sec == "🏁 Grade":
        open_f = sorted([f for f in all_fights if f["status"] == "OPEN"], key=lambda x: str(x.get("lock_time") or ""))
        if open_f:
            sf = st.selectbox("Select Open Bout:", open_f, format_func=lambda x: f"{x['fighter_a']} vs {x['fighter_b']} • {format_fight_times(x['lock_time'])}", key="adm_gr_sel")
            with st.form("adm_grade_f"):
                win = st.segmented_control("Official Winner:", [sf["fighter_a"], sf["fighter_b"], "Draw"], default=sf["fighter_a"]) or sf["fighter_a"]
                meth = st.segmented_control("Method:", ["KO/TKO", "Decision", "Draw"], default="KO/TKO") or "KO/TKO"
                rnd = st.number_input("Stoppage Round (1–12, ignored for Decision):", min_value=1, max_value=12, value=6)
                c1, c2 = st.columns(2)
                if c1.form_submit_button("✅ Save Result", type="primary", use_container_width=True) and supabase:
                    supabase.table("fights").update({"status": "FINISHED", "actual_winner": win, "actual_method": meth, "actual_round": int(rnd) if meth == "KO/TKO" else None}).eq("id", sf["id"]).execute()
                    clear_db_cache()
                    st.rerun()
                if c2.form_submit_button("🚫 Void Bout", use_container_width=True) and supabase:
                    supabase.table("fights").update({"status": "CANCELLED"}).eq("id", sf["id"]).execute()
                    clear_db_cache()
                    st.rerun()
        else:
            st.info("All bouts are currently graded!")

        fin_f = sorted([f for f in all_fights if f["status"] in ["FINISHED", "CANCELLED"]], key=lambda x: str(x.get("lock_time") or ""), reverse=True)
        if fin_f:
            with st.expander("↩️ Re-Open or Fix a Graded / Cancelled Bout", expanded=False):
                rf = st.selectbox("Select Bout to Re-Open:", fin_f[:30], format_func=lambda x: f"{x['fighter_a']} vs {x['fighter_b']} ({x['status']})", key="adm_reopen_sel")
                if st.button("🔓 Re-Open Bout (Reset to OPEN)", use_container_width=True) and supabase:
                    supabase.table("fights").update({"status": "OPEN", "actual_winner": None, "actual_method": None, "actual_round": None}).eq("id", rf["id"]).execute()
                    clear_db_cache()
                    st.rerun()

    elif adm_sec == "➕ Add Fight":
        with st.form("adm_add_fight"):
            c1, c2 = st.columns(2)
            fa = c1.text_input("Red Corner Fighter").strip()
            fb = c2.text_input("Blue Corner Fighter").strip()
            ev = st.text_input("Event Name", value="Pro Fight Night").strip()
            wc = st.text_input("Weight Class / Title (Optional)", placeholder="e.g. Heavyweight • WBC Title").strip()
            d1, t1, x2_col = st.columns([1.3, 1.1, 1])
            f_date = d1.date_input("Fight Date", value=uk_now.date(), format="DD/MM/YYYY")
            f_time = t1.time_input("Ringwalk (UK)", value=time(22, 0))
            is_main = x2_col.checkbox("🔥 2X Pts", value=False)
            if st.form_submit_button("➕ Add Fight to Card", type="primary", use_container_width=True) and fa and fb and supabase:
                iso_utc = datetime.combine(f_date, f_time, tzinfo=ZoneInfo("Europe/London")).astimezone(timezone.utc).isoformat()
                wc_final = f"[2X] {wc}".strip() if is_main else wc
                supabase.table("fights").insert({"id": f"pro_{int(datetime.now().timestamp())}", "event_name": ev, "fighter_a": fa, "fighter_b": fb, "weight_class": wc_final, "lock_time": iso_utc, "status": "OPEN", "league_scope": "GLOBAL"}).execute()
                clear_db_cache()
                st.rerun()

    elif adm_sec == "📦 Bulk Paste":
        with st.form("adm_bulk_paste"):
            b_ev = st.text_input("Show / Event Name", placeholder="e.g. Riyadh Season • Wembley").strip()
            bd1, bt1 = st.columns(2)
            b_date = bd1.date_input("Card Date", value=uk_now.date(), format="DD/MM/YYYY")
            b_time = bt1.time_input("Card Lock Time (UK)", value=time(20, 0))
            raw_lines = st.text_area("Paste Bouts (add [2X] on Main Event line):", height=150, placeholder="Tyson Fury vs Oleksandr Usyk [2X]\nFabio Wardley vs Frazer Clarke")
            if st.form_submit_button("🚀 Import Entire Fight Card", type="primary", use_container_width=True) and raw_lines.strip() and supabase:
                iso_utc = datetime.combine(b_date, b_time, tzinfo=ZoneInfo("Europe/London")).astimezone(timezone.utc).isoformat()
                base_ts = int(datetime.now().timestamp())
                bulk_rows = []
                for idx, ln in enumerate(raw_lines.splitlines()):
                    clean_ln = ln.strip()
                    if not clean_ln:
                        continue
                    is_2x = "[2X]" in clean_ln.upper()
                    clean_ln = re.sub(r"\[2X\]", "", clean_ln, flags=re.IGNORECASE).strip()
                    parts = re.split(r"\s+(?:vs\.?|v\.?)\s+", clean_ln, maxsplit=1, flags=re.IGNORECASE)
                    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
                        bulk_rows.append({"id": f"pro_{base_ts}_{idx}", "event_name": b_ev or "Pro Fight Night", "fighter_a": parts[0].strip(), "fighter_b": parts[1].strip(), "weight_class": "[2X]" if is_2x else "", "lock_time": iso_utc, "status": "OPEN", "league_scope": "GLOBAL"})
                if bulk_rows:
                    supabase.table("fights").insert(bulk_rows).execute()
                    clear_db_cache()
                    st.rerun()
    elif adm_sec == "🌐 Auto-Sync":
        has_key = bool(st.secrets.get("ODDS_API_KEY", os.environ.get("ODDS_API_KEY", "")).strip())
        diag = st.session_state.get("odds_api_diag")
        d_col1, d_col2 = st.columns([2.5, 1])
        if not has_key:
            d_col1.warning("📡 **Odds API:** `ODDS_API_KEY` not found in Streamlit Secrets.")
        elif diag and diag.get("ok"):
            d_col1.info(f"📡 **Odds API Connected** • **{diag['events']}** live bout(s) indexed • **{diag['rem']}** monthly credits left")
        elif diag and diag.get("err"):
            d_col1.error(f"📡 **Odds API Error:** {diag['err']}")
        else:
            d_col1.info("📡 **Odds API:** Cached (tap Force Sync to refresh live feed)")
        if d_col2.button("🔄 Force Sync Odds", use_container_width=True):
            fetch_live_boxing_odds_and_sync.clear()
            clear_db_cache()
            st.rerun()

        st.divider()
        if st.button("🔍 Scan Live Pro Schedule Now", type="primary", use_container_width=True):
            st.session_state["espn_scan_res"] = _fetch_espn_upcoming_bouts()
        scanned = st.session_state.get("espn_scan_res")
        if scanned is not None:
            existing_pairs = {f"{x['fighter_a'].lower()}|{x['fighter_b'].lower()}" for x in all_fights}
            new_items = [b for b in scanned if f"{b['fighter_a'].lower()}|{b['fighter_b'].lower()}" not in existing_pairs]
            if not new_items:
                st.info("No new unadded pro bouts found right now.")
            else:
                picked_idx = st.multiselect("Select Bouts to Import:", list(range(len(new_items))), default=list(range(len(new_items))), format_func=lambda i: f"{new_items[i]['fighter_a']} vs {new_items[i]['fighter_b']} ({new_items[i]['event_name']})")
                if st.button(f"📥 Import {len(picked_idx)} Selected Bout(s)", type="primary", use_container_width=True) and picked_idx and supabase:
                    base_ts = int(datetime.now().timestamp())
                    rows_ins = [{"id": f"pro_{base_ts}_{i}", "event_name": new_items[i]["event_name"], "fighter_a": new_items[i]["fighter_a"], "fighter_b": new_items[i]["fighter_b"], "weight_class": new_items[i]["weight_class"], "lock_time": new_items[i]["lock_time"], "status": "OPEN", "league_scope": "GLOBAL"} for i in picked_idx]
                    supabase.table("fights").insert(rows_ins).execute()
                    st.session_state.pop("espn_scan_res", None)
                    clear_db_cache()
                    st.rerun()

    elif adm_sec == "🔥 2X & Edit":
        if all_fights:
            ef = st.selectbox("Select Fight:", sorted(all_fights, key=lambda x: str(x.get("lock_time") or ""), reverse=True)[:50], format_func=lambda x: f"{'🔥 [2X] ' if is_double_points_fight(x) else ''}{x['fighter_a']} vs {x['fighter_b']} ({x['status']})", key="adm_ed_f")
            cur_2x = is_double_points_fight(ef)
            tog_lbl = "❄️ Remove 2X Double Points" if cur_2x else "🔥 Make 2X Main Event (Double Points)"
            if st.button(tog_lbl, type="primary" if not cur_2x else "secondary", use_container_width=True) and supabase:
                raw_wc = re.sub(r"\[2X\]", "", str(ef.get("weight_class") or ""), flags=re.IGNORECASE).strip()
                new_wc = raw_wc if cur_2x else f"[2X] {raw_wc}".strip()
                supabase.table("fights").update({"weight_class": new_wc}).eq("id", ef["id"]).execute()
                clear_db_cache()
                st.rerun()

            with st.form("adm_edit_f_form"):
                ec1, ec2 = st.columns(2)
                efa = ec1.text_input("Red Corner", value=ef["fighter_a"]).strip()
                efb = ec2.text_input("Blue Corner", value=ef["fighter_b"]).strip()
                eev = st.text_input("Event Name", value=ef.get("event_name") or "").strip()
                ewc = st.text_input("Weight / Title ([2X] = Double Pts)", value=ef.get("weight_class") or "").strip()
                elt = st.text_input("Lock Time (ISO UTC)", value=str(ef.get("lock_time") or "")).strip()
                b_sv, b_dl = st.columns(2)
                if b_sv.form_submit_button("💾 Save Changes", use_container_width=True) and supabase:
                    supabase.table("fights").update({"fighter_a": efa, "fighter_b": efb, "event_name": eev, "weight_class": ewc, "lock_time": elt}).eq("id", ef["id"]).execute()
                    clear_db_cache()
                    st.rerun()
                if b_dl.form_submit_button("🗑️ Delete Bout", use_container_width=True) and supabase:
                    supabase.table("picks").delete().eq("fight_id", ef["id"]).execute()
                    supabase.table("fights").delete().eq("id", ef["id"]).execute()
                    clear_db_cache()
                    st.rerun()

    elif adm_sec == "⏰ Delay Shift":
        open_evs = sorted({f.get("event_name") or "Pro Fight Night" for f in all_fights if f["status"] == "OPEN"})
        if open_evs:
            sel_ev = st.selectbox("Select Event Running Late:", open_evs, key="adm_delay_ev")
            d_mins = st.segmented_control("Shift All Open Bouts By:", [-15, 15, 30, 60], default=30, format_func=lambda m: f"{m:+d} min") or 30
            dc1, dc2 = st.columns(2)
            if dc1.button(f"⏱️ Apply {d_mins:+d}m Shift", type="primary", use_container_width=True) and supabase:
                for f in all_fights:
                    if f["status"] == "OPEN" and (f.get("event_name") or "Pro Fight Night") == sel_ev:
                        dt_cur = datetime.fromisoformat(str(f["lock_time"]).replace(" ", "T").replace("Z", "+00:00"))
                        supabase.table("fights").update({"lock_time": (dt_cur + timedelta(minutes=int(d_mins))).isoformat()}).eq("id", f["id"]).execute()
                clear_db_cache()
                st.rerun()
            if dc2.button("🗑️ Delete Entire Event", use_container_width=True) and supabase:
                for f in all_fights:
                    if (f.get("event_name") or "Pro Fight Night") == sel_ev:
                        supabase.table("picks").delete().eq("fight_id", f["id"]).execute()
                        supabase.table("fights").delete().eq("id", f["id"]).execute()
                clear_db_cache()
                st.rerun()
        else:
            st.info("No open events available to shift.")

    elif adm_sec.startswith("🏟️ Packs"):
        if "prm_built_pack" in st.session_state:
            vp = st.session_state["prm_built_pack"]
            st.markdown(f"### 👀 Preview Show Launch Pack — `{vp['code']}`")
            if vp.get("emailed"):
                st.success(f"✅ Branded HTML Launch Pack sent to **{vp['email']}** with A4 Show Poster PDF attached!")

            pv1, pv2 = st.columns(2)
            with pv1:
                st.caption("🔥 Auto-Generated Main Event Poster")
                st.image(vp.get("me_poster") or vp["tent"], use_container_width=True)
            with pv2:
                st.caption("🔗 Links Included in HTML Email")
                st.text_input("Spectator QR Running Order:", value=vp["join_link"], disabled=True, key="pv_jlnk")
                st.text_input("1-Tap Ringside Host Control:", value=vp["magic_link"], disabled=True, key="pv_mlnk")
                st.text_input("Coach & Corner Live Queue:", value=vp.get("bs_link", ""), disabled=True, key="pv_bslnk")
                st.download_button("📦 Download Full Media Kit (.zip — 5 Assets)", vp["zip"], f"{vp['code'].lower()}-launch-pack.zip", "application/zip", type="primary", use_container_width=True)
                d1, d2 = st.columns(2)
                d1.download_button("🖨️ A4 Poster (.pdf)", vp["pdf"], f"{vp['code'].lower()}-poster.pdf", "application/pdf", use_container_width=True)
                d2.download_button("🪧 Table Card (.png)", vp["tent"], f"{vp['code'].lower()}-table-card.png", "image/png", use_container_width=True)

            edit_subj = st.text_input("Email Subject:", value=vp["subj"], key="pv_esubj")
            edit_body = st.text_area("Review / Edit Plain-Text Fallback:", value=vp["body"], height=150, key="pv_ebody")
            sb1, sb2, sb3 = st.columns([2, 1, 1])
            if sb1.button(f"📧 Send Branded HTML Email ({vp['email']})", type="primary", use_container_width=True):
                ok = send_admin_alert_email(edit_subj, edit_body, to_override=vp["email"], pdf_bytes=vp["pdf"], pdf_filename=f"{vp['code'].lower()}-poster.pdf", html_body=vp.get("html_body", "")) if "@" in vp["email"] else False
                if ok:
                    vp["emailed"] = True
                    st.rerun()
                else:
                    st.error("⚠️ Email failed — check NOTIFY_EMAIL & GMAIL_APP_PASSWORD in Secrets.")
            mailto_u = f"mailto:{urllib.parse.quote(vp['email'])}?subject={urllib.parse.quote(edit_subj)}&body={urllib.parse.quote(edit_body)}"
            sb2.link_button("✉️ Mail App", mailto_u, use_container_width=True)
            if sb3.button("✖ Close", use_container_width=True):
                st.session_state.pop("prm_built_pack", None)
                st.rerun()
            st.divider()

        if prm_reqs:
            sel_req = st.selectbox("Select Pending Request:", prm_reqs, key="adm_prm_sel")
            r_row = all_leagues[sel_req]
            r_prize, r_clogo, r_spon, r_slogo, _, r_meta_raw = unpack_league_branding(r_row.get("prize_note", ""))
            try:
                r_meta = json.loads(r_meta_raw) if r_meta_raw else {}
            except Exception:
                r_meta = {}
            req_email = r_meta.get("email") or r_meta.get("contact", "")
            req_name = r_meta.get("name") or r_row.get("creator_username", "Host")
            bouts_preview = f"\n\n🥊 **Submitted Running Order / Bouts:**\n{r_meta.get('bouts')}" if r_meta.get("bouts") else ""
            st.info(f"**{r_meta.get('org', sel_req)}** ({r_meta.get('type', '')})\n\n📧 **{req_name}** • `{req_email}` • 📅 {r_meta.get('date', '')}\n\n📝 {r_meta.get('note', '')}{bouts_preview}")
            p1, p2, p3 = st.columns(3)
            if r_clogo:
                p1.image(io.BytesIO(base64.b64decode(r_clogo)), caption="Club Logo", width=90)
            if r_slogo:
                p2.image(io.BytesIO(base64.b64decode(r_slogo)), caption="Sponsor Logo", width=90)
            if r_meta.get("bs_img"):
                p3.image(io.BytesIO(base64.b64decode(r_meta["bs_img"])), caption=f"Bout Sheet ({r_meta.get('bs_name', 'image')})", use_container_width=True)
            elif r_meta.get("bs_name"):
                p3.info(f"📎 File emailed: `{r_meta['bs_name']}`")

            pro_dates = {get_tiered_date_bucket(f.get("lock_time"))[0]: get_tiered_date_bucket(f.get("lock_time"))[1] for f in all_fights if (f.get("league_scope") or "GLOBAL").upper() == "GLOBAL"}
            sug_code = re.sub(r"[^A-Z0-9]", "", r_meta.get("org", "CLUB").upper())[:14] or "CLUBSHOW"
            with st.form("adm_1click_prm"):
                vc1, vc2, vc3 = st.columns(3)
                new_lg_code = vc1.text_input("Show / Card Code", value=sug_code).strip().upper()
                new_host_u = vc2.text_input("Coach / Host Nickname", value=re.sub(r"[^a-zA-Z0-9_]", "", req_name.replace(" ", ""))[:15] or "ClubHost").strip()
                new_host_pin = vc3.text_input("Host PIN", value="2026").strip()
                inc_dates = st.multiselect("Include Pro Fight Dates (Optional):", list(pro_dates.keys()), default=[], format_func=lambda k: pro_dates[k])
                b_launch, b_del = st.columns(2)
                if b_launch.form_submit_button("👀 Build & Preview Show Pack", type="primary", use_container_width=True) and supabase:
                    if new_lg_code and not is_system_league(new_lg_code) and new_lg_code not in all_leagues:
                        inv_c = generate_invite_code()
                        packed_pw = pack_pin_and_recovery(new_host_pin)
                        final_brand = pack_league_branding(r_prize, r_clogo, r_spon, r_slogo)
                        sel_toks = ",".join([f"DATE:{k}" for k in inc_dates])
                        supabase.table("leagues").insert({"league_name": new_lg_code, "invite_code": inv_c, "creator_username": new_host_u, "selected_fights": sel_toks, "prize_note": final_brand, "members": f"AUTH:{new_host_u}:{packed_pw}"}).execute()

                        inv_c = generate_invite_code()
                        packed_pw = pack_pin_and_recovery(new_host_pin)
                        final_brand = pack_league_branding(r_prize, r_clogo, r_spon, r_slogo)
                        sel_toks = ",".join([f"DATE:{k}" for k in inc_dates])
                        init_state = unpack_show_state("")
                        init_state["ticket_url"] = str(r_meta.get("tix") or "").strip()
                        init_members = f"AUTH:{new_host_u}:{packed_pw}|SHOWSTATE:" + json.dumps(init_state, separators=(",", ":"))
                        supabase.table("leagues").insert({"league_name": new_lg_code, "invite_code": inv_c, "creator_username": new_host_u, "selected_fights": sel_toks, "prize_note": final_brand, "members": init_members}).execute()

                        b_lines = [ln.strip() for ln in str(r_meta.get("bouts") or "").splitlines() if re.search(r"\bvs\.?\b", ln, re.I)]
                        if b_lines:
                            try:
                                ev_d = datetime.strptime(r_meta.get("date", ""), "%a %d %b %Y").date()
                            except Exception:
                                ev_d = datetime.now(ZoneInfo("Europe/London")).date()
                            base_dt = datetime.combine(ev_d, time(19, 30), tzinfo=ZoneInfo("Europe/London")).astimezone(timezone.utc)
                            club_rows = []
                            for idx, bln in enumerate(b_lines):
                                is_2x = ("[2X]" in bln.upper()) or (idx == 0 and not any("[2X]" in x.upper() for x in b_lines))
                                cln = re.sub(r"\[2X\]", "", bln, flags=re.I).strip()
                                pts = re.split(r"\bvs\.?\b", cln, maxsplit=1, flags=re.I)
                                if len(pts) == 2 and pts[0].strip() and pts[1].strip():
                                    bout_iso = (base_dt + timedelta(minutes=idx * 15)).isoformat()
                                    club_rows.append({"id": f"{new_lg_code.lower()}_{int(datetime.now().timestamp())}_{idx:02d}", "event_name": r_meta.get("org", new_lg_code), "fighter_a": pts[0].strip(), "fighter_b": pts[1].strip(), "weight_class": "[2X]" if is_2x else "", "lock_time": bout_iso, "status": "OPEN", "league_scope": new_lg_code})
                            if club_rows:
                                supabase.table("fights").insert(club_rows).execute()

                        supabase.table("leagues").delete().eq("league_name", sel_req).execute()
                        clear_db_cache()
                        join_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'view': 'card', 'league': new_lg_code})}"
                        magic_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'league': new_lg_code, 'host': new_host_u, 'key': new_host_pin})}"
                        bs_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'view': 'backstage', 'league': new_lg_code})}"
                        cl_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'view': 'club', 'league': new_lg_code})}"
                        tv_lnk = f"{APP_SHARE_URL}/?{urllib.parse.urlencode({'view': 'tv', 'league': new_lg_code})}"
                        org_disp = r_meta.get("org", new_lg_code)
                        subj = f"🔔 Your {org_disp} Digital Fight Night Programme & Media Pack is Ready!"
                        email_body = (
                            f"Hi {req_name},\n\nYour Final Bell Digital Fight Card & QR Running Order Pack for {org_disp} is LIVE!\n\n"
                            f"1. SPECTATOR QR RUNNING ORDER: {join_lnk}\n"
                            f"2. 1-TAP RINGSIDE HOST CONTROL: {magic_lnk}\n"
                            f"3. COACH & CORNER LIVE QUEUE: {bs_lnk}\n"
                            f"4. VENUE BIG-SCREEN TV: {tv_lnk}\n"
                            f"5. CLUB SEASON ARCHIVE: {cl_lnk}\n\n"
                            f"Your print-ready A4 QR Wall Poster (.pdf) is attached. Have a great show!\nFinal Bell Ringside"
                        )
                        html_email = f"""
                        <div style="background:#0b0e14;color:#f8fafc;font-family:Arial,sans-serif;padding:24px;border-radius:14px;border:2px solid #d4af37;max-width:600px;margin:auto;">
                          <div style="text-align:center;border-bottom:1px solid #263046;padding-bottom:14px;margin-bottom:16px;">
                            <div style="font-size:11px;font-weight:bold;color:#e5c158;letter-spacing:1.5px;">🔔 FINAL BELL RINGSIDE</div>
                            <h1 style="margin:6px 0 4px 0;font-size:24px;color:#ffffff;">{org_disp} IS LIVE!</h1>
                            <div style="font-size:13px;color:#cbd5e1;">Hi {req_name}, your complete fight night running order &amp; ringside controls are ready.</div>
                          </div>
                          <div style="margin-bottom:14px;">
                            <a href="{magic_lnk}" style="display:block;background:#d4af37;color:#0b0e14;text-decoration:none;font-weight:bold;text-align:center;padding:13px;border-radius:10px;font-size:15px;margin-bottom:10px;">🎛️ Open 1-Tap Ringside Host Control</a>
                            <a href="{join_lnk}" style="display:block;background:#181f30;color:#e5c158;border:1px solid #d4af37;text-decoration:none;font-weight:bold;text-align:center;padding:11px;border-radius:10px;font-size:14px;margin-bottom:8px;">📱 View Live Spectator QR Running Order</a>
                            <a href="{bs_lnk}" style="display:block;background:#181f30;color:#6ee7b7;border:1px solid #10b981;text-decoration:none;font-weight:bold;text-align:center;padding:11px;border-radius:10px;font-size:14px;margin-bottom:8px;">🎽 Open Coach &amp; Corner Live Queue</a>
                            <a href="{tv_lnk}" style="display:block;background:#121622;color:#cbd5e1;border:1px solid #334155;text-decoration:none;font-weight:bold;text-align:center;padding:10px;border-radius:10px;font-size:13px;margin-bottom:8px;">📺 Venue Big-Screen TV Display</a>
                            <a href="{cl_lnk}" style="display:block;background:#121622;color:#cbd5e1;border:1px solid #334155;text-decoration:none;font-weight:bold;text-align:center;padding:10px;border-radius:10px;font-size:13px;">🏛️ Permanent Club Season Archive</a>
                          </div>
                          <div style="background:#121622;border:1px solid #263046;border-radius:10px;padding:12px;font-size:12px;color:#cbd5e1;line-height:1.5;">
                            <strong style="color:#e5c158;">⚡ Quick Ringside Tips:</strong><br/>
                            • Print the attached <strong>A4 QR Wall Poster (.pdf)</strong> for your entrance doors &amp; bar.<br/>
                            • Inside Host Control, tap <strong>🔴 Send to Ring</strong> during bouts and download <strong>Boxer 'Fighting Tonight' Promo Cards</strong>.<br/>
                            • Reply directly to this email anytime if you need help with late bout changes.
                          </div>
                        </div>
                        """
                        me_r, me_b = "RED CORNER", "BLUE CORNER"
                        if b_lines:
                            first_pts = re.split(r"\bvs\.?\b", re.sub(r"\[2X\]", "", b_lines[0], flags=re.I), maxsplit=1, flags=re.I)
                            if len(first_pts) == 2:
                                me_r, me_b = first_pts[0].strip(), first_pts[1].strip()
                        pdf_out = build_qr_flyer_pdf_bytes(org_disp, "SCAN-CARD", join_lnk, r_prize, r_clogo, r_spon, r_slogo)
                        tent_out = build_table_tent_png_bytes(org_disp, "SCAN-CARD", join_lnk, r_prize, r_clogo, r_spon)
                        me_out = build_main_event_poster_png_bytes(org_disp, me_r, me_b, r_meta.get("date", ""), r_prize, join_lnk, r_clogo, r_spon)
                        zip_out = build_launch_pack_zip_bytes(new_lg_code, org_disp, r_meta.get("date", ""), r_prize, join_lnk, r_clogo, r_spon, r_slogo, me_r, me_b)
                        st.session_state["prm_built_pack"] = {"code": new_lg_code, "email": req_email, "emailed": False, "subj": subj, "body": email_body, "html_body": html_email, "join_link": join_lnk, "magic_link": magic_lnk, "bs_link": bs_lnk, "tv_link": tv_lnk, "pdf": pdf_out, "tent": tent_out, "me_poster": me_out, "zip": zip_out}
                        st.rerun()
                if b_del.form_submit_button("🗑️ Dismiss Request", use_container_width=True) and supabase:
                    supabase.table("leagues").delete().eq("league_name", sel_req).execute()
                    clear_db_cache()
                    st.rerun()
        elif "prm_built_pack" not in st.session_state:
            st.info("No pending Show Programme requests right now.")

    elif adm_sec.startswith("🥊 Matchmaking"):
        st.caption(f"Manage all **{len(mm_items)}** active Fight-Ready Boxers & Open Show Slots on the UK Matchmaking Board.")
        if mm_items:
            sel_mm_adm = st.selectbox(
                "Select Listing to Edit or Remove:",
                mm_items,
                format_func=lambda x: f"[{'🟢 BOXER' if x.get('kind')=='BOXER' else '📢 SHOW'}] {x.get('name')} • {x.get('weight')} ({x.get('org')})",
                key="adm_mm_sel",
            )
            with st.form("adm_mm_edit_form"):
                mc1, mc2 = st.columns(2)
                m_nm = mc1.text_input("Boxer / Show Name", value=sel_mm_adm.get("name", "")).strip()
                m_org = mc2.text_input("Gym / Club / Venue", value=sel_mm_adm.get("org", "")).strip()
                mc3, mc4 = st.columns(2)
                m_wt = mc3.text_input("Weight (kg / Division)", value=sel_mm_adm.get("weight", "")).strip()
                m_exp = mc4.text_input("Experience / Date", value=sel_mm_adm.get("exp", "")).strip()
                mc5, mc6 = st.columns(2)
                m_cd = mc5.text_input("Ruleset / Code", value=sel_mm_adm.get("code", "")).strip()
                m_rg = mc6.text_input("UK Region", value=sel_mm_adm.get("region", "")).strip()
                m_ct = st.text_input("Contact (WhatsApp / @IG / Email)", value=sel_mm_adm.get("contact", "")).strip()
                m_nt = st.text_input("Notes", value=sel_mm_adm.get("notes", "")).strip()
                b_msv, b_mdl = st.columns(2)
                if b_msv.form_submit_button("💾 Save Listing Changes", type="primary", use_container_width=True):
                    for it in mm_items:
                        if it.get("id") == sel_mm_adm.get("id"):
                            it.update({"name": m_nm, "org": m_org, "weight": m_wt, "exp": m_exp, "code": m_cd, "region": m_rg, "contact": m_ct, "notes": m_nt})
                    _save_mm_listings(mm_items)
                    st.success("✅ Listing updated!")
                    st.rerun()
                if b_mdl.form_submit_button("🗑️ Delete / Mark Matched", use_container_width=True):
                    _save_mm_listings([x for x in mm_items if x.get("id") != sel_mm_adm.get("id")])
                    st.success("✅ Listing removed!")
                    st.rerun()
        else:
            st.info("No active matchmaking listings right now.")

    elif adm_sec == "🏢 Leagues":
        priv_lgs = [k for k in sorted(all_leagues.keys()) if not is_system_league(k)]
        if priv_lgs:
            sel_l = st.selectbox("Select Private League:", priv_lgs, key="adm_lg_sel")
            l_obj = all_leagues[sel_l]
            roster = get_league_roster(sel_l, all_leagues, all_picks)
            st.info(f"**Host:** {l_obj.get('creator_username')} • **Invite Code:** `{l_obj.get('invite_code')}` • **Members ({len(roster)}):** {', '.join(roster) or 'None yet'}")
            if st.button(f"🗑️ Delete {sel_l} League", use_container_width=True) and supabase:
                supabase.table("picks").delete().eq("league_code", sel_l).execute()
                supabase.table("leagues").delete().eq("league_name", sel_l).execute()
                clear_db_cache()
                st.rerun()
        else:
            st.info("No private leagues created yet.")

    elif adm_sec == "👥 Players":
        users_map = {}
        for p in all_picks:
            u = str(p.get("username") or "").strip()
            if u:
                users_map.setdefault(u.lower(), u)
        for lc, lg in all_leagues.items():
            if str(lc or "").strip().upper().startswith(("REQ_", "ODDS_CACHE", "MATCHMAKING_BOARD")):
                continue
            cu = str(lg.get("creator_username") or "").strip()
            if cu and not re.fullmatch(r"[0-9a-f]{16,}", cu.lower()) and cu.lower() not in {"system", "admin", "global"}:
                users_map.setdefault(cu.lower(), cu)
            for t in re.split(r"[|,]", str(lg.get("members") or "")):
                t = t.strip()
                if not t or t.startswith(("NOTE:", "PRMREQ:", "LIVE:", "UPDATED:", "SHOWSTATE:", "MMDATA:")):
                    continue
                if t.startswith("AUTH:"):
                    parts = t.split(":", 2)
                    u = parts[1].strip() if len(parts) >= 2 else ""
                elif t.startswith("MEMBER:"):
                    u = t.split(":", 1)[1].strip()
                else:
                    u = t
                if u and ":" not in u and not re.fullmatch(r"[0-9a-f]{16,}", u.lower()) and u.lower() not in {"system", "admin", "global"}:
                    users_map.setdefault(u.lower(), u)

        all_users = sorted(users_map.values(), key=lambda x: x.lower())
        if all_users:
            st.caption(f"Total registered players: **{len(all_users)}** (including accounts with 0 picks)")
            pu = st.selectbox("Select Player:", all_users, key="adm_u_sel")
            u_cnt = sum(1 for p in all_picks if str(p.get("username") or "").strip().lower() == pu.lower())
            st.info(f"**{pu}** • Locked-in picks across all leagues: **{u_cnt}** {'(No picks yet)' if u_cnt == 0 else ''}")
            new_pin = st.text_input("New PIN (4+ chars)", type="password", key="adm_u_npin").strip()
            uc1, uc2 = st.columns(2)
            if uc1.button("💾 Reset Player PIN", type="primary", use_container_width=True) and len(new_pin) >= 4:
                update_user_credentials_everywhere(pu, pack_pin_and_recovery(new_pin), all_leagues)
                st.success(f"✅ PIN updated for {pu}!")
            if uc2.button("🗑️ Delete Player Account & Picks", use_container_width=True) and supabase:
                supabase.table("picks").delete().ilike("username", pu).execute()
                for lc, lg in all_leagues.items():
                    if str(lc or "").strip().upper().startswith(("REQ_", "ODDS_CACHE", "MATCHMAKING_BOARD")):
                        continue
                    raw_m = str(lg.get("members") or "")
                    toks = []
                    for t in re.split(r"[|,]", raw_m):
                        t = t.strip()
                        if not t:
                            continue
                        if t.startswith("AUTH:") and len(t.split(":", 2)) >= 2 and t.split(":", 2)[1].strip().lower() == pu.lower():
                            continue
                        if t.startswith("MEMBER:") and t.split(":", 1)[1].strip().lower() == pu.lower():
                            continue
                        if t.lower() == pu.lower():
                            continue
                        toks.append(t)
                    if "|".join(toks) != raw_m:
                        supabase.table("leagues").update({"members": "|".join(toks)}).eq("league_name", lc).execute()
                clear_db_cache()
                st.rerun()
        else:
            st.info("No registered players found yet.")

    elif adm_sec == "📊 Audit & CSV":
        ac1, ac2 = st.columns(2)
        if ac1.button("🔄 Refresh DB Cache", use_container_width=True):
            clear_db_cache()
            st.rerun()
        if ac2.button("📧 Send Test Email", use_container_width=True):
            if send_admin_alert_email("🔔 Final Bell Test Email", f"Your Gmail SMTP alert system is working!\nApp URL: {APP_SHARE_URL}"):
                st.success("✅ Test email sent to your NOTIFY_EMAIL!")
            else:
                st.error("⚠️ Failed — check NOTIFY_EMAIL & GMAIL_APP_PASSWORD in Secrets.")
        open_bouts = sorted([f for f in all_fights if f["status"] == "OPEN"], key=lambda x: str(x.get("lock_time") or ""))
        if open_bouts:
            cov_rows = [{"Bout": f"{f['fighter_a']} vs {f['fighter_b']}", "2X": "🔥" if is_double_points_fight(f) else "", "Picks": sum(1 for p in all_picks if p["fight_id"] == f["id"]), "Kickoff": format_fight_times(f["lock_time"])} for f in open_bouts]
            st.dataframe(pd.DataFrame(cov_rows), use_container_width=True, hide_index=True)
        c_csv1, c_csv2 = st.columns(2)
        c_csv1.download_button("📥 Export Fights (.csv)", pd.DataFrame(all_fights).to_csv(index=False), "final-bell-fights.csv", "text/csv", use_container_width=True)
        c_csv2.download_button("📥 Export Picks (.csv)", pd.DataFrame(all_picks).to_csv(index=False), "final-bell-picks.csv", "text/csv", use_container_width=True)
