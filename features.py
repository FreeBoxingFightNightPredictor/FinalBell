import os
import re
import io
import json
import base64
import random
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
    build_qr_flyer_pdf_bytes, build_table_tent_png_bytes, build_whatsapp_url,
    pack_bout_show_meta, unpack_bout_show_meta, build_mc_running_order_pdf_bytes,
    _load_font, _round_paste,
)
from auth_db import (
    supabase, clear_db_cache, send_admin_alert_email,
    pack_pin_and_recovery, generate_invite_code, get_league_roster,
    update_user_credentials_everywhere,
)

APP_SHARE_URL = "https://uk-boxing-predictor.streamlit.app"
TIP_JAR_URL = "https://ko-fi.com/freeboxingringsidepredictor"
TIP_PROMOTER_URL = TIP_JAR_URL
AMAZON_TITLE = "🥊 Train Like a Pro — Top Rated Boxing Gear"
AMAZON_TEXT = "Shop Top-Rated Boxing Gloves, Hand Wraps & Punch Bags on Amazon UK"
AMAZON_URL = "https://link.amazon"
AMAZON_URL_GLOVES = "https://link.amazon"
AMAZON_URL_WRAPS = "https://link.amazon"
AMAZON_URL_GUARDS = "https://link.amazon"
AMAZON_URL_BAGS = "https://link.amazon"


def build_invite_link(league_code, invite_code):
    base = APP_SHARE_URL.rstrip("/")
    return f"{base}/?{urllib.parse.urlencode({'league': league_code, 'code': invite_code})}"


def build_social_urls(share_text, share_url=APP_SHARE_URL):
    enc_txt = urllib.parse.quote(share_text)
    enc_url = urllib.parse.quote(share_url)
    x_url = "https://x.com" + "/intent/post?text=" + enc_txt
    fb_url = "https://facebook.com" + "/sharer/sharer.php?u=" + enc_url + "&quote=" + enc_txt
    tg_url = "https://t.me" + "/share/url?url=" + enc_url + "&text=" + enc_txt
    return x_url, fb_url, tg_url


def render_social_share_grid(share_text, share_url=APP_SHARE_URL):
    sx, sfb, stg = build_social_urls(share_text, share_url)
    swa = "https://whatsapp.com" + "/send?text=" + urllib.parse.quote(share_text)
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
    f2.link_button("🔔 Drop a Tip in the Ringside Jar", TIP_JAR_URL, use_container_width=True)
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


def render_local_invite_kit(league_code, invite_code, key_suffix="", prize_note="", logo_b64="", spon_txt="", slogo_b64="", extra_sponsors=None, is_show=False):
    base = APP_SHARE_URL.rstrip("/")
    inv_url = build_invite_link(league_code, invite_code)
    card_url = f"{base}/?{urllib.parse.urlencode({'view': 'card', 'league': league_code})}"

    if is_show:
        share_msg = f"🥊 {league_code} Official Fight Night Running Order & Live Results:\n{card_url}"
        target_url = card_url
    else:
        share_msg = f"🥊 Join {league_code} on Final Bell Predictor (Code: {invite_code}):\n{inv_url}"
        target_url = inv_url

    c1, c2 = st.columns([2.3, 1])
    with c1:
        if is_show:
            st.caption(f"📱 **Show Code:** `{league_code}` • **Live QR Programme Link:**")
            st.text_input("Spectator QR Programme Link:", value=card_url, disabled=True, key=f"inv_u_{league_code}_{key_suffix}")
        else:
            st.caption(f"🔑 **League Code:** `{league_code}` • **Invite Code:** `{invite_code}`")
            st.text_input("Predictor Invite Link:", value=inv_url, disabled=True, key=f"inv_u_{league_code}_{key_suffix}")
        pdf_bytes = build_qr_flyer_pdf_bytes(league_code, "SCAN-CARD" if is_show else invite_code, target_url, prize_note, logo_b64, spon_txt, slogo_b64, extra_sponsors)
        st.download_button("🖨️ A4 QR Poster (.pdf)", pdf_bytes, f"{league_code.lower()}-qr-poster.pdf", "application/pdf", key=f"pdf_{league_code}_{key_suffix}", use_container_width=True)
        tent_bytes = build_table_tent_png_bytes(league_code, "SCAN-CARD" if is_show else invite_code, target_url, prize_note, logo_b64, spon_txt)
        st.download_button("🪧 Download Table / Bar Card (.png)", tent_bytes, f"{league_code.lower()}-table-card.png", "image/png", key=f"tnt_{league_code}_{key_suffix}", use_container_width=True)
    with c2:
        st.image(generate_qr_png_bytes(target_url, logo_b64 or get_default_brand_logo_b64()), caption="Scan with Phone Camera", use_container_width=True)
    render_social_share_grid(share_msg, target_url)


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


def render_concierge_setup_box(all_leagues, key_prefix="top", show_banner=True):
    open_key = f"open_concierge_{key_prefix}"
    is_open = st.session_state.get(open_key, not show_banner)

    if show_banner:
        st.markdown(
            "<div style='background:linear-gradient(90deg,#121622 0%,#26180d 100%);border:1.5px solid rgba(212,175,55,0.6);border-radius:14px 14px 0 0;border-bottom:none;padding:11px 14px 8px 14px;margin-top:6px;'>"
            "<div style='font-size:10px;font-weight:900;color:#e5c158;letter-spacing:0.6px;'>🏟️ FOR BOXING GYMS, AMATEUR CLUBS & SHOW PROMOTERS</div>"
            "<div style='font-size:15px;font-weight:900;color:#fff;margin-top:2px;'>Get a Free QR Fight Night Running Order & Poster Pack</div>"
            "<div style='font-size:11.5px;color:#cbd5e1;margin-top:2px;'>Main Event pinned at the top • Walkout songs & records • Digital Raffle • Bout of the Night vote • A4 QR posters & MC sheets</div>"
            "</div>",
            unsafe_allow_html=True,
        )
        btn_lbl = "✖ Close Show Pack Request Form" if is_open else "📋 Request Free Digital Fight Card & QR Pack"
        if st.button(btn_lbl, key=f"tog_conc_{key_prefix}", type="primary" if not is_open else "secondary", use_container_width=True):
            st.session_state[open_key] = not is_open
            st.rerun()

    if is_open:
        with st.container(border=True):
            if st.button("👀 Preview Live Spectator Running Order Demo", key=f"demo_btn_{key_prefix}", use_container_width=True):
                st.session_state[f"show_demo_{key_prefix}"] = not st.session_state.get(f"show_demo_{key_prefix}", False)

            if st.session_state.get(f"show_demo_{key_prefix}"):
                demo_logo = get_default_brand_logo_b64()
                sim_key = f"demo_sim_done_{key_prefix}"
                botn_key = f"demo_botn_{key_prefix}"
                cheers_key = f"demo_cheers_{key_prefix}"

                if botn_key not in st.session_state:
                    st.session_state[botn_key] = {"me": 42, "b2": 19, "b1": 27, "voted": None}
                if cheers_key not in st.session_state:
                    st.session_state[cheers_key] = {"me_r": 47, "me_b": 38, "b2_r": 21, "b2_b": 19, "b1_r": 54, "b1_b": 26}

                f_col1, f_col2 = st.columns([1.8, 1.2])
                demo_filter = f_col1.segmented_control(
                    "Filter Bouts:", ["All (3)", "Upcoming", "Results"], default="All (3)",
                    key=f"demo_flt_{key_prefix}", label_visibility="collapsed"
                ) or "All (3)"
                sim_finished = f_col2.toggle("⚡ Simulate Main Event Result", key=sim_key)

                q_search = st.text_input(
                    "Search boxer or gym:", placeholder="🔍 Search fighter or club (e.g. Witham, Tommy, Essex)...",
                    key=f"demo_q_{key_prefix}", label_visibility="collapsed"
                ).strip().lower()

                st.markdown(
                    f"<div style='background:#0b0e14;border:1.5px solid rgba(212,175,55,0.6);border-radius:12px 12px 0 0;border-bottom:none;padding:10px 12px;margin-top:4px;'>"
                    f"<div style='display:flex;align-items:center;gap:10px;background:linear-gradient(90deg,#121622 0%,#26180d 100%);border:1px solid rgba(212,175,55,0.45);border-radius:10px;padding:7px 10px;'>"
                    f"<img src='data:image/png;base64,{demo_logo}' style='height:38px;width:38px;border-radius:8px;border:1px solid #d4af37;background:#090c12;padding:2px;'/>"
                    f"<div style='min-width:0;flex:1;'>"
                    f"<div style='font-size:9.5px;font-weight:900;color:#e5c158;letter-spacing:0.4px;'>DOORS 6:30PM • FIRST BELL 7:30PM • LIVE QR PROGRAMME</div>"
                    f"<div style='font-size:13px;font-weight:900;color:#fff;'>🥊 YOURCLUBABC • OFFICIAL RUNNING ORDER</div>"
                    f"</div></div></div>",
                    unsafe_allow_html=True,
                )

                me_done = bool(sim_finished)
                demo_bouts = [
                    {
                        "id": "me", "role": "MAIN EVENT", "is_me": True,
                        "red": "Tommy Miller • Witham ABC", "blue": "Billy Carter • Essex",
                        "meta": "Welterweight • 3x2 Mins • Walkouts: Still D.R.E. vs Lose Yourself",
                        "done": me_done,
                        "st_txt": "✅ Tommy Miller (PTS)" if me_done else "🔔 NEXT IN RING",
                        "st_bg": "#064e3b" if me_done else "#78350f",
                        "st_fg": "#a7f3d0" if me_done else "#fde68a",
                        "st_bd": "#10b981" if me_done else "#f59e0b",
                    },
                    {
                        "id": "b2", "role": "BOUT 2", "is_me": False,
                        "red": "Jack Reed • Chelmsford", "blue": "Ollie Shaw • Colchester",
                        "meta": "Middleweight • 3x2 Mins • Record: 5-1 vs 4-2",
                        "done": False,
                        "st_txt": "⏰ 8:15 PM", "st_bg": "#121621", "st_fg": "#cbd5e1", "st_bd": "#262d40",
                    },
                    {
                        "id": "b1", "role": "BOUT 1", "is_me": False,
                        "red": "Alfie Cole • Witham ABC", "blue": "Harry Webb • Southend",
                        "meta": "Lightweight • 3x2 Mins",
                        "done": True,
                        "st_txt": "✅ Alfie Cole (PTS)", "st_bg": "#064e3b", "st_fg": "#a7f3d0", "st_bd": "#10b981",
                    },
                ]

                shown_any = False
                bd_votes = st.session_state[botn_key]
                tot_v = max(1, bd_votes["me"] + bd_votes["b2"] + bd_votes["b1"])

                for b in demo_bouts:
                    if demo_filter == "Upcoming" and b["done"]:
                        continue
                    if demo_filter == "Results" and not b["done"]:
                        continue
                    if q_search and q_search not in f"{b['red']} {b['blue']} {b['meta']}".lower():
                        continue
                    shown_any = True

                    role_h = (
                        f"<span style='background:#7f1d1d;color:#fde68a;border:1px solid #d4af37;border-radius:5px;padding:1px 6px;font-size:9.5px;font-weight:900;'>🔥 {b['role']}</span>"
                        if b["is_me"]
                        else f"<span style='font-size:9.5px;font-weight:800;color:#94a3b8;'>{b['role']}</span>"
                    )

                    st.markdown(
                        f"<div style='background:#090c12;border-left:1.5px solid rgba(212,175,55,0.6);border-right:1.5px solid rgba(212,175,55,0.6);padding:6px 12px;'>"
                        f"<div style='background:#0f131d;border:1px solid #1e2536;border-radius:10px;padding:8px 10px;'>"
                        f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:5px;'>{role_h}"
                        f"<span style='background:{b['st_bg']};color:{b['st_fg']};border:1px solid {b['st_bd']};border-radius:5px;padding:1px 6px;font-size:9.5px;font-weight:800;'>{b['st_txt']}</span></div>"
                        f"<div style='display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:6px;'>"
                        f"<div style='background:rgba(185,28,28,0.2);border-left:3px solid #dc2626;border-radius:6px;padding:5px 7px;'><div style='font-size:8px;color:#f87171;font-weight:900;'>RED CORNER</div><div style='font-size:11.5px;font-weight:800;color:#fff;'>{b['red']}</div></div>"
                        f"<div style='font-size:9.5px;font-weight:900;color:#e5c158;'>VS</div>"
                        f"<div style='background:rgba(29,78,216,0.2);border-right:3px solid #2563eb;border-radius:6px;padding:5px 7px;text-align:right;'><div style='font-size:8px;color:#60a5fa;font-weight:900;'>BLUE CORNER</div><div style='font-size:11.5px;font-weight:800;color:#fff;'>{b['blue']}</div></div>"
                        f"</div><div style='font-size:10px;color:#94a3b8;text-align:center;margin-top:4px;'>{b['meta']}</div>"
                        f"</div></div>",
                        unsafe_allow_html=True,
                    )

                    ch = st.session_state[cheers_key]
                    vpct = round((bd_votes[b["id"]] / tot_v) * 100)
                    is_v = bd_votes["voted"] == b["id"]
                    ac1, ac2, ac3 = st.columns([1, 1, 1.3])
                    if ac1.button(f"👏 Red ({ch[b['id'] + '_r']})", key=f"dc_r_{b['id']}_{key_prefix}", use_container_width=True):
                        ch[b["id"] + "_r"] += 1
                        st.rerun()
                    if ac2.button(f"👏 Blue ({ch[b['id'] + '_b']})", key=f"dc_b_{b['id']}_{key_prefix}", use_container_width=True):
                        ch[b["id"] + "_b"] += 1
                        st.rerun()
                    if ac3.button(f"{'✅ ' if is_v else '🏆 '}Bout of Night ({vpct}%)", key=f"dbotn_{b['id']}_{key_prefix}", use_container_width=True):
                        if bd_votes["voted"] and bd_votes["voted"] != b["id"]:
                            bd_votes[bd_votes["voted"]] -= 1
                        if bd_votes["voted"] != b["id"]:
                            bd_votes[b["id"]] += 1
                            bd_votes["voted"] = b["id"]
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
                sc1.info("📱 **100% Pure Digital Show Programme — Zero Predictor Clutter:** Spectators scan your table card or wall poster to check bout order, walkouts, cheer fighters, vote Bout of the Night & enter the interval raffle.")
                sc2.image(generate_qr_png_bytes(f"{APP_SHARE_URL.rstrip('/')}/?view=card", demo_logo), caption="Scan for Fight Order", use_container_width=True)
                sample_pdf = build_qr_flyer_pdf_bytes("YOURCLUBABC", "SCAN-CARD", f"{APP_SHARE_URL.rstrip('/')}/?view=card", "Official Show Running Order", demo_logo, "Your Local Sponsor")
                st.download_button("🖨️ Download Sample A4 Show Poster (.pdf)", sample_pdf, "sample-show-poster.pdf", "application/pdf", key=f"smp_pdf_{key_prefix}", use_container_width=True)
                st.divider()

            t1, t2 = st.columns([2.2, 1.3])
            t1.markdown("<div style='font-size:11.5px;color:#f3d98b;padding-top:6px;'>💛 <strong>Free for Grassroots Gyms & Amateur Clubs</strong> — Supported by voluntary promoter & sponsor tips.</div>", unsafe_allow_html=True)
            t2.link_button("🛎️ Ringside Tip Jar", TIP_PROMOTER_URL, use_container_width=True)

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
                    "<div style='background:#121622;border:1px solid rgba(212,175,55,0.45);border-radius:10px;padding:8px 11px;margin:4px 0 8px 0;font-size:11.5px;color:#e2e8f0;'>"
                    "<strong style='color:#e5c158;'>✅ All Included Free in Your Digital Show Pack:</strong><br/>"
                    "📱 Mobile QR Running Order (with Walkouts & Records) • 🎟️ Digital Interval Raffle & Bout of the Night Vote • 🖨️ A4 QR Poster, Table Cards & MC Sheet (.pdf) • 📺 Venue Show TV Screen"
                    "</div>",
                    unsafe_allow_html=True,
                )
                c_spon = st.text_input("Show Sponsor(s) / Shoutout (Optional)", placeholder="e.g. Smith & Co Scaffolding • The Crown Pub").strip()
                c_main = st.text_input("🔥 Main Event (Pinned #1 at the Top)", placeholder="e.g. Tommy Miller vs Billy Carter").strip()
                c_undercard = st.text_area(
                    "🥊 Rest of the Bout Order (One Fight Per Line — Optional)",
                    height=115,
                    placeholder="Jack Reed vs Ollie Shaw\nAlfie Cole vs Harry Webb\n\n(Or just upload a photo/PDF of your bout sheet above!)",
                ).strip()
                tip_choice = st.selectbox("Optional Promoter Support:", ["🆓 Free Grassroots Gym / Club Setup", "🛎️ We left a tip in the Ringside Tip Jar", "🤝 Local Sponsor is covering a Tip"])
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
                        full_note = f"{tip_choice} • Full Show Pack (QR Running Order, Walkouts, Raffle, A4 Poster, Table Cards, MC Sheet & Show TV)"
                        req_meta = json.dumps({"org": c_org, "type": v_type, "name": c_name, "email": c_email, "date": c_date, "note": full_note, "bouts": c_note, "bs_name": bs_fname, "bs_img": bs_prev_b64})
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
                            f"🥊 We've Received Your {c_org} Show Programme Request!",
                            f"Hi {c_name},\n\nThanks for requesting a Final Bell Digital Fight Card & QR Running Order Pack for {c_org} ({v_type})!\n\nWe're setting up your mobile fight programme (with the Main Event pinned at the top, full bout order, walkouts, interval raffle & your 1-tap Live Ringside Control link), A4 QR wall poster, table cards, and printable MC sheet now, and will email your full launch pack to you shortly.\n\nIf you have any late bout changes or extra sponsor logos, just reply directly to this email.\n\nFinal Bell Boxing\n{APP_SHARE_URL}",
                            to_override=c_email,
                        )
                        st.success(f"✅ Show Programme Request Received! We've emailed a confirmation to **{c_email}** and will send your mobile running order link, live host control link, A4 QR poster, table cards & MC sheet shortly.")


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
    st.markdown(f"### 🎛️ Ringside Show Control — `{league_code}`")

    club_bouts = sorted(
        [f for f in all_fights if (f.get("league_scope") or "").upper() == league_code],
        key=lambda x: (0 if is_double_points_fight(x) else 1, str(x.get("lock_time") or ""), str(x.get("id") or "")),
    )

    h_tabs = ["🏁 Live Results", "✏️ Bouts & Walkouts", "🎟️ Raffle & Vote", "📢 Banner & Branding", "📲 QR, TV & MC Sheet"]
    h_sec = st.pills("Ringside Tool:", h_tabs, default=h_tabs[0], key=f"hm_nav_{league_code}", label_visibility="collapsed") or h_tabs[0]

    if h_sec == "🏁 Live Results":
        if not club_bouts:
            st.info("No bouts on your running order yet — tap **✏️ Bouts & Walkouts** to add your fight card!")
        else:
            st.caption("⚡ Every result updates the **Spectator QR Programme** and **Venue Show TV** automatically within 8 seconds.")
            open_b = [b for b in club_bouts if b["status"] == "OPEN"]
            fin_b = [b for b in club_bouts if b["status"] in ["FINISHED", "CANCELLED"]]
            if open_b:
                sf = st.selectbox(
                    "Select Bout to Grade Live:",
                    open_b,
                    format_func=lambda x: f"{'🔥 MAIN EVENT: ' if is_double_points_fight(x) else ''}{x['fighter_a']} vs {x['fighter_b']}",
                    key=f"hm_gr_sel_{league_code}",
                )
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
                        clear_db_cache()
                        st.rerun()
                    if g2.form_submit_button("🚫 Scratch / Bout Off", use_container_width=True) and supabase:
                        supabase.table("fights").update({"status": "CANCELLED"}).eq("id", sf["id"]).execute()
                        clear_db_cache()
                        st.rerun()
            else:
                st.success("🏆 All bouts on this show have been graded!")

            if fin_b:
                with st.expander(f"✅ Completed / Scratched Bouts ({len(fin_b)}) — Tap to Fix / Re-Open", expanded=False):
                    rf = st.selectbox("Select Bout to Re-Open:", fin_b, format_func=lambda x: f"{x['fighter_a']} vs {x['fighter_b']} ({x['status']})", key=f"hm_reop_{league_code}")
                    if st.button("↩️ Re-Open Bout (Reset to OPEN)", use_container_width=True, key=f"hm_reop_btn_{league_code}") and supabase:
                        supabase.table("fights").update({"status": "OPEN", "actual_winner": None, "actual_method": None, "actual_round": None}).eq("id", rf["id"]).execute()
                        clear_db_cache()
                        st.rerun()

    elif h_sec == "✏️ Bouts & Walkouts":
        uk_now = datetime.now(ZoneInfo("Europe/London"))
        with st.expander("➕ Add New Bout (with Gym, Record & Walkout Song)", expanded=(len(club_bouts) == 0)):
            with st.form(f"host_add_bout_{league_code}"):
                c1, c2 = st.columns(2)
                fa = c1.text_input("Red Corner Boxer *").strip()
                fb = c2.text_input("Blue Corner Boxer *").strip()
                g1, g2 = st.columns(2)
                ga = g1.text_input("Red Gym / Club (Optional)", placeholder="e.g. Witham ABC").strip()
                gb = g2.text_input("Blue Gym / Club (Optional)", placeholder="e.g. Chelmsford ABC").strip()
                r1, r2 = st.columns(2)
                ra = r1.text_input("Red Record / Age (Optional)", placeholder="e.g. 6-1 • Age 21").strip()
                rb = r2.text_input("Blue Record / Age (Optional)", placeholder="e.g. 5-2 • Age 22").strip()
                w1, w2 = st.columns(2)
                wa = w1.text_input("Red Walkout Song (Optional)", placeholder="e.g. Still D.R.E.").strip()
                wb = w2.text_input("Blue Walkout Song (Optional)", placeholder="e.g. Lose Yourself").strip()
                w_in = st.text_input("Weight / Rounds (e.g. Welterweight • 3x2 Mins)").strip()
                d_col, t_col, m_col = st.columns([1.3, 1.1, 1])
                b_dt = d_col.date_input("Show Date", value=uk_now.date(), format="DD/MM/YYYY")
                b_tm = t_col.time_input("Bell Time (UK)", value=time(20, 0))
                is_me_new = m_col.checkbox("🔥 Main Event", value=(len(club_bouts) == 0))
                if st.form_submit_button("➕ Add Bout to Running Order", type="primary", use_container_width=True) and fa and fb and supabase:
                    iso_utc = datetime.combine(b_dt, b_tm, tzinfo=ZoneInfo("Europe/London")).astimezone(timezone.utc).isoformat()
                    fid = f"{league_code.lower()}_{int(datetime.now().timestamp())}"
                    wc_val = f"[2X] {w_in}".strip() if is_me_new else w_in
                    meta_blob = pack_bout_show_meta(ga, ra, wa, gb, rb, wb)
                    supabase.table("fights").insert({
                        "id": fid, "event_name": f"{league_code} Fight Night",
                        "fighter_a": fa, "fighter_b": fb, "weight_class": wc_val,
                        "odds_b": meta_blob, "lock_time": iso_utc,
                        "status": "OPEN", "league_scope": league_code,
                    }).execute()
                    clear_db_cache()
                    st.rerun()

        if club_bouts:
            ef = st.selectbox("Select Existing Bout to Edit / Delete:", club_bouts, format_func=lambda x: f"{'🔥 [MAIN] ' if is_double_points_fight(x) else ''}{x['fighter_a']} vs {x['fighter_b']}", key=f"hm_ed_sel_{league_code}")
            emeta = unpack_bout_show_meta(ef.get("odds_b"))
            cur_me = is_double_points_fight(ef)
            if st.button("❄️ Remove Main Event Tag" if cur_me else "🔥 Set as Main Event (Pins to Top)", use_container_width=True, key=f"hm_me_tog_{league_code}") and supabase:
                raw_w = re.sub(r"\[2X\]", "", str(ef.get("weight_class") or ""), flags=re.I).strip()
                supabase.table("fights").update({"weight_class": raw_w if cur_me else f"[2X] {raw_w}".strip()}).eq("id", ef["id"]).execute()
                clear_db_cache()
                st.rerun()

            with st.form(f"hm_ed_form_{league_code}"):
                ec1, ec2 = st.columns(2)
                efa = ec1.text_input("Red Corner", value=ef["fighter_a"]).strip()
                efb = ec2.text_input("Blue Corner", value=ef["fighter_b"]).strip()
                eg1, eg2 = st.columns(2)
                ega = eg1.text_input("Red Gym / Club", value=emeta["ga"]).strip()
                egb = eg2.text_input("Blue Gym / Club", value=emeta["gb"]).strip()
                er1, er2 = st.columns(2)
                era = er1.text_input("Red Record / Age", value=emeta["ra"]).strip()
                erb = er2.text_input("Blue Record / Age", value=emeta["rb"]).strip()
                ew1, ew2 = st.columns(2)
                ewa = ew1.text_input("Red Walkout Song", value=emeta["wa"]).strip()
                ewb = ew2.text_input("Blue Walkout Song", value=emeta["wb"]).strip()
                ewc = st.text_input("Weight / Rounds ([2X] = Main Event)", value=ef.get("weight_class") or "").strip()
                elt = st.text_input("Bell Time (ISO UTC — controls bout order)", value=str(ef.get("lock_time") or "")).strip()
                sv_b, dl_b = st.columns(2)
                if sv_b.form_submit_button("💾 Save Bout Changes", type="primary", use_container_width=True) and supabase:
                    new_meta = pack_bout_show_meta(ega, era, ewa, egb, erb, ewb, emeta["nt"])
                    supabase.table("fights").update({
                        "fighter_a": efa, "fighter_b": efb, "weight_class": ewc,
                        "odds_b": new_meta, "lock_time": elt,
                    }).eq("id", ef["id"]).execute()
                    clear_db_cache()
                    st.rerun()
                if dl_b.form_submit_button("🗑️ Delete Bout", use_container_width=True) and supabase:
                    supabase.table("fights").delete().eq("id", ef["id"]).execute()
                    clear_db_cache()
                    st.rerun()

    elif h_sec == "🎟️ Raffle & Vote":
        raw_mem = str(lg.get("members") or "")
        toks = [t for t in raw_mem.split("|") if t]

        st.markdown("#### 🎟️ Digital Interval Raffle Draw")
        raffle_on = "RAFFLEOPEN:1" in toks
        r_entries = [t.replace("RAFFLE:", "", 1) for t in toks if t.startswith("RAFFLE:")]
        cur_rwin = next((t.replace("RAFFLEWIN:", "", 1) for t in reversed(toks) if t.startswith("RAFFLEWIN:")), "")

        rc1, rc2 = st.columns(2)
        if rc1.button("🟢 Open Spectator Raffle Entry" if not raffle_on else "🔴 Close Raffle Entries", use_container_width=True, key=f"raf_tog_{league_code}") and supabase:
            cleaned = [t for t in toks if not t.startswith("RAFFLEOPEN:")]
            if not raffle_on:
                cleaned.append("RAFFLEOPEN:1")
            supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", league_code).execute()
            clear_db_cache()
            st.rerun()

        if rc2.button(f"🎲 Draw Live Winner ({len(r_entries)} Entries)", type="primary", use_container_width=True, disabled=(len(r_entries) == 0), key=f"raf_drw_{league_code}") and supabase:
            winner_entry = random.choice(r_entries)
            cleaned = [t for t in toks if not t.startswith("RAFFLEWIN:")]
            cleaned.append(f"RAFFLEWIN:{winner_entry}")
            supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", league_code).execute()
            clear_db_cache()
            st.rerun()

        if cur_rwin:
            st.success(f"🎉 **Published Interval Raffle Winner:** `{cur_rwin}` (Live on Spectator Programme & Show TV!)")
            if st.button("✖ Clear Raffle Winner Banner", key=f"raf_clr_{league_code}") and supabase:
                cleaned = [t for t in toks if not t.startswith("RAFFLEWIN:")]
                supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", league_code).execute()
                clear_db_cache()
                st.rerun()

        with st.form(f"raf_add_f_{league_code}", clear_on_submit=True):
            ra1, ra2 = st.columns([2.5, 1])
            walk_tkt = ra1.text_input("Add Walk-Up Ticket / Name:", placeholder="e.g. Ticket #104 - Sarah").strip()[:45]
            if ra2.form_submit_button("➕ Add Entry", use_container_width=True) and walk_tkt and supabase:
                toks.append(f"RAFFLE:{walk_tkt}")
                supabase.table("leagues").update({"members": "|".join(toks)}).eq("league_name", league_code).execute()
                clear_db_cache()
                st.rerun()

        st.divider()
        st.markdown("#### 🏆 Fans' Bout of the Night Crowd Vote")
        botn_counts = {}
        for t in toks:
            if t.startswith("BOTN:"):
                parts = t.split(":")
                if len(parts) == 3 and parts[2].isdigit():
                    botn_counts[parts[1]] = int(parts[2])

        if botn_counts and club_bouts:
            ranked_b = sorted(club_bouts, key=lambda b: botn_counts.get(b["id"], 0), reverse=True)
            for b in ranked_b:
                vc = botn_counts.get(b["id"], 0)
                if vc > 0:
                    st.write(f"• **{b['fighter_a']} vs {b['fighter_b']}** — **{vc}** fan vote(s)")
            top_b = ranked_b[0]
            if botn_counts.get(top_b["id"], 0) > 0:
                if st.button(f"👑 Crown '{top_b['fighter_a']} vs {top_b['fighter_b']}' Bout of the Night!", type="primary", use_container_width=True, key=f"crw_botn_{league_code}") and supabase:
                    cleaned = [t for t in toks if not t.startswith("BOTNWIN:")]
                    cleaned.append(f"BOTNWIN:{top_b['fighter_a']} vs {top_b['fighter_b']}")
                    supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", league_code).execute()
                    clear_db_cache()
                    st.rerun()
        else:
            st.caption("Spectator votes appear here live as fans tap **🏆 Bout of Night** on the QR programme.")

    elif h_sec == "📢 Banner & Branding":
        raw_mem = str(lg.get("members") or "")
        cur_live = next((x.replace("LIVE:", "", 1) for x in reversed(raw_mem.split("|")) if x.startswith("LIVE:") and x.replace("LIVE:", "", 1).strip()), "")
        with st.form(f"hm_live_banner_{league_code}"):
            lb_txt = st.text_input("📢 Live Ringside Announcement Banner (Shows at top of spectator programme):", value=cur_live, placeholder="e.g. 🛎️ 15-MIN INTERVAL • BAR OPEN & RAFFLE DRAW SOON!").strip()[:120]
            b_pub, b_clr = st.columns(2)
            if b_pub.form_submit_button("📢 Publish Live Banner", type="primary", use_container_width=True) and supabase:
                cleaned = "|".join([t for t in raw_mem.split("|") if t and not t.startswith("LIVE:")])
                updated = (cleaned + "|" if cleaned else "") + f"LIVE:{lb_txt}"
                supabase.table("leagues").update({"members": updated}).eq("league_name", league_code).execute()
                clear_db_cache()
                st.rerun()
            if b_clr.form_submit_button("✖ Clear Banner", use_container_width=True) and supabase:
                cleaned = "|".join([t for t in raw_mem.split("|") if t and not t.startswith("LIVE:")])
                supabase.table("leagues").update({"members": cleaned}).eq("league_name", league_code).execute()
                clear_db_cache()
                st.rerun()

        with st.expander("🎨 Edit Doors/Tagline, Sponsor, Logos & Hall of Fame", expanded=False):
            up_logo = st.file_uploader("Update Club / Show Logo", type=["png", "jpg", "jpeg", "webp"], key=f"h_lg_{league_code}")
            up_slogo = st.file_uploader("Update Sponsor Logo", type=["png", "jpg", "jpeg", "webp"], key=f"h_slg_{league_code}")
            with st.form(f"host_brand_{league_code}"):
                np = st.text_input("Show Tagline / Doors Time", value=prize).strip()
                ns = st.text_input("Sponsor Shoutout", value=spon).strip()
                nh = st.text_input("Hall of Fame / Club Notes", value=hof).strip()
                if st.form_submit_button("💾 Save Show Branding", use_container_width=True) and supabase:
                    new_brand = pack_league_branding(np[:80], encode_logo_to_b64(up_logo) or logo_b64, ns[:90], encode_logo_to_b64(up_slogo) or slogo_b64, extra_sp, nh[:140])
                    supabase.table("leagues").update({"prize_note": new_brand}).eq("league_name", league_code).execute()
                    clear_db_cache()
                    st.rerun()

    else:
        base = APP_SHARE_URL.rstrip("/")
        card_lnk = f"{base}/?{urllib.parse.urlencode({'view': 'card', 'league': league_code})}"
        tv_lnk = f"{base}/?{urllib.parse.urlencode({'view': 'tv', 'mode': 'show', 'league': league_code})}"
        st.caption("📱 **Spectator Running Order Link (QR Code — Zero Predictor Clutter):**")
        st.code(card_lnk, language=None)
        st.caption("📺 **Venue Big-Screen Show TV Link (Running Order, Results & Sponsors):**")
        st.code(tv_lnk, language=None)

        mc_pdf = build_mc_running_order_pdf_bytes(league_code, prize, club_bouts, logo_b64, spon)
        st.download_button("🎙️ Download MC / Announcer & Corner Sheet (.pdf)", mc_pdf, f"{league_code.lower()}-mc-corner-sheet.pdf", "application/pdf", use_container_width=True)

        render_local_invite_kit(league_code, inv_code, key_suffix="host_mgr", prize_note=prize, logo_b64=logo_b64, spon_txt=spon, slogo_b64=slogo_b64, extra_sponsors=extra_sp, is_show=True)
def render_full_admin_panel(all_fights, all_leagues, all_picks):
    open_cnt = sum(1 for f in all_fights if (f.get("status") or "").upper() == "OPEN")
    fin_cnt = sum(1 for f in all_fights if (f.get("status") or "").upper() == "FINISHED")
    prm_reqs = [k for k in all_leagues if k.startswith("REQ_")]
    lg_cnt = sum(1 for k in all_leagues if "GLOBAL" not in k.upper() and not k.startswith("REQ_"))

    st.markdown(
        f"<div style='display:grid;grid-template-columns:repeat(4,1fr);gap:6px;background:#0b0e14;border:1px solid rgba(212,175,55,0.45);border-radius:12px;padding:8px 6px;margin:6px 0 8px 0;text-align:center;'>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>🟢 OPEN</div><div style='font-size:17px;font-weight:900;color:#fff;'>{open_cnt}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>✅ GRADED</div><div style='font-size:17px;font-weight:900;color:#10b981;'>{fin_cnt}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>📋 PACK REQS</div><div style='font-size:17px;font-weight:900;color:#f87171;'>{len(prm_reqs)}</div></div>"
        f"<div><div style='font-size:10px;color:#94a3b8;font-weight:700;'>🏟️ CLUBS</div><div style='font-size:17px;font-weight:900;color:#e5c158;'>{lg_cnt}</div></div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    adm_tabs = [
        "🏁 Grade", "➕ Add Fight", "📦 Bulk Paste", "🌐 Auto-Sync",
        "🔥 2X & Edit", "⏰ Delay Shift", f"🏟️ Packs ({len(prm_reqs)})",
        "🏢 Leagues", "👥 Players", "📊 Audit & CSV",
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
            st.markdown(f"### 👀 Preview Show Running Order Pack — `{vp['code']}`")
            if vp.get("emailed"):
                st.success(f"✅ Sent to **{vp['email']}** with A4 Show Poster PDF attached!")

            pv1, pv2 = st.columns(2)
            with pv1:
                st.caption("🪧 Table / Bar Card Preview")
                st.image(vp["tent"], use_container_width=True)
            with pv2:
                st.caption("🔗 Links Included in Email")
                st.text_input("Spectator Running Order Link (QR):", value=vp["join_link"], disabled=True, key="pv_jlnk")
                st.text_input("1-Tap Coach / Host Control Link:", value=vp["magic_link"], disabled=True, key="pv_mlnk")
                st.text_input("Venue Show TV Screen:", value=vp["tv_link"], disabled=True, key="pv_tvlnk")
                d1, d2 = st.columns(2)
                d1.download_button("🖨️ A4 Poster (.pdf)", vp["pdf"], f"{vp['code'].lower()}-poster.pdf", "application/pdf", use_container_width=True)
                d2.download_button("🪧 Table Card (.png)", vp["tent"], f"{vp['code'].lower()}-table-card.png", "image/png", use_container_width=True)

            edit_subj = st.text_input("Email Subject:", value=vp["subj"], key="pv_esubj")
            edit_body = st.text_area("Review / Edit Email Message Before Sending:", value=vp["body"], height=190, key="pv_ebody")
            sb1, sb2, sb3 = st.columns([2, 1, 1])
            if sb1.button(f"📧 Send Email Now ({vp['email']})", type="primary", use_container_width=True):
                ok = send_admin_alert_email(edit_subj, edit_body, to_override=vp["email"], pdf_bytes=vp["pdf"], pdf_filename=f"{vp['code'].lower()}-poster.pdf") if "@" in vp["email"] else False
                if ok:
                    vp["emailed"] = True
                    st.rerun()
                else:
                    st.error("⚠️ Email failed — check `NOTIFY_EMAIL` & `GMAIL_APP_PASSWORD` in Secrets, or use the Mail App fallback button.")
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

            sug_code = re.sub(r"[^A-Z0-9]", "", r_meta.get("org", "CLUB").upper())[:14] or "CLUBSHOW"
            with st.form("adm_1click_prm"):
                vc1, vc2, vc3 = st.columns(3)
                new_lg_code = vc1.text_input("Show / Card Code", value=sug_code).strip().upper()
                new_host_u = vc2.text_input("Coach / Host Nickname", value=re.sub(r"[^a-zA-Z0-9_]", "", req_name.replace(" ", ""))[:15] or "ClubHost").strip()
                new_host_pin = vc3.text_input("Host PIN", value="2026").strip()
                b_launch, b_del = st.columns(2)
                if b_launch.form_submit_button("👀 Build & Preview Show Pack", type="primary", use_container_width=True) and supabase:
                    if new_lg_code and "GLOBAL" not in new_lg_code and new_lg_code not in all_leagues:
                        inv_c = generate_invite_code()
                        packed_pw = pack_pin_and_recovery(new_host_pin)
                        final_brand = pack_league_branding(r_prize, r_clogo, r_spon, r_slogo)
                        supabase.table("leagues").insert({"league_name": new_lg_code, "invite_code": inv_c, "creator_username": new_host_u, "selected_fights": "", "prize_note": final_brand, "members": f"AUTH:{new_host_u}:{packed_pw}"}).execute()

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
                        base = APP_SHARE_URL.rstrip("/")
                        join_lnk = f"{base}/?{urllib.parse.urlencode({'view': 'card', 'league': new_lg_code})}"
                        magic_lnk = f"{base}/?{urllib.parse.urlencode({'league': new_lg_code, 'host': new_host_u, 'key': new_host_pin})}"
                        tv_lnk = f"{base}/?{urllib.parse.urlencode({'view': 'tv', 'mode': 'show', 'league': new_lg_code})}"
                        subj = f"🥊 Your {r_meta.get('org', new_lg_code)} Fight Night Running Order & QR Poster Pack is Ready!"
                        email_body = f"Hi {req_name},\n\nYour Final Bell Digital Fight Card & QR Running Order for {r_meta.get('org', new_lg_code)} is LIVE!\n\n1. SPECTATOR RUNNING ORDER LINK (QR Code Link — Auto-Updates Live):\n{join_lnk}\n\n2. COACH / HOST LIVE CONTROL LINK (Grade Bouts, Walkouts, Raffle & Live Banner):\n{magic_lnk}\n\n3. VENUE SHOW TV SCREEN:\n{tv_lnk}\n\nYour A4 QR Poster PDF is attached.\nFinal Bell Boxing"
                        pdf_out = build_qr_flyer_pdf_bytes(new_lg_code, "SCAN-CARD", join_lnk, r_prize, r_clogo, r_spon, r_slogo)
                        tent_out = build_table_tent_png_bytes(new_lg_code, "SCAN-CARD", join_lnk, r_prize, r_clogo, r_spon)
                        st.session_state["prm_built_pack"] = {"code": new_lg_code, "email": req_email, "emailed": False, "subj": subj, "body": email_body, "join_link": join_lnk, "magic_link": magic_lnk, "tv_link": tv_lnk, "pdf": pdf_out, "tent": tent_out}
                        st.rerun()
                if b_del.form_submit_button("🗑️ Dismiss Request", use_container_width=True) and supabase:
                    supabase.table("leagues").delete().eq("league_name", sel_req).execute()
                    clear_db_cache()
                    st.rerun()
        elif "prm_built_pack" not in st.session_state:
            st.info("No pending Show Programme requests right now.")

    elif adm_sec == "🏢 Leagues":
        priv_lgs = [k for k in sorted(all_leagues.keys()) if "GLOBAL" not in k.upper() and not k.startswith("REQ_")]
        if priv_lgs:
            sel_l = st.selectbox("Select Private League / Show:", priv_lgs, key="adm_lg_sel")
            l_obj = all_leagues[sel_l]
            roster = get_league_roster(sel_l, all_leagues, all_picks)
            st.info(f"**Host:** {l_obj.get('creator_username')} • **Invite Code:** `{l_obj.get('invite_code')}` • **Members ({len(roster)}):** {', '.join(roster) or 'None yet'}")
            if st.button(f"🗑️ Delete {sel_l} League / Show", use_container_width=True) and supabase:
                supabase.table("picks").delete().eq("league_code", sel_l).execute()
                supabase.table("leagues").delete().eq("league_name", sel_l).execute()
                clear_db_cache()
                st.rerun()
        else:
            st.info("No private leagues or shows created yet.")

    elif adm_sec == "👥 Players":
        users_map = {}
        for p in all_picks:
            u = str(p.get("username") or "").strip()
            if u:
                users_map.setdefault(u.lower(), u)
        for lc, lg in all_leagues.items():
            if lc.startswith("REQ_"):
                continue
            cu = str(lg.get("creator_username") or "").strip()
            if cu and not re.fullmatch(r"[0-9a-f]{16,}", cu.lower()) and cu.lower() not in {"system", "admin", "global"}:
                users_map.setdefault(cu.lower(), cu)
            for t in re.split(r"[|,]", str(lg.get("members") or "")):
                t = t.strip()
                if not t or t.startswith(("NOTE:", "PRMREQ:", "LIVE:", "RAFFLE", "BOTN", "CHEER")):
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
            st.caption(f"Total registered players & hosts: **{len(all_users)}**")
            pu = st.selectbox("Select Account:", all_users, key="adm_u_sel")
            u_cnt = sum(1 for p in all_picks if str(p.get("username") or "").strip().lower() == pu.lower())
            st.info(f"**{pu}** • Locked-in picks across all leagues: **{u_cnt}** {'(Host / No picks yet)' if u_cnt == 0 else ''}")
            new_pin = st.text_input("New PIN (4+ chars)", type="password", key="adm_u_npin").strip()
            uc1, uc2 = st.columns(2)
            if uc1.button("💾 Reset Account PIN", type="primary", use_container_width=True) and len(new_pin) >= 4:
                update_user_credentials_everywhere(pu, pack_pin_and_recovery(new_pin), all_leagues)
                st.success(f"✅ PIN updated for {pu}!")
            if uc2.button("🗑️ Delete Account & Picks", use_container_width=True) and supabase:
                supabase.table("picks").delete().ilike("username", pu).execute()
                for lc, lg in all_leagues.items():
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
            st.info("No registered accounts found yet.")

    elif adm_sec == "📊 Audit & CSV":
        ac1, ac2 = st.columns(2)
        if ac1.button("🔄 Refresh DB Cache", use_container_width=True):
            clear_db_cache()
            st.rerun()
        if ac2.button("📧 Send Test Email", use_container_width=True):
            if send_admin_alert_email("🥊 Final Bell Test Email", f"Your Gmail SMTP alert system is working!\nApp URL: {APP_SHARE_URL}"):
                st.success("✅ Test email sent to your NOTIFY_EMAIL!")
            else:
                st.error("⚠️ Failed — check NOTIFY_EMAIL & GMAIL_APP_PASSWORD in Secrets.")
        open_bouts = sorted([f for f in all_fights if f["status"] == "OPEN"], key=lambda x: str(x.get("lock_time") or ""))
        if open_bouts:
            cov_rows = [{"Bout": f"{f['fighter_a']} vs {f['fighter_b']}", "Scope": f.get("league_scope") or "GLOBAL", "2X": "🔥" if is_double_points_fight(f) else "", "Picks": sum(1 for p in all_picks if p["fight_id"] == f["id"]), "Kickoff": format_fight_times(f["lock_time"])} for f in open_bouts]
            st.dataframe(pd.DataFrame(cov_rows), use_container_width=True, hide_index=True)
        c_csv1, c_csv2 = st.columns(2)
        c_csv1.download_button("📥 Export Fights (.csv)", pd.DataFrame(all_fights).to_csv(index=False), "final-bell-fights.csv", "text/csv", use_container_width=True)
        c_csv2.download_button("📥 Export Picks (.csv)", pd.DataFrame(all_picks).to_csv(index=False), "final-bell-picks.csv", "text/csv", use_container_width=True)
