import os
import io
import zipfile
import json
import base64
import urllib.parse
import streamlit as st
import qrcode
from PIL import Image, ImageDraw, ImageFont
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.lib import colors


def _load_font(size, bold=True):
    paths = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for p in paths:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _round_paste(base_img, overlay_rgba, pos, radius=14):
    w, h = overlay_rgba.size
    mask = Image.new("L", (w, h), 0)
    md = ImageDraw.Draw(mask)
    md.rounded_rectangle([0, 0, w, h], radius=radius, fill=255)
    base_img.paste(overlay_rgba, pos, mask)


def build_whatsapp_url(share_text):
    return "https://whatsapp.com" + urllib.parse.quote_plus(share_text)


@st.cache_data(show_spinner=False)
def get_default_brand_logo_b64():
    for fname in ["logo.png", "final_bell_logo.png", "assets/logo.png"]:
        if os.path.exists(fname):
            try:
                with open(fname, "rb") as f:
                    im = Image.open(f).convert("RGBA")
                    im.thumbnail((256, 256), Image.LANCZOS)
                    buf = io.BytesIO()
                    im.save(buf, format="PNG", optimize=True)
                    return base64.b64encode(buf.getvalue()).decode("ascii")
            except Exception:
                pass

    S = 1024
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Outer Championship Gold Rim & Deep Obsidian Badge
    d.rounded_rectangle([24, 24, S - 24, S - 24], radius=220, fill=(10, 14, 24, 255), outline=(212, 175, 55, 255), width=32)
    d.rounded_rectangle([72, 72, S - 72, S - 72], radius=182, outline=(229, 193, 88, 170), width=8)

    # Boxing Ring Ropes & Warm Spotlight Glow
    overlay = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    ropes = [(300, (220, 38, 38, 85)), (440, (241, 245, 249, 65)), (580, (37, 99, 235, 85))]
    for ry, rcol in ropes:
        od.line([(88, ry), (S - 88, ry)], fill=rcol, width=12)

    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gld = ImageDraw.Draw(glow)
    for r in range(340, 10, -10):
        alpha = int(20 * (1 - r / 340))
        gld.ellipse([540 - r, 460 - r, 540 + r, 460 + r], fill=(229, 193, 88, alpha))
    img = Image.alpha_composite(img, overlay)
    img = Image.alpha_composite(img, glow)
    d = ImageDraw.Draw(img)

    # Rich Mahogany Wooden Base with Gold Trim
    d.rounded_rectangle([176, 792, 848, 868], radius=20, fill=(112, 58, 28, 255), outline=(212, 175, 55, 255), width=8)
    d.rounded_rectangle([190, 802, 834, 824], radius=8, fill=(178, 104, 56, 255))

    # Brushed Steel Chrome L-Bracket Stand
    d.rounded_rectangle([226, 184, 288, 796], radius=14, fill=(148, 160, 178, 255), outline=(55, 65, 81, 255), width=6)
    d.rectangle([240, 194, 260, 788], fill=(241, 245, 249, 255))
    d.rounded_rectangle([218, 178, 636, 238], radius=28, fill=(158, 170, 188, 255), outline=(55, 65, 81, 255), width=6)
    d.rectangle([232, 188, 624, 208], fill=(248, 250, 252, 255))
    d.ellipse([236, 192, 274, 230], fill=(51, 65, 85, 255), outline=(229, 193, 88, 255), width=6)

    # Heavy Steel Mounting Shackle & Brass Crown Loop
    d.rounded_rectangle([514, 168, 578, 276], radius=22, outline=(203, 213, 225, 255), width=18)
    d.rounded_rectangle([514, 168, 578, 276], radius=22, outline=(71, 85, 105, 255), width=4)
    d.rounded_rectangle([504, 244, 588, 266], radius=6, fill=(148, 163, 184, 255), outline=(55, 65, 81, 255), width=4)
    d.ellipse([520, 256, 572, 306], outline=(212, 175, 55, 255), width=14)

    # Smooth 24k Gold Flared Championship Bell
    bell_mask = Image.new("L", (S, S), 0)
    md = ImageDraw.Draw(bell_mask)
    md.rounded_rectangle([468, 294, 624, 336], radius=20, fill=255)
    for y in range(320, 552):
        t = (y - 320) / 232.0
        half_w = int(76 + (t ** 1.65) * 108)
        md.line([(546 - half_w, y), (546 + half_w, y)], fill=255)
    md.rounded_rectangle([354, 536, 738, 576], radius=20, fill=255)

    bell_grad = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(bell_grad)
    for x in range(354, 739):
        nx = (x - 354) / 384.0
        spec = max(0.0, 1.0 - abs(nx - 0.35) * 3.2) ** 2
        rim_shade = 0.65 + 0.35 * (1.0 - abs(nx - 0.45) * 1.5)
        r = int(min(255, 210 * rim_shade + 55 * spec))
        g = int(min(255, 162 * rim_shade + 80 * spec))
        b = int(min(255, 42 * rim_shade + 120 * spec))
        gd.line([(x, 290), (x, 580)], fill=(r, g, b, 255))

    # Engraved Bell Grooves & Rim Highlight
    gd.line([(452, 426), (640, 426)], fill=(125, 88, 16, 200), width=7)
    gd.line([(362, 538), (730, 538)], fill=(125, 88, 16, 220), width=7)
    img.paste(bell_grad, (0, 0), bell_mask)

    # Golden Clapper & Chain Links
    for idx, cy in enumerate(range(580, 782, 26)):
        if idx % 2 == 0:
            d.rounded_rectangle([535, cy, 557, cy + 30], radius=10, outline=(226, 232, 240, 255), width=6)
        else:
            d.line([(546, cy + 4), (546, cy + 26)], fill=(148, 163, 184, 255), width=8)

    # Striking Hammer & Impact Sparks
    d.line([(724, 434), (866, 336)], fill=(180, 110, 56, 255), width=24)
    d.line([(724, 434), (866, 336)], fill=(222, 160, 102, 255), width=8)
    d.rounded_rectangle([684, 412, 756, 474], radius=14, fill=(220, 38, 38, 255), outline=(255, 247, 214, 255), width=6)
    d.line([(766, 392), (812, 376)], fill=(255, 247, 214, 255), width=10)
    d.line([(774, 430), (826, 436)], fill=(229, 193, 88, 255), width=10)
    d.line([(758, 466), (802, 494)], fill=(255, 247, 214, 255), width=10)

    # Timekeeper's Wooden Mallet on Base
    d.rounded_rectangle([386, 748, 766, 776], radius=10, fill=(162, 96, 48, 255), outline=(74, 40, 18, 255), width=4)
    d.rounded_rectangle([646, 744, 770, 780], radius=10, fill=(30, 24, 20, 255))
    d.rounded_rectangle([358, 722, 416, 792], radius=14, fill=(229, 193, 138, 255), outline=(105, 76, 42, 255), width=6)

    im_out = img.resize((256, 256), Image.LANCZOS)
    buf = io.BytesIO()
    im_out.save(buf, format="PNG", optimize=True)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def encode_logo_to_b64(uploaded_file, max_px=240):
    if uploaded_file is None:
        return ""
    try:
        im = Image.open(uploaded_file).convert("RGBA")
        im.thumbnail((max_px, max_px), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception:
        return ""


def pack_league_branding(prize="", logo_b64="", spon_txt="", slogo_b64="", extra_sponsors=None, hof_txt=""):
    payload = {
        "p": str(prize or "").strip(),
        "l": str(logo_b64 or "").strip(),
        "s": str(spon_txt or "").strip(),
        "sl": str(slogo_b64 or "").strip(),
        "ex": extra_sponsors or [],
        "h": str(hof_txt or "").strip(),
    }
    if not any(payload.values()):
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
                d.get("p", ""),
                d.get("l", ""),
                d.get("s", ""),
                d.get("sl", ""),
                d.get("ex") or [],
                d.get("h", ""),
            )
        except Exception:
            return s, "", "", "", [], ""
    return s, "", "", "", [], ""


def get_all_sponsors(spon_txt="", slogo_b64="", extra_sponsors=None):
    out = []
    if str(spon_txt or "").strip() or str(slogo_b64 or "").strip():
        out.append({"text": str(spon_txt or "").strip(), "logo": str(slogo_b64 or "").strip(), "url": ""})
    for item in extra_sponsors or []:
        if isinstance(item, dict) and (item.get("text") or item.get("logo")):
            raw_u = str(item.get("url") or "").strip()
            if raw_u and not raw_u.startswith(("http://", "https://")):
                raw_u = "https://" + raw_u
            out.append({
                "text": str(item.get("text") or "").strip(),
                "logo": str(item.get("logo") or "").strip(),
                "url": raw_u,
            })
    return out


def render_league_branding(league_name, prize_note="", logo_b64="", spon_txt="", slogo_b64="", extra_sponsors=None, hof_txt=""):
    use_logo = logo_b64 or get_default_brand_logo_b64()
    logo_html = (
        f"<img src='data:image/png;base64,{use_logo}' "
        f"style='height:44px;width:44px;border-radius:10px;object-fit:contain;border:1px solid #d4af37;background:#090c12;padding:2px;flex-shrink:0;'/>"
    )
    prize_html = f"<div style='font-size:11px;font-weight:800;color:#e5c158;'>{prize_note}</div>" if prize_note else ""
    hof_html = f"<div style='font-size:10.5px;color:#cbd5e1;margin-top:2px;'>🏅 <strong>Hall of Fame:</strong> {hof_txt}</div>" if hof_txt else ""

    st.markdown(
        f"<div style='display:flex;align-items:center;gap:11px;background:linear-gradient(90deg,#121622 0%,#26180d 100%);"
        f"border:1px solid rgba(212,175,55,0.45);border-radius:12px;padding:8px 12px;margin:4px 0 6px 0;'>"
        f"{logo_html}<div style='min-width:0;flex:1;'>{prize_html}"
        f"<div style='font-size:14px;font-weight:900;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>🥊 {league_name}</div>"
        f"{hof_html}</div></div>",
        unsafe_allow_html=True,
    )

    sponsors = get_all_sponsors(spon_txt, slogo_b64, extra_sponsors)
    for sp in sponsors:
        sp_img = (
            f"<img src='data:image/png;base64,{sp['logo']}' "
            f"style='height:28px;width:28px;border-radius:6px;object-fit:contain;background:#090c12;padding:2px;flex-shrink:0;'/>"
            if sp.get("logo")
            else ""
        )
        sp_lbl = sp.get("text") or "Official Show Partner"
        link_tag = "<span style='margin-left:auto;font-size:10.5px;font-weight:800;color:#e5c158;white-space:nowrap;'>Visit ↗</span>" if sp.get("url") else ""
        card_html = (
            f"<div style='display:flex;align-items:center;gap:9px;background:linear-gradient(90deg,#111622 0%,#1d170d 100%);"
            f"border:1px solid rgba(212,175,55,0.4);border-radius:9px;padding:6px 10px;margin-bottom:6px;'>"
            f"{sp_img}<div style='font-size:11.5px;color:#fff;min-width:0;'><span style='color:#e5c158;font-weight:800;'>🤝 OFFICIAL SPONSOR:</span> {sp_lbl}</div>{link_tag}</div>"
        )
        if sp.get("url"):
            st.markdown(f"<a href='{sp['url']}' target='_blank' rel='noopener noreferrer' style='text-decoration:none;display:block;'>{card_html}</a>", unsafe_allow_html=True)
        else:
            st.markdown(card_html, unsafe_allow_html=True)


def generate_qr_png_bytes(url_text, logo_b64=""):
    qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=10, border=2)
    qr.add_data(url_text)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0a0d14", back_color="#ffffff").convert("RGBA")

    use_logo = logo_b64 or get_default_brand_logo_b64()
    if use_logo:
        try:
            badge = Image.open(io.BytesIO(base64.b64decode(use_logo))).convert("RGBA")
            w, h = img.size
            bsz = int(w * 0.26)
            badge = badge.resize((bsz, bsz), Image.LANCZOS)
            pad = max(4, int(bsz * 0.08))
            box = Image.new("RGBA", (bsz + pad * 2, bsz + pad * 2), (255, 255, 255, 255))
            box.paste(badge, (pad, pad), badge)
            img.paste(box, ((w - box.width) // 2, (h - box.height) // 2), box)
        except Exception:
            pass

    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def build_table_tent_png_bytes(league_name, invite_code, join_url, prize_note="", logo_b64="", spon_txt=""):
    W, H = 900, 1240
    img = Image.new("RGB", (W, H), (10, 13, 20))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, W - 20, H - 20], outline=(212, 175, 55), width=6)
    d.rectangle([20, 20, W - 20, 210], fill=(20, 25, 38))

    f_title = _load_font(44, bold=True)
    f_sub = _load_font(24, bold=True)
    f_body = _load_font(22, bold=False)
    f_code = _load_font(30, bold=True)

    use_logo = logo_b64 or get_default_brand_logo_b64()
    if use_logo:
        try:
            lg = Image.open(io.BytesIO(base64.b64decode(use_logo))).convert("RGBA").resize((130, 130), Image.LANCZOS)
            _round_paste(img, lg, (55, 50), radius=18)
        except Exception:
            pass

    d.text((215, 58), str(league_name)[:22], fill=(229, 193, 88), font=f_title)
    sub_line = prize_note[:38] if prize_note else "OFFICIAL FIGHT NIGHT PROGRAMME"
    d.text((215, 118), sub_line, fill=(255, 255, 255), font=f_sub)

    qr_bytes = generate_qr_png_bytes(join_url, use_logo)
    qr_im = Image.open(io.BytesIO(qr_bytes)).convert("RGB").resize((520, 520), Image.NEAREST)
    d.rounded_rectangle([175, 265, 725, 815], radius=24, fill=(255, 255, 255), outline=(212, 175, 55), width=5)
    img.paste(qr_im, (190, 280))

    d.text((195, 855), "SCAN WITH PHONE CAMERA", fill=(229, 193, 88), font=f_code)
    d.text((170, 905), "Live Bout Order • Results • Predictor", fill=(203, 213, 225), font=f_body)

    if invite_code and invite_code != "SCAN-CARD":
        d.rounded_rectangle([180, 965, 720, 1035], radius=14, fill=(24, 30, 46), outline=(212, 175, 55), width=2)
        d.text((225, 984), f"INVITE CODE: {invite_code}", fill=(255, 255, 255), font=f_sub)

    if spon_txt:
        d.rounded_rectangle([60, 1065, W - 60, 1165], radius=14, fill=(26, 21, 13), outline=(180, 140, 45), width=2)
        d.text((95, 1100), f"🤝 SPONSOR: {spon_txt[:42]}", fill=(243, 217, 139), font=f_body)
    else:
        d.text((130, 1105), "Running a show? Get this FREE: https://finalbell.streamlit.app/?view=info", fill=(229, 193, 88), font=_load_font(18, bold=True))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build_qr_flyer_pdf_bytes(league_name, invite_code, join_url, prize_note="", logo_b64="", spon_txt="", slogo_b64="", extra_sponsors=None):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4

    c.setFillColor(colors.HexColor("#0a0d14"))
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor("#d4af37"))
    c.setLineWidth(4)
    c.roundRect(24, 24, W - 48, H - 48, 18, fill=0, stroke=1)

    c.setFillColor(colors.HexColor("#141926"))
    c.roundRect(42, H - 155, W - 84, 115, 14, fill=1, stroke=0)

    use_logo = logo_b64 or get_default_brand_logo_b64()
    if use_logo:
        try:
            lg_reader = ImageReader(io.BytesIO(base64.b64decode(use_logo)))
            c.drawImage(lg_reader, 58, H - 142, width=88, height=88, mask="auto")
        except Exception:
            pass

    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 26)
    c.drawString(162, H - 88, str(league_name)[:26])

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 13)
    sub_hdr = prize_note[:54] if prize_note else "OFFICIAL FIGHT NIGHT RUNNING ORDER & PREDICTOR"
    c.drawString(162, H - 114, sub_hdr)

    c.setFillColor(colors.HexColor("#94a3b8"))
    c.setFont("Helvetica", 11)
    c.drawString(162, H - 134, "Scan below with your phone camera — no app download required")

    qr_size = 310
    qr_x = (W - qr_size) / 2
    qr_y = H - 515
    c.setFillColor(colors.white)
    c.setStrokeColor(colors.HexColor("#d4af37"))
    c.setLineWidth(3)
    c.roundRect(qr_x - 16, qr_y - 16, qr_size + 32, qr_size + 32, 18, fill=1, stroke=1)

    qr_bytes = generate_qr_png_bytes(join_url, use_logo)
    c.drawImage(ImageReader(io.BytesIO(qr_bytes)), qr_x, qr_y, width=qr_size, height=qr_size)

    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 20)
    c.drawCentredString(W / 2, qr_y - 52, "SCAN FOR LIVE BOUT ORDER & RESULTS")

    c.setFillColor(colors.HexColor("#cbd5e1"))
    c.setFont("Helvetica", 13)
    c.drawCentredString(W / 2, qr_y - 76, "Main Event pinned at the top • Live ringside updates • Free fight picks")

    if invite_code and invite_code != "SCAN-CARD":
        c.setFillColor(colors.HexColor("#181e2e"))
        c.setStrokeColor(colors.HexColor("#d4af37"))
        c.setLineWidth(1.5)
        c.roundRect(130, qr_y - 125, W - 260, 34, 8, fill=1, stroke=1)
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 14)
        c.drawCentredString(W / 2, qr_y - 113, f"LEAGUE INVITE CODE: {invite_code}")

    sponsors = get_all_sponsors(spon_txt, slogo_b64, extra_sponsors)
    if sponsors:
        sp = sponsors[0]
        c.setFillColor(colors.HexColor("#1a150d"))
        c.setStrokeColor(colors.HexColor("#b48c2d"))
        c.setLineWidth(1.5)
        c.roundRect(48, 56, W - 96, 68, 12, fill=1, stroke=1)
        tx_x = 68
        if sp.get("logo"):
            try:
                sp_reader = ImageReader(io.BytesIO(base64.b64decode(sp["logo"])))
                c.drawImage(sp_reader, 62, 66, width=48, height=48, mask="auto")
                tx_x = 122
            except Exception:
                pass
        c.setFillColor(colors.HexColor("#e5c158"))
        c.setFont("Helvetica-Bold", 10)
        c.drawString(tx_x, 102, "OFFICIAL SHOW SPONSOR")
        c.setFillColor(colors.white)
        c.setFont("Helvetica-Bold", 14)
        c.drawString(tx_x, 80, (sp.get("text") or league_name)[:55])
    else:
        c.setFillColor(colors.HexColor("#e5c158"))
        c.setFont("Helvetica-Bold", 10.5)
        c.drawCentredString(W / 2, 54, "Running a show? Get this live QR programme FREE → https://finalbell.streamlit.app/?view=info")

    c.showPage()
    c.save()
    return buf.getvalue()


def build_show_recap_png_bytes(league_name, bouts, fotn_winner="", logo_b64="", spon_txt="", slogo_b64="", extra_sponsors=None):
    rows = bouts[:10]
    W = 1080
    H = max(720, 290 + len(rows) * 68 + (130 if fotn_winner else 0))
    img = Image.new("RGB", (W, H), (10, 13, 20))
    d = ImageDraw.Draw(img)
    d.rectangle([20, 20, W - 20, H - 20], outline=(212, 175, 55), width=4)
    d.rectangle([20, 20, W - 20, 150], fill=(22, 19, 14))

    f_title = _load_font(40, bold=True)
    f_sub = _load_font(20, bold=True)
    f_row = _load_font(22, bold=True)
    f_res = _load_font(20, bold=True)
    f_sm = _load_font(18, bold=True)

    use_logo = logo_b64 or get_default_brand_logo_b64()
    if use_logo:
        try:
            lg = Image.open(io.BytesIO(base64.b64decode(use_logo))).convert("RGBA").resize((96, 96), Image.LANCZOS)
            _round_paste(img, lg, (44, 36), radius=14)
        except Exception:
            pass

    d.text((160, 42), f"{str(league_name)[:26]} • OFFICIAL RESULTS", fill=(229, 193, 88), font=f_title)
    d.text((160, 96), "FINAL BELL FIGHT NIGHT RECAP", fill=(203, 213, 225), font=f_sub)

    y = 175
    for idx, b in enumerate(rows):
        is_me = "[2X]" in str(b.get("weight_class") or "").upper()
        bg = (38, 28, 12) if is_me else (17, 22, 34)
        bd = (212, 175, 55) if is_me else (40, 50, 72)
        d.rounded_rectangle([42, y, W - 42, y + 56], radius=10, fill=bg, outline=bd, width=2)
        tag = "MAIN EVENT" if is_me else f"BOUT {idx + 1}"
        d.text((58, y + 16), tag, fill=(229, 193, 88), font=f_sm)
        match_txt = f"{b.get('fighter_a', '')} vs {b.get('fighter_b', '')}"[:34]
        d.text((205, y + 15), match_txt, fill=(255, 255, 255), font=f_row)
        if b.get("status") == "FINISHED":
            rnd_s = f" R{b['actual_round']}" if b.get("actual_round") else ""
            res_s = f"WIN: {b.get('actual_winner', '')[:18]} ({b.get('actual_method', '')}{rnd_s})"
            res_col = (110, 231, 183)
        elif b.get("status") == "CANCELLED":
            res_s, res_col = "BOUT OFF", (156, 163, 175)
        else:
            res_s, res_col = "UPCOMING", (253, 230, 138)
        d.text((W - 395, y + 16), res_s, fill=res_col, font=f_res)
        y += 66

    if fotn_winner:
        y += 10
        d.rounded_rectangle([42, y, W - 42, y + 68], radius=12, fill=(46, 24, 12), outline=(245, 158, 11), width=2)
        d.text((64, y + 20), f"🏆 CROWD FIGHT OF THE NIGHT: {fotn_winner[:44]}", fill=(253, 230, 138), font=f_row)

    sponsors = get_all_sponsors(spon_txt, slogo_b64, extra_sponsors)
    if sponsors:
        sp = sponsors[0]
        d.text((44, H - 56), f"🤝 OFFICIAL SPONSOR: {(sp.get('text') or league_name)[:56]}", fill=(229, 193, 88), font=f_sm)
    else:
        d.text((44, H - 56), "Powered by Final Bell • https://finalbell.streamlit.app", fill=(148, 163, 184), font=f_sm)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
def build_boxer_promo_png_bytes(league_name, bout_label, fighter_name, opponent_name, corner_side, meta_txt, card_url, logo_b64="", spon_txt="", fighter_bio="", fighter_ig=""):
    W, H = 1080, 1080
    img = Image.new("RGB", (W, H), (10, 13, 20))
    d = ImageDraw.Draw(img)
    is_red = (corner_side or "").upper() == "RED"
    accent = (220, 38, 38) if is_red else (37, 99, 235)
    d.rectangle([22, 22, W - 22, H - 22], outline=(212, 175, 55), width=5)
    d.rectangle([22, 22, W - 22, 195], fill=(20, 24, 36))
    d.rectangle([22, 195, W - 22, 212], fill=accent)

    f_club = _load_font(34, bold=True)
    f_tag = _load_font(22, bold=True)
    f_hero = _load_font(52, bold=True)
    f_vs = _load_font(28, bold=True)
    f_opp = _load_font(36, bold=True)
    f_meta = _load_font(23, bold=True)
    f_sm = _load_font(20, bold=True)

    use_logo = logo_b64 or get_default_brand_logo_b64()
    if use_logo:
        try:
            lg = Image.open(io.BytesIO(base64.b64decode(use_logo))).convert("RGBA").resize((120, 120), Image.LANCZOS)
            _round_paste(img, lg, (48, 46), radius=16)
        except Exception:
            pass

    d.text((190, 54), str(league_name)[:24], fill=(229, 193, 88), font=f_club)
    d.text((190, 108), f"FIGHTING TONIGHT • {bout_label}", fill=(255, 255, 255), font=f_tag)

    corner_lbl = "🟥 RED CORNER" if is_red else "🟦 BLUE CORNER"
    if fighter_ig:
        ig_clean = "@" + str(fighter_ig).lstrip("@").strip()
        corner_lbl += f"  •  {ig_clean}"
    d.text((64, 242), corner_lbl[:46], fill=(248, 113, 113) if is_red else (96, 165, 250), font=f_tag)
    d.text((64, 286), str(fighter_name)[:24].upper(), fill=(255, 255, 255), font=f_hero)

    y_cur = 356
    if fighter_bio:
        d.text((64, y_cur), str(fighter_bio)[:46], fill=(253, 230, 138), font=f_meta)
        y_cur += 42

    d.text((64, y_cur + 6), "VERSUS", fill=(229, 193, 88), font=f_vs)
    d.text((64, y_cur + 52), str(opponent_name)[:28], fill=(203, 213, 225), font=f_opp)

    if meta_txt:
        d.rounded_rectangle([60, 545, W - 60, 603], radius=12, fill=(18, 23, 36), outline=(51, 65, 85), width=2)
        d.text((82, 561), str(meta_txt)[:48], fill=(253, 230, 138), font=f_meta)

    qr_bytes = generate_qr_png_bytes(card_url, use_logo)
    qr_im = Image.open(io.BytesIO(qr_bytes)).convert("RGB").resize((245, 245), Image.NEAREST)
    d.rounded_rectangle([60, 645, 329, 914], radius=16, fill=(255, 255, 255), outline=(212, 175, 55), width=3)
    img.paste(qr_im, (72, 657))

    d.text((364, 675), "SCAN FOR LIVE RUNNING ORDER", fill=(229, 193, 88), font=f_vs)
    d.text((364, 725), "• Vote Back Red / Back Blue live", fill=(226, 232, 240), font=f_meta)
    d.text((364, 765), "• Tap to cheer & see instant results", fill=(226, 232, 240), font=f_meta)
    d.text((364, 805), "• Get tickets & vote Fight of the Night", fill=(226, 232, 240), font=f_meta)

    if spon_txt:
        d.text((60, 955), f"🤝 OFFICIAL SPONSOR: {spon_txt[:48]}", fill=(229, 193, 88), font=f_sm)
    d.text((60, 1002), "Running a show? Get this live QR programme FREE → finalbell.streamlit.app/?view=info", fill=(148, 163, 184), font=_load_font(18, bold=True))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
def build_club_info_flyer_pdf_bytes(info_url):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4

    def _wrap(txt, x, y, max_w, fname, fsize, col, lead=13.5):
        c.setFont(fname, fsize)
        c.setFillColor(col)
        line = ""
        for w in txt.split():
            tst = f"{line} {w}".strip()
            if c.stringWidth(tst, fname, fsize) <= max_w:
                line = tst
            else:
                c.drawString(x, y, line)
                y -= lead
                line = w
        if line:
            c.drawString(x, y, line)
            y -= lead
        return y

    c.setFillColor(colors.HexColor("#0b0e14"))
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor("#d4af37"))
    c.setLineWidth(3)
    c.roundRect(22, 22, W - 44, H - 44, 16, fill=0, stroke=1)

    c.setFillColor(colors.HexColor("#141926"))
    c.roundRect(38, H - 146, W - 76, 108, 12, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#dc2626"))
    c.rect(38, H - 146, W - 76, 5, fill=1, stroke=0)

    use_logo = get_default_brand_logo_b64()
    tx_x = 54
    if use_logo:
        try:
            im = Image.open(io.BytesIO(base64.b64decode(use_logo))).convert("RGBA").resize((360, 360), Image.LANCZOS)
            mask = Image.new("L", (360, 360), 0)
            ImageDraw.Draw(mask).ellipse([4, 4, 356, 356], fill=255)
            circ = Image.new("RGBA", (360, 360), (0, 0, 0, 0))
            circ.paste(im, (0, 0), mask)
            ImageDraw.Draw(circ).ellipse([4, 4, 356, 356], outline=(212, 175, 55, 255), width=10)
            lbuf = io.BytesIO()
            circ.save(lbuf, format="PNG")
            lbuf.seek(0)
            c.drawImage(ImageReader(lbuf), 50, H - 134, width=84, height=84, mask="auto")
            tx_x = 148
        except Exception:
            pass

    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 9)
    c.drawString(tx_x, H - 60, "FINAL BELL RINGSIDE  •  UK AMATEUR CLUBS & PROMOTERS")
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 17)
    c.drawString(tx_x, H - 86, "FREE DIGITAL FIGHT NIGHT PROGRAMME")
    c.setFillColor(colors.HexColor("#6ee7b7"))
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(tx_x, H - 108, "100% Free for Grassroots Boxing  •  No Subscriptions  •  No App Needed")

    y = H - 168
    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 11.5)
    c.drawString(42, y, "MODERNISE YOUR FIGHT NIGHT EXPERIENCE")
    y -= 15
    y = _wrap("Replace static printed programmes with an interactive, real-time mobile running order. Built specifically for UK boxing clubs and promoters, Final Bell Ringside keeps spectators, corners, and sponsors synchronised throughout the entire event—at zero cost to your club.", 42, y, W - 84, "Helvetica", 9.8, colors.HexColor("#e2e8f0"), lead=13)

    y -= 4
    stats = [("£0 CLUB COST", "100% Free Setup & Hosting"), ("8-SEC UPDATES", "Live Ring & Results Sync"), ("£300–£500+", "Club Sponsor Potential")]
    st_w = (W - 84 - 16) / 3.0
    for idx, (big_t, sm_t) in enumerate(stats):
        sx = 42 + idx * (st_w + 8)
        c.setFillColor(colors.HexColor("#1a150b"))
        c.setStrokeColor(colors.HexColor("#b48c2d"))
        c.setLineWidth(1)
        c.roundRect(sx, y - 38, st_w, 38, 8, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#e5c158"))
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(sx + st_w / 2, y - 16, big_t)
        c.setFillColor(colors.HexColor("#cbd5e1"))
        c.setFont("Helvetica", 8)
        c.drawCentredString(sx + st_w / 2, y - 30, sm_t)
    y -= 54

    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 11.5)
    c.drawString(42, y, "EVERYTHING INCLUDED IN YOUR FREE SHOW PACK")
    y -= 11

    boxes = [
        ("1. LIVE SPECTATOR QR RUNNING ORDER & RING STATUS", "• Fans scan a QR poster at the door or bar—Main Event stays pinned #1 at the top.\n• Tap one button ringside to flash 'IN RING NOW' and publish winners in 2 seconds.\n• Live 'Back Red / Back Blue' crowd voting, tap-to-cheer meters & Fight of the Night poll.", "#181f30", "#3b4764"),
        ("2. COACH & CORNER LIVE QUEUE & PRINT-READY POSTERS", "• Mobile live queue for corners showing In Ring Now, Gloving Up & Warming Up.\n• Private host checklist for weigh-ins, medicals & gloves + 10-second bulk bout paster.\n• Custom A4 QR Wall Posters (.pdf) & Bar Table Cards (.png) with your club badge.", "#181f30", "#d4af37"),
        ("3. RAISE EXTRA CLUB FUNDS WITH YOUR OWN SPONSORS (KEEP 100%)", "• Feature up to 5 clickable show sponsors + individual Bout Sponsors on your running order.\n• Download 1080x1080 'Fighting Tonight' Instagram promo graphics for every boxer on your bill.\n• Clubs routinely raise £300–£500+ from local businesses to cover hall & medical costs.", "#241b0d", "#e5c158"),
    ]
    for title, bullets, bg_hex, bd_hex in boxes:
        box_h = 84
        c.setFillColor(colors.HexColor(bg_hex))
        c.setStrokeColor(colors.HexColor(bd_hex))
        c.setLineWidth(1.5)
        c.roundRect(42, y - box_h, W - 84, box_h, 10, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#e5c158"))
        c.setFont("Helvetica-Bold", 10.5)
        c.drawString(56, y - 17, title)
        by = y - 32
        for line in bullets.split("\n"):
            by = _wrap(line, 56, by, W - 112, "Helvetica", 9.0, colors.white, lead=11.5)
        y -= (box_h + 7)

    y -= 12
    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 11)
    c.drawString(42, y, "HOW IT WORKS IN 3 SIMPLE STEPS")
    y -= 10
    steps = [
        ("STEP 1: SEND BOUTS", "Upload a photo of your bout sheet or paste your matchups & club logo."),
        ("STEP 2: DISPLAY QR", "Print your A4 posters & table cards and share boxer promo graphics."),
        ("STEP 3: RUN RINGSIDE", "Flash In Ring Now & grade bouts in 2 seconds from any phone."),
    ]
    col_w = (W - 84 - 16) / 3.0
    for idx, (st_title, st_desc) in enumerate(steps):
        sx = 42 + idx * (col_w + 8)
        c.setFillColor(colors.HexColor("#121622"))
        c.setStrokeColor(colors.HexColor("#2d3748"))
        c.setLineWidth(1)
        c.roundRect(sx, y - 60, col_w, 60, 8, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#6ee7b7"))
        c.setFont("Helvetica-Bold", 9.2)
        c.drawString(sx + 10, y - 16, st_title)
        _wrap(st_desc, sx + 10, y - 29, col_w - 20, "Helvetica", 8.3, colors.HexColor("#cbd5e1"), lead=10.5)

    c.setFillColor(colors.HexColor("#121622"))
    c.setStrokeColor(colors.HexColor("#d4af37"))
    c.setLineWidth(2)
    c.roundRect(42, 36, W - 84, 114, 12, fill=1, stroke=1)

    qr_bytes = generate_qr_png_bytes(info_url, use_logo)
    c.setFillColor(colors.white)
    c.roundRect(56, 47, 92, 92, 8, fill=1, stroke=0)
    c.drawImage(ImageReader(io.BytesIO(qr_bytes)), 60, 51, width=84, height=84)

    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 12.5)
    c.drawString(162, 125, "CLAIM YOUR FREE SHOW PACK IN 60 SECONDS")
    c.setFillColor(colors.white)
    c.setFont("Helvetica", 9.5)
    c.drawString(162, 107, "1. Scan the QR code to try the live demo & submit your show date.")
    c.drawString(162, 91, "2. Upload a photo of your bout sheet or paste your matchups.")
    c.drawString(162, 75, "3. We email your live QR links, posters & ringside controls ready for doors open.")
    c.setFillColor(colors.HexColor("#94a3b8"))
    c.setFont("Helvetica-Bold", 7.8)
    c.drawString(162, 53, f"Final Bell Ringside  •  finalbellringside@gmail.com  •  {info_url.replace('https://', '')}")

    c.showPage()
    c.save()
    return buf.getvalue()
def build_main_event_poster_png_bytes(show_title, main_red, main_blue, show_date, venue_txt, card_url, logo_b64="", spon_txt=""):
    W, H = 1080, 1080
    img = Image.new("RGB", (W, H), (10, 13, 20))
    d = ImageDraw.Draw(img)
    d.rectangle([22, 22, W - 22, H - 22], outline=(212, 175, 55), width=5)
    d.rectangle([22, 22, W - 22, 210], fill=(18, 22, 34))
    d.rectangle([22, 210, W - 22, 222], fill=(220, 38, 38))

    f_org = _load_font(38, bold=True)
    f_sub = _load_font(22, bold=True)
    f_tag = _load_font(26, bold=True)
    f_fgt = _load_font(50, bold=True)
    f_vs = _load_font(34, bold=True)
    f_sm = _load_font(19, bold=True)

    use_logo = logo_b64 or get_default_brand_logo_b64()
    if use_logo:
        try:
            lg = Image.open(io.BytesIO(base64.b64decode(use_logo))).convert("RGBA").resize((126, 126), Image.LANCZOS)
            _round_paste(img, lg, (48, 52), radius=18)
        except Exception:
            pass

    d.text((196, 62), str(show_title)[:26].upper(), fill=(229, 193, 88), font=f_org)
    sub_line = " • ".join([x for x in [show_date, venue_txt] if x]) or "OFFICIAL LIVE FIGHT NIGHT"
    d.text((196, 118), sub_line[:44], fill=(255, 255, 255), font=f_sub)

    d.rounded_rectangle([320, 252, 760, 304], radius=12, fill=(127, 29, 29), outline=(212, 175, 55), width=2)
    d.text((W // 2, 278), "🔥 HEADLINE MAIN EVENT", fill=(253, 230, 138), font=f_tag, anchor="mm")

    d.text((W // 2, 375), str(main_red or "RED CORNER")[:24].upper(), fill=(248, 113, 113), font=f_fgt, anchor="mm")
    d.text((W // 2, 445), "VS", fill=(229, 193, 88), font=f_vs, anchor="mm")
    d.text((W // 2, 515), str(main_blue or "BLUE CORNER")[:24].upper(), fill=(96, 165, 250), font=f_fgt, anchor="mm")

    qr_bytes = generate_qr_png_bytes(card_url, use_logo)
    qr_im = Image.open(io.BytesIO(qr_bytes)).convert("RGB").resize((240, 240), Image.NEAREST)
    d.rounded_rectangle([64, 620, 328, 884], radius=16, fill=(255, 255, 255), outline=(212, 175, 55), width=3)
    img.paste(qr_im, (76, 632))

    d.text((362, 650), "SCAN FOR LIVE RUNNING ORDER", fill=(229, 193, 88), font=f_tag)
    d.text((362, 700), "• Full bout order & live ring status", fill=(226, 232, 240), font=f_sub)
    d.text((362, 740), "• Vote Back Red / Blue & cheer fighters", fill=(226, 232, 240), font=f_sub)
    d.text((362, 780), "• Instant official results & Fight of the Night", fill=(226, 232, 240), font=f_sub)

    if spon_txt:
        d.text((60, 945), f"🤝 OFFICIAL SHOW SPONSOR: {spon_txt[:46]}", fill=(229, 193, 88), font=f_sm)
    d.text((60, 995), "Running a show? Get this live QR programme FREE → finalbell.streamlit.app/?view=info", fill=(148, 163, 184), font=_load_font(18, bold=True))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def build_ig_story_png_bytes(show_title, show_date, venue_txt, card_url, logo_b64="", spon_txt=""):
    W, H = 1080, 1920
    img = Image.new("RGB", (W, H), (10, 13, 20))
    d = ImageDraw.Draw(img)
    d.rectangle([28, 28, W - 28, H - 28], outline=(212, 175, 55), width=6)

    use_logo = logo_b64 or get_default_brand_logo_b64()
    if use_logo:
        try:
            lg = Image.open(io.BytesIO(base64.b64decode(use_logo))).convert("RGBA").resize((210, 210), Image.LANCZOS)
            _round_paste(img, lg, ((W - 210) // 2, 140), radius=28)
        except Exception:
            pass

    f_title = _load_font(56, bold=True)
    f_sub = _load_font(30, bold=True)
    f_cta = _load_font(38, bold=True)

    d.text((W // 2, 415), str(show_title)[:24].upper(), fill=(229, 193, 88), font=f_title, anchor="mm")
    d.text((W // 2, 485), "OFFICIAL LIVE FIGHT NIGHT PROGRAMME", fill=(255, 255, 255), font=f_sub, anchor="mm")
    if show_date or venue_txt:
        d.text((W // 2, 540), " • ".join([x for x in [show_date, venue_txt] if x])[:42], fill=(148, 163, 184), font=f_sub, anchor="mm")

    qr_bytes = generate_qr_png_bytes(card_url, use_logo)
    qr_im = Image.open(io.BytesIO(qr_bytes)).convert("RGB").resize((520, 520), Image.NEAREST)
    d.rounded_rectangle([255, 640, 825, 1210], radius=26, fill=(255, 255, 255), outline=(212, 175, 55), width=5)
    img.paste(qr_im, (280, 665))

    d.text((W // 2, 1295), "SCAN OR TAP LINK FOR LIVE BOUTS", fill=(229, 193, 88), font=f_cta, anchor="mm")
    d.text((W // 2, 1360), "Live Ring Status • Crowd Polls • Instant Results", fill=(226, 232, 240), font=f_sub, anchor="mm")

    if spon_txt:
        d.text((W // 2, 1540), f"🤝 SPONSOR: {spon_txt[:40]}", fill=(253, 230, 138), font=f_sub, anchor="mm")
    d.text((W // 2, 1790), "Powered by Final Bell Ringside", fill=(148, 163, 184), font=_load_font(24, bold=True), anchor="mm")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def build_personalized_sponsor_pdf_bytes(show_title, show_date, venue_txt, card_url, logo_b64=""):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    W, H = A4

    c.setFillColor(colors.HexColor("#0b0e14"))
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setStrokeColor(colors.HexColor("#d4af37"))
    c.setLineWidth(3)
    c.roundRect(22, 22, W - 44, H - 44, 16, fill=0, stroke=1)

    c.setFillColor(colors.HexColor("#141926"))
    c.roundRect(38, H - 144, W - 76, 106, 12, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#dc2626"))
    c.rect(38, H - 144, W - 76, 5, fill=1, stroke=0)

    use_logo = logo_b64 or get_default_brand_logo_b64()
    tx_x = 54
    if use_logo:
        try:
            c.drawImage(ImageReader(io.BytesIO(base64.b64decode(use_logo))), 50, H - 132, width=82, height=82, mask="auto")
            tx_x = 144
        except Exception:
            pass

    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 9)
    c.drawString(tx_x, H - 60, f"OFFICIAL SPONSORSHIP OPPORTUNITIES • {str(show_title)[:32].upper()}")
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 17.5)
    c.drawString(tx_x, H - 86, "PUT YOUR BUSINESS RINGSIDE ON FIGHT NIGHT")
    sub_dt = " • ".join([x for x in [show_date, venue_txt] if x]) or "Upcoming Live Boxing Event"
    c.setFillColor(colors.HexColor("#6ee7b7"))
    c.setFont("Helvetica-Bold", 9.8)
    c.drawString(tx_x, H - 108, sub_dt[:56])

    y = H - 172
    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 11.5)
    c.drawString(42, y, "WHY SPONSOR OUR LIVE DIGITAL FIGHT NIGHT PROGRAMME?")
    y -= 16
    c.setFillColor(colors.HexColor("#e2e8f0"))
    c.setFont("Helvetica", 9.8)
    c.drawString(42, y, "Spectators scan our QR posters & table cards to follow live bouts, vote & view results all night.")
    y -= 24

    tiers = [
        ("TIER 1: INDIVIDUAL BOUT SPONSOR (Suggested Rate: £35 – £50 per bout)", "• Your business name featured directly inside your sponsored bout card on every fan's phone.\n• Shoutout on our post-show official results recap graphic shared across social media.", "#181f30", "#3b4764"),
        ("TIER 2: OFFICIAL SHOW BANNER PARTNER (Suggested Rate: £75 – £120 per show)", "• Rotating banner with your logo, offer text & CLICKABLE LINK to your website or Instagram.\n• Displayed on the live spectator programme, venue TV screen & printed A4 QR entrance posters.", "#181f30", "#d4af37"),
        ("TIER 3: HEADLINE MAIN EVENT SPONSOR (Suggested Rate: £150 – £250+ per show)", "• Exclusive branding on the Main Event bout card + top sponsor slot on all A4 posters & table cards.\n• Featured on every boxer's shareable 1080x1080 'Fighting Tonight' Instagram promo graphic.", "#241b0d", "#e5c158"),
    ]
    for title, bullets, bg_hex, bd_hex in tiers:
        box_h = 92
        c.setFillColor(colors.HexColor(bg_hex))
        c.setStrokeColor(colors.HexColor(bd_hex))
        c.setLineWidth(1.5)
        c.roundRect(42, y - box_h, W - 84, box_h, 10, fill=1, stroke=1)
        c.setFillColor(colors.HexColor("#e5c158"))
        c.setFont("Helvetica-Bold", 10.5)
        c.drawString(56, y - 20, title)
        by = y - 38
        c.setFillColor(colors.white)
        c.setFont("Helvetica", 9.2)
        for ln in bullets.split("\n"):
            c.drawString(56, by, ln)
            by -= 14
        y -= (box_h + 12)

    c.setFillColor(colors.HexColor("#121622"))
    c.setStrokeColor(colors.HexColor("#d4af37"))
    c.setLineWidth(2)
    c.roundRect(42, 42, W - 84, 118, 12, fill=1, stroke=1)
    qr_bytes = generate_qr_png_bytes(card_url, use_logo)
    c.setFillColor(colors.white)
    c.roundRect(56, 53, 94, 94, 8, fill=1, stroke=0)
    c.drawImage(ImageReader(io.BytesIO(qr_bytes)), 60, 57, width=86, height=86)

    c.setFillColor(colors.HexColor("#e5c158"))
    c.setFont("Helvetica-Bold", 12.5)
    c.drawString(164, 130, f"SPONSOR {str(show_title)[:28].upper()}")
    c.setFillColor(colors.white)
    c.setFont("Helvetica", 9.5)
    c.drawString(164, 111, "1. Scan the QR code to preview the live mobile fight night programme.")
    c.drawString(164, 94, "2. Reply to the club with your logo, short offer text & website/Instagram link.")
    c.drawString(164, 77, "3. 100% of sponsorship goes directly towards supporting the club's show.")
    c.setFillColor(colors.HexColor("#94a3b8"))
    c.setFont("Helvetica-Bold", 8)
    c.drawString(164, 55, "Powered by Final Bell Ringside  •  finalbellringside@gmail.com")

    c.showPage()
    c.save()
    return buf.getvalue()

def build_launch_pack_zip_bytes(league_code, show_title, show_date, venue_txt, card_url, logo_b64="", spon_txt="", slogo_b64="", main_red="", main_blue=""):
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"01_{league_code}_A4_QR_Poster.pdf", build_qr_flyer_pdf_bytes(show_title, "SCAN-CARD", card_url, venue_txt, logo_b64, spon_txt, slogo_b64))
        zf.writestr(f"02_{league_code}_Table_Bar_Card.png", build_table_tent_png_bytes(show_title, "SCAN-CARD", card_url, venue_txt, logo_b64, spon_txt))
        zf.writestr(f"03_{league_code}_Instagram_Story_1080x1920.png", build_ig_story_png_bytes(show_title, show_date, venue_txt, card_url, logo_b64, spon_txt))
        zf.writestr(f"04_{league_code}_Main_Event_Poster_1080x1080.png", build_main_event_poster_png_bytes(show_title, main_red, main_blue, show_date, venue_txt, card_url, logo_b64, spon_txt))
        zf.writestr(f"05_{league_code}_Local_Sponsor_Pitch_Sheet.pdf", build_personalized_sponsor_pdf_bytes(show_title, show_date, venue_txt, card_url, logo_b64))
    zbuf.seek(0)
    return zbuf.getvalue()
