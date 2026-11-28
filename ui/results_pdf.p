import os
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
#  HEADER  (drawn on every page)
# ─────────────────────────────────────────────
def _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path=None):
    """
    lab_info keys: name, tagline, address, phone, email, website, logo_path

    Layout zones (left → right):
      [ LOGO ] [ lab name / tagline / address ] ........ [ contacts ] [ QR ]
    The QR sits in its own reserved right-corner strip on a white card, and
    all right-aligned contact text stops to the LEFT of that strip so the two
    can never overlap.
    """
    HEADER_H  = 96        # taller band to fit a larger logo + QR comfortably
    SUBBAR_H  = 18        # thin accent strip at the bottom of the header

    # ── Blue top band ──────────────────────────────────────────────────────
    _draw_filled_rect(c, 0, height - HEADER_H, width, HEADER_H, PRIMARY)

    band_top    = height
    band_bottom = height - HEADER_H

    # ── QR code: reserved top-right corner, on a white backing card ────────
    QR_SIZE      = 72
    QR_RIGHT_PAD = 14
    qr_x = width - QR_SIZE - QR_RIGHT_PAD
    qr_y = band_bottom + (HEADER_H - QR_SIZE) / 2          # vertically centred
    if qr_tmp_path and os.path.isfile(qr_tmp_path):
        # White card behind the QR so it scans cleanly against the blue band
        _draw_filled_rect(c, qr_x - 5, qr_y - 5, QR_SIZE + 10, QR_SIZE + 10,
                          WHITE, radius=5)
        c.drawImage(qr_tmp_path, qr_x, qr_y, width=QR_SIZE, height=QR_SIZE)
        contact_right_x = qr_x - 14   # contacts must stop before the QR card
    else:
        contact_right_x = width - 14

    # ── Logo (optional) — larger, vertically centred, far left ─────────────
    logo = lab_info.get("logo_path")
    text_start_x = 16
    LOGO_SIZE = 72
    if logo and os.path.isfile(logo):
        try:
            c.drawImage(
                logo, 16, band_bottom + (HEADER_H - LOGO_SIZE) / 2,
                width=LOGO_SIZE, height=LOGO_SIZE,
                preserveAspectRatio=True, mask="auto",
            )
            text_start_x = 16 + LOGO_SIZE + 14   # push text clear of the logo
        except Exception:
            pass

    # ── Lab name / tagline / address (left block) ──────────────────────────
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(text_start_x, height - 36, lab_info.get("name", "Laboratory"))

    c.setFont("Helvetica-Oblique", 9)
    c.setFillColor(colors.HexColor("#B3D4FF"))
    tagline = lab_info.get("tagline", "")
    if tagline:
        c.drawString(text_start_x, height - 50, tagline)

    c.setFont("Helvetica", 8)
    c.setFillColor(colors.HexColor("#CFE2FF"))
    address = lab_info.get("address", "")
    if address:
        c.drawString(text_start_x, height - 63, f"Address: {address}")

    # ── Contact info (right-aligned, stops before the QR card) ─────────────
    c.setFont("Helvetica", 8.5)
    c.setFillColor(WHITE)
    phone   = lab_info.get("phone", "")
    email   = lab_info.get("email", "")
    website = lab_info.get("website", "")
    if phone:
        c.drawRightString(contact_right_x, height - 30, f"Tel: {phone}")
    if email:
        c.drawRightString(contact_right_x, height - 44, email)
    if website:
        c.drawRightString(contact_right_x, height - 58, website)

    # ── Accent sub-bar ─────────────────────────────────────────────────────
    _draw_filled_rect(c, 0, band_bottom - SUBBAR_H, width, SUBBAR_H, ACCENT)
    c.setFillColor(WHITE)
    c.setFont("Helvetica-Bold", 8)
    c.drawRightString(width - 12, band_bottom - SUBBAR_H + 5,
                      lab_info.get("website", ""))

    return HEADER_H + SUBBAR_H   # total pixels consumed from top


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
    photo = patient.get("photo")
    ph_size = 58
    photo_drawn = False
    if photo and os.path.isfile(photo):
        try:
            c.drawImage(photo, width - ph_size - 22, y - (ph_size - 14),
                        width=ph_size, height=ph_size,
                        preserveAspectRatio=True, mask="auto")
            photo_drawn = True
        except Exception:
            photo_drawn = False

    # Right text column shifts left when a photo is present, so values never
    # run under the photo.
    col1_x = 20
    col3_x = 360 if photo_drawn else 390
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
#  SIGNATURE / FOOTER
# ─────────────────────────────────────────────
def _draw_footer(c, width, lab_info, performer=None, order_id=None, page_num=1, total_pages=1):
    """Draw the bottom footer band and signature block."""
    FOOTER_Y  = 90   # absolute y from bottom where signature block starts
    BAND_H    = 28   # blue footer bar height

    # ── Signature block ────────────────────────────────────────────────────
    sig_y = FOOTER_Y
    c.setStrokeColor(DARK_GREY)
    c.setLineWidth(0.6)
    # Two signature slots
    c.line(20, sig_y, 160, sig_y)
    c.line(width - 170, sig_y, width - 30, sig_y)

    c.setFont("Helvetica-Bold", 8.5)
    c.setFillColor(DARK_GREY)

    perf_name = "—"
    perf_role = "Authorized Staff"
    perf_desig = ""
    if performer:
        perf_name  = performer.get("full_name") or performer.get("username") or "—"
        perf_role  = performer.get("role", "Lab Technician").replace("_", " ").title()
        perf_desig = performer.get("designation", "")

    c.drawString(20, sig_y - 12, perf_name)
    c.setFont("Helvetica", 7.5)
    c.setFillColor(MID_GREY)
    c.drawString(20, sig_y - 22, f"{perf_role}{' – ' + perf_desig if perf_desig else ''}")
    c.setFont("Helvetica-Oblique", 7)
    c.drawString(20, sig_y + 3, "Authorised Signatory")

    # Right side: static "Lab Director" slot
    c.setFont("Helvetica-Bold", 8.5)
    c.setFillColor(DARK_GREY)
    c.drawString(width - 170, sig_y - 12, "Lab Director / Pathologist")
    c.setFont("Helvetica-Oblique", 7)
    c.drawString(width - 170, sig_y + 3, "Authorised Signatory")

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
):
    """
    Generate a professional lab-results PDF.

    lab_info (dict, optional):
        name, tagline, address, phone, email, website, logo_path

    performer (dict, optional):
        full_name / username, role, designation
    """
    if not HAS_REPORTLAB:
        raise ImportError("The 'reportlab' package is missing.")

    if lab_info is None:
        lab_info = {"name": lab_name}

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
                         order.get("id"), page_num, total_pages)
            c.showPage()
            page_num += 1
            consumed = _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path)
            y = height - consumed
            y = _draw_table_header(c, y)

        y = _draw_test_group_header(c, y, test_name, sample_type, width)

        for comp, item in pairs:
            if y < PAGE_MARGIN_BOTTOM + 20:
                _draw_footer(c, width, lab_info, performer,
                             order.get("id"), page_num, total_pages)
                c.showPage()
                page_num += 1
                consumed = _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path)
                y = height - consumed
                y = _draw_table_header(c, y)

            y = _draw_row(c, y, comp, item, row_index)
            row_index += 1

        # Test description note
        description = test.get("description")
        if description:
            if y < PAGE_MARGIN_BOTTOM + 40:
                _draw_footer(c, width, lab_info, performer,
                             order.get("id"), page_num, total_pages)
                c.showPage()
                page_num += 1
                consumed = _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path)
                y = height - consumed
                y = _draw_table_header(c, y)

            y -= 6
            style = ParagraphStyle("note", fontSize=7.5, textColor=MID_GREY,
                                   leading=10, leftIndent=10, fontName="Helvetica-Oblique")
            p = Paragraph(f"<b>ADVICE:</b> {description}", style)
            pw, ph = p.wrap(TABLE_RIGHT - 30, 200)
            if y - ph < PAGE_MARGIN_BOTTOM:
                _draw_footer(c, width, lab_info, performer,
                             order.get("id"), page_num, total_pages)
                c.showPage()
                page_num += 1
                consumed = _draw_header(c, width, height, lab_info, order, patient, qr_tmp_path)
                y = height - consumed
                y = _draw_table_header(c, y)
                y -= 6
            p.drawOn(c, 20, y - ph)
            y -= ph + 10

        y -= 4   # inter-test spacing

    # ─── Footer on last page ───────────────────────────────────────────────
    _draw_footer(c, width, lab_info, performer,
                 order.get("id"), page_num, total_pages)

    c.save()

    # Cleanup temp QR file
    if qr_tmp_path:
        try:
            os.remove(qr_tmp_path)
        except Exception:
            pass