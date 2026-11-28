"""
permissions.py
==============
Role-based access control for the sidebar sections in main_app.py.

`admin` always has full access, regardless of what's listed below.
Every other role is restricted to exactly what's listed against each nav key.
A key with no entry here is open to every signed-in role by default.

This is enforced in two places (both required — hiding the sidebar button
alone is not security):
  1. main_app.py only renders nav buttons the current role can_access().
  2. main_app.py._switch() refuses to switch to a key the role can't access,
     even if something else (e.g. a quick-action callback) tries to.

It also determines each role's landing screen after login: main_app.py
defaults to the first key in NAV_ITEMS order that the role can_access(), so
removing "dashboard" for a role (as done below for receptionist) makes that
role land on whatever's next instead (Patients), with no special-casing.
"""

NAV_PERMISSIONS = {
    # Dashboard is open to everyone EXCEPT receptionist — front-desk staff
    # land straight on Patients instead (see main_app.py's default-screen
    # selection, which just picks the first accessible nav item).
    "dashboard": {
        "doctor", "physician", "nurse", "dentist", "radiologist",
        "pathologist", "pharmacist",
        "lab_tech", "lab_technician", "lab_technologist", "lab_assistant",
        "stock_manager", "accountant", "cashier", "dental_cashier",
    },
    # "patients" is the shared registry across departments — lab AND dental
    # front-desk roles both need it.
    "patients": {
        "receptionist", "dental_receptionist", "doctor", "physician", "nurse", "dentist",
        "radiologist", "pathologist", "pharmacist",
        "lab_tech", "lab_technician", "lab_technologist", "lab_assistant",
    },
    # Lab-specific: dental_receptionist/dental_cashier deliberately excluded —
    # "Orders" is lab test ordering, not relevant to dentistry front-desk work.
    "orders": {
        "receptionist", "doctor", "physician", "nurse", "dentist",
        "radiologist", "pathologist", "pharmacist",
        "lab_tech", "lab_technician", "lab_technologist", "lab_assistant",
    },
    "results": {
        "doctor", "physician", "pathologist",
        "lab_tech", "lab_technician", "lab_technologist", "lab_assistant",
    },
    "dental": {
        "dentist", "dental_receptionist", "dental_cashier",
    },
    # Lab-specific payments — dental billing lives inside the "dental" screen's
    # own Billing tab instead, so dental_receptionist/dental_cashier don't
    # need this lab-only screen.
    "payments": {
        "receptionist", "cashier", "accountant",
    },
    "reports": {
        "accountant",
    },
    "accounting": {
        "accountant",
    },
    "tests": {
        "stock_manager",
    },
    "staff":    set(),   # admin only
    "payroll":  {"accountant"},
    "settings": set(),   # admin only
}


def can_access(role: str, nav_key: str) -> bool:
    """Dashboard (or any key not listed) is open to everyone signed in."""
    if role == "admin":
        return True
    allowed = NAV_PERMISSIONS.get(nav_key)
    if allowed is None:
        return True
    return role in allowed


def allowed_keys(role: str, all_keys) -> list:
    """Filter an ordered list of nav keys down to what this role can see,
    preserving order."""
    return [k for k in all_keys if can_access(role, k)]


# ─────────────────────────────────────────────────────────────────────────────
# Tab-level permissions WITHIN the Dentistry screen (ui/dental.py).
#
# "dental" itself is a single nav key (see NAV_PERMISSIONS above), but it has
# several internal tabs with very different audiences: Charting/Prescriptions
# are clinical (dentist only), while Treatments/Appointments/Recalls/Billing
# are front-desk work a dental_receptionist or dental_cashier also needs.
# Enforced the same two-places way as can_access(): ui/dental.py only renders
# tab buttons the role can_access_dental_tab(), and its tab-switch function
# refuses to switch to a tab the role can't access.
# ─────────────────────────────────────────────────────────────────────────────
DENTAL_TAB_PERMISSIONS = {
    "charting":      {"dentist"},
    "treatments":    {"dentist", "dental_receptionist"},
    "appointments":  {"dentist", "dental_receptionist"},
    "prescriptions":  {"dentist"},
    "drug_inventory": {"dentist"},
    "recalls":        {"dentist", "dental_receptionist"},
    "billing":       {"dentist", "dental_receptionist", "dental_cashier"},
}


def can_access_dental_tab(role: str, tab_key: str) -> bool:
    if role == "admin":
        return True
    allowed = DENTAL_TAB_PERMISSIONS.get(tab_key)
    if allowed is None:
        return True
    return role in allowed
