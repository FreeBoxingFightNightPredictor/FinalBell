import re
import time as pytime
import urllib.parse
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import pandas as pd
import streamlit as st

from scoring import (
    calculate_pick_points, is_double_points_fight, clean_title_text,
    is_fight_locked, format_fight_times, get_tiered_date_bucket,
    format_round_group_label, get_consensus_summary, get_hype_label,
    get_fighter_badges, get_player_badges, fetch_live_boxing_odds_and_sync,
    get_odds_display,
)
from media import (
    get_default_brand_logo_b64, encode_logo_to_b64, pack_league_branding,
    unpack_league_branding, get_all_sponsors, render_sponsor_bar_html,
    unpack_bout_show_meta,
)
from auth_db import (
    supabase, clear_db_cache, get_db_snapshot, get_admin_password,
    send_admin_alert_email, pack_pin_and_recovery, verify_user_pin,
    generate_invite_code, get_user_leagues, get_league_roster,
    get_user_record_across_leagues, save_user_recovery_email,
)
from features import (
    APP_SHARE_URL, TIP_JAR_URL, render_social_share_grid, render_footer,
    generate_podium_recap_png_bytes, render_unpicked_reminder_box,
    render_ringside_corner, render_local_invite_kit, build_share_slip_text,
    show_confirmation_modal, render_concierge_setup_box,
    render_host_league_manager, render_full_admin_panel,
)

st.set_page_config(
    page_title="Final Bell • Boxing Predictor & Live Fight Cards",
    page_icon="🥊",
    layout="centered",
    initial_sidebar_state="collapsed",
)

def _qp_str(key, default=""):
    val = st.query_params.get(key, default)
    if isinstance(val, list):
        return str(val[0]).strip() if val else default
    return str(val).strip() if val is not None else default

st.markdown("""
<style>
  @import url('https://googleapis.com');
  html, body, [class*="css"] { font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif; }
  .stApp { background-color: #090c12; color: #f8fafc; }
  .block-container { padding-top: 0.85rem !important; padding-bottom: 2.5rem !important; max-width: 720px; }
  header[data-testid="stHeader"] { background: rgba(9,12,18,0.85); }
  .hero-banner {
    background: linear-gradient(135deg, #111623 0%, #1e160d 60%, #2a180c 100%);
    border: 1.5px solid rgba(212, 175, 55, 0.55);
    border-radius: 16px;
    padding: 14px 16px;
    margin-bottom: 10px;
    box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }
  .fight-card {
    background: #0f131d;
    border: 1px solid #1e2536;
    border-radius: 14px;
    padding: 12px 14px;
    margin-bottom: 8px;
  }
  .fight-card-2x {
    background: linear-gradient(180deg, #161412 0%, #0f131d 100%);
    border: 1.5px solid rgba(212, 175, 55, 0.65);
  }
  div[data-testid="stButton"] button { border-radius: 10px; font-weight: 700; }
  div[data-testid="stLinkButton"] a { border-radius: 10px; font-weight: 700; }
</style>
""", unsafe_allow_html=True)

all_fights, all_leagues, all_picks = get_db_snapshot()

def compute_standings(fights_list, picks_list, league_filter=None, date_bucket=None, roster_names=None):
    fight_map = {f["id"]: f for f in fights_list}
    scores = {}
    if roster_names:
        for rn in roster_names:
            if rn:
                scores[rn] = {"Player": rn, "Total Points": 0, "Picks": 0, "Winners": 0, "Exact": 0}

    for p in picks_list:
        if league_filter and (p.get("league_code") or "GLOBAL").upper() != league_filter.upper():
            continue
        f = fight_map.get(p.get("fight_id"))
        if not f:
            continue
        if date_bucket and get_tiered_date_bucket(f.get("lock_time"))[0] != date_bucket:
            continue
        u = str(p.get("username") or "").strip()
        if not u:
            continue
        rec = scores.setdefault(u, {"Player": u, "Total Points": 0, "Picks": 0, "Winners": 0, "Exact": 0})
        rec["Picks"] += 1
        if f.get("status") == "FINISHED":
            pts, is_exact = calculate_pick_points(p, f)
            rec["Total Points"] += pts
            if pts > 0:
                rec["Winners"] += 1
            if is_exact:
                rec["Exact"] += 1

    rows = sorted(scores.values(), key=lambda x: (-x["Total Points"], -x["Exact"], -x["Winners"], x["Player"].lower()))
    return pd.DataFrame(rows) if rows else pd.DataFrame(columns=["Player", "Total Points", "Picks", "Winners", "Exact"])

# ==============================================================================
# 1. VENUE BIG-SCREEN TV MODE (?view=tv)
# ==============================================================================
if _qp_str("view").lower() == "tv":
    tv_lg = _qp_str("league", "GLOBAL").upper()
    tv_mode = _qp_str("mode", "").lower()
    lg_obj = all_leagues.get(tv_lg, {})
    prize, logo_b64, spon, slogo_b64, extra_sp, _ = unpack_league_branding(lg_obj.get("prize_note", ""))
    badge = logo_b64 or get_default_brand_logo_b64()
    all_sp = get_all_sponsors(spon, slogo_b64, extra_sp)

    is_show_tv = (tv_mode == "show") or (tv_lg != "GLOBAL" and not (lg_obj.get("selected_fights") or "").strip())
    qr_target = f"{APP_SHARE_URL.rstrip('/')}/?{urllib.parse.urlencode({'view': 'card', 'league': tv_lg})}" if is_show_tv else (
        f"{APP_SHARE_URL.rstrip('/')}/?{urllib.parse.urlencode({'league': tv_lg, 'code': lg_obj.get('invite_code', '')})}" if tv_lg != "GLOBAL" else APP_SHARE_URL.rstrip("/")
    )

    if is_show_tv:
        from media import generate_qr_png_bytes
        import base64
        qr_b64 = base64.b64encode(generate_qr_png_bytes(qr_target, badge)).decode("utf-8")
        raw_mem = str(lg_obj.get("members") or "")
        toks = [t for t in raw_mem.split("|") if t]
        live_banner = next((t.replace("LIVE:", "", 1) for t in reversed(toks) if t.startswith("LIVE:") and t.replace("LIVE:", "", 1).strip()), "")
        raf_win = next((t.replace("RAFFLEWIN:", "", 1) for t in reversed(toks) if t.startswith("RAFFLEWIN:") and t.replace("RAFFLEWIN:", "", 1).strip()), "")
        botn_win = next((t.replace("BOTNWIN:", "", 1) for t in reversed(toks) if t.startswith("BOTNWIN:") and t.replace("BOTNWIN:", "", 1).strip()), "")

        st.markdown(
            f"<div style='background:linear-gradient(90deg,#111623 0%,#26180d 100%);border:2px solid #d4af37;border-radius:16px;padding:14px 18px;display:flex;align-items:center;justify-content:space-between;gap:14px;margin-bottom:10px;'>"
            f"<div style='display:flex;align-items:center;gap:14px;'>"
            f"<img src='data:image/png;base64,{badge}' style='height:62px;width:62px;border-radius:12px;border:1.5px solid #d4af37;'/>"
            f"<div><div style='font-size:12px;font-weight:900;color:#e5c158;letter-spacing:1px;'>{prize or 'OFFICIAL FIGHT NIGHT RUNNING ORDER'}</div>"
            f"<div style='font-size:26px;font-weight:900;color:#fff;'>🥊 {tv_lg} • LIVE SHOW CARD</div></div></div>"
            f"<div style='text-align:center;background:#fff;padding:5px;border-radius:10px;'>"
            f"<img src='data:image/png;base64,{qr_b64}' style='height:68px;width:68px;display:block;'/>"
            f"<div style='font-size:8.5px;font-weight:900;color:#090c12;margin-top:2px;'>SCAN PROGRAMME</div></div></div>",
            unsafe_allow_html=True,
        )
        if live_banner:
            st.warning(f"📢 **ANNOUNCEMENT:** {live_banner}")
        if raf_win:
            st.success(f"🎟️ **INTERVAL RAFFLE WINNER:** {raf_win}")
        if botn_win:
            st.info(f"👑 **FANS' BOUT OF THE NIGHT:** {botn_win}")

        show_bouts = sorted(
            [f for f in all_fights if (f.get("league_scope") or "").upper() == tv_lg],
            key=lambda x: (0 if is_double_points_fight(x) else 1, str(x.get("lock_time") or ""), str(x.get("id") or "")),
        )
        for idx, b in enumerate(show_bouts):
            is_me = is_double_points_fight(b)
            role_lbl = "🔥 MAIN EVENT" if is_me else f"BOUT {len(show_bouts) - idx}"
            meta = unpack_bout_show_meta(b.get("odds_b"))
            r_sub = " • ".join([x for x in [meta["ga"], meta["ra"]] if x])
            b_sub = " • ".join([x for x in [meta["gb"], meta["rb"]] if x])
            if b["status"] == "FINISHED":
                st_badge = f"<span style='background:#064e3b;color:#a7f3d0;border:1px solid #10b981;border-radius:6px;padding:3px 9px;font-size:12px;font-weight:900;'>✅ {b.get('actual_winner')} ({b.get('actual_method')})</span>"
            elif b["status"] == "CANCELLED":
                st_badge = "<span style='background:#3f1d1d;color:#fca5a5;border-radius:6px;padding:3px 9px;font-size:12px;font-weight:900;'>🚫 SCRATCHED</span>"
            else:
                st_badge = f"<span style='background:#1e293b;color:#fde68a;border:1px solid #d4af37;border-radius:6px;padding:3px 9px;font-size:12px;font-weight:900;'>⏰ {format_fight_times(b.get('lock_time'))}</span>"

            st.markdown(
                f"<div style='background:#0f131d;border:1.5px solid {'#d4af37' if is_me else '#1e2536'};border-radius:12px;padding:10px 14px;margin-bottom:8px;'>"
                f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;'>"
                f"<span style='font-size:12px;font-weight:900;color:#e5c158;'>{role_lbl} • {clean_title_text(b.get('weight_class'))}</span>{st_badge}</div>"
                f"<div style='display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:10px;'>"
                f"<div style='background:rgba(185,28,28,0.22);border-left:4px solid #dc2626;border-radius:8px;padding:7px 10px;'>"
                f"<div style='font-size:16px;font-weight:900;color:#fff;'>{b['fighter_a']}</div>"
                f"<div style='font-size:11px;color:#fca5a5;'>{r_sub}</div></div>"
                f"<div style='font-size:13px;font-weight:900;color:#e5c158;'>VS</div>"
                f"<div style='background:rgba(29,78,216,0.22);border-right:4px solid #2563eb;border-radius:8px;padding:7px 10px;text-align:right;'>"
                f"<div style='font-size:16px;font-weight:900;color:#fff;'>{b['fighter_b']}</div>"
                f"<div style='font-size:11px;color:#93c5fd;'>{b_sub}</div></div></div></div>",
                unsafe_allow_html=True,
            )
        if all_sp:
            sp_idx = int(pytime.time() // 10) % len(all_sp)
            st.markdown(render_sponsor_bar_html(all_sp[sp_idx]), unsafe_allow_html=True)
    else:
        st.markdown(
            f"<div style='background:linear-gradient(90deg,#111623 0%,#26180d 100%);border:2px solid #d4af37;border-radius:16px;padding:14px 18px;display:flex;align-items:center;gap:14px;margin-bottom:10px;'>"
            f"<img src='data:image/png;base64,{badge}' style='height:58px;width:58px;border-radius:12px;border:1.5px solid #d4af37;'/>"
            f"<div><div style='font-size:12px;font-weight:900;color:#e5c158;'>FINAL BELL • LIVE VENUE LEADERBOARD</div>"
            f"<div style='font-size:24px;font-weight:900;color:#fff;'>{tv_lg if tv_lg != 'GLOBAL' else 'MAIN PRO STANDINGS'}</div></div></div>",
            unsafe_allow_html=True,
        )
        roster = get_league_roster(tv_lg, all_leagues, all_picks) if tv_lg != "GLOBAL" else None
        df_tv = compute_standings(all_fights, all_picks, league_filter=tv_lg, roster_names=roster)
        if not df_tv.empty:
            st.dataframe(df_tv.head(15), use_container_width=True, hide_index=True)
        else:
            st.info("Waiting for first picks to lock in...")
        if all_sp:
            sp_idx = int(pytime.time() // 10) % len(all_sp)
            st.markdown(render_sponsor_bar_html(all_sp[sp_idx]), unsafe_allow_html=True)

    pytime.sleep(10)
    st.rerun()

# ==============================================================================
# 2. SPECTATOR QR RUNNING ORDER PROGRAMME (?view=card&league=...)
# ==============================================================================
if _qp_str("view").lower() == "card":
    card_lg = _qp_str("league", "").upper()
    lg_obj = all_leagues.get(card_lg, {})
    prize, logo_b64, spon, slogo_b64, extra_sp, hof = unpack_league_branding(lg_obj.get("prize_note", ""))
    badge = logo_b64 or get_default_brand_logo_b64()
    all_sp = get_all_sponsors(spon, slogo_b64, extra_sp)

    raw_mem = str(lg_obj.get("members") or "")
    toks = [t for t in raw_mem.split("|") if t]
    live_banner = next((t.replace("LIVE:", "", 1) for t in reversed(toks) if t.startswith("LIVE:") and t.replace("LIVE:", "", 1).strip()), "")
    raffle_open = "RAFFLEOPEN:1" in toks
    raf_win = next((t.replace("RAFFLEWIN:", "", 1) for t in reversed(toks) if t.startswith("RAFFLEWIN:") and t.replace("RAFFLEWIN:", "", 1).strip()), "")
    botn_win = next((t.replace("BOTNWIN:", "", 1) for t in reversed(toks) if t.startswith("BOTNWIN:") and t.replace("BOTNWIN:", "", 1).strip()), "")

    st.markdown(
        f"<div class='hero-banner' style='display:flex;align-items:center;gap:12px;'>"
        f"<img src='data:image/png;base64,{badge}' style='height:54px;width:54px;border-radius:12px;border:1.5px solid #d4af37;background:#090c12;padding:2px;'/>"
        f"<div style='min-width:0;flex:1;'>"
        f"<div style='font-size:10px;font-weight:900;color:#e5c158;letter-spacing:0.6px;'>{prize or 'OFFICIAL FIGHT NIGHT RUNNING ORDER'}</div>"
        f"<div style='font-size:19px;font-weight:900;color:#fff;line-height:1.15;'>🥊 {card_lg or 'FINAL BELL'} • FIGHT CARD</div>"
        f"</div></div>",
        unsafe_allow_html=True,
    )

    if live_banner:
        st.warning(f"📢 **RINGSIDE ANNOUNCEMENT:** {live_banner}")
    if raf_win:
        st.success(f"🎉 **INTERVAL RAFFLE WINNER:** `{raf_win}` — Head to the ringside desk to claim your prize!")
    if botn_win:
        st.info(f"👑 **FANS' BOUT OF THE NIGHT:** {botn_win}")

    if raffle_open and card_lg and supabase:
        with st.expander("🎟️ Enter Tonight's Digital Interval Raffle (Free)", expanded=True):
            if st.session_state.get(f"raf_entered_{card_lg}"):
                st.success(f"✅ You're in the draw as **{st.session_state[f'raf_entered_{card_lg}']}**! Watch the big screen & this page at the interval.")
            else:
                with st.form(f"spec_raf_{card_lg}"):
                    r_in = st.text_input("Your Name & Table / Ticket #:", placeholder="e.g. Mike • Table 4").strip()[:45]
                    if st.form_submit_button("🎟️ Enter Interval Raffle", type="primary", use_container_width=True) and r_in:
                        fresh_mem = str(all_leagues.get(card_lg, {}).get("members") or "")
                        upd = (fresh_mem + "|" if fresh_mem else "") + f"RAFFLE:{r_in}"
                        supabase.table("leagues").update({"members": upd}).eq("league_name", card_lg).execute()
                        st.session_state[f"raf_entered_{card_lg}"] = r_in
                        clear_db_cache()
                        st.rerun()

    show_bouts = sorted(
        [f for f in all_fights if (f.get("league_scope") or "").upper() == card_lg],
        key=lambda x: (0 if is_double_points_fight(x) else 1, str(x.get("lock_time") or ""), str(x.get("id") or "")),
    )

    fc1, fc2 = st.columns([1.6, 1.4])
    flt = fc1.segmented_control("Filter:", ["All", "Upcoming", "Results"], default="All", label_visibility="collapsed") or "All"
    q_boxer = fc2.text_input("Search:", placeholder="🔍 Fighter / gym...", label_visibility="collapsed").strip().lower()

    cheers_map = {}
    botn_map = {}
    for t in toks:
        if t.startswith("CHEER:"):
            pts = t.split(":")
            if len(pts) == 4 and pts[3].isdigit():
                cheers_map[(pts[1], pts[2])] = int(pts[3])
        elif t.startswith("BOTN:"):
            pts = t.split(":")
            if len(pts) == 3 and pts[2].isdigit():
                botn_map[pts[1]] = int(pts[2])

    tot_botn = max(1, sum(botn_map.values()))
    voted_bout = st.session_state.get(f"botn_voted_{card_lg}")

    for idx, b in enumerate(show_bouts):
        if flt == "Upcoming" and b["status"] != "OPEN":
            continue
        if flt == "Results" and b["status"] == "OPEN":
            continue
        meta = unpack_bout_show_meta(b.get("odds_b"))
        search_blob = f"{b['fighter_a']} {b['fighter_b']} {meta['ga']} {meta['gb']} {b.get('weight_class', '')}".lower()
        if q_boxer and q_boxer not in search_blob:
            continue

        is_me = is_double_points_fight(b)
        role_html = (
            "<span style='background:#7f1d1d;color:#fde68a;border:1px solid #d4af37;border-radius:6px;padding:2px 7px;font-size:10px;font-weight:900;'>🔥 MAIN EVENT</span>"
            if is_me
            else f"<span style='font-size:10.5px;font-weight:800;color:#94a3b8;'>BOUT {len(show_bouts) - idx}</span>"
        )
        if b["status"] == "FINISHED":
            st_html = f"<span style='background:#064e3b;color:#a7f3d0;border-radius:6px;padding:2px 7px;font-size:10.5px;font-weight:800;'>✅ {b.get('actual_winner')} ({b.get('actual_method')})</span>"
        elif b["status"] == "CANCELLED":
            st_html = "<span style='background:#3f1d1d;color:#fca5a5;border-radius:6px;padding:2px 7px;font-size:10.5px;font-weight:800;'>🚫 SCRATCHED</span>"
        else:
            st_html = f"<span style='background:#121621;color:#cbd5e1;border:1px solid #262d40;border-radius:6px;padding:2px 7px;font-size:10.5px;font-weight:800;'>⏰ {format_fight_times(b.get('lock_time'))}</span>"

        r_info = " • ".join([x for x in [meta["ga"], meta["ra"]] if x])
        b_info = " • ".join([x for x in [meta["gb"], meta["rb"]] if x])
        walk_line = ""
        if meta["wa"] or meta["wb"]:
            walk_line = f"<div style='font-size:10.5px;color:#e5c158;text-align:center;margin-top:4px;'>🎵 Walkouts: <strong>{meta['wa'] or 'TBA'}</strong> vs <strong>{meta['wb'] or 'TBA'}</strong></div>"

        st.markdown(
            f"<div class='fight-card {'fight-card-2x' if is_me else ''}'>"
            f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;'>{role_html}{st_html}</div>"
            f"<div style='display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px;'>"
            f"<div style='background:rgba(185,28,28,0.18);border-left:3px solid #dc2626;border-radius:8px;padding:6px 8px;'>"
            f"<div style='font-size:8.5px;color:#f87171;font-weight:900;'>RED CORNER</div>"
            f"<div style='font-size:13.5px;font-weight:800;color:#fff;'>{b['fighter_a']}</div>"
            f"<div style='font-size:10px;color:#cbd5e1;'>{r_info}</div></div>"
            f"<div style='font-size:11px;font-weight:900;color:#e5c158;'>VS</div>"
            f"<div style='background:rgba(29,78,216,0.18);border-right:3px solid #2563eb;border-radius:8px;padding:6px 8px;text-align:right;'>"
            f"<div style='font-size:8.5px;color:#60a5fa;font-weight:900;'>BLUE CORNER</div>"
            f"<div style='font-size:13.5px;font-weight:800;color:#fff;'>{b['fighter_b']}</div>"
            f"<div style='font-size:10px;color:#cbd5e1;'>{b_info}</div></div></div>"
            f"<div style='font-size:10.5px;color:#94a3b8;text-align:center;margin-top:5px;'>{clean_title_text(b.get('weight_class'))}</div>"
            f"{walk_line}</div>",
            unsafe_allow_html=True,
        )

        rc = cheers_map.get((b["id"], "R"), 0)
        bc = cheers_map.get((b["id"], "B"), 0)
        bv = botn_map.get(b["id"], 0)
        vpct = round((bv / tot_botn) * 100) if sum(botn_map.values()) > 0 else 0
        c1, c2, c3 = st.columns([1, 1, 1.35])
        if c1.button(f"👏 Red ({rc})", key=f"ch_r_{b['id']}", use_container_width=True) and supabase and card_lg:
            prefix = f"CHEER:{b['id']}:R:"
            cleaned = [t for t in toks if not t.startswith(prefix)]
            cleaned.append(f"{prefix}{rc + 1}")
            supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", card_lg).execute()
            clear_db_cache()
            st.rerun()
        if c2.button(f"👏 Blue ({bc})", key=f"ch_b_{b['id']}", use_container_width=True) and supabase and card_lg:
            prefix = f"CHEER:{b['id']}:B:"
            cleaned = [t for t in toks if not t.startswith(prefix)]
            cleaned.append(f"{prefix}{bc + 1}")
            supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", card_lg).execute()
            clear_db_cache()
            st.rerun()
        if c3.button(f"{'✅ ' if voted_bout == b['id'] else '🏆 '}Bout of Night ({vpct}%)", key=f"bn_{b['id']}", use_container_width=True) and supabase and card_lg:
            if voted_bout != b["id"]:
                prefix = f"BOTN:{b['id']}:"
                cleaned = [t for t in toks if not t.startswith(prefix)]
                cleaned.append(f"{prefix}{bv + 1}")
                supabase.table("leagues").update({"members": "|".join(cleaned)}).eq("league_name", card_lg).execute()
                st.session_state[f"botn_voted_{card_lg}"] = b["id"]
                clear_db_cache()
                st.rerun()

    if all_sp:
        for sp in all_sp:
            st.markdown(render_sponsor_bar_html(sp), unsafe_allow_html=True)
    if hof:
        st.info(f"🏛️ **Club Notice:** {hof}")
    if st.button("🔄 Refresh Live Results", use_container_width=True):
        clear_db_cache()
        st.rerun()
    render_footer()
    st.stop()

# ==============================================================================
# 3. MAIN APP: PRO PREDICTOR & RINGSIDE SHOW CONTROL
# ==============================================================================
qp_league = _qp_str("league", "").upper()
qp_code = _qp_str("code", "").upper()
qp_host = _qp_str("host", "")
qp_key = _qp_str("key", "")

if qp_league and qp_host and qp_key and not st.session_state.get("active_user"):
    if verify_user_pin(qp_host, qp_key, all_leagues):
        st.session_state["active_user"] = qp_host
        st.session_state["active_league"] = qp_league

active_user = st.session_state.get("active_user", "")
default_logo = get_default_brand_logo_b64()

st.markdown(
    f"<div class='hero-banner' style='display:flex;align-items:center;gap:12px;'>"
    f"<img src='data:image/png;base64,{default_logo}' style='height:52px;width:52px;border-radius:12px;border:1.5px solid #d4af37;background:#090c12;padding:2px;'/>"
    f"<div style='min-width:0;flex:1;'>"
    f"<div style='font-size:10px;font-weight:900;color:#e5c158;letter-spacing:0.7px;'>100% FREE SKILL-BASED BOXING PREDICTOR & LIVE FIGHT CARDS</div>"
    f"<div style='font-size:21px;font-weight:900;color:#fff;line-height:1.15;'>🥊 FINAL BELL BOXING</div>"
    f"</div></div>",
    unsafe_allow_html=True,
)

if not active_user:
    render_concierge_setup_box(all_leagues, key_prefix="top", show_banner=True)

if not active_user:
    with st.expander("🔑 Sign In or Create Free Predictor Account (Save Picks & Join Leagues)", expanded=bool(qp_league or qp_code)):
        auth_mode = st.segmented_control("Account:", ["Sign In", "Create Free Account"], default="Create Free Account" if qp_code else "Sign In", label_visibility="collapsed") or "Sign In"
        with st.form("auth_form"):
            ac1, ac2 = st.columns(2)
            u_in = ac1.text_input("Fighter Nickname *", placeholder="e.g. RingsideKing").strip()
            p_in = ac2.text_input("4+ Digit PIN *", type="password", placeholder="••••").strip()
            e_in = ""
            if auth_mode == "Create Free Account":
                e_in = st.text_input("Recovery Email (Optional — for PIN resets)", placeholder="e.g. you@example.com").strip()
            if st.form_submit_button("🥊 Enter Arena" if auth_mode == "Sign In" else "✅ Create Account & Enter", type="primary", use_container_width=True):
                if len(u_in) < 2 or len(p_in) < 4:
                    st.error("⚠️ Enter a nickname (2+ chars) and a PIN (4+ chars).")
                elif auth_mode == "Sign In":
                    if verify_user_pin(u_in, p_in, all_leagues):
                        st.session_state["active_user"] = u_in
                        if qp_league:
                            st.session_state["active_league"] = qp_league
                        st.rerun()
                    else:
                        st.error("❌ Incorrect nickname or PIN.")
                else:
                    existing_users = {p.get("username", "").lower() for p in all_picks}
                    for lg in all_leagues.values():
                        if lg.get("creator_username"):
                            existing_users.add(lg["creator_username"].lower())
                        for t in str(lg.get("members") or "").split("|"):
                            if t.startswith("AUTH:") and len(t.split(":")) >= 2:
                                existing_users.add(t.split(":")[1].lower())
                    if u_in.lower() in existing_users:
                        st.error("⚠️ That nickname is already taken — switch to Sign In or pick another.")
                    elif supabase:
                        packed = pack_pin_and_recovery(p_in, e_in)
                        gl_obj = all_leagues.get("GLOBAL", {})
                        raw_m = str(gl_obj.get("members") or "")
                        upd_m = (raw_m + "|" if raw_m else "") + f"AUTH:{u_in}:{packed}"
                        if "GLOBAL" in all_leagues:
                            supabase.table("leagues").update({"members": upd_m}).eq("league_name", "GLOBAL").execute()
                        else:
                            supabase.table("leagues").insert({"league_name": "GLOBAL", "invite_code": "GLOBAL", "creator_username": "SYSTEM", "selected_fights": "", "prize_note": "", "members": upd_m}).execute()
                        clear_db_cache()
                        st.session_state["active_user"] = u_in
                        if qp_league:
                            st.session_state["active_league"] = qp_league
                        st.rerun()
else:
    wins_tot, exact_tot, pts_tot = get_user_record_across_leagues(active_user, all_fights, all_picks)
    p_badges = get_player_badges(wins_tot, exact_tot, pts_tot)
    u1, u2 = st.columns([2.5, 1])
    u1.markdown(
        f"<div style='background:#0f131d;border:1px solid #1e2536;border-radius:10px;padding:7px 11px;font-size:12.5px;'>"
        f"🥊 <strong>{active_user}</strong> • <span style='color:#e5c158;font-weight:800;'>{pts_tot} PTS</span> ({wins_tot}W • {exact_tot} Exact) {p_badges}</div>",
        unsafe_allow_html=True,
    )
    if u2.button("🚪 Sign Out", use_container_width=True):
        st.session_state.pop("active_user", None)
        st.session_state.pop("active_league", None)
        st.rerun()

if active_user and qp_league and qp_code and qp_league in all_leagues and supabase:
    target_lg = all_leagues[qp_league]
    if str(target_lg.get("invite_code") or "").upper() == qp_code:
        raw_m = str(target_lg.get("members") or "")
        if f"MEMBER:{active_user}" not in raw_m and f"AUTH:{active_user}:" not in raw_m:
            upd_m = (raw_m + "|" if raw_m else "") + f"MEMBER:{active_user}"
            supabase.table("leagues").update({"members": upd_m}).eq("league_name", qp_league).execute()
            clear_db_cache()
            st.session_state["active_league"] = qp_league
            st.success(f"🎉 Joined **{qp_league}**!")

user_lgs = get_user_leagues(active_user, all_leagues, all_picks) if active_user else ["GLOBAL"]
if "GLOBAL" not in user_lgs:
    user_lgs = ["GLOBAL"] + user_lgs

cur_lg = st.session_state.get("active_league", qp_league if qp_league in user_lgs else "GLOBAL")
if cur_lg not in user_lgs:
    cur_lg = "GLOBAL"

if len(user_lgs) > 1:
    sel_lg = st.selectbox(
        "Active League / Show:",
        user_lgs,
        index=user_lgs.index(cur_lg),
        format_func=lambda k: "🌍 Main Pro Predictor (GLOBAL)" if k == "GLOBAL" else (
            f"🎛️ {k} (Show Programme & Host Control)" if not (all_leagues.get(k, {}).get("selected_fights") or "").strip() and any((f.get("league_scope") or "").upper() == k for f in all_fights)
            else f"🏆 {k} (Private League)"
        ),
    )
    if sel_lg != cur_lg:
        st.session_state["active_league"] = sel_lg
        cur_lg = sel_lg
        st.rerun()

lg_obj = all_leagues.get(cur_lg, {})
is_host = bool(active_user and cur_lg != "GLOBAL" and str(lg_obj.get("creator_username") or "").strip().lower() == active_user.lower())
is_pure_show = bool(
    cur_lg != "GLOBAL"
    and not (lg_obj.get("selected_fights") or "").strip()
    and (any((f.get("league_scope") or "").upper() == cur_lg for f in all_fights) or is_host)
)
# ==============================================================================
# 4. MAIN NAVIGATION TABS
# ==============================================================================
nav_items = ["🎛️ Ringside Show Control"] if is_pure_show else ["🥊 Fight Card & Picks", "🏆 Standings", "🏟️ Leagues & Clubs"]
if st.session_state.get("is_admin"):
    nav_items.append("⚙️ Admin")

active_tab = st.pills("Navigation:", nav_items, default=nav_items[0], label_visibility="collapsed") or nav_items[0]

# --- VIEW A: RINGSIDE SHOW CONTROL (FOR CLUB SHOW HOSTS) ---
if active_tab == "🎛️ Ringside Show Control":
    render_host_league_manager(cur_lg, active_user, all_fights, all_leagues, all_picks)

# --- VIEW B: FIGHT CARD & PICKS (GLOBAL + PRIVATE PREDICTOR LEAGUES) ---
elif active_tab == "🥊 Fight Card & Picks":
    if cur_lg != "GLOBAL":
        prize, logo_b64, spon, slogo_b64, extra_sp, hof = unpack_league_branding(lg_obj.get("prize_note", ""))
        badge = logo_b64 or get_default_brand_logo_b64()
        st.markdown(
            f"<div style='background:#0f131d;border:1px solid rgba(212,175,55,0.45);border-radius:12px;padding:10px 12px;display:flex;align-items:center;gap:10px;margin-bottom:8px;'>"
            f"<img src='data:image/png;base64,{badge}' style='height:42px;width:42px;border-radius:8px;'/>"
            f"<div><div style='font-size:14px;font-weight:900;color:#fff;'>🏆 {cur_lg}</div>"
            f"<div style='font-size:11.5px;color:#e5c158;'>{prize or 'Private Predictor League'}</div></div></div>",
            unsafe_allow_html=True,
        )
        all_sp = get_all_sponsors(spon, slogo_b64, extra_sp)
        for sp in all_sp:
            st.markdown(render_sponsor_bar_html(sp), unsafe_allow_html=True)

        if is_host:
            roster = get_league_roster(cur_lg, all_leagues, all_picks)
            open_ids = {f["id"] for f in all_fights if f["status"] == "OPEN"}
            picked_users = {p["username"].lower() for p in all_picks if (p.get("league_code") or "").upper() == cur_lg and p["fight_id"] in open_ids}
            unpicked = [r for r in roster if r.lower() not in picked_users]
            render_unpicked_reminder_box(cur_lg, lg_obj.get("invite_code", ""), unpicked)

    if cur_lg == "GLOBAL":
        visible_fights = [f for f in all_fights if (f.get("league_scope") or "GLOBAL").upper() == "GLOBAL"]
    else:
        sel_tokens = [x.strip() for x in (lg_obj.get("selected_fights") or "").split(",") if x.strip()]
        sel_dates = {x.replace("DATE:", "", 1) for x in sel_tokens if x.startswith("DATE:")}
        sel_ids = {x for x in sel_tokens if not x.startswith("DATE:")}
        visible_fights = [
            f for f in all_fights
            if (f.get("league_scope") or "").upper() == cur_lg
            or (
                (f.get("league_scope") or "GLOBAL").upper() == "GLOBAL"
                and (f["id"] in sel_ids or get_tiered_date_bucket(f.get("lock_time"))[0] in sel_dates or not sel_tokens)
            )
        ]

    buckets = {}
    for f in visible_fights:
        bk, bl = get_tiered_date_bucket(f.get("lock_time"))
        buckets[bk] = bl

    if buckets:
        bk_keys = sorted(buckets.keys())
        open_bks = [k for k in bk_keys if any(f["status"] == "OPEN" and get_tiered_date_bucket(f.get("lock_time"))[0] == k for f in visible_fights)]
        def_bk = open_bks[0] if open_bks else bk_keys[-1]
        sel_bk = st.selectbox("Select Fight Night:", bk_keys, index=bk_keys.index(def_bk), format_func=lambda k: buckets[k])
        card_fights = [f for f in visible_fights if get_tiered_date_bucket(f.get("lock_time"))[0] == sel_bk]
    else:
        card_fights = visible_fights

    card_fights = sorted(card_fights, key=lambda x: (0 if is_double_points_fight(x) else 1, str(x.get("lock_time") or "")))

    user_picks_map = {}
    if active_user:
        for p in all_picks:
            if str(p.get("username") or "").strip().lower() == active_user.lower() and (p.get("league_code") or "GLOBAL").upper() == cur_lg:
                user_picks_map[p["fight_id"]] = p

    if not card_fights:
        st.info("No bouts scheduled on this fight card yet. Check back soon!")
    else:
        pending_selections = {}
        for f in card_fights:
            is_2x = is_double_points_fight(f)
            locked = is_fight_locked(f.get("lock_time"), f.get("status"))
            existing_p = user_picks_map.get(f["id"])
            hype = get_hype_label(f)
            cons = get_consensus_summary(f["id"], all_picks)
            oa, ob = get_odds_display(f)

            top_badge = "<span style='background:#7f1d1d;color:#fde68a;border:1px solid #d4af37;border-radius:6px;padding:2px 7px;font-size:10px;font-weight:900;'>🔥 2X MAIN EVENT</span>" if is_2x else f"<span style='font-size:10.5px;font-weight:800;color:#e5c158;'>{hype}</span>"
            if f["status"] == "FINISHED":
                st_lbl = f"<span style='background:#064e3b;color:#a7f3d0;border-radius:6px;padding:2px 7px;font-size:10.5px;font-weight:800;'>✅ {f.get('actual_winner')} ({f.get('actual_method')})</span>"
            elif f["status"] == "CANCELLED":
                st_lbl = "<span style='background:#3f1d1d;color:#fca5a5;border-radius:6px;padding:2px 7px;font-size:10.5px;font-weight:800;'>🚫 VOID</span>"
            elif locked:
                st_lbl = "<span style='background:#78350f;color:#fde68a;border-radius:6px;padding:2px 7px;font-size:10.5px;font-weight:800;'>🔒 LOCKED IN RING</span>"
            else:
                st_lbl = f"<span style='background:#121621;color:#cbd5e1;border:1px solid #262d40;border-radius:6px;padding:2px 7px;font-size:10.5px;font-weight:800;'>⏰ {format_fight_times(f.get('lock_time'))}</span>"

            st.markdown(
                f"<div class='fight-card {'fight-card-2x' if is_2x else ''}'>"
                f"<div style='display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;'>{top_badge}{st_lbl}</div>"
                f"<div style='display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px;'>"
                f"<div style='background:rgba(185,28,28,0.18);border-left:3px solid #dc2626;border-radius:8px;padding:6px 8px;'>"
                f"<div style='font-size:13.5px;font-weight:800;color:#fff;'>{f['fighter_a']}</div>"
                f"<div style='font-size:10.5px;color:#fca5a5;'>{oa}</div></div>"
                f"<div style='font-size:11px;font-weight:900;color:#e5c158;'>VS</div>"
                f"<div style='background:rgba(29,78,216,0.18);border-right:3px solid #2563eb;border-radius:8px;padding:6px 8px;text-align:right;'>"
                f"<div style='font-size:13.5px;font-weight:800;color:#fff;'>{f['fighter_b']}</div>"
                f"<div style='font-size:10.5px;color:#93c5fd;'>{ob}</div></div></div>"
                f"<div style='font-size:10.5px;color:#94a3b8;text-align:center;margin-top:5px;'>{clean_title_text(f.get('weight_class'))} • {cons}</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

            if not locked:
                def_w = existing_p["pick_winner"] if existing_p else f["fighter_a"]
                def_m = existing_p["pick_method"] if existing_p else "KO/TKO"
                def_r = existing_p["pick_round"] if (existing_p and existing_p.get("pick_round")) else 6
                pc1, pc2 = st.columns(2)
                w_pick = pc1.selectbox("Winner:", [f["fighter_a"], f["fighter_b"], "Draw"], index=[f["fighter_a"], f["fighter_b"], "Draw"].index(def_w) if def_w in [f["fighter_a"], f["fighter_b"], "Draw"] else 0, key=f"pw_{cur_lg}_{f['id']}", label_visibility="collapsed")
                m_pick = pc2.selectbox("Method:", ["KO/TKO", "Decision", "Draw"], index=["KO/TKO", "Decision", "Draw"].index(def_m) if def_m in ["KO/TKO", "Decision", "Draw"] else 0, key=f"pm_{cur_lg}_{f['id']}", label_visibility="collapsed")
                r_pick = None
                if m_pick == "KO/TKO":
                    r_opts = [2, 4, 6, 8, 10, 12]
                    r_pick = st.segmented_control("Stoppage Window:", r_opts, default=def_r if def_r in r_opts else 4, format_func=format_round_group_label, key=f"pr_{cur_lg}_{f['id']}", label_visibility="collapsed") or 4
                pending_selections[f["id"]] = {"fight_id": f["id"], "pick_winner": w_pick, "pick_method": m_pick, "pick_round": r_pick}
            elif existing_p:
                pts_earned, is_ex = calculate_pick_points(existing_p, f) if f["status"] == "FINISHED" else (0, False)
                r_tag = f" ({format_round_group_label(existing_p['pick_round'])})" if existing_p.get("pick_method") == "KO/TKO" and existing_p.get("pick_round") else ""
                res_badge = f" • **+{pts_earned} PTS** {'🎯 EXACT!' if is_ex else ''}" if f["status"] == "FINISHED" else ""
                st.caption(f"🔒 Your Pick: **{existing_p['pick_winner']}** ({existing_p.get('pick_method', '')}{r_tag}){res_badge}")

        if pending_selections:
            if not active_user:
                st.info("🔑 **Sign in or create a free account above** to lock in your picks & climb the leaderboard!")
            elif st.button(f"🔒 Lock In {len(pending_selections)} Pick(s) for {cur_lg}", type="primary", use_container_width=True) and supabase:
                saved_rows = []
                for fid, sel in pending_selections.items():
                    supabase.table("picks").delete().eq("fight_id", fid).ilike("username", active_user).eq("league_code", cur_lg).execute()
                    row = {"fight_id": fid, "username": active_user, "league_code": cur_lg, "pick_winner": sel["pick_winner"], "pick_method": sel["pick_method"], "pick_round": sel["pick_round"]}
                    supabase.table("picks").insert(row).execute()
                    saved_rows.append(row)
                clear_db_cache()
                show_confirmation_modal(active_user, cur_lg, saved_rows, {f["id"]: f for f in card_fights}, lg_obj.get("invite_code", ""))

    if cur_lg != "GLOBAL":
        render_ringside_corner(cur_lg, all_leagues, active_user)

# --- VIEW C: STANDINGS & PODIUM RECAP ---
elif active_tab == "🏆 Standings":
    roster = get_league_roster(cur_lg, all_leagues, all_picks) if cur_lg != "GLOBAL" else None
    df_lb = compute_standings(all_fights, all_picks, league_filter=cur_lg, roster_names=roster)
    if df_lb.empty:
        st.info("No standings recorded yet — lock in picks on the Fight Card tab!")
    else:
        df_lb.insert(0, "Rank", [f"#{i + 1}" for i in range(len(df_lb))])
        st.dataframe(df_lb, use_container_width=True, hide_index=True)
        prize, logo_b64, spon, slogo_b64, extra_sp, _ = unpack_league_branding(lg_obj.get("prize_note", ""))
        recap_png = generate_podium_recap_png_bytes(cur_lg, "All-Time Standings", df_lb.drop(columns=["Rank"]), len(df_lb), logo_b64, spon, slogo_b64, extra_sp)
        st.download_button("📸 Download Podium Standings Card (.png)", recap_png, f"{cur_lg.lower()}-podium.png", "image/png", use_container_width=True)

# --- VIEW D: PRIVATE LEAGUES & CLUB SHOW PACKS ---
elif active_tab == "🏟️ Leagues & Clubs":
    st.markdown("### 🏆 Join or Create a Private Predictor League")
    with st.expander("➕ Join an Existing Private League", expanded=True):
        with st.form("join_lg_form"):
            jc1, jc2 = st.columns(2)
            j_lg = jc1.text_input("League Code *", value=qp_league).strip().upper()
            j_cd = jc2.text_input("Invite Code *", value=qp_code).strip().upper()
            if st.form_submit_button("🤝 Join League", type="primary", use_container_width=True):
                if not active_user:
                    st.error("⚠️ Sign in or create a free account at the top first.")
                elif j_lg in all_leagues and str(all_leagues[j_lg].get("invite_code") or "").upper() == j_cd and supabase:
                    raw_m = str(all_leagues[j_lg].get("members") or "")
                    if f"MEMBER:{active_user}" not in raw_m:
                        supabase.table("leagues").update({"members": (raw_m + "|" if raw_m else "") + f"MEMBER:{active_user}"}).eq("league_name", j_lg).execute()
                        clear_db_cache()
                        st.session_state["active_league"] = j_lg
                        st.rerun()
                else:
                    st.error("❌ Invalid League Code or Invite Code.")

    with st.expander("🆕 Create Your Own Private Predictor League", expanded=False):
        with st.form("create_lg_form"):
            nl_name = re.sub(r"[^A-Z0-9_]", "", st.text_input("New League Code * (e.g. ESSEXBOYS)").strip().upper())[:16]
            nl_prize = st.text_input("League Tagline / Prize Note (Optional)", placeholder="e.g. Winner gets a pint!").strip()[:80]
            if st.form_submit_button("🚀 Create Private League", type="primary", use_container_width=True):
                if not active_user:
                    st.error("⚠️ Sign in or create a free account at the top first.")
                elif not nl_name or "GLOBAL" in nl_name or nl_name in all_leagues:
                    st.error("⚠️ Choose a unique league code.")
                elif supabase:
                    ic = generate_invite_code()
                    supabase.table("leagues").insert({"league_name": nl_name, "invite_code": ic, "creator_username": active_user, "selected_fights": "", "prize_note": pack_league_branding(nl_prize), "members": f"MEMBER:{active_user}"}).execute()
                    clear_db_cache()
                    st.session_state["active_league"] = nl_name
                    st.rerun()

    if cur_lg != "GLOBAL":
        st.divider()
        prize, logo_b64, spon, slogo_b64, extra_sp, _ = unpack_league_branding(lg_obj.get("prize_note", ""))
        render_local_invite_kit(cur_lg, lg_obj.get("invite_code", ""), key_suffix="lg_tab", prize_note=prize, logo_b64=logo_b64, spon_txt=spon, slogo_b64=slogo_b64, extra_sponsors=extra_sp, is_show=False)

    st.divider()
    render_concierge_setup_box(all_leagues, key_prefix="clubs_tab", show_banner=True)

# --- VIEW E: MASTER ADMIN PANEL ---
elif active_tab == "⚙️ Admin" and st.session_state.get("is_admin"):
    render_full_admin_panel(all_fights, all_leagues, all_picks)

render_footer()
with st.expander("🔐 Admin Access", expanded=False):
    if st.session_state.get("is_admin"):
        if st.button("🔒 Lock Admin Panel", use_container_width=True):
            st.session_state["is_admin"] = False
            st.rerun()
    else:
        with st.form("admin_unlock_f"):
            adm_pw = st.text_input("Admin Password:", type="password").strip()
            if st.form_submit_button("Unlock", use_container_width=True):
                if adm_pw and adm_pw == get_admin_password():
                    st.session_state["is_admin"] = True
                    st.rerun()
                else:
                    st.error("❌ Invalid admin password.")
