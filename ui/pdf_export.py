import os
import re
from datetime import datetime
import tempfile

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
    HAS_REPORTLAB = True
except ImportError:
    HAS_REPORTLAB = False

try:
    import qrcode
    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False


# ─────────────────────────────────────────────
#  COLOUR PALETTE  (tweak to match your brand)
# ─────────────────────────────────────────────
PRIMARY        = colors.HexColor("#1565C0")   # deep blue  – header bar, accents
PRIMARY_LIGHT  = colors.HexColor("#E3F0FF")   # pale blue  – alternate row tint
ACCENT         = colors.HexColor("#0288D1")   # mid blue   – sub-header band
WHITE          = colors.white
BLACK          = colors.black
DARK_GREY      = colors.HexColor("#333333")
MID_GREY       = colors.HexColor("#666666")
LIGHT_GREY     = colors.HexColor("#EEEEEE")
RED_FLAG       = colors.HexColor("#D32F2F")
BLUE_FLAG      = colors.HexColor("#0277BD")
GREEN_OK       = colors.HexColor("#2E7D32")


# ─────────────────────────────────────────────
#  HELPERS
# ─────────────────────────────────────────────
def _auto_flag(value_str, ref_min, ref_max):
    if value_str is None or str(value_str).strip() == "":
        return ""
    try:
        v = float(str(value_str).strip())
    except ValueError:
        return ""
    if ref_min is not None and v < float(ref_min):
        return "Low"
    if ref_max is not None and v > float(ref_max):
        return "High"
    if ref_min is not None or ref_max is not None:
        return "Normal"
    return ""


def _ref_str(rmin, rmax):
    if rmin is not None and rmax is not None:
        return f"{rmin} – {rmax}"
    if rmin is not None:
        return f">= {rmin}"
    if rmax is not None:
        return f"<= {rmax}"
    return ""


def _generate_qr_data(lab_name, order, patient, items_with_components):
    lines = [f"LAB: {lab_name}",
             f"ORDER: #{order.get('id', 0):04d}",
             f"PATIENT: {patient.get('full_name', '—')}",
             f"DATE: {str(order.get('order_date', ''))[:10]}",
             "---"]
    for comp, item in items_with_components:
        val  = item.get("result_value", "N/A")
        name = comp.get("component_name", "Test")
        unit = item.get("unit") or comp.get("unit") or ""
        lines.append(f"{name}: {val} {unit}")
    return "\n".join(lines)


def _draw_filled_rect(c, x, y, w, h, fill_color, stroke=False, stroke_color=None, radius=0):
    c.setFillColor(fill_color)
    if stroke:
        c.setStrokeColor(stroke_color or fill_color)
        c.roundRect(x, y, w, h, radius, fill=1, stroke=1)
    else:
        c.roundRect(x, y, w, h, radius, fill=1, stroke=0)


# ─────────────────────────────────────────────
#  HEADER  (drawn on every page)  — REDESIGNED
# ─────────────────────────────────────────────
def _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path=None):
    """
    Professional / international report header.

    lab_info keys:
        name, tagline, address, phone, email, website, logo_path
        accreditation (optional)  e.g. "ISO 15189:2022"
        registration  (optional)  e.g. "Reg. No. LAB-2024-0918"

    Layout
        [ LOGO ]  Lab Name (brand color)                       [ QR ]
                  Tagline                                  Scan to verify
                  [ISO badge] [Reg. badge]
        ── Contact strip: Address | Tel | Email | Web (even cells) ──
        ── thin accent rule ──
    """
    TOP_ZONE_H = 84      # white zone: logo + name + badges
    STRIP_H    = 24      # contact strip
    ACCENT_H   = 3       # bottom accent rule
    TITLE_H    = 26       # "LABORATORY RESULTS" title band, below the accent rule
    HEADER_H   = TOP_ZONE_H + STRIP_H + ACCENT_H + TITLE_H

    LEFT  = 24
    RIGHT = width - 24

    # ── White top zone (explicit, so it sits on any page bg) ──────────────
    _draw_filled_rect(c, 0, height - TOP_ZONE_H, width, TOP_ZONE_H, WHITE)

    # ── QR (top-right) with caption — reserve its width first ─────────────
    QR = 52
    qr_x = RIGHT - QR
    qr_y = height - 16 - QR
    right_limit = RIGHT
    if qr_tmp_path and os.path.isfile(qr_tmp_path):
        c.setStrokeColor(LIGHT_GREY)
        c.setLineWidth(0.6)
        c.roundRect(qr_x - 3, qr_y - 3, QR + 6, QR + 6, 4, fill=0, stroke=1)
        c.drawImage(qr_tmp_path, qr_x, qr_y, width=QR, height=QR)
        c.setFont("Helvetica", 6)
        c.setFillColor(MID_GREY)
        c.drawCentredString(qr_x + QR / 2, qr_y - 10, "Scan to verify")
        right_limit = qr_x - 18

    # ── Logo (left) ───────────────────────────────────────────────────────
    LOGO = 56
    logo_y = height - 18 - LOGO
    text_x = LEFT
    logo = lab_info.get("logo_path")
    if logo and os.path.isfile(logo):
        try:
            c.drawImage(logo, LEFT, logo_y, width=LOGO, height=LOGO,
                        preserveAspectRatio=True, mask="auto")
            text_x = LEFT + LOGO + 16
        except Exception:
            pass

    # ── Lab name (brand color, auto-shrink to fit) ────────────────────────
    name  = lab_info.get("name", "Laboratory")
    fs    = 18
    max_w = right_limit - text_x
    c.setFont("Helvetica-Bold", fs)
    while c.stringWidth(name, "Helvetica-Bold", fs) > max_w and fs > 11:
        fs -= 1
        c.setFont("Helvetica-Bold", fs)
    c.setFillColor(PRIMARY)
    name_y = height - 34
    c.drawString(text_x, name_y, name)

    # ── Tagline ───────────────────────────────────────────────────────────
    tagline = lab_info.get("tagline", "")
    next_y = name_y - 15
    if tagline:
        c.setFont("Helvetica-Oblique", 9)
        c.setFillColor(MID_GREY)
        c.drawString(text_x, next_y, tagline)
        next_y -= 16

    # ── Accreditation / registration badges ───────────────────────────────
    badges = [b for b in (lab_info.get("accreditation"),
                          lab_info.get("registration")) if b]
    bx = text_x
    for label in badges:
        c.setFont("Helvetica-Bold", 7.5)
        tw = c.stringWidth(label, "Helvetica-Bold", 7.5)
        bw = tw + 12
        _draw_filled_rect(c, bx, next_y - 2, bw, 13,
                          colors.HexColor("#F2F8FF"), stroke=True,
                          stroke_color=colors.HexColor("#BCD9F5"), radius=3)
        c.setFillColor(BLUE_FLAG)
        c.drawString(bx + 6, next_y + 1.5, label)
        bx += bw + 8

    # ── Contact strip: even cells with labels ─────────────────────────────
    strip_y = height - TOP_ZONE_H - STRIP_H
    _draw_filled_rect(c, 0, strip_y, width, STRIP_H, PRIMARY)

    parts = []
    if lab_info.get("address"): parts.append(("ADDRESS", lab_info["address"]))
    if lab_info.get("phone"):   parts.append(("TEL",     lab_info["phone"]))
    if lab_info.get("email"):   parts.append(("EMAIL",   lab_info["email"]))
    if lab_info.get("website"): parts.append(("WEB",     lab_info["website"]))

    if parts:
        n = len(parts)
        cell_w = width / n
        for i, (label, val) in enumerate(parts):
            cx = i * cell_w
            # subtle divider between cells
            if i > 0:
                c.setStrokeColor(WHITE)
                c.setStrokeAlpha(0.22)
                c.setLineWidth(0.5)
                c.line(cx, strip_y + 4, cx, strip_y + STRIP_H - 4)
                c.setStrokeAlpha(1)
            # label
            c.setFont("Helvetica-Bold", 6.5)
            c.setFillColor(colors.HexColor("#A9CDF5"))
            c.drawCentredString(cx + cell_w / 2, strip_y + STRIP_H - 9, label)
            # value (auto-shrink to its cell)
            vfs = 8.5
            c.setFont("Helvetica", vfs)
            while (c.stringWidth(str(val), "Helvetica", vfs) > cell_w - 14
                   and vfs > 6):
                vfs -= 0.5
                c.setFont("Helvetica", vfs)
            c.setFillColor(WHITE)
            c.drawCentredString(cx + cell_w / 2, strip_y + 4, str(val))

    # ── Accent rule ───────────────────────────────────────────────────────
    _draw_filled_rect(c, 0, strip_y - ACCENT_H, width, ACCENT_H, ACCENT)

    # ── Document title — centred, bold, blue ───────────────────────────────
    title_y = strip_y - ACCENT_H - TITLE_H
    c.setFillColor(WHITE)
    c.rect(0, title_y, width, TITLE_H, fill=1, stroke=0)
    c.setFont("Helvetica-Bold", 13)
    c.setFillColor(PRIMARY)
    c.drawCentredString(width / 2, title_y + (TITLE_H / 2) - 4, "LABORATORY RESULTS")

    return HEADER_H   # total pixels consumed from top


# ─────────────────────────────────────────────
#  PATIENT INFO SECTION
# ─────────────────────────────────────────────
def _draw_patient_section(c, width, top_y, order, patient, lab_info):
    """Returns new y after drawing the patient section."""
    y = top_y - 10

    # ── Section header bar ─────────────────────────────────────────────────
    bar_h = 16
    _draw_filled_rect(c, 14, y - bar_h, width - 28, bar_h, PRIMARY_LIGHT)
    c.setFillColor(PRIMARY)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(20, y - bar_h + 4, "PATIENT INFORMATION")
    y -= bar_h + 6

    # ── Patient photo (right-most, spans the info rows) ────────────────────
    # Draw it FIRST so we know how much horizontal room the text columns have.
    # The frame is always reserved; it's left empty when no photo is set.
    photo = patient.get("photo")
    ph_size = 58
    ph_x = width - ph_size - 22
    ph_y = y - (ph_size - 14)
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.6)
    c.roundRect(ph_x, ph_y, ph_size, ph_size, 4, fill=0, stroke=1)
    if photo and os.path.isfile(photo):
        try:
            c.drawImage(photo, ph_x, ph_y, width=ph_size, height=ph_size,
                        preserveAspectRatio=True, mask="auto")
        except Exception:
            pass

    # Right text column always shifts left to leave room for the photo frame.
    col1_x = 20
    col3_x = 360
    line_h = 14

    def kv(canvas, x, cy, key, val, key_w=85):
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.setFillColor(MID_GREY)
        canvas.drawString(x, cy, key)
        canvas.setFont("Helvetica", 8.5)
        canvas.setFillColor(DARK_GREY)
        canvas.drawString(x + key_w, cy, str(val or "—"))

    kv(c, col1_x, y, "Patient Name:", patient.get("full_name", "—"))
    kv(c, col3_x, y, "Order ID:", f"#{order.get('id', 0):04d}")
    y -= line_h

    kv(c, col1_x, y, "Age / Gender:",
       f"{patient.get('age','—')} / {patient.get('gender','—')}")
    date_raw = str(order.get("order_date", ""))[:16].replace("T", " ")
    kv(c, col3_x, y, "Collected:", date_raw)
    y -= line_h

    kv(c, col1_x, y, "Phone:", patient.get("phone", "—"))
    kv(c, col3_x, y, "Reported:",
       datetime.now().strftime("%Y-%m-%d %H:%M"))
    y -= line_h

    kv(c, col1_x, y, "Next of Kin:", patient.get("next_of_kin", "—"))
    kv(c, col3_x, y, "NOK Phone:", patient.get("next_of_kin_phone", "—"))
    y -= line_h

    y -= 8
    # Divider
    c.setStrokeColor(PRIMARY)
    c.setLineWidth(0.8)
    c.line(14, y, width - 14, y)
    c.setLineWidth(0.4)
    return y - 8


# ─────────────────────────────────────────────
#  RESULTS TABLE
# ─────────────────────────────────────────────
COL_X = {
    "component": 20,
    "method":    165,
    "result":    270,
    "flag":      320,
    "unit":      370,
    "ref":       435,
}
TABLE_RIGHT = 580


def _draw_table_header(c, y):
    """Draw column header row. Returns new y."""
    bar_h = 16
    _draw_filled_rect(c, 14, y - bar_h, TABLE_RIGHT - 14, bar_h, PRIMARY)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 8.5)
    c.drawString(COL_X["component"], y - bar_h + 4, "Investigation")
    c.drawString(COL_X["method"],    y - bar_h + 4, "Method")
    c.drawString(COL_X["result"],    y - bar_h + 4, "Result")
    c.drawString(COL_X["flag"],      y - bar_h + 4, "Flag")
    c.drawString(COL_X["unit"],      y - bar_h + 4, "Unit")
    c.drawString(COL_X["ref"],       y - bar_h + 4, "Ref. Range")
    return y - bar_h - 2


def _draw_test_group_header(c, y, test_name, sample_type, width):
    """Pale-blue band for each test group. Returns new y."""
    band_h = 16
    _draw_filled_rect(c, 14, y - band_h, TABLE_RIGHT - 14, band_h, PRIMARY_LIGHT)
    c.setFillColor(PRIMARY)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(20, y - band_h + 4, test_name.upper())
    # Sample label right-aligned to the table edge so it never collides with
    # a long test-group name on the left.
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(ACCENT)
    c.drawRightString(TABLE_RIGHT - 8, y - band_h + 4, f"Sample: {sample_type}")
    return y - band_h - 2


def _draw_row(c, y, comp, item, row_index):
    """Draw a single result row. Returns new y."""
    ROW_H = 14

    # Alternate row background
    if row_index % 2 == 0:
        _draw_filled_rect(c, 14, y - ROW_H, TABLE_RIGHT - 14, ROW_H,
                          colors.HexColor("#F8FBFF"))

    val   = str(item.get("result_value") or "")
    rmin  = item.get("reference_min") or comp.get("reference_min")
    rmax  = item.get("reference_max") or comp.get("reference_max")
    flag  = item.get("flag") or _auto_flag(val, rmin, rmax)
    unit  = str(item.get("unit") or comp.get("unit") or "")
    ref   = _ref_str(rmin, rmax)
    meth  = str(comp.get("method") or "")

    text_y = y - ROW_H + 4

    c.setFont("Helvetica", 8.5)
    c.setFillColor(DARK_GREY)
    c.drawString(COL_X["component"], text_y, str(comp.get("component_name", "—")))

    c.setFont("Helvetica-Oblique", 7.5)
    c.setFillColor(MID_GREY)
    c.drawString(COL_X["method"], text_y, meth)

    # Result value – bold + colour if flagged
    if flag == "High":
        c.setFillColor(RED_FLAG)
        c.setFont("Helvetica-Bold", 8.5)
    elif flag == "Low":
        c.setFillColor(BLUE_FLAG)
        c.setFont("Helvetica-Bold", 8.5)
    else:
        c.setFillColor(DARK_GREY)
        c.setFont("Helvetica", 8.5)
    c.drawString(COL_X["result"], text_y, val)

    # Flag pill
    if flag in ("High", "Low"):
        pill_w, pill_h = 28, 10
        pill_x = COL_X["flag"]
        pill_y = y - ROW_H + 2
        pill_col = RED_FLAG if flag == "High" else BLUE_FLAG
        _draw_filled_rect(c, pill_x, pill_y, pill_w, pill_h, pill_col, radius=3)
        c.setFillColor(WHITE)
        c.setFont("Helvetica-Bold", 7)
        c.drawCentredString(pill_x + pill_w / 2, pill_y + 2, flag.upper())

    c.setFillColor(MID_GREY)
    c.setFont("Helvetica", 8)
    c.drawString(COL_X["unit"], text_y, unit)

    c.setFont("Helvetica", 8)
    c.setFillColor(DARK_GREY)
    c.drawString(COL_X["ref"], text_y, ref)

    # Bottom row border
    c.setStrokeColor(LIGHT_GREY)
    c.setLineWidth(0.3)
    c.line(14, y - ROW_H, TABLE_RIGHT, y - ROW_H)

    new_y = y - ROW_H

    # Remarks — on their own clear line below the row (never overlapping it)
    rem = item.get("remarks")
    if rem and rem != "Notes (optional)":
        REM_H = 12
        rem_text_y = new_y - REM_H + 3
        c.setFont("Helvetica-Oblique", 7.5)
        c.setFillColor(BLUE_FLAG)
        c.drawString(COL_X["component"] + 6, rem_text_y, f"\u25B8 {rem}")
        # faint separator under the remark
        c.setStrokeColor(LIGHT_GREY)
        c.setLineWidth(0.3)
        c.line(14, new_y - REM_H, TABLE_RIGHT, new_y - REM_H)
        new_y -= REM_H

    return new_y


# ─────────────────────────────────────────────
#  SIGNATORIES
# ─────────────────────────────────────────────
# Exactly two signatures print on the report, in this order:
#   1. Generated By — whoever was logged in when the PDF was produced (the
#      `performer` dict, built from auth.user in ui/results.py). The staff
#      table only stores a username/role (no real "full name" column), so
#      the printed name is derived from the username (see
#      _username_to_full_name below).
#   2. Verified by (Lab Manager) — looked up from staff_list by role, same
#      as before. This is the final sign-off step, so it prints last.
LAB_MANAGER_ROLES = ("laboratory_manager", "lab_manager", "labmanager", "manager")


def _norm_role(role):
    """Normalise a role string for tolerant matching."""
    return str(role or "").strip().lower().replace(" ", "_").replace("-", "_")


def _display_role(role):
    """'lab_technician' -> 'Lab Technician' for printing."""
    role = _norm_role(role)
    return role.replace("_", " ").title() if role else ""


def _username_to_full_name(username):
    """Staff only have a username (no full_name column), so the printed
    name is derived from it: 'john.doe' / 'john_doe' -> 'John Doe'."""
    parts = [p for p in re.split(r"[.\-_\s]+", str(username or "").strip()) if p]
    return " ".join(p.capitalize() for p in parts) if parts else str(username or "")


def _resolve_lab_manager(staff_list):
    """First staff member tagged as Lab Manager, for the verification slot.
    Blank name (handwritten signature line) if nobody is tagged."""
    match = next(
        (s for s in (staff_list or []) if _norm_role(s.get("role")) in LAB_MANAGER_ROLES),
        None,
    )
    name = ""
    if match:
        raw_name = (match.get("full_name") or match.get("username") or "").strip()
        name = _username_to_full_name(raw_name) if raw_name else ""
    return {"name": name, "role_label": "Verified by (Lab Manager)"}


def _resolve_generated_by(performer):
    """The logged-in user who generated the PDF — name derived from their
    username, role printed below it. Blank line if no performer given."""
    if not performer:
        return {"name": "", "role_label": "Generated By"}
    raw_name = performer.get("full_name") or performer.get("username") or ""
    name = _username_to_full_name(raw_name) if raw_name else ""
    role_label = _display_role(performer.get("role")) or "Generated By"
    return {"name": name, "role_label": role_label}


def _resolve_signatories(staff_list, performer=None):
    """Returns the 2 signatories to print: [Generated By, Verified by (Lab Manager)]."""
    return [_resolve_generated_by(performer), _resolve_lab_manager(staff_list)]


# ─────────────────────────────────────────────
#  SIGNATURE / FOOTER
# ─────────────────────────────────────────────
def _draw_footer(c, width, lab_info, performer=None, order_id=None,
                 page_num=1, total_pages=1, signatories=None):
    """Draw the bottom footer band and signature block."""
    FOOTER_Y  = 92   # absolute y from bottom where signature lines sit
    BAND_H    = 28   # blue footer bar height

    # ── Signatory columns (Generated By | Verified by Lab Manager) ─────────
    if not signatories:
        # Fallback: both slots blank, with role labels
        signatories = _resolve_signatories([])

    LEFT_MARGIN  = 24
    RIGHT_MARGIN = 24
    usable = width - LEFT_MARGIN - RIGHT_MARGIN
    n      = max(1, len(signatories))
    col_w  = usable / n
    # Role label can be long (e.g. "Verified by (Lab Manager)"), so the
    # signature line itself stays comfortably inside the column even with
    # 4 columns instead of 3.
    line_w = min(col_w - 24, 150)

    sig_y = FOOTER_Y
    for i, sig in enumerate(signatories):
        cx = LEFT_MARGIN + i * col_w

        # Signature line (blank space above it for the handwritten signature)
        c.setStrokeColor(DARK_GREY)
        c.setLineWidth(0.6)
        c.line(cx, sig_y, cx + line_w, sig_y)

        # Name (or blank) below the line
        c.setFont("Helvetica-Bold", 8.5)
        c.setFillColor(DARK_GREY)
        name = sig.get("name") or ""
        c.drawString(cx, sig_y - 12, name if name else "—")

        # Role / designation — shrink font slightly if the label is long so
        # it still fits inside its narrower column without truncating.
        role_label = sig.get("role_label", "")
        label_font_size = 7.5
        c.setFont("Helvetica", label_font_size)
        while (c.stringWidth(role_label, "Helvetica", label_font_size) > line_w
               and label_font_size > 6):
            label_font_size -= 0.5
            c.setFont("Helvetica", label_font_size)
        c.setFillColor(MID_GREY)
        c.drawString(cx, sig_y - 22, role_label)

    # ── Bottom blue band ───────────────────────────────────────────────────
    band_y = BAND_H - 2
    _draw_filled_rect(c, 0, 0, width, band_y + 2, PRIMARY)

    c.setFillColor(WHITE)
    c.setFont("Helvetica-Oblique", 7.5)
    c.drawString(14, 8, f"Generated by KodData Ltd Platform  |  Printed: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    c.setFont("Helvetica-Bold", 7.5)
    order_label = f"Order #{order_id:04d}" if order_id else ""
    c.drawRightString(width - 14, 8,
                      f"{order_label}   |   Page {page_num} of {total_pages}")


# ─────────────────────────────────────────────
#  MAIN PUBLIC FUNCTION
# ─────────────────────────────────────────────
def generate_results_pdf(
    filepath,
    lab_name,
    order,
    patient,
    tests_map,
    items_with_components,
    performer=None,
    lab_info=None,
    staff_list=None,
):
    """
    Generate a professional lab-results PDF.

    lab_info (dict, optional):
        name, tagline, address, phone, email, website, logo_path,
        accreditation (optional), registration (optional)

    performer (dict, optional):
        full_name / username, role — the logged-in user who generated this
        PDF. Prints as the first ("Generated By") signatory; the name is
        derived from the username since staff have no full_name column.

    staff_list (list[dict], optional):
        The staff table. The first staff member tagged as Lab Manager
        becomes the second signatory, labelled "Verified by (Lab Manager)"
        to represent final sign-off on the report. Blank (handwritten)
        signature line if nobody is tagged.
    """
    if not HAS_REPORTLAB:
        raise ImportError("The 'reportlab' package is missing.")

    if lab_info is None:
        lab_info = {"name": lab_name}

    # Resolve the two signing slots once, reused on every page footer.
    signatories = _resolve_signatories(staff_list, performer)

    width, height = A4

    # ── Pre-build QR code ─────────────────────────────────────────────────
    qr_tmp_path = None
    if HAS_QRCODE:
        qr_data = _generate_qr_data(lab_info.get("name", lab_name),
                                    order, patient, items_with_components)
        qr = qrcode.QRCode(version=1, box_size=8, border=1)
        qr.add_data(qr_data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
        img.save(tmp.name)
        tmp.close()
        qr_tmp_path = tmp.name

    # ── Group by test ──────────────────────────────────────────────────────
    by_test = {}
    for comp, item in items_with_components:
        tid = comp.get("test_id")
        by_test.setdefault(tid, []).append((comp, item))

    # ── Estimate page count (rough) ───────────────────────────────────────
    total_rows = sum(len(pairs) for pairs in by_test.values())
    ROWS_PAGE1  = 16   # conservative: first page has header + patient block
    ROWS_OTHERS = 28
    if total_rows <= ROWS_PAGE1:
        total_pages = 1
    else:
        extra = total_rows - ROWS_PAGE1
        total_pages = 1 + (extra + ROWS_OTHERS - 1) // ROWS_OTHERS

    c = canvas.Canvas(filepath, pagesize=A4)
    PAGE_MARGIN_BOTTOM = 100   # keep clear for footer

    # ─── PAGE 1 ────────────────────────────────────────────────────────────
    page_num = 1
    consumed = _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path)
    y = height - consumed
    y = _draw_patient_section(c, width, y, order, patient, lab_info)

    # Table header
    y = _draw_table_header(c, y)

    row_index = 0
    styles = getSampleStyleSheet()

    for tid, pairs in by_test.items():
        test        = tests_map.get(tid, {})
        test_name   = str(test.get("test_name", "Unknown Test"))
        sample_type = str(test.get("sample_type", "—"))

        # New page if not enough room for group header + at least one row
        if y < PAGE_MARGIN_BOTTOM + 40:
            _draw_footer(c, width, lab_info, performer,
                         order.get("id"), page_num, total_pages, signatories)
            c.showPage()
            page_num += 1
            consumed = _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path)
            y = height - consumed
            y = _draw_table_header(c, y)

        y = _draw_test_group_header(c, y, test_name, sample_type, width)

        for comp, item in pairs:
            if y < PAGE_MARGIN_BOTTOM + 20:
                _draw_footer(c, width, lab_info, performer,
                             order.get("id"), page_num, total_pages, signatories)
                c.showPage()
                page_num += 1
                consumed = _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path)
                y = height - consumed
                y = _draw_table_header(c, y)

            y = _draw_row(c, y, comp, item, row_index)
            row_index += 1

        y -= 4   # inter-test spacing

    # ─── Footer on last page ───────────────────────────────────────────────
    _draw_footer(c, width, lab_info, performer,
                 order.get("id"), page_num, total_pages, signatories)

    c.save()

    # Cleanup temp QR file
    if qr_tmp_path:
        try:
            os.remove(qr_tmp_path)
        except Exception:
            pass
