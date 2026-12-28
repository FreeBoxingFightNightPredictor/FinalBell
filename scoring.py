import os
import re
import json
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
import streamlit as st

ROUND_GROUP_MAP = {
    2: "Early (Rds 1–4)",
    6: "Mid (Rds 5–8)",
    10: "Late (Rds 9–12)",
}
ROUND_GROUP_PILLS = ["⚡ Early (1–4)", "🔥 Mid (5–8)", "🏁 Late (9–12)"]


def round_num_to_group_code(rnd_val):
    if rnd_val is None or str(rnd_val).strip() == "":
        return None
    try:
        r = int(float(rnd_val))
    except Exception:
        return None
    if r <= 4:
        return 2
    if r <= 8:
        return 6
    return 10


def format_round_group_label(rnd_val):
    gc = round_num_to_group_code(rnd_val)
    return ROUND_GROUP_MAP.get(gc, "")


def is_double_points_fight(fight_obj):
    if not isinstance(fight_obj, dict):
        return False
    blob = f"{fight_obj.get('weight_class') or ''} {fight_obj.get('title_info') or ''} {fight_obj.get('event_name') or ''}".upper()
    return "[2X]" in blob or "MAIN EVENT" in blob


def clean_title_text(raw_title):
    s = re.sub(r"\[2X\]", "", str(raw_title or ""), flags=re.IGNORECASE).strip()
    return s[:42]


def _parse_iso_dt(dt_str):
    if not dt_str:
        return None
    try:
        s = str(dt_str).strip().replace(" ", "T").replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def is_locked(lock_time_str):
    dt = _parse_iso_dt(lock_time_str)
    if not dt:
        return False
    return datetime.now(timezone.utc) >= dt


def format_fight_times(lock_time_str):
    dt = _parse_iso_dt(lock_time_str)
    if not dt:
        return "TBD"
    uk = dt.astimezone(ZoneInfo("Europe/London"))
    et = dt.astimezone(ZoneInfo("America/New_York"))
    return f"{uk.strftime('%a %d %b • %H:%M')} UK ({et.strftime('%I:%M%p').lstrip('0')} ET)"


def get_tiered_date_bucket(iso_utc_str):
    try:
        dt_uk = datetime.fromisoformat(str(iso_utc_str).replace(" ", "T").replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/London"))
        now_uk = datetime.now(ZoneInfo("Europe/London"))
        days_diff = (dt_uk.date() - now_uk.date()).days
        if days_diff < 0:
            return "ARCHIVE", "🗄️ Past Cards"
        if days_diff <= 14:
            return dt_uk.strftime("%Y-%m-%d"), f"🥊 {dt_uk.strftime('%a %d %b')}"
        return dt_uk.strftime("%Y-%m"), f"🗓️ {dt_uk.strftime('%b %Y')}"
    except Exception:
        return "9999-12-31", "🗓️ TBC"


def get_countdown_badge(lock_time_str, status="OPEN"):
    st_up = str(status or "OPEN").upper()
    if st_up == "FINISHED":
        return "<span class='badge-pill' style='background:#064e3b;color:#a7f3d0;border:1px solid #10b981;'>✅ FINAL</span>"
    if st_up == "CANCELLED":
        return "<span class='badge-pill' style='background:#1f2937;color:#9ca3af;border:1px solid #4b5563;'>🚫 VOID</span>"
    dt = _parse_iso_dt(lock_time_str)
    if not dt:
        return "<span class='badge-pill' style='background:#1e293b;color:#cbd5e1;'>⏳ OPEN</span>"
    diff = (dt - datetime.now(timezone.utc)).total_seconds()
    if diff <= 0:
        return "<span class='badge-pill' style='background:#7f1d1d;color:#fecaca;border:1px solid #ef4444;'>🔒 LOCKED</span>"
    hrs = int(diff // 3600)
    mins = int((diff % 3600) // 60)
    if hrs >= 48:
        lbl = f"⏳ {hrs // 24}d {hrs % 24}h"
    elif hrs >= 1:
        lbl = f"⏳ {hrs}h {mins}m"
    else:
        lbl = f"🔥 {max(1, mins)}m left"
    return f"<span class='badge-pill' style='background:#172554;color:#93c5fd;border:1px solid #2563eb;'>{lbl}</span>"


def calculate_fight_points(pick_row, fight_obj):
    if not pick_row or not fight_obj:
        return 0, False
    if str(fight_obj.get("status") or "").upper() != "FINISHED":
        return 0, False
    pw = str(pick_row.get("pick_winner") or "").strip()
    aw = str(fight_obj.get("actual_winner") or "").strip()
    if not pw or not aw or pw.lower() != aw.lower():
        return 0, False

    pts = 5
    exact = False
    pm = str(pick_row.get("pick_method") or "").strip().upper()
    am = str(fight_obj.get("actual_method") or "").strip().upper()

    if pw.lower() == "draw" and aw.lower() == "draw":
        pts += 3
        exact = True
    elif pm and am and pm == am:
        pts += 3
        if pm == "DECISION":
            exact = True
        elif pm == "KO/TKO":
            pg = round_num_to_group_code(pick_row.get("pick_round"))
            ag = round_num_to_group_code(fight_obj.get("actual_round"))
            if pg is not None and ag is not None and pg == ag:
                pts += 5
                exact = True

    if is_double_points_fight(fight_obj):
        pts *= 2
    return pts, exact


def compute_player_summary(user_rows, fight_lookup):
    pts_total, exact_cnt, wins_cnt, scored_cnt, streak = 0, 0, 0, 0, 0
    ordered = sorted(user_rows, key=lambda r: str((fight_lookup.get(r["fight_id"]) or {}).get("lock_time") or ""))
    for p in ordered:
        f = fight_lookup.get(p["fight_id"])
        if not f or str(f.get("status") or "").upper() != "FINISHED":
            continue
        scored_cnt += 1
        pts, ex = calculate_fight_points(p, f)
        pts_total += pts
        if pts > 0:
            wins_cnt += 1
            exact_cnt += 1 if ex else 0
            streak += 1
        else:
            streak = 0
    acc = round((wins_cnt / scored_cnt) * 100) if scored_cnt else 0
    return {"pts": pts_total, "exact": exact_cnt, "wins": wins_cnt, "scored": scored_cnt, "acc": acc, "streak": streak}


def render_crowd_bar(fight_obj, all_picks):
    fid = fight_obj.get("id")
    fp = [p for p in all_picks if p.get("fight_id") == fid]
    if not fp:
        return
    tot = len(fp)
    fa, fb = fight_obj.get("fighter_a", ""), fight_obj.get("fighter_b", "")
    ca = sum(1 for p in fp if p.get("pick_winner") == fa)
    cb = sum(1 for p in fp if p.get("pick_winner") == fb)
    pa = round((ca / tot) * 100)
    pb = round((cb / tot) * 100)
    pd_pct = max(0, 100 - pa - pb)
    st.markdown(
        f"<div style='margin:3px 0 6px 0;'>"
        f"<div style='display:flex;justify-content:space-between;font-size:10px;color:#94a3b8;font-weight:700;margin-bottom:2px;'>"
        f"<span>🟥 {pa}%</span><span>👥 {tot} Pick{'s' if tot != 1 else ''}{f' • 🤝 {pd_pct}%' if pd_pct else ''}</span><span>{pb}% 🟦</span>"
        f"</div>"
        f"<div style='display:flex;height:5px;border-radius:99px;overflow:hidden;background:#1e293b;'>"
        f"<div style='width:{pa}%;background:#dc2626;'></div>"
        f"<div style='width:{pd_pct}%;background:#64748b;'></div>"
        f"<div style='width:{pb}%;background:#2563eb;'></div>"
        f"</div></div>",
        unsafe_allow_html=True,
    )


def _parse_db_odds_pair(oa_str, ob_str):
    try:
        ma = re.search(r"(\d+(?:\.\d+)?)", str(oa_str or ""))
        mb = re.search(r"(\d+(?:\.\d+)?)", str(ob_str or ""))
        if not (ma and mb):
            return None
        pa, pb = float(ma.group(1)), float(mb.group(1))
        if pa <= 1.0 or pb <= 1.0:
            return None
        imp_a = round((1.0 / pa) / ((1.0 / pa) + (1.0 / pb)) * 100)
        return (pa, pb, imp_a, 100 - imp_a)
    except Exception:
        return None


def _save_persistent_odds_cache(_supabase_client, odds_map):
    if not (_supabase_client and odds_map):
        return
    try:
        ts_uk = datetime.now(ZoneInfo("Europe/London")).strftime("%d %b %H:%M")
        blob = "ODDSCACHE:" + json.dumps({"ts": ts_uk, "map": {k: list(v) for k, v in odds_map.items()}}, separators=(",", ":"))
        existing = _supabase_client.table("leagues").select("league_name").eq("league_name", "ODDS_CACHE").execute().data or []
        if existing:
            _supabase_client.table("leagues").update({"prize_note": blob, "members": f"UPDATED:{ts_uk}"}).eq("league_name", "ODDS_CACHE").execute()
        else:
            _supabase_client.table("leagues").insert({
                "league_name": "ODDS_CACHE",
                "invite_code": "CACHE",
                "creator_username": "SYSTEM",
                "selected_fights": "",
                "prize_note": blob,
                "members": f"UPDATED:{ts_uk}",
            }).execute()
    except Exception:
        pass


def _load_persistent_odds_cache(_supabase_client, fight_rows=None):
    cached_map = {}
    cached_ts = ""
    if _supabase_client:
        try:
            res = _supabase_client.table("leagues").select("prize_note").eq("league_name", "ODDS_CACHE").execute().data or []
            if res:
                raw = str(res[0].get("prize_note") or "")
                if raw.startswith("ODDSCACHE:"):
                    data = json.loads(raw[len("ODDSCACHE:"):])
                    cached_ts = str(data.get("ts") or "")
                    for k, v in (data.get("map") or {}).items():
                        if isinstance(v, list) and len(v) == 4:
                            cached_map[k] = (float(v[0]), float(v[1]), int(v[2]), int(v[3]))
        except Exception:
            pass
    for r in (fight_rows or []):
        fa = str(r.get("fighter_a") or "").strip().lower()
        fb = str(r.get("fighter_b") or "").strip().lower()
        if fa and fb and f"{fa}|{fb}" not in cached_map:
            parsed = _parse_db_odds_pair(r.get("odds_a"), r.get("odds_b"))
            if parsed:
                pa, pb, imp_a, imp_b = parsed
                cached_map[f"{fa}|{fb}"] = (pa, pb, imp_a, imp_b)
                cached_map[f"{fb}|{fa}"] = (pb, pa, imp_b, imp_a)
    return cached_map, cached_ts


@st.cache_data(ttl=7200, show_spinner=False)
def fetch_live_boxing_odds_and_sync(_supabase_client=None):
    odds_map = {}
    added_cnt = 0
    existing_pairs = set()
    fight_rows = []
    if _supabase_client:
        try:
            fight_rows = _supabase_client.table("fights").select("id,fighter_a,fighter_b,odds_a,odds_b,status").execute().data or []
            for r in fight_rows:
                a, b = str(r.get("fighter_a") or "").strip().lower(), str(r.get("fighter_b") or "").strip().lower()
                existing_pairs.update({f"{a}|{b}", f"{b}|{a}"})
        except Exception:
            pass

    new_rows = []
    base_ts = int(datetime.now(timezone.utc).timestamp())

    try:
        espn_h = "site.api.espn." + "com"
        now_utc = datetime.now(timezone.utc)
        for wk in range(6):
            s_dt = now_utc + timedelta(days=wk * 7)
            e_dt = s_dt + timedelta(days=7)
            eu = f"https://{espn_h}/apis/site/v2/sports/boxing/scoreboard?dates={s_dt.strftime('%Y%m%d')}-{e_dt.strftime('%Y%m%d')}&limit=100"
            with urllib.request.urlopen(urllib.request.Request(eu, headers={"User-Agent": "Mozilla/5.0"}), timeout=8) as eresp:
                edata = json.loads(eresp.read().decode("utf-8"))
            for ev in (edata.get("events") or []):
                ev_title = (ev.get("shortName") or ev.get("name") or "Pro Fight Night").strip()
                for comp in (ev.get("competitions") or []):
                    st_nm = ((comp.get("status") or {}).get("type") or {}).get("name", "")
                    if "FINAL" in st_nm.upper():
                        continue
                    comps = comp.get("competitors") or []
                    if len(comps) >= 2:
                        fa = (comps[0].get("athlete", {}).get("displayName") or "").strip()
                        fb = (comps[1].get("athlete", {}).get("displayName") or "").strip()
                        dt_s = (comp.get("date") or ev.get("date") or "").strip()
                        wc = ((comp.get("notes") or [{}])[0].get("headline") or "").strip()
                        if fa and fb and dt_s and f"{fa.lower()}|{fb.lower()}" not in existing_pairs:
                            new_rows.append({"id": f"espn_{base_ts}_{len(new_rows)}", "event_name": ev_title, "fighter_a": fa, "fighter_b": fb, "weight_class": wc, "lock_time": dt_s, "status": "OPEN", "league_scope": "GLOBAL"})
                            existing_pairs.update({f"{fa.lower()}|{fb.lower()}", f"{fb.lower()}|{fa.lower()}"})
    except Exception:
        pass

    api_key = str(st.secrets.get("ODDS_API_KEY", os.environ.get("ODDS_API_KEY", ""))).strip()
    live_ok = False
    err_msg = ""
    if api_key:
        try:
            host = "api.the-odds-api." + "com"
            u = f"https://{host}/v4/sports/boxing_boxing/odds/?apiKey={api_key}&regions=uk&markets=h2h&oddsFormat=decimal"
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10) as resp:
                rem = resp.headers.get("x-requests-remaining", "?")
                events = json.loads(resp.read().decode("utf-8"))
            live_ok = True
            for idx, ev in enumerate(events):
                h_raw, a_raw = (ev.get("home_team") or "").strip(), (ev.get("away_team") or "").strip()
                h_team, a_team = h_raw.lower(), a_raw.lower()
                commence, ev_title = (ev.get("commence_time") or "").strip(), (ev.get("sport_title") or "Pro Fight Night").strip()
                bms = ev.get("bookmakers") or []
                if bms:
                    by_key = {b.get("key"): b for b in bms}
                    pref = next((by_key[k] for k in ["bet365", "williamhill", "ladbrokes_uk", "coral", "paddypower", "skybet", "unibet_uk"] if k in by_key), bms[0])
                    outcomes = ((pref.get("markets") or [{}])[0].get("outcomes") or [])
                    prices = {o.get("name", "").strip().lower(): float(o.get("price", 0)) for o in outcomes if o.get("price")}
                    pa, pb = prices.get(h_team, 0.0), prices.get(a_team, 0.0)
                    if pa > 1.0 and pb > 1.0:
                        imp_a = round((1.0 / pa) / ((1.0 / pa) + (1.0 / pb)) * 100)
                        imp_b = 100 - imp_a
                        odds_map[f"{h_team}|{a_team}"] = (pa, pb, imp_a, imp_b)
                        odds_map[f"{a_team}|{h_team}"] = (pb, pa, imp_b, imp_a)
                if _supabase_client and h_raw and a_raw and commence and f"{h_team}|{a_team}" not in existing_pairs:
                    new_rows.append({"id": f"odds_{base_ts}_{idx}", "event_name": ev_title, "fighter_a": h_raw, "fighter_b": a_raw, "weight_class": "", "lock_time": commence, "status": "OPEN", "league_scope": "GLOBAL"})
                    existing_pairs.update({f"{h_team}|{a_team}", f"{a_team}|{h_team}"})
            if odds_map:
                _save_persistent_odds_cache(_supabase_client, odds_map)
            st.session_state["odds_api_diag"] = {"ok": True, "events": len(events), "rem": rem, "err": ""}
        except urllib.error.HTTPError as he:
            err_msg = f"HTTP {he.code} (Monthly quota reached)" if he.code in (401, 429) else f"HTTP {he.code}: {he.reason}"
        except Exception as e:
            err_msg = str(e)[:90]

    if not live_ok or not odds_map:
        cached_map, cached_ts = _load_persistent_odds_cache(_supabase_client, fight_rows)
        for k, v in cached_map.items():
            odds_map.setdefault(k, v)
        if not live_ok and api_key:
            bouts_cnt = len(odds_map) // 2
            cache_note = f" • Serving {bouts_cnt} cached bout(s){f' from {cached_ts}' if cached_ts else ''}" if bouts_cnt else ""
            st.session_state["odds_api_diag"] = {"ok": False, "events": bouts_cnt, "rem": "0", "err": f"{err_msg}{cache_note}"}

    if _supabase_client and new_rows:
        try:
            _supabase_client.table("fights").insert(new_rows).execute()
            added_cnt = len(new_rows)
        except Exception:
            pass
    return odds_map, added_cnt


_UK_FRACS = [
    (0.10, "1/10"), (0.125, "1/8"), (0.143, "1/7"), (0.167, "1/6"), (0.20, "1/5"),
    (0.222, "2/9"), (0.25, "1/4"), (0.286, "2/7"), (0.30, "3/10"), (0.333, "1/3"),
    (0.364, "4/11"), (0.40, "2/5"), (0.444, "4/9"), (0.50, "1/2"), (0.533, "8/15"),
    (0.571, "4/7"), (0.615, "8/13"), (0.667, "4/6"), (0.727, "8/11"), (0.80, "4/5"),
    (0.833, "5/6"), (0.909, "10/11"), (1.00, "EVS"), (1.10, "11/10"), (1.20, "6/5"),
    (1.25, "5/4"), (1.375, "11/8"), (1.50, "6/4"), (1.625, "13/8"), (1.75, "7/4"),
    (1.875, "15/8"), (2.00, "2/1"), (2.25, "9/4"), (2.50, "5/2"), (2.75, "11/4"),
    (3.00, "3/1"), (3.333, "10/3"), (3.50, "7/2"), (4.00, "4/1"), (4.50, "9/2"),
    (5.00, "5/1"), (5.50, "11/2"), (6.00, "6/1"), (6.50, "13/2"), (7.00, "7/1"),
    (7.50, "15/2"), (8.00, "8/1"), (9.00, "9/1"), (10.0, "10/1"), (11.0, "11/1"),
    (12.0, "12/1"), (14.0, "14/1"), (16.0, "16/1"), (20.0, "20/1"), (25.0, "25/1"),
]


def _dec_to_frac(dec_val):
    try:
        v = float(dec_val) - 1.0
        if v <= 0.02:
            return "1/50"
        if v > 25.0:
            return f"{round(v)}/1"
        return min(_UK_FRACS, key=lambda x: abs(x[0] - v))[1]
    except Exception:
        return ""


def get_split_fighter_odds(fighter_a, fighter_b, odds_map):
    if not odds_map:
        return "", ""
    fa, fb = str(fighter_a or "").strip().lower(), str(fighter_b or "").strip().lower()
    hit = odds_map.get(f"{fa}|{fb}")
    if not hit:
        la, lb = fa.split()[-1] if fa else "", fb.split()[-1] if fb else ""
        for k, v in odds_map.items():
            ka, kb = k.split("|", 1)
            if la and lb and la in ka and lb in kb:
                hit = v
                break
    if not hit:
        return "", ""
    pa, pb, imp_a, imp_b = hit
    fa_frac, fb_frac = _dec_to_frac(pa), _dec_to_frac(pb)
    red_sub = f"<div style='font-size:11px;font-weight:700;color:#fca5a5;margin-top:3px;'>📊 {fa_frac} ({pa:.2f} • {imp_a}%)</div>"
    blue_sub = f"<div style='font-size:11px;font-weight:700;color:#93c5fd;margin-top:3px;'>📊 {fb_frac} ({pb:.2f} • {imp_b}%)</div>"
    return red_sub, blue_sub
