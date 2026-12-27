import io
import os
import re
import json
import base64
import html
import urllib.parse
import streamlit as st
from PIL import Image, ImageDraw, ImageFont

try:
    import qrcode
except Exception:
    qrcode = None


def _load_font(size, bold=False):
    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
            "arialbd.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "arial.ttf",
        ]
    )
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                pass
    return ImageFont.load_default()


def _round_paste(base_img, overlay_rgba, xy, radius=14):
    w, h = overlay_rgba.size
    mask = Image.new("L", (w, h), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([0, 0, w, h], radius=radius, fill=255)
    base_img.paste(overlay_rgba, xy, mask)


@st.cache_data(show_spinner=False)
def get_default_brand_logo_b64():
    W = 240
    img = Image.new("RGBA", (W, W), (11, 15, 25, 255))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([6, 6, W - 6, W - 6], radius=44, fill=(14, 19, 32, 255), outline=(212, 175, 55, 255), width=7)
    draw.rounded_rectangle([18, 18, W - 18, W - 18], radius=34, outline=(180, 140, 45, 160), width=2)

    # Ring ropes
    for ry in (62, 86, 110):
        draw.line([(36, ry), (W - 36, ry)], fill=(212, 175, 55, 170), width=3)

    # Stylized championship bell & crown emblem
    draw.pieslice([76, 48, 164, 128], start=180, end=360, fill=(229, 193, 88, 255))
    draw.rectangle([76, 86, 164, 118], fill=(229, 193, 88, 255))
    draw.rounded_rectangle([68, 112, 172, 126], radius=6, fill=(248, 224, 142, 255))
    draw.ellipse([110, 122, 130, 138], fill=(180, 135, 35, 255))

    f_main = _load_font(34, bold=True)
    f_sub = _load_font(22, bold=True)
    draw.text((42, 144), "FINAL", fill=(255, 255, 255, 255), font=f_main)
    draw.text((64, 180), "BELL", fill=(229, 193, 88, 255), font=f_sub)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("utf-8")


def encode_logo_to_b64(uploaded_file, max_px=260):
    if uploaded_file is None:
        return ""
    try:
        uploaded_file.seek(0)
        im = Image.open(uploaded_file).convert("RGBA")
        im.thumbnail((max_px, max_px), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception:
        return ""


def pack_league_branding(prize="", logo_b64="", spon_txt="", slogo_b64="", extra_sponsors=None, hof_txt=""):
    payload = {
        "p": str(prize or "").strip(),
        "l": str(logo_b64 or "").strip(),
        "s": str(spon_txt or "").strip(),
        "sl": str(slogo_b64 or "").strip(),
        "es": extra_sponsors if isinstance(extra_sponsors, list) else [],
        "h": str(hof_txt or "").strip(),
    }
    if not any([payload["p"], payload["l"], payload["s"], payload["sl"], payload["es"], payload["h"]]):
        return ""
    return "BRANDJSON:" + json.dumps(payload, separators=(",", ":"))


def unpack_league_branding(raw_val):
    s = str(raw_val or "").strip()
    if not s:
        return "", "", "", "", [], ""
    if s.startswith("BRANDJSON:"):
        try:
            d = json.loads(s[len("BRANDJSON:"):])
            return (
                str(d.get("p") or ""),
                str(d.get("l") or ""),
                str(d.get("s") or ""),
                str(d.get("sl") or ""),
                d.get("es") if isinstance(d.get("es"), list) else [],
                str(d.get("h") or ""),
            )
        except Exception:
            return s, "", "", "", [], ""
    return s, "", "", "", [], ""


def get_all_sponsors(spon_txt="", slogo_b64="", extra_sponsors=None):
    out = []
    if str(spon_txt or "").strip() or str(slogo_b64 or "").strip():
        out.append({"text": str(spon_txt or "").strip(), "logo": str(slogo_b64 or "").strip(), "url": ""})
    if isinstance(extra_sponsors, list):
        for item in extra_sponsors:
            if isinstance(item, dict) and (item.get("text") or item.get("logo")):
                out.append({
                    "text": str(item.get("text") or "").strip(),
                    "logo": str(item.get("logo") or "").strip(),
                    "url": str(item.get("url") or "").strip(),
                })
    return out


def render_sponsor_bar_html(sp):
    if not isinstance(sp, dict):
        return ""
    txt = html.escape(str(sp.get("text") or "Official Show Partner"))
    lg = str(sp.get("logo") or "").strip()
    url = str(sp.get("url") or "").strip()
    img_h = f"<img src='data:image/png;base64,{lg}' style='height:28px;width:28px;border-radius:6px;object-fit:contain;background:#fff;padding:2px;'/>" if lg else ""
    inner = (
        f"<div style='display:flex;align-items:center;gap:10px;background:linear-gradient(90deg,#111622 0%,#1d170d 100%);"
        f"border:1px solid rgba(212,175,55,0.45);border-radius:10px;padding:7px 11px;margin-bottom:7px;'>"
        f"{img_h}"
        f"<div style='font-size:12px;color:#f8fafc;'><span style='color:#e5c158;font-weight:900;'>🤝 OFFICIAL PARTNER:</span> {txt}</div>"
        f"</div>"
    )
    if url.startswith(("http://", "https://")):
        return f"<a href='{html.escape(url)}' target='_blank' rel='noopener noreferrer' style='text-decoration:none;'>{inner}</a>"
    return inner


def pack_bout_show_meta(ga="", ra="", wa="", gb="", rb="", wb="", nt=""):
    payload = {
        "ga": str(ga or "").strip(),
        "ra": str(ra or "").strip(),
        "wa": str(wa or "").strip(),
        "gb": str(gb or "").strip(),
        "rb": str(rb or "").strip(),
        "wb": str(wb or "").strip(),
        "nt": str(nt or "").strip(),
    }
    if not any(payload.values()):
        return ""
    return "SHOWMETA:" + json.dumps(payload, separators=(",", ":"))


def unpack_bout_show_meta(raw_val):
    empty = {"ga": "", "ra": "", "wa": "", "gb": "", "rb": "", "wb": "", "nt": ""}
    s = str(raw_val or "").strip()
    if not s or not s.startswith("SHOWMETA:"):
        return empty
    try:
        d = json.loads(s[len("SHOWMETA:"):])
        return {k: str(d.get(k) or "") for k in empty}
    except Exception:
        return empty
def generate_qr_png_bytes(url, logo_b64=""):
    if qrcode is None:
        im = Image.new("RGB", (320, 320), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle([12, 12, 308, 308], outline=(15, 23, 42), width=6)
        d.text((64, 148), "SCAN QR LINK", fill=(15, 23, 42), font=_load_font(22, bold=True))
        b = io.BytesIO()
        im.save(b, format="PNG")
        return b.getvalue()

    qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=10, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    qr_im = qr.make_image(fill_color="#090c12", back_color="#ffffff").convert("RGBA")
    qr_im = qr_im.resize((360, 360), Image.NEAREST)

    badge = logo_b64 or get_default_brand_logo_b64()
    if badge:
        try:
            lg = Image.open(io.BytesIO(base64.b64decode(badge))).convert("RGBA")
            lg_sz = 76
            lg = lg.resize((lg_sz, lg_sz), Image.LANCZOS)
            pad = 6
            bg_box = Image.new("RGBA", (lg_sz + pad * 2, lg_sz + pad * 2), (255, 255, 255, 255))
            pos = ((360 - bg_box.width) // 2, (360 - bg_box.height) // 2)
            _round_paste(qr_im, bg_box, pos, radius=14)
            _round_paste(qr_im, lg, (pos[0] + pad, pos[1] + pad), radius=10)
        except Exception:
            pass

    out = io.BytesIO()
    qr_im.convert("RGB").save(out, format="PNG")
    return out.getvalue()


def build_table_tent_png_bytes(league_code, invite_code, target_url, prize_note="", logo_b64="", spon_txt=""):
    W, H = 760, 1040
    img = Image.new("RGB", (W, H), (10, 13, 20))
    draw = ImageDraw.Draw(img)

    draw.rectangle([18, 18, W - 18, H - 18], outline=(212, 175, 55), width=5)
    draw.rectangle([18, 18, W - 18, 210], fill=(24, 20, 14))

    f_xl = _load_font(44, bold=True)
    f_lg = _load_font(26, bold=True)
    f_md = _load_font(21, bold=True)
    f_sm = _load_font(17, bold=False)

    badge = logo_b64 or get_default_brand_logo_b64()
    if badge:
        try:
            lg_im = Image.open(io.BytesIO(base64.b64decode(badge))).convert("RGBA").resize((120, 120), Image.LANCZOS)
            _round_paste(img, lg_im, (46, 52), radius=18)
        except Exception:
            pass

    is_show = (invite_code == "SCAN-CARD")
    sub_hdr = "LIVE FIGHT NIGHT RUNNING ORDER" if is_show else "FREE BOXING PREDICTOR LEAGUE"
    draw.text((190, 56), sub_hdr, fill=(229, 193, 88), font=f_sm)
    draw.text((190, 92), str(league_code)[:18], fill=(255, 255, 255), font=f_xl)
    if prize_note:
        draw.text((190, 150), str(prize_note)[:38], fill=(203, 213, 225), font=f_sm)

    # QR white card
    qr_bytes = generate_qr_png_bytes(target_url, badge)
    qr_im = Image.open(io.BytesIO(qr_bytes)).convert("RGB").resize((430, 430), Image.NEAREST)
    draw.rounded_rectangle([145, 255, W - 145, 725], radius=24, fill=(255, 255, 255), outline=(212, 175, 55), width=4)
    img.paste(qr_im, (165, 275))

    cta = "SCAN WITH PHONE CAMERA FOR LIVE BOUT ORDER" if is_show else f"SCAN TO JOIN • CODE: {invite_code}"
    draw.text((82, 760), cta[:44], fill=(229, 193, 88), font=f_lg)
    draw.text((120, 808), "No App Download Required • Instant Live Updates", fill=(203, 213, 225), font=f_md)

    if spon_txt:
        draw.rounded_rectangle([46, 875, W - 46, 955], radius=12, fill=(24, 20, 14), outline=(180, 140, 45), width=2)
        draw.text((70, 902), f"OFFICIAL SPONSOR: {str(spon_txt)[:44]}", fill=(243, 217, 139), font=f_md)
    else:
        draw.text((155, 905), "Powered by Final Bell Boxing", fill=(148, 163, 184), font=f_md)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build_qr_flyer_pdf_bytes(league_code, invite_code, target_url, prize_note="", logo_b64="", spon_txt="", slogo_b64="", extra_sponsors=None):
    # A4 portrait at 150 DPI -> 1240 x 1754 px
    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), (10, 13, 20))
    draw = ImageDraw.Draw(img)

    draw.rectangle([34, 34, W - 34, H - 34], outline=(212, 175, 55), width=8)
    draw.rectangle([34, 34, W - 34, 340], fill=(24, 20, 14))

    f_huge = _load_font(68, bold=True)
    f_lg = _load_font(38, bold=True)
    f_md = _load_font(30, bold=True)
    f_sm = _load_font(24, bold=False)

    badge = logo_b64 or get_default_brand_logo_b64()
    if badge:
        try:
            lg_im = Image.open(io.BytesIO(base64.b64decode(badge))).convert("RGBA").resize((190, 190), Image.LANCZOS)
            _round_paste(img, lg_im, (82, 88), radius=26)
        except Exception:
            pass

    is_show = (invite_code == "SCAN-CARD")
    top_tag = "OFFICIAL FIGHT NIGHT RUNNING ORDER" if is_show else "OFFICIAL BOXING PREDICTOR LEAGUE"
    draw.text((310, 92), top_tag, fill=(229, 193, 88), font=f_md)
    draw.text((310, 142), str(league_code)[:18], fill=(255, 255, 255), font=f_huge)
    if prize_note:
        draw.text((310, 232), str(prize_note)[:44], fill=(203, 213, 225), font=f_sm)

    # Large central QR card
    qr_bytes = generate_qr_png_bytes(target_url, badge)
    qr_im = Image.open(io.BytesIO(qr_bytes)).convert("RGB").resize((720, 720), Image.NEAREST)
    draw.rounded_rectangle([230, 410, W - 230, 1190], radius=34, fill=(255, 255, 255), outline=(212, 175, 55), width=6)
    img.paste(qr_im, (260, 440))

    headline = "SCAN FOR LIVE BOUT ORDER & RESULTS" if is_show else f"SCAN TO ENTER • CODE: {invite_code}"
    subline = "Check Walkouts, Cheer Fighters & Vote Bout of the Night" if is_show else "100% Free Skill-Based Predictions • Live Leaderboard"
    draw.text((150, 1245), headline[:42], fill=(229, 193, 88), font=f_lg)
    draw.text((195, 1308), subline[:52], fill=(226, 232, 240), font=f_sm)

    all_sp = get_all_sponsors(spon_txt, slogo_b64, extra_sponsors)
    if all_sp:
        sp = all_sp[0]
        draw.rounded_rectangle([80, 1420, W - 80, 1595], radius=18, fill=(24, 20, 14), outline=(180, 140, 45), width=3)
        tx_x = 115
        if sp.get("logo"):
            try:
                sl_im = Image.open(io.BytesIO(base64.b64decode(sp["logo"]))).convert("RGBA").resize((110, 110), Image.LANCZOS)
                _round_paste(img, sl_im, (110, 1452), radius=14)
                tx_x = 245
            except Exception:
                pass
        draw.text((tx_x, 1460), "PROUDLY SPONSORED BY:", fill=(229, 193, 88), font=f_sm)
        draw.text((tx_x, 1502), str(sp.get("text") or league_code)[:38], fill=(255, 255, 255), font=f_lg)

    draw.text((340, 1655), "Powered by Final Bell Boxing • No App Needed", fill=(148, 163, 184), font=f_sm)

    buf = io.BytesIO()
    img.save(buf, format="PDF", resolution=150.0)
    return buf.getvalue()


def build_mc_running_order_pdf_bytes(league_code, prize_note="", bouts_list=None, logo_b64="", spon_txt=""):
    # Clean printable A4 white/dark-ink sheet for MC, Ring Announcer & Corner Inspectors
    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    draw.rectangle([36, 36, W - 36, 210], fill=(15, 23, 42))
    draw.rectangle([36, 36, W - 36, H - 36], outline=(15, 23, 42), width=4)

    f_title = _load_font(42, bold=True)
    f_sub = _load_font(22, bold=True)
    f_bout = _load_font(25, bold=True)
    f_meta = _load_font(19, bold=False)

    badge = logo_b64 or get_default_brand_logo_b64()
    if badge:
        try:
            lg_im = Image.open(io.BytesIO(base64.b64decode(badge))).convert("RGBA").resize((126, 126), Image.LANCZOS)
            _round_paste(img, lg_im, (60, 60), radius=16)
        except Exception:
            pass

    draw.text((210, 62), f"{league_code} • MC & CORNER RUNNING ORDER", fill=(229, 193, 88), font=f_title)
    draw.text((210, 120), str(prize_note or "Official Show Sheet • Red Corner vs Blue Corner")[:62], fill=(241, 245, 249), font=f_sub)
    if spon_txt:
        draw.text((210, 158), f"Sponsor: {str(spon_txt)[:58]}", fill=(203, 213, 225), font=f_meta)

    bouts = bouts_list or []
    y = 240
    if not bouts:
        draw.text((70, y), "No bouts added to this running order yet.", fill=(51, 65, 85), font=f_bout)
    else:
        for idx, b in enumerate(bouts[:12]):
            wc_raw = str(b.get("weight_class") or "")
            is_me = "[2X]" in wc_raw.upper()
            wc_clean = re.sub(r"\[2X\]", "", wc_raw, flags=re.I).strip()
            role = "MAIN EVENT" if is_me else f"BOUT {len(bouts) - idx}"
            meta = unpack_bout_show_meta(b.get("odds_b"))

            box_h = 112
            if y + box_h > H - 110:
                break
            fill_bg = (254, 249, 195) if is_me else (248, 250, 252)
            draw.rounded_rectangle([56, y, W - 56, y + box_h], radius=12, fill=fill_bg, outline=(100, 116, 139), width=2)

            draw.text((76, y + 12), f"{role}  |  {wc_clean or 'Standard Rounds'}", fill=(180, 83, 9) if is_me else (71, 85, 105), font=f_meta)
            draw.text((W - 290, y + 12), "RESULT: ______________", fill=(15, 23, 42), font=f_meta)

            red_lbl = f"RED: {b.get('fighter_a', '')}" + (f" ({meta['ga']})" if meta["ga"] else "")
            blue_lbl = f"BLUE: {b.get('fighter_b', '')}" + (f" ({meta['gb']})" if meta["gb"] else "")
            draw.text((76, y + 44), f"{red_lbl[:34]}   VS   {blue_lbl[:34]}", fill=(15, 23, 42), font=f_bout)

            walk_str = f"Walkouts: {meta['wa'] or '-'}  /  {meta['wb'] or '-'}" if (meta["wa"] or meta["wb"]) else "Walkouts: Not listed"
            rec_str = f"Records: {meta['ra'] or '-'} vs {meta['rb'] or '-'}" if (meta["ra"] or meta["rb"]) else ""
            draw.text((76, y + 80), f"{walk_str}    {rec_str}"[:78], fill=(71, 85, 105), font=f_meta)

            y += box_h + 12

    draw.text((60, H - 76), "Generated by Final Bell Boxing • Live Results & QR Programme Sync", fill=(100, 116, 139), font=f_meta)

    buf = io.BytesIO()
    img.save(buf, format="PDF", resolution=150.0)
    return buf.getvalue()
