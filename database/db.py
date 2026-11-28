import sqlite3
import hashlib
import sys
from datetime import datetime, timedelta, date
import random
from pathlib import Path

# Resolve next to the .exe when frozen, or next to the project root in dev —
# never relative to CWD, since a desktop shortcut can launch with any CWD.
if getattr(sys, "frozen", False):
    _DB_PATH = Path(sys.executable).parent / "lab_saas.db"
else:
    _DB_PATH = Path(__file__).parent.parent / "lab_saas.db"
DB_NAME = str(_DB_PATH)


# ─────────────────────────────────────────────────────────────────────────────
def connect():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


# ═════════════════════════════════════════════════════════════════════════════
# SOFT DELETE CONFIG
# Excluded tables: saas_licenses, saas_system_meta
# ═════════════════════════════════════════════════════════════════════════════
SOFT_DELETE_TABLES = [
    "saas_organizations",
    "saas_staff",
    "saas_patients",
    "saas_test_categories",
    "saas_tests",
    "saas_test_components",
    "saas_inventory_items",
    "saas_test_orders",
    "saas_payments",
    "saas_dental_procedures",
    "saas_dental_treatments",
    "saas_dental_payments",
    "saas_dental_appointments",
    "saas_dental_prescriptions",
    "saas_dental_drugs",
]

ACTIVE = "deleted_at IS NULL"


# ─────────────────────────────────────────────────────────────────────────────
def create_tables():
    conn   = connect()
    cursor = conn.cursor()
    cursor.execute("PRAGMA foreign_keys = ON")

    # ── ORGANIZATIONS ─────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_organizations (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL,
            logo       TEXT,
            email      TEXT,
            phone      TEXT,
            website    TEXT,
            address    TEXT,
            lab_reg_no TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMP
        )
    """)

    # ── DENTAL ORGANIZATION (separate identity for dentistry printouts —
    # falls back to saas_organizations above when no name is set here) ────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_organization (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT,
            logo       TEXT,
            email      TEXT,
            phone      TEXT,
            website    TEXT,
            address    TEXT,
            reg_no     TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── REPORT SETTINGS ───────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_report_settings (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            technician_name  TEXT,
            technician_title TEXT DEFAULT 'Laboratory In-Charge',
            signature_image  TEXT,
            stamp_image      TEXT,
            updated_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("SELECT COUNT(*) FROM saas_report_settings")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
            INSERT INTO saas_report_settings (technician_name, technician_title, signature_image, stamp_image)
            VALUES ('Dr. Sarah Nakato', 'Laboratory Manager', '', '')
        """)

    # ── STAFF ─────────────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_staff (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            username   TEXT UNIQUE NOT NULL,
            password   TEXT NOT NULL,
            role       TEXT DEFAULT 'lab_tech',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_payroll_profiles (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            staff_id      INTEGER NOT NULL UNIQUE,
            base_salary   REAL NOT NULL DEFAULT 0,
            allowance     REAL NOT NULL DEFAULT 0,
            deduction     REAL NOT NULL DEFAULT 0,
            currency      TEXT NOT NULL DEFAULT 'UGX',
            updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (staff_id) REFERENCES saas_staff (id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_payroll_runs (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            period        TEXT NOT NULL UNIQUE,
            status        TEXT NOT NULL DEFAULT 'Draft',
            total_gross   REAL NOT NULL DEFAULT 0,
            total_net     REAL NOT NULL DEFAULT 0,
            created_by    INTEGER,
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES saas_staff (id)
        )
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_payroll_items (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            payroll_run_id INTEGER NOT NULL,
            staff_id      INTEGER NOT NULL,
            base_salary   REAL NOT NULL DEFAULT 0,
            allowance     REAL NOT NULL DEFAULT 0,
            deduction     REAL NOT NULL DEFAULT 0,
            gross_pay     REAL NOT NULL DEFAULT 0,
            net_pay       REAL NOT NULL DEFAULT 0,
            UNIQUE (payroll_run_id, staff_id),
            FOREIGN KEY (payroll_run_id) REFERENCES saas_payroll_runs (id),
            FOREIGN KEY (staff_id) REFERENCES saas_staff (id)
        )
    """)

    # ── PATIENTS ──────────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_patients (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name         TEXT NOT NULL,
            age               INTEGER,
            gender            TEXT,
            phone             TEXT UNIQUE,
            nin               TEXT,
            passport          TEXT,
            weight            REAL,
            address           TEXT,
            next_of_kin       TEXT,
            next_of_kin_phone TEXT,
            photo             TEXT,
            created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at        TIMESTAMP
        )
    """)

    # ── TEST CATEGORIES ───────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_test_categories (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL UNIQUE,
            description TEXT,
            is_active   INTEGER NOT NULL DEFAULT 1,
            sort_order  INTEGER NOT NULL DEFAULT 0,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at  TIMESTAMP
        )
    """)

    # ── TESTS ─────────────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_tests (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            test_name   TEXT    NOT NULL,
            category_id INTEGER,
            sample_type TEXT,
            description TEXT,
            price       REAL    DEFAULT 0,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at  TIMESTAMP,
            FOREIGN KEY (category_id) REFERENCES saas_test_categories (id)
        )
    """)

    existing_test_cols = [
        row[1]
        for row in cursor.execute("PRAGMA table_info(saas_tests)").fetchall()
    ]
    new_test_cols = {
        "sample_type":     "TEXT",
        "description":     "TEXT",
        "category_id":     "INTEGER",
        "price":           "REAL DEFAULT 0",
        "category_legacy": "TEXT",
    }
    for col, col_type in new_test_cols.items():
        if col not in existing_test_cols:
            cursor.execute(f"ALTER TABLE saas_tests ADD COLUMN {col} {col_type}")

    if "category" in existing_test_cols:
        cursor.execute("""
            UPDATE saas_tests
            SET    category_legacy = category
            WHERE  category_legacy IS NULL AND category IS NOT NULL
        """)
        distinct_cats = cursor.execute(
            "SELECT DISTINCT category FROM saas_tests WHERE category IS NOT NULL"
        ).fetchall()
        for (cat_name,) in distinct_cats:
            cursor.execute(
                "INSERT OR IGNORE INTO saas_test_categories (name) VALUES (?)", (cat_name,)
            )
            cat_id = cursor.execute(
                "SELECT id FROM saas_test_categories WHERE name = ?", (cat_name,)
            ).fetchone()[0]
            cursor.execute("""
                UPDATE saas_tests SET category_id = ?
                WHERE category = ? AND category_id IS NULL
            """, (cat_id, cat_name))
        cursor.execute("UPDATE saas_tests SET category = NULL")

    # ── TEST COMPONENTS ───────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_test_components (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            test_id        INTEGER NOT NULL,
            component_name TEXT    NOT NULL,
            unit           TEXT,
            reference_min  REAL,
            reference_max  REAL,
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at     TIMESTAMP,
            FOREIGN KEY (test_id) REFERENCES saas_tests (id)
        )
    """)

    # ── INVENTORY ─────────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_inventory_items (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            name              TEXT    NOT NULL,
            description       TEXT,
            category          TEXT,
            unit              TEXT    NOT NULL,
            unit_cost         REAL    DEFAULT 0,
            quantity_in_stock REAL    NOT NULL DEFAULT 0,
            reorder_level     REAL    DEFAULT 0,
            supplier          TEXT,
            batch_number      TEXT,
            expiry_date       DATE,
            is_active         INTEGER NOT NULL DEFAULT 1,
            created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at        TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_test_inventory_defaults (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            test_id           INTEGER NOT NULL,
            inventory_item_id INTEGER NOT NULL,
            quantity_used     REAL    NOT NULL DEFAULT 1,
            notes             TEXT,
            created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (test_id, inventory_item_id),
            FOREIGN KEY (test_id)           REFERENCES saas_tests          (id),
            FOREIGN KEY (inventory_item_id) REFERENCES saas_inventory_items (id)
        )
    """)

    # ── TEST ORDERS ───────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_test_orders (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id INTEGER NOT NULL,
            staff_id   INTEGER,
            status     TEXT      DEFAULT 'Pending',
            order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES saas_patients (id),
            FOREIGN KEY (staff_id)   REFERENCES saas_staff    (id)
        )
    """)

    # Workflow/audit fields added incrementally so existing customer databases
    # upgrade in place without rebuilding the orders table.
    order_cols = {row[1] for row in cursor.execute(
        "PRAGMA table_info(saas_test_orders)").fetchall()}
    order_migrations = {
        "payment_authorized": "INTEGER NOT NULL DEFAULT 0",
        "authorization_reason": "TEXT",
        "authorized_by": "INTEGER",
        "authorized_at": "TIMESTAMP",
        "results_entered_by": "INTEGER",
        "results_entered_at": "TIMESTAMP",
        "verified_by": "INTEGER",
        "verified_at": "TIMESTAMP",
        "released_at": "TIMESTAMP",
        "cancel_reason": "TEXT",
    }
    for column, definition in order_migrations.items():
        if column not in order_cols:
            cursor.execute(
                f"ALTER TABLE saas_test_orders ADD COLUMN {column} {definition}")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_order_specimens (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id           INTEGER NOT NULL,
            accession_number   TEXT NOT NULL UNIQUE,
            sample_type        TEXT,
            container_type     TEXT,
            collected_by       INTEGER,
            collected_at       TIMESTAMP,
            received_by        INTEGER,
            received_at        TIMESTAMP,
            condition          TEXT DEFAULT 'Acceptable',
            status             TEXT NOT NULL DEFAULT 'Collected',
            rejection_reason   TEXT,
            recollection_notes TEXT,
            created_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at         TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (order_id) REFERENCES saas_test_orders (id),
            FOREIGN KEY (collected_by) REFERENCES saas_staff (id),
            FOREIGN KEY (received_by) REFERENCES saas_staff (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_order_inventory_usage (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id          INTEGER NOT NULL,
            inventory_item_id INTEGER NOT NULL,
            quantity_used     REAL    NOT NULL DEFAULT 1,
            unit_cost_at_use  REAL    DEFAULT 0,
            notes             TEXT,
            recorded_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (order_id)          REFERENCES saas_test_orders    (id),
            FOREIGN KEY (inventory_item_id) REFERENCES saas_inventory_items (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_inventory_movements (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            item_type      TEXT NOT NULL DEFAULT 'lab',
            item_id        INTEGER NOT NULL,
            movement_type  TEXT NOT NULL,
            quantity       REAL NOT NULL,
            balance_after  REAL NOT NULL,
            reference_type TEXT,
            reference_id   INTEGER,
            staff_id       INTEGER,
            notes          TEXT,
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_lab_inventory_quantity
        AFTER UPDATE OF quantity_in_stock ON saas_inventory_items
        WHEN NEW.quantity_in_stock <> OLD.quantity_in_stock
        BEGIN
          INSERT INTO saas_inventory_movements
            (item_type,item_id,movement_type,quantity,balance_after,notes)
          VALUES ('lab', NEW.id,
            CASE WHEN NEW.quantity_in_stock > OLD.quantity_in_stock THEN 'stock_in' ELSE 'usage' END,
            ABS(NEW.quantity_in_stock - OLD.quantity_in_stock), NEW.quantity_in_stock,
            'Automatic stock movement');
        END
    """)

    # ── RESULT ITEMS ──────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_result_items (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id      INTEGER NOT NULL,
            component_id  INTEGER NOT NULL,
            result_value  TEXT,
            unit          TEXT,
            reference_min REAL,
            reference_max REAL,
            flag          TEXT,
            remarks       TEXT,
            recorded_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (order_id)     REFERENCES saas_test_orders     (id),
            FOREIGN KEY (component_id) REFERENCES saas_test_components (id)
        )
    """)
    result_cols = {row[1] for row in cursor.execute(
        "PRAGMA table_info(saas_result_items)").fetchall()}
    for column, definition in {
        "recorded_by": "INTEGER",
        "updated_at": "TIMESTAMP",
    }.items():
        if column not in result_cols:
            cursor.execute(
                f"ALTER TABLE saas_result_items ADD COLUMN {column} {definition}")

    # ── PAYMENTS ──────────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_payments (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id   INTEGER NOT NULL,
            patient_id INTEGER NOT NULL,
            amount     REAL    NOT NULL,
            balance    REAL    DEFAULT 0,
            method     TEXT    DEFAULT 'Cash',
            status     TEXT    DEFAULT 'Paid',
            paid_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at TIMESTAMP,
            FOREIGN KEY (order_id)   REFERENCES saas_test_orders (id),
            FOREIGN KEY (patient_id) REFERENCES saas_patients    (id)
        )
    """)
    payment_cols = {row[1] for row in cursor.execute(
        "PRAGMA table_info(saas_payments)").fetchall()}
    for column, definition in {
        "reference": "TEXT",
        "received_by": "INTEGER",
    }.items():
        if column not in payment_cols:
            cursor.execute(
                f"ALTER TABLE saas_payments ADD COLUMN {column} {definition}")

    # ── BOOKS OF ACCOUNT ──────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_chart_of_accounts (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            code           TEXT    NOT NULL UNIQUE,
            name           TEXT    NOT NULL,
            account_type   TEXT    NOT NULL,   -- asset|liability|equity|revenue|expense
            normal_balance TEXT    NOT NULL,   -- debit|credit
            is_system      INTEGER NOT NULL DEFAULT 0,
            is_active      INTEGER NOT NULL DEFAULT 1,
            parent_id      INTEGER REFERENCES saas_chart_of_accounts (id),
            created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_journal_entries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_date  DATE    NOT NULL DEFAULT (date('now')),
            reference   TEXT,
            description TEXT    NOT NULL,
            source_type TEXT    NOT NULL,    -- expense|manual
            source_id   INTEGER,
            is_posted   INTEGER NOT NULL DEFAULT 1,
            created_by  INTEGER REFERENCES saas_staff (id),
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_journal_lines (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            journal_entry_id INTEGER NOT NULL REFERENCES saas_journal_entries (id) ON DELETE CASCADE,
            account_id       INTEGER NOT NULL REFERENCES saas_chart_of_accounts (id),
            debit            REAL    NOT NULL DEFAULT 0,
            credit           REAL    NOT NULL DEFAULT 0,
            memo             TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_expenses (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_date     DATE    NOT NULL DEFAULT (date('now')),
            account_id       INTEGER NOT NULL REFERENCES saas_chart_of_accounts (id),
            amount           REAL    NOT NULL,
            description      TEXT    NOT NULL,
            payment_method   TEXT    NOT NULL DEFAULT 'cash',  -- cash|payable
            paid_by          INTEGER REFERENCES saas_staff (id),
            journal_entry_id INTEGER REFERENCES saas_journal_entries (id),
            created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_reconciliations (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            recon_date    DATE    NOT NULL UNIQUE,
            expected_cash REAL    NOT NULL DEFAULT 0,
            actual_cash   REAL    NOT NULL DEFAULT 0,
            variance      REAL    NOT NULL DEFAULT 0,
            notes         TEXT,
            reconciled_by INTEGER REFERENCES saas_staff (id),
            created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ── DENTISTRY ─────────────────────────────────────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_procedures (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT    NOT NULL,
            category    TEXT,
            description TEXT,
            price       REAL    DEFAULT 0,
            created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at  TIMESTAMP
        )
    """)
    existing_procedure_cols = [
        row[1] for row in cursor.execute("PRAGMA table_info(saas_dental_procedures)").fetchall()
    ]
    if "cost_price" not in existing_procedure_cols:
        cursor.execute("ALTER TABLE saas_dental_procedures ADD COLUMN cost_price REAL DEFAULT 0")

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_chart (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id    INTEGER NOT NULL,
            tooth_number  TEXT    NOT NULL,   -- FDI notation, e.g. '11', '48'
            condition     TEXT    NOT NULL DEFAULT 'Healthy',
            notes         TEXT,
            updated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (patient_id, tooth_number),
            FOREIGN KEY (patient_id) REFERENCES saas_patients (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_treatments (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id     INTEGER NOT NULL,
            staff_id       INTEGER,
            status         TEXT      DEFAULT 'Planned',  -- Planned|In Progress|Completed|Cancelled
            chief_complaint TEXT,
            treatment_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at     TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES saas_patients (id),
            FOREIGN KEY (staff_id)   REFERENCES saas_staff    (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_treatment_items (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            treatment_id  INTEGER NOT NULL,
            procedure_id  INTEGER NOT NULL,
            tooth_numbers TEXT,    -- comma-separated FDI codes, or '' for whole-mouth procedures
            price         REAL    NOT NULL DEFAULT 0,
            status        TEXT    NOT NULL DEFAULT 'Planned',  -- Planned|Completed
            notes         TEXT,
            recorded_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (treatment_id) REFERENCES saas_dental_treatments (id),
            FOREIGN KEY (procedure_id) REFERENCES saas_dental_procedures (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_payments (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            treatment_id INTEGER NOT NULL,
            patient_id   INTEGER NOT NULL,
            amount       REAL    NOT NULL,
            balance      REAL    DEFAULT 0,
            method       TEXT    DEFAULT 'Cash',
            status       TEXT    DEFAULT 'Paid',
            paid_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at   TIMESTAMP,
            FOREIGN KEY (treatment_id) REFERENCES saas_dental_treatments (id),
            FOREIGN KEY (patient_id)   REFERENCES saas_patients          (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_appointments (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id      INTEGER NOT NULL,
            staff_id        INTEGER,
            appointment_at  TIMESTAMP NOT NULL,
            duration_mins   INTEGER NOT NULL DEFAULT 30,
            reason          TEXT,
            status          TEXT      DEFAULT 'Scheduled',  -- Scheduled|Confirmed|Completed|Cancelled|No-Show
            notes           TEXT,
            created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at      TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES saas_patients (id),
            FOREIGN KEY (staff_id)   REFERENCES saas_staff    (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_prescriptions (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            treatment_id  INTEGER,
            patient_id    INTEGER NOT NULL,
            staff_id      INTEGER,
            prescribed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            notes         TEXT,
            deleted_at    TIMESTAMP,
            FOREIGN KEY (treatment_id) REFERENCES saas_dental_treatments (id),
            FOREIGN KEY (patient_id)   REFERENCES saas_patients          (id),
            FOREIGN KEY (staff_id)     REFERENCES saas_staff             (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_prescription_items (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            prescription_id INTEGER NOT NULL,
            drug_name       TEXT    NOT NULL,
            dosage          TEXT,
            frequency       TEXT,
            duration        TEXT,
            instructions    TEXT,
            FOREIGN KEY (prescription_id) REFERENCES saas_dental_prescriptions (id)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_recalls (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            patient_id   INTEGER NOT NULL,
            treatment_id INTEGER,
            due_date     DATE    NOT NULL,
            reason       TEXT,
            status       TEXT      DEFAULT 'Pending',  -- Pending|Contacted|Completed|Cancelled
            notes        TEXT,
            created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id)   REFERENCES saas_patients          (id),
            FOREIGN KEY (treatment_id) REFERENCES saas_dental_treatments (id)
        )
    """)

    # ── DENTAL DRUG CATALOG (so prescriptions select instead of typing) ───────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_dental_drugs (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            name              TEXT    NOT NULL UNIQUE,
            category          TEXT,
            default_dosage    TEXT,
            default_frequency TEXT,
            default_duration  TEXT,
            unit              TEXT    DEFAULT 'tablets',
            quantity_in_stock REAL    NOT NULL DEFAULT 0,
            reorder_level     REAL    NOT NULL DEFAULT 0,
            unit_cost         REAL    DEFAULT 0,
            supplier          TEXT,
            batch_number      TEXT,
            expiry_date       DATE,
            is_active         INTEGER NOT NULL DEFAULT 1,
            created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            deleted_at        TIMESTAMP
        )
    """)

    existing_drug_cols = [
        row[1] for row in cursor.execute("PRAGMA table_info(saas_dental_drugs)").fetchall()
    ]
    new_drug_cols = {
        "unit":              "TEXT DEFAULT 'tablets'",
        "quantity_in_stock": "REAL NOT NULL DEFAULT 0",
        "reorder_level":     "REAL NOT NULL DEFAULT 0",
        "unit_cost":         "REAL DEFAULT 0",
        "supplier":          "TEXT",
        "batch_number":      "TEXT",
        "expiry_date":       "DATE",
    }
    for col, col_type in new_drug_cols.items():
        if col not in existing_drug_cols:
            cursor.execute(f"ALTER TABLE saas_dental_drugs ADD COLUMN {col} {col_type}")
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS trg_dental_drug_quantity
        AFTER UPDATE OF quantity_in_stock ON saas_dental_drugs
        WHEN NEW.quantity_in_stock <> OLD.quantity_in_stock
        BEGIN
          INSERT INTO saas_inventory_movements
            (item_type,item_id,movement_type,quantity,balance_after,notes)
          VALUES ('dental', NEW.id,
            CASE WHEN NEW.quantity_in_stock > OLD.quantity_in_stock THEN 'stock_in' ELSE 'usage' END,
            ABS(NEW.quantity_in_stock - OLD.quantity_in_stock), NEW.quantity_in_stock,
            'Automatic stock movement');
        END
    """)

    existing_rx_item_cols = [
        row[1] for row in cursor.execute("PRAGMA table_info(saas_dental_prescription_items)").fetchall()
    ]
    if "quantity" not in existing_rx_item_cols:
        cursor.execute("ALTER TABLE saas_dental_prescription_items ADD COLUMN quantity REAL")

    # ── SYSTEM META (key/value preferences store) ──────────────────────────────
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS saas_system_meta (
            key   TEXT PRIMARY KEY,
            value TEXT
        )
    """)

    conn.commit()
    _ensure_soft_delete_columns(cursor)
    conn.commit()
    conn.close()
    print("[OK] Database created / migrated successfully!")


# ═════════════════════════════════════════════════════════════════════════════
# SOFT-DELETE HELPERS
#
# Every UI delete action should go through delete_record()/soft_delete(), not
# hard_delete(). Soft delete just stamps deleted_at and never touches rows
# that other tables reference via FK (orders -> patients, components -> tests,
# etc.), so it can never trip a foreign-key violation. hard_delete() is kept
# only for genuinely permanent purges (e.g. an "Empty Trash" action) and
# disables FK enforcement for that one statement so a deliberate purge of a
# parent row is never blocked by orphaned children either.
# ═════════════════════════════════════════════════════════════════════════════
def _ensure_soft_delete_columns(cursor):
    added = []
    for table in SOFT_DELETE_TABLES:
        exists = cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone()
        if not exists:
            continue
        cols = [r[1] for r in cursor.execute(f"PRAGMA table_info({table})").fetchall()]
        if "deleted_at" not in cols:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN deleted_at TIMESTAMP")
            added.append(table)
    if added:
        print(f"  -> Added deleted_at to: {', '.join(added)}")


def _assert_soft_delete_table(table):
    if table not in SOFT_DELETE_TABLES:
        raise ValueError(f"'{table}' is not configured for soft delete.")


def delete_record(table, row_id):
    """Preferred entry point for every 'Delete' button in the UI.

    Always soft-deletes — never raises a foreign-key error, since the row
    stays in place (just hidden from list_active()) and anything still
    pointing at it keeps working.
    """
    return soft_delete(table, row_id)


def soft_delete(table, row_id):
    _assert_soft_delete_table(table)
    conn = connect()
    cursor = conn.cursor()
    cursor.execute(
        f"UPDATE {table} SET deleted_at = CURRENT_TIMESTAMP WHERE id = ? AND deleted_at IS NULL",
        (row_id,)
    )
    changed = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return changed


def restore(table, row_id):
    _assert_soft_delete_table(table)
    conn = connect()
    cursor = conn.cursor()
    cursor.execute(
        f"UPDATE {table} SET deleted_at = NULL WHERE id = ? AND deleted_at IS NOT NULL",
        (row_id,)
    )
    changed = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return changed


def hard_delete(table, row_id):
    """Permanently erase a row — only for explicit 'Empty Trash' actions.

    Foreign keys are switched off for this single connection/statement so a
    deliberate permanent purge can never fail with an IntegrityError just
    because some other (possibly also-trashed) row still references it.
    """
    conn = connect()
    conn.execute("PRAGMA foreign_keys = OFF")
    cursor = conn.cursor()
    cursor.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))
    changed = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return changed


def list_active(table, columns="*"):
    _assert_soft_delete_table(table)
    conn = connect()
    cursor = conn.cursor()
    rows = cursor.execute(
        f"SELECT {columns} FROM {table} WHERE {ACTIVE} ORDER BY id"
    ).fetchall()
    conn.close()
    return rows


def list_trashed(table, columns="*"):
    _assert_soft_delete_table(table)
    conn = connect()
    cursor = conn.cursor()
    rows = cursor.execute(
        f"SELECT {columns} FROM {table} WHERE deleted_at IS NOT NULL ORDER BY deleted_at DESC"
    ).fetchall()
    conn.close()
    return rows


# ── HELPER: get or create a category ─────────────────────────────────────────
def get_or_create_category(cursor, name):
    cursor.execute("SELECT id, deleted_at FROM saas_test_categories WHERE name = ?", (name,))
    row = cursor.fetchone()
    if row:
        cat_id, deleted_at = row
        if deleted_at is not None:
            cursor.execute(
                "UPDATE saas_test_categories SET deleted_at = NULL WHERE id = ?", (cat_id,)
            )
        return cat_id
    cursor.execute("INSERT INTO saas_test_categories (name) VALUES (?)", (name,))
    return cursor.lastrowid


# ── INVENTORY HELPERS ─────────────────────────────────────────────────────────
def add_inventory_item(name, unit, category=None, description=None,
                       unit_cost=0, quantity_in_stock=0, reorder_level=0,
                       supplier=None, batch_number=None, expiry_date=None):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saas_inventory_items
            (name, description, category, unit, unit_cost,
             quantity_in_stock, reorder_level, supplier, batch_number, expiry_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (name, description, category, unit, unit_cost,
          quantity_in_stock, reorder_level, supplier, batch_number, expiry_date))
    item_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return item_id


def link_inventory_to_test(test_id, inventory_item_id, quantity_used=1, notes=None):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saas_test_inventory_defaults
            (test_id, inventory_item_id, quantity_used, notes)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(test_id, inventory_item_id)
        DO UPDATE SET quantity_used = excluded.quantity_used,
                      notes         = excluded.notes
    """, (test_id, inventory_item_id, quantity_used, notes))
    conn.commit()
    conn.close()


def record_order_inventory_usage(order_id, inventory_item_id, quantity_used, notes=None):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT unit_cost FROM saas_inventory_items WHERE id = ?", (inventory_item_id,)
    )
    row = cursor.fetchone()
    unit_cost_at_use = row[0] if row else 0
    cursor.execute("""
        INSERT INTO saas_order_inventory_usage
            (order_id, inventory_item_id, quantity_used, unit_cost_at_use, notes)
        VALUES (?, ?, ?, ?, ?)
    """, (order_id, inventory_item_id, quantity_used, unit_cost_at_use, notes))
    cursor.execute("""
        UPDATE saas_inventory_items
        SET    quantity_in_stock = MAX(0, quantity_in_stock - ?),
               updated_at        = CURRENT_TIMESTAMP
        WHERE  id = ?
    """, (quantity_used, inventory_item_id))
    conn.commit()
    conn.close()


def get_low_stock_items():
    conn = connect()
    cursor = conn.cursor()
    rows = cursor.execute("""
        SELECT id, name, category, unit, quantity_in_stock, reorder_level, supplier
        FROM   saas_inventory_items
        WHERE  is_active = 1 AND deleted_at IS NULL
          AND  quantity_in_stock <= reorder_level
        ORDER  BY quantity_in_stock ASC
    """).fetchall()
    conn.close()
    return rows


# ═════════════════════════════════════════════════════════════════════════════
# BOOKS OF ACCOUNT — chart of accounts, journal, expenses, reconciliation
# ═════════════════════════════════════════════════════════════════════════════
LAB_ACCOUNTS = [
    # code,   name,                                     type,        normal_balance, is_system
    ("1001", "Cash",                                     "asset",     "debit",  1),
    ("1002", "Bank",                                     "asset",     "debit",  1),
    ("1100", "Accounts Receivable",                       "asset",     "debit",  1),
    ("1200", "Inventory — Reagents & Consumables",        "asset",     "debit",  1),
    ("2001", "Accounts Payable",                          "liability", "credit", 1),
    ("2100", "Accrued Expenses",                          "liability", "credit", 0),
    ("3001", "Owner's Capital",                           "equity",    "credit", 1),
    ("3002", "Retained Earnings",                         "equity",    "credit", 1),
    ("4001", "Lab Test Revenue",                          "revenue",   "credit", 1),
    ("4100", "Discounts Given",                           "revenue",   "debit",  1),
    ("5001", "Cost of Reagents & Consumables Used",       "expense",   "debit",  1),
    ("6001", "Rent Expense",                              "expense",   "debit",  0),
    ("6002", "Utilities Expense",                         "expense",   "debit",  0),
    ("6003", "Salaries Expense",                          "expense",   "debit",  0),
    ("6004", "Equipment Maintenance Expense",             "expense",   "debit",  0),
    ("6005", "Miscellaneous Expense",                     "expense",   "debit",  0),
]


def seed_chart_of_accounts():
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM saas_chart_of_accounts")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return
    cursor.executemany("""
        INSERT INTO saas_chart_of_accounts (code, name, account_type, normal_balance, is_system)
        VALUES (?, ?, ?, ?, ?)
    """, LAB_ACCOUNTS)
    conn.commit()
    conn.close()
    print(f"[OK] {len(LAB_ACCOUNTS)} chart-of-accounts entries seeded!")


def create_journal_entry(entry_date, description, source_type, source_id=None,
                          reference=None, created_by=None, cursor=None):
    """Insert a journal_entries row. Pass an open `cursor` to participate in a
    caller's transaction (e.g. alongside the expense row); otherwise this
    opens and commits its own connection."""
    owns_conn = cursor is None
    conn = None
    if owns_conn:
        conn = connect()
        cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saas_journal_entries
            (entry_date, reference, description, source_type, source_id, created_by)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (entry_date, reference, description, source_type, source_id, created_by))
    entry_id = cursor.lastrowid
    if owns_conn:
        conn.commit()
        conn.close()
    return entry_id


def add_journal_line(entry_id, account_id, debit=0, credit=0, memo=None, cursor=None):
    """Exactly one of debit/credit should be non-zero. Pass an open `cursor`
    to participate in a caller's transaction."""
    owns_conn = cursor is None
    conn = None
    if owns_conn:
        conn = connect()
        cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saas_journal_lines (journal_entry_id, account_id, debit, credit, memo)
        VALUES (?, ?, ?, ?, ?)
    """, (entry_id, account_id, debit, credit, memo))
    if owns_conn:
        conn.commit()
        conn.close()


def post_expense(expense_date, account_id, amount, description,
                  payment_method="cash", paid_by=None):
    """Records an expense AND posts its journal entry atomically:
        DR  <account_id>                 (the expense account chosen)
            CR  Cash (1001)               if payment_method == "cash"
            CR  Accrued Expenses (2100)   if payment_method == "payable"
    Returns the new expense row id.
    """
    conn = connect()
    cursor = conn.cursor()
    try:
        credit_code = "1001" if payment_method == "cash" else "2100"
        cursor.execute(
            "SELECT id FROM saas_chart_of_accounts WHERE code = ?", (credit_code,)
        )
        credit_account_id = cursor.fetchone()[0]

        entry_id = create_journal_entry(
            entry_date=expense_date,
            description=description,
            source_type="expense",
            reference=f"EXP-{expense_date}",
            cursor=cursor,
        )
        add_journal_line(entry_id, account_id, debit=amount,
                          memo=description, cursor=cursor)
        add_journal_line(entry_id, credit_account_id, credit=amount,
                          memo=description, cursor=cursor)

        cursor.execute("""
            INSERT INTO saas_expenses
                (expense_date, account_id, amount, description,
                 payment_method, paid_by, journal_entry_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (expense_date, account_id, amount, description,
              payment_method, paid_by, entry_id))
        expense_id = cursor.lastrowid
        conn.commit()
        return expense_id
    finally:
        conn.close()


def get_expenses(start_date=None, end_date=None):
    conn = connect()
    cursor = conn.cursor()
    q = """
        SELECT e.id, e.expense_date, a.code, a.name, e.description,
               e.amount, e.payment_method, s.username
        FROM   saas_expenses e
        JOIN   saas_chart_of_accounts a ON a.id = e.account_id
        LEFT JOIN saas_staff s ON s.id = e.paid_by
    """
    params = []
    if start_date and end_date:
        q += " WHERE e.expense_date BETWEEN ? AND ?"
        params = [start_date, end_date]
    q += " ORDER BY e.expense_date DESC, e.id DESC"
    rows = cursor.execute(q, params).fetchall()
    conn.close()
    return rows


def journal_entries_for_range(start_date, end_date):
    conn = connect()
    cursor = conn.cursor()
    rows = cursor.execute("""
        SELECT id, entry_date, reference, description, source_type
        FROM   saas_journal_entries
        WHERE  entry_date BETWEEN ? AND ?
        ORDER  BY entry_date DESC, id DESC
    """, (start_date, end_date)).fetchall()
    conn.close()
    return rows


def get_journal_entry_lines(entry_id):
    conn = connect()
    cursor = conn.cursor()
    rows = cursor.execute("""
        SELECT l.id, a.code, a.name, l.debit, l.credit, l.memo
        FROM   saas_journal_lines l
        JOIN   saas_chart_of_accounts a ON a.id = l.account_id
        WHERE  l.journal_entry_id = ?
        ORDER  BY l.id
    """, (entry_id,)).fetchall()
    conn.close()
    return rows


def trial_balance(start_date=None, end_date=None):
    """Returns one row per active account:
    (code, name, account_type, normal_balance, debit_total, credit_total)."""
    conn = connect()
    cursor = conn.cursor()
    q = """
        SELECT a.code, a.name, a.account_type, a.normal_balance,
               COALESCE(SUM(l.debit), 0)  AS debit_total,
               COALESCE(SUM(l.credit), 0) AS credit_total
        FROM   saas_chart_of_accounts a
        LEFT JOIN saas_journal_lines l ON l.account_id = a.id
        LEFT JOIN saas_journal_entries j ON j.id = l.journal_entry_id
    """
    params = []
    q += " WHERE a.is_active = 1"
    if start_date and end_date:
        q += " AND (j.entry_date IS NULL OR j.entry_date BETWEEN ? AND ?)"
        params = [start_date, end_date]
    q += " GROUP BY a.id ORDER BY a.code"
    rows = cursor.execute(q, params).fetchall()
    conn.close()
    return rows


def add_account(code, name, account_type, normal_balance):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saas_chart_of_accounts (code, name, account_type, normal_balance)
        VALUES (?, ?, ?, ?)
    """, (code, name, account_type, normal_balance))
    acc_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return acc_id


def list_accounts(include_inactive=True):
    conn = connect()
    cursor = conn.cursor()
    q = "SELECT id, code, name, account_type, normal_balance, is_system, is_active FROM saas_chart_of_accounts"
    if not include_inactive:
        q += " WHERE is_active = 1"
    q += " ORDER BY code"
    rows = cursor.execute(q).fetchall()
    conn.close()
    return rows


def toggle_account_active(account_id):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT is_system, is_active FROM saas_chart_of_accounts WHERE id = ?", (account_id,)
    )
    row = cursor.fetchone()
    if not row or row[0] == 1:
        conn.close()
        return False
    cursor.execute(
        "UPDATE saas_chart_of_accounts SET is_active = ? WHERE id = ?",
        (0 if row[1] else 1, account_id)
    )
    conn.commit()
    conn.close()
    return True


def get_expected_cash(recon_date):
    """Sum of cash payments received on this date — the lab's equivalent of
    pharmacy's 'cash sales', since payments ARE the revenue event here."""
    conn = connect()
    cursor = conn.cursor()
    row = cursor.execute("""
        SELECT COALESCE(SUM(amount), 0) FROM saas_payments
        WHERE  method = 'Cash' AND deleted_at IS NULL AND date(paid_at) = ?
    """, (recon_date,)).fetchone()
    conn.close()
    return row[0]


def get_reconciliation(recon_date):
    conn = connect()
    cursor = conn.cursor()
    row = cursor.execute(
        "SELECT * FROM saas_reconciliations WHERE recon_date = ?", (recon_date,)
    ).fetchone()
    conn.close()
    return row


def save_reconciliation(recon_date, expected_cash, actual_cash, notes, reconciled_by):
    variance = actual_cash - expected_cash
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saas_reconciliations
            (recon_date, expected_cash, actual_cash, variance, notes, reconciled_by)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(recon_date) DO UPDATE SET
            expected_cash = excluded.expected_cash,
            actual_cash   = excluded.actual_cash,
            variance      = excluded.variance,
            notes         = excluded.notes,
            reconciled_by = excluded.reconciled_by
    """, (recon_date, expected_cash, actual_cash, variance, notes, reconciled_by))
    conn.commit()
    conn.close()
    return variance


def list_reconciliations():
    conn = connect()
    cursor = conn.cursor()
    rows = cursor.execute("""
        SELECT r.recon_date, r.expected_cash, r.actual_cash, r.variance, s.username
        FROM   saas_reconciliations r
        LEFT JOIN saas_staff s ON s.id = r.reconciled_by
        ORDER  BY r.recon_date DESC
    """).fetchall()
    conn.close()
    return rows


# ═════════════════════════════════════════════════════════════════════════════
# DENTISTRY — procedure catalog, tooth chart
# ═════════════════════════════════════════════════════════════════════════════
DENTAL_PROCEDURES = [
    # (name, category, price)
    ("Dental Consultation / Examination", "General",      15000),
    ("Scaling & Polishing (Oral Prophylaxis)", "General",  50000),
    ("Fluoride Treatment", "General",                      25000),
    ("Dental X-Ray (Periapical)", "Diagnostic",            20000),
    ("Dental X-Ray (Panoramic / OPG)", "Diagnostic",       60000),
    ("Tooth Extraction (Simple)", "Oral Surgery",          30000),
    ("Tooth Extraction (Surgical / Impacted)", "Oral Surgery", 80000),
    ("Dental Filling — Composite (per tooth)", "Restorative", 40000),
    ("Dental Filling — Amalgam (per tooth)", "Restorative", 35000),
    ("Root Canal Treatment (RCT) — Anterior", "Endodontics", 120000),
    ("Root Canal Treatment (RCT) — Posterior", "Endodontics", 150000),
    ("Pulpotomy (Pediatric)", "Endodontics",               60000),
    ("Crown — Porcelain", "Prosthodontics",                250000),
    ("Crown — Metal", "Prosthodontics",                    180000),
    ("Bridge (per unit)", "Prosthodontics",                200000),
    ("Veneer (per tooth)", "Prosthodontics",               200000),
    ("Denture — Full (Upper or Lower)", "Prosthodontics",  350000),
    ("Denture — Partial", "Prosthodontics",                250000),
    ("Dental Implant (per tooth)", "Prosthodontics",       1500000),
    ("Gum Treatment (Periodontal Therapy)", "Periodontics", 100000),
    ("Teeth Whitening", "Cosmetic",                        150000),
    ("Mouthguard / Nightguard", "Cosmetic",                 80000),
    ("Orthodontic Consultation", "Orthodontics",            30000),
    ("Braces — Full Treatment (initial fee)", "Orthodontics", 800000),
]

TOOTH_CONDITIONS = [
    "Healthy", "Decayed", "Filled", "Missing", "Crowned",
    "Root Canal Treated", "Impacted", "Fractured", "Sealant",
    "Bridge / Pontic", "Implant", "Extraction Planned",
]

# FDI (ISO-3950) notation, permanent adult dentition, 4 quadrants of 8 teeth.
FDI_QUADRANTS = {
    "Upper Right": ["18", "17", "16", "15", "14", "13", "12", "11"],
    "Upper Left":  ["21", "22", "23", "24", "25", "26", "27", "28"],
    "Lower Left":  ["31", "32", "33", "34", "35", "36", "37", "38"],
    "Lower Right": ["48", "47", "46", "45", "44", "43", "42", "41"],
}


def seed_dental_procedures():
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM saas_dental_procedures")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return
    cursor.executemany("""
        INSERT INTO saas_dental_procedures (name, category, price)
        VALUES (?, ?, ?)
    """, DENTAL_PROCEDURES)
    conn.commit()
    conn.close()
    print(f"[OK] {len(DENTAL_PROCEDURES)} dental procedures seeded!")


DENTAL_DRUGS = [
    # (name, category, default_dosage, default_frequency, default_duration,
    #  unit, quantity_in_stock, reorder_level, unit_cost)
    ("Amoxicillin",                 "Antibiotic",        "500mg",        "3x daily",      "5 days",          "tablets", 200, 40, 300),
    ("Amoxicillin + Clavulanate (Augmentin)", "Antibiotic", "625mg",      "2x daily",      "5 days",          "tablets", 100, 20, 900),
    ("Metronidazole",               "Antibiotic",        "400mg",        "3x daily",      "5 days",          "tablets", 200, 40, 150),
    ("Clindamycin",                 "Antibiotic",        "300mg",        "3x daily",      "5 days",          "capsules", 100, 20, 700),
    ("Azithromycin",                "Antibiotic",        "500mg",        "1x daily",      "3 days",          "tablets", 90,  18, 1200),
    ("Doxycycline",                 "Antibiotic",        "100mg",        "2x daily",      "7 days",          "tablets", 140, 28, 250),
    ("Cefuroxime",                  "Antibiotic",        "250mg",        "2x daily",      "5 days",          "tablets", 100, 20, 800),
    ("Paracetamol (Acetaminophen)", "Analgesic",         "500–1000mg",   "Every 6 hours",  "As needed",       "tablets", 300, 50, 100),
    ("Ibuprofen",                   "Analgesic / NSAID", "400mg",        "3x daily",      "3–5 days",        "tablets", 250, 50, 150),
    ("Diclofenac",                  "Analgesic / NSAID", "50mg",         "2x daily",      "3–5 days",        "tablets", 200, 40, 150),
    ("Tramadol",                    "Analgesic",         "50mg",         "Every 8 hours",  "As needed",       "tablets", 80,  20, 500),
    ("Mefenamic Acid",              "Analgesic / NSAID", "500mg",        "3x daily",      "3 days",          "tablets", 150, 30, 200),
    ("Chlorhexidine Mouthwash 0.2%", "Antiseptic",       "15mL rinse",   "2x daily",      "7 days",          "bottles", 20,  5,  18000),
    ("Hydrogen Peroxide Mouthwash", "Antiseptic",        "Diluted rinse", "2x daily",      "5 days",         "bottles", 15,  3,  12000),
    ("Lidocaine Topical Gel 2%",    "Local Anaesthetic", "Apply thin layer", "Before procedure", "Single use", "tubes",  15,  3,  15000),
    ("Benzocaine Gel",              "Local Anaesthetic", "Apply thin layer", "As needed",   "Short term",      "tubes",  15,  3,  12000),
    ("Dexamethasone",               "Corticosteroid",    "4mg",          "1x daily",      "3 days",          "tablets", 60,  15, 250),
    ("Prednisolone",                "Corticosteroid",    "5mg",          "1x daily",      "3–5 days",        "tablets", 60,  15, 200),
    ("Fluoride Gel/Varnish",        "Preventive",        "Applied in-clinic", "Per visit",   "—",             "tubes",  20,  5,  20000),
    ("Vitamin B-Complex",           "Supplement",        "1 tablet",     "1x daily",      "2 weeks",          "tablets", 150, 30, 150),
]


def seed_dental_drugs():
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM saas_dental_drugs")
    if cursor.fetchone()[0] == 0:
        cursor.executemany("""
            INSERT INTO saas_dental_drugs
                (name, category, default_dosage, default_frequency, default_duration,
                 unit, quantity_in_stock, reorder_level, unit_cost)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, DENTAL_DRUGS)
        conn.commit()
        conn.close()
        print(f"[OK] {len(DENTAL_DRUGS)} dental drugs seeded!")
        return

    # Drugs were already seeded (e.g. before the inventory columns existed
    # in this install) — backfill starting stock only for rows still at the
    # untouched 0/0 default, never overwriting real stock data.
    backfilled = 0
    for name, category, dosage, freq, duration, unit, qty, reorder, cost in DENTAL_DRUGS:
        cursor.execute("""
            UPDATE saas_dental_drugs
            SET    quantity_in_stock = ?, reorder_level = ?, unit_cost = ?, unit = ?
            WHERE  name = ? AND quantity_in_stock = 0 AND unit_cost = 0
        """, (qty, reorder, cost, unit, name))
        backfilled += cursor.rowcount
    conn.commit()
    conn.close()
    if backfilled:
        print(f"[OK] Backfilled starting stock for {backfilled} dental drugs!")


def dispense_drug(drug_id, quantity):
    """Decrements stock when a drug is dispensed against a prescription.
    Floors at 0 rather than blocking — mirrors record_order_inventory_usage's
    behaviour for lab consumables. Returns the resulting quantity_in_stock."""
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE saas_dental_drugs
        SET    quantity_in_stock = MAX(0, quantity_in_stock - ?)
        WHERE  id = ?
    """, (quantity, drug_id))
    conn.commit()
    row = cursor.execute(
        "SELECT quantity_in_stock FROM saas_dental_drugs WHERE id = ?", (drug_id,)
    ).fetchone()
    conn.close()
    return row[0] if row else 0


def restock_drug(drug_id, quantity, unit_cost=None, batch_number=None, expiry_date=None):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE saas_dental_drugs
        SET    quantity_in_stock = quantity_in_stock + ?,
               unit_cost         = COALESCE(?, unit_cost),
               batch_number      = COALESCE(?, batch_number),
               expiry_date       = COALESCE(?, expiry_date)
        WHERE  id = ?
    """, (quantity, unit_cost, batch_number, expiry_date, drug_id))
    conn.commit()
    conn.close()


def get_low_stock_drugs():
    conn = connect()
    cursor = conn.cursor()
    rows = cursor.execute("""
        SELECT id, name, category, unit, quantity_in_stock, reorder_level, supplier
        FROM   saas_dental_drugs
        WHERE  is_active = 1 AND deleted_at IS NULL
          AND  quantity_in_stock <= reorder_level
        ORDER  BY quantity_in_stock ASC
    """).fetchall()
    conn.close()
    return rows


def add_dental_drug(name, category=None, default_dosage=None, default_frequency=None,
                    default_duration=None, unit="tablets", quantity_in_stock=0,
                    reorder_level=0, unit_cost=0, supplier=None, batch_number=None,
                    expiry_date=None):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saas_dental_drugs
            (name, category, default_dosage, default_frequency, default_duration,
             unit, quantity_in_stock, reorder_level, unit_cost, supplier, batch_number, expiry_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (name, category, default_dosage, default_frequency, default_duration,
          unit, quantity_in_stock, reorder_level, unit_cost, supplier, batch_number, expiry_date))
    drug_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return drug_id


def get_dental_chart(patient_id):
    """Returns {tooth_number: (condition, notes)} for every tooth that has
    a recorded condition. Teeth with no row are implicitly 'Healthy'."""
    conn = connect()
    cursor = conn.cursor()
    rows = cursor.execute(
        "SELECT tooth_number, condition, notes FROM saas_dental_chart WHERE patient_id = ?",
        (patient_id,)
    ).fetchall()
    conn.close()
    return {t: (c, n) for t, c, n in rows}


def set_tooth_condition(patient_id, tooth_number, condition, notes=None):
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("""
        INSERT INTO saas_dental_chart (patient_id, tooth_number, condition, notes)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(patient_id, tooth_number) DO UPDATE SET
            condition  = excluded.condition,
            notes      = excluded.notes,
            updated_at = CURRENT_TIMESTAMP
    """, (patient_id, tooth_number, condition, notes))
    conn.commit()
    conn.close()


def seed_dental_demo():
    """Demo staff + sample clinical data so the Dentistry module isn't empty
    out of the box. Idempotent — only runs once (checked via the demo
    dentist account)."""
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM saas_staff WHERE username = 'dr.kintu'")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    demo_staff = [
        ("dr.kintu",        _hash(_seed_password("dr.kintu")), "dentist"),
        ("front.dental",    _hash(_seed_password("front.dental")),  "dental_receptionist"),
        ("cashier.dental",  _hash(_seed_password("cashier.dental")),  "dental_cashier"),
    ]
    cursor.executemany(
        "INSERT OR IGNORE INTO saas_staff (username, password, role) VALUES (?, ?, ?)",
        demo_staff
    )
    cursor.execute("SELECT id FROM saas_staff WHERE username = 'dr.kintu'")
    dentist_id = cursor.fetchone()[0]

    patients = cursor.execute("SELECT id FROM saas_patients ORDER BY id LIMIT 3").fetchall()
    if not patients:
        conn.commit()
        conn.close()
        return
    patient_ids = [p[0] for p in patients]

    # Sample tooth chart entries
    chart_samples = [
        (patient_ids[0], "16", "Decayed", "Mild caries, mesial surface"),
        (patient_ids[0], "11", "Filled", "Composite filling, 2023"),
        (patient_ids[0], "48", "Missing", "Extracted — impacted wisdom tooth"),
    ]
    if len(patient_ids) > 1:
        chart_samples.append((patient_ids[1], "26", "Crowned", "Porcelain crown, 2022"))
    for pid, tooth, condition, notes in chart_samples:
        cursor.execute("""
            INSERT INTO saas_dental_chart (patient_id, tooth_number, condition, notes)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(patient_id, tooth_number) DO NOTHING
        """, (pid, tooth, condition, notes))

    # Sample treatment with one procedure item
    cursor.execute("""
        INSERT INTO saas_dental_treatments (patient_id, staff_id, status, chief_complaint)
        VALUES (?, ?, 'Completed', 'Toothache, upper right molar')
    """, (patient_ids[0], dentist_id))
    treatment_id = cursor.lastrowid
    cursor.execute("SELECT id, price FROM saas_dental_procedures WHERE name LIKE 'Dental Filling — Composite%'")
    proc = cursor.fetchone()
    if proc:
        cursor.execute("""
            INSERT INTO saas_dental_treatment_items
                (treatment_id, procedure_id, tooth_numbers, price, status)
            VALUES (?, ?, '16', ?, 'Completed')
        """, (treatment_id, proc[0], proc[1]))

    # Sample appointment (upcoming)
    cursor.execute("""
        INSERT INTO saas_dental_appointments
            (patient_id, staff_id, appointment_at, duration_mins, reason, status)
        VALUES (?, ?, datetime('now', '+3 days'), 30, 'Routine check-up', 'Scheduled')
    """, (patient_ids[0], dentist_id))

    # Sample recall (6-month follow-up)
    cursor.execute("""
        INSERT INTO saas_dental_recalls
            (patient_id, treatment_id, due_date, reason, status)
        VALUES (?, ?, date('now', '+6 months'), '6-month checkup', 'Pending')
    """, (patient_ids[0], treatment_id))

    conn.commit()
    conn.close()
    print("[OK] Dentistry demo data seeded!")


# ═════════════════════════════════════════════════════════════════════════════
# SEED: LAB TESTS (60+ common tests)
# ═════════════════════════════════════════════════════════════════════════════
def seed_tests():
    COMMON_TESTS = [

        # ── HAEMATOLOGY ───────────────────────────────────────────────────────
        ("Complete Blood Count – 3-Part Differential", "Haematology", "Whole Blood (EDTA)",
         "Basic CBC with 3-part WBC differential. Used for screening anaemia, infection, platelet disorders.", 18000,
         [("Haemoglobin (HB)", "g/dL", 12.0, 17.5), ("White Blood Cells (WBC)", "x10³/µL", 4.0, 11.0),
          ("Red Blood Cells (RBC)", "x10⁶/µL", 4.2, 5.9), ("Platelets (PLT)", "x10³/µL", 150.0, 400.0),
          ("Haematocrit (HCT)", "%", 37.0, 52.0), ("Mean Cell Volume (MCV)", "fL", 80.0, 100.0),
          ("Mean Cell Haemoglobin (MCH)", "pg", 27.0, 33.0), ("MCHC", "g/dL", 32.0, 36.0),
          ("Lymphocytes %", "%", 20.0, 45.0), ("Monocytes %", "%", 2.0, 10.0), ("Granulocytes %", "%", 43.0, 76.0)]),

        ("Complete Blood Count – 5-Part Differential (CBC)", "Haematology", "Whole Blood (EDTA)",
         "Standard full blood count with 5-part WBC differential.", 25000,
         [("Haemoglobin (HB)", "g/dL", 12.0, 17.5), ("White Blood Cells (WBC)", "x10³/µL", 4.0, 11.0),
          ("Red Blood Cells (RBC)", "x10⁶/µL", 4.2, 5.9), ("Platelets (PLT)", "x10³/µL", 150.0, 400.0),
          ("Haematocrit (HCT)", "%", 37.0, 52.0), ("Mean Cell Volume (MCV)", "fL", 80.0, 100.0),
          ("Mean Cell Haemoglobin (MCH)", "pg", 27.0, 33.0), ("MCHC", "g/dL", 32.0, 36.0),
          ("Neutrophils %", "%", 40.0, 75.0), ("Lymphocytes %", "%", 20.0, 45.0),
          ("Monocytes %", "%", 2.0, 10.0), ("Eosinophils %", "%", 1.0, 6.0), ("Basophils %", "%", 0.0, 1.0)]),

        ("Complete Blood Count – Extended (5-Part + RDW & Platelet Indices)", "Haematology", "Whole Blood (EDTA)",
         "Extended CBC adding RDW and platelet indices.", 35000,
         [("Haemoglobin (HB)", "g/dL", 12.0, 17.5), ("White Blood Cells (WBC)", "x10³/µL", 4.0, 11.0),
          ("Red Blood Cells (RBC)", "x10⁶/µL", 4.2, 5.9), ("Platelets (PLT)", "x10³/µL", 150.0, 400.0),
          ("Haematocrit (HCT)", "%", 37.0, 52.0), ("Mean Cell Volume (MCV)", "fL", 80.0, 100.0),
          ("Mean Cell Haemoglobin (MCH)", "pg", 27.0, 33.0), ("MCHC", "g/dL", 32.0, 36.0),
          ("RDW-CV", "%", 11.5, 14.5), ("RDW-SD", "fL", 37.0, 54.0),
          ("Neutrophils %", "%", 40.0, 75.0), ("Neutrophils (Absolute)", "x10³/µL", 1.8, 7.5),
          ("Lymphocytes %", "%", 20.0, 45.0), ("Lymphocytes (Absolute)", "x10³/µL", 1.0, 4.5),
          ("Monocytes %", "%", 2.0, 10.0), ("Monocytes (Absolute)", "x10³/µL", 0.2, 1.0),
          ("Eosinophils %", "%", 1.0, 6.0), ("Eosinophils (Absolute)", "x10³/µL", 0.0, 0.5),
          ("Basophils %", "%", 0.0, 1.0), ("Basophils (Absolute)", "x10³/µL", 0.0, 0.1),
          ("Mean Platelet Volume (MPV)", "fL", 7.5, 12.5), ("Platelet Distribution Width (PDW)", "fL", 9.0, 17.0),
          ("Plateletcrit (PCT)", "%", 0.1, 0.5), ("P-LCR (Large Cell Ratio)", "%", 13.0, 43.0)]),

        ("Erythrocyte Sedimentation Rate (ESR)", "Haematology", "Whole Blood (EDTA)",
         "Non-specific marker of systemic inflammation.", 10000,
         [("ESR", "mm/hr", 0.0, 20.0)]),

        ("Peripheral Blood Film (PBF)", "Haematology", "Whole Blood (EDTA)",
         "Manual microscopic examination of stained blood smear.", 15000,
         [("Red Cell Morphology", None, None, None), ("White Cell Morphology", None, None, None),
          ("Platelet Morphology", None, None, None), ("Parasites Seen", None, None, None),
          ("Comment / Impression", None, None, None)]),

        ("Malaria Rapid Diagnostic Test (RDT)", "Haematology", "Whole Blood (EDTA or Capillary)",
         "Point-of-care immunochromatographic strip test for malaria antigens.", 8000,
         [("Plasmodium falciparum (HRP-2)", None, None, None), ("Pan-Malarial Antigen (pLDH)", None, None, None)]),

        ("Malaria Blood Smear – Microscopy", "Haematology", "Whole Blood (Capillary / EDTA)",
         "Gold-standard malaria test identifying species and parasite density.", 12000,
         [("Thick Film – Parasites Seen", None, None, None), ("Thin Film – Species Identification", None, None, None),
          ("Plasmodium Species", None, None, None), ("Parasite Density", "parasites/µL", None, None),
          ("Stage (Ring / Trophozoite / Schizont / Gametocyte)", None, None, None)]),

        ("Blood Group & Rhesus Factor", "Haematology", "Whole Blood (EDTA or Plain)",
         "Determines ABO blood group and Rh factor. Essential before transfusions and antenatal care.", 10000,
         [("ABO Blood Group", None, None, None), ("Rhesus Factor (Rh D)", None, None, None)]),

        ("Coagulation Profile (PT / APTT)", "Haematology", "Whole Blood (Citrate — Blue Top)",
         "Evaluates extrinsic and intrinsic coagulation pathways.", 30000,
         [("Prothrombin Time (PT)", "seconds", 11.0, 13.5), ("INR", None, 0.8, 1.2),
          ("APTT", "seconds", 25.0, 38.0), ("Fibrinogen", "g/L", 2.0, 4.0)]),

        ("Sickle Cell Screening (Sickling Test)", "Haematology", "Whole Blood (EDTA)",
         "Solubility-based screening for haemoglobin S.", 10000,
         [("Sickling", None, None, None)]),

        ("Haemoglobin Electrophoresis", "Haematology", "Whole Blood (EDTA)",
         "Separates haemoglobin variants to identify sickle cell disease, thalassaemia, and other haemoglobinopathies.", 40000,
         [("HbA", "%", 95.0, 98.0), ("HbA2", "%", 1.5, 3.5), ("HbF", "%", 0.0, 1.0),
          ("HbS", "%", 0.0, 0.0), ("HbC", "%", 0.0, 0.0), ("Interpretation", None, None, None)]),

        ("G6PD Deficiency Screening", "Haematology", "Whole Blood (EDTA)",
         "Measures G6PD enzyme activity. Mandatory before prescribing primaquine or dapsone.", 20000,
         [("G6PD Activity", "U/gHb", 4.6, 13.5), ("Interpretation", None, None, None)]),

        # ── CLINICAL CHEMISTRY ────────────────────────────────────────────────
        ("Random Blood Sugar (RBS)", "Clinical Chemistry", "Whole Blood (Fluoride — Grey Top) or Serum",
         "Non-fasting glucose screen for diabetes and hypoglycaemia.", 8000,
         [("Glucose (Random)", "mmol/L", 3.9, 11.1)]),

        ("Fasting Blood Sugar (FBS)", "Clinical Chemistry", "Whole Blood (Fluoride — Grey Top) or Serum",
         "Preferred initial test for diabetes after 8-hour fast.", 8000,
         [("Glucose (Fasting)", "mmol/L", 3.9, 6.1)]),

        ("HbA1c (Glycated Haemoglobin)", "Clinical Chemistry", "Whole Blood (EDTA)",
         "Gold standard for long-term diabetes monitoring. Reflects 2–3 month average glucose.", 45000,
         [("Glycated Haemoglobin (HbA1c)", "%", 0.0, 6.5)]),

        ("Lipid Profile", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top, 10–12 hr fast)",
         "Measures lipid fractions to assess cardiovascular disease risk.", 35000,
         [("Total Cholesterol", "mmol/L", 0.0, 5.2), ("LDL Cholesterol", "mmol/L", 0.0, 3.4),
          ("HDL Cholesterol", "mmol/L", 1.0, None), ("Triglycerides", "mmol/L", 0.0, 1.7),
          ("VLDL Cholesterol", "mmol/L", 0.0, 0.77), ("LDL/HDL Ratio", None, 0.0, 3.5)]),

        ("Liver Function Tests (LFTs)", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "Panel assessing liver health, injury, and synthetic function.", 50000,
         [("Total Bilirubin", "µmol/L", 3.4, 20.5), ("Direct Bilirubin", "µmol/L", 0.0, 6.8),
          ("Indirect Bilirubin", "µmol/L", 0.0, 13.7), ("ALT (SGPT)", "U/L", 7.0, 56.0),
          ("AST (SGOT)", "U/L", 10.0, 40.0), ("Alkaline Phosphatase (ALP)", "U/L", 44.0, 147.0),
          ("GGT", "U/L", 9.0, 48.0), ("Total Protein", "g/L", 64.0, 83.0),
          ("Albumin", "g/L", 35.0, 50.0), ("Globulin", "g/L", 23.0, 35.0), ("A:G Ratio", None, 1.0, 2.5)]),

        ("Renal Function Tests (RFTs)", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "Evaluates kidney excretory function and electrolyte balance.", 40000,
         [("Urea", "mmol/L", 2.5, 7.1), ("Creatinine", "µmol/L", 62.0, 115.0),
          ("eGFR", "mL/min/1.73m²", 90.0, None), ("Uric Acid", "µmol/L", 208.0, 428.0),
          ("Sodium (Na⁺)", "mmol/L", 136.0, 145.0), ("Potassium (K⁺)", "mmol/L", 3.5, 5.1),
          ("Chloride (Cl⁻)", "mmol/L", 98.0, 107.0), ("Bicarbonate (HCO₃⁻)", "mmol/L", 22.0, 29.0)]),

        ("Basic Metabolic Panel (BMP)", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "8-analyte panel for emergency kidney function, electrolytes, and glucose.", 35000,
         [("Glucose (Fasting)", "mmol/L", 3.9, 6.1), ("Calcium (Ca²⁺)", "mmol/L", 2.1, 2.6),
          ("Sodium (Na⁺)", "mmol/L", 136.0, 145.0), ("Potassium (K⁺)", "mmol/L", 3.5, 5.1),
          ("Chloride (Cl⁻)", "mmol/L", 98.0, 107.0), ("Bicarbonate (HCO₃⁻) / CO₂", "mmol/L", 22.0, 29.0),
          ("BUN (Urea)", "mmol/L", 2.5, 7.1), ("Creatinine", "µmol/L", 62.0, 115.0),
          ("eGFR", "mL/min/1.73m²", 90.0, None)]),

        ("Comprehensive Metabolic Panel (CMP)", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "Extends the BMP with liver proteins and enzymes (14+ analytes).", 65000,
         [("Glucose (Fasting)", "mmol/L", 3.9, 6.1), ("Calcium (Ca²⁺)", "mmol/L", 2.1, 2.6),
          ("Sodium (Na⁺)", "mmol/L", 136.0, 145.0), ("Potassium (K⁺)", "mmol/L", 3.5, 5.1),
          ("Chloride (Cl⁻)", "mmol/L", 98.0, 107.0), ("Bicarbonate (HCO₃⁻) / CO₂", "mmol/L", 22.0, 29.0),
          ("BUN (Urea)", "mmol/L", 2.5, 7.1), ("Creatinine", "µmol/L", 62.0, 115.0),
          ("eGFR", "mL/min/1.73m²", 90.0, None), ("Total Protein", "g/L", 64.0, 83.0),
          ("Albumin", "g/L", 35.0, 50.0), ("Globulin", "g/L", 23.0, 35.0),
          ("Total Bilirubin", "µmol/L", 3.4, 20.5), ("Direct Bilirubin", "µmol/L", 0.0, 6.8),
          ("ALT (SGPT)", "U/L", 7.0, 56.0), ("AST (SGOT)", "U/L", 10.0, 40.0),
          ("Alkaline Phosphatase (ALP)", "U/L", 44.0, 147.0)]),

        ("Thyroid Function Tests – Standard (TSH + FT3 + FT4)", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "Standard thyroid panel measuring TSH and active thyroid hormones.", 60000,
         [("TSH", "mIU/L", 0.4, 4.0), ("Free T3 (FT3)", "pmol/L", 3.5, 6.5), ("Free T4 (FT4)", "pmol/L", 11.5, 22.7)]),

        ("Electrolytes", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "Principal ions maintaining fluid balance and homeostasis.", 30000,
         [("Sodium (Na⁺)", "mmol/L", 136.0, 145.0), ("Potassium (K⁺)", "mmol/L", 3.5, 5.1),
          ("Chloride (Cl⁻)", "mmol/L", 98.0, 107.0), ("Bicarbonate (HCO₃⁻)", "mmol/L", 22.0, 29.0),
          ("Calcium (Ca²⁺)", "mmol/L", 2.1, 2.6), ("Phosphate", "mmol/L", 0.8, 1.5),
          ("Magnesium (Mg²⁺)", "mmol/L", 0.7, 1.1)]),

        ("Cardiac Enzymes", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top) — URGENT",
         "Biomarkers of cardiac muscle damage used in AMI diagnosis.", 70000,
         [("Troponin I", "ng/mL", 0.0, 0.04), ("CK-MB", "U/L", 0.0, 25.0),
          ("Total CK (Creatine Kinase)", "U/L", 30.0, 170.0), ("LDH", "U/L", 140.0, 280.0)]),

        ("C-Reactive Protein (CRP)", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "Sensitive acute-phase reactant and marker of inflammation.", 20000,
         [("CRP", "mg/L", 0.0, 10.0)]),

        ("Vitamin D (25-OH)", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "Best indicator of overall vitamin D status.", 70000,
         [("25-Hydroxyvitamin D", "nmol/L", 50.0, 250.0)]),

        ("Iron Studies", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top, fasting)",
         "Full characterisation of iron metabolism.", 40000,
         [("Serum Iron", "µmol/L", 11.0, 30.0), ("TIBC", "µmol/L", 45.0, 72.0),
          ("Transferrin Saturation", "%", 20.0, 55.0), ("Ferritin", "ng/mL", 12.0, 300.0)]),

        ("Amylase & Lipase", "Clinical Chemistry", "Serum (Plain — Red/Yellow Top)",
         "Pancreatic enzymes markedly elevated in acute pancreatitis.", 30000,
         [("Serum Amylase", "U/L", 0.0, 100.0), ("Serum Lipase", "U/L", 0.0, 60.0)]),

        # ── URINALYSIS ────────────────────────────────────────────────────────
        ("Urinalysis – Dipstick (Macroscopic Only)", "Urinalysis", "Urine (Midstream Clean Catch)",
         "Rapid semi-quantitative chemical analysis of urine using a reagent strip.", 5000,
         [("Colour", None, None, None), ("Appearance", None, None, None),
          ("pH", None, 4.5, 8.5), ("Specific Gravity", None, 1.005, 1.030),
          ("Protein", None, None, None), ("Glucose", None, None, None),
          ("Ketones", None, None, None), ("Blood / Haemoglobin", None, None, None),
          ("Bilirubin", None, None, None), ("Urobilinogen", "EU/dL", 0.1, 1.0),
          ("Nitrites", None, None, None), ("Leucocyte Esterase", None, None, None)]),

        ("Urinalysis – Full (Dipstick + Microscopy)", "Urinalysis", "Urine (Midstream Clean Catch)",
         "Combines chemical dipstick analysis with microscopic examination.", 10000,
         [("Colour", None, None, None), ("Appearance", None, None, None),
          ("pH", None, 4.5, 8.5), ("Specific Gravity", None, 1.005, 1.030),
          ("Protein", None, None, None), ("Glucose", None, None, None),
          ("Ketones", None, None, None), ("Blood / Haemoglobin", None, None, None),
          ("Bilirubin", None, None, None), ("Urobilinogen", "EU/dL", 0.1, 1.0),
          ("Nitrites", None, None, None), ("Leucocyte Esterase", None, None, None),
          ("WBCs (Microscopy)", "/HPF", 0.0, 5.0), ("RBCs (Microscopy)", "/HPF", 0.0, 3.0),
          ("Epithelial Cells", "/HPF", 0.0, 5.0), ("Casts", None, None, None),
          ("Crystals", None, None, None), ("Bacteria", None, None, None)]),

        ("Urine Pregnancy Test (UPT)", "Urinalysis", "Urine (First Morning — Midstream)",
         "Immunochromatographic test detecting hCG in urine.", 8000,
         [("hCG (Urine)", None, None, None)]),

        # ── SEROLOGY ──────────────────────────────────────────────────────────
        ("HIV Rapid Test (1 & 2)", "Serology", "Whole Blood (Capillary or Venous) or Serum",
         "Point-of-care test detecting antibodies to HIV-1 and HIV-2.", 10000,
         [("HIV 1 & 2 Antibodies", None, None, None)]),

        ("Hepatitis B Surface Antigen (HBsAg) – Screening", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Detects HBsAg, the hallmark of Hepatitis B infection.", 15000,
         [("HBsAg", None, None, None)]),

        ("Hepatitis B Full Profile", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Comprehensive panel of Hepatitis B serological markers.", 70000,
         [("HBsAg (Surface Antigen)", None, None, None), ("Anti-HBs (Surface Antibody)", "mIU/mL", 0.0, None),
          ("Anti-HBc IgM (Acute Core Ab)", None, None, None), ("Anti-HBc IgG (Past / Chronic Ab)", None, None, None),
          ("HBeAg (e-Antigen – Replication)", None, None, None), ("Anti-HBe (e-Antibody)", None, None, None),
          ("Interpretation / Stage", None, None, None)]),

        ("Hepatitis C Antibody (Anti-HCV)", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Screens for antibodies against Hepatitis C virus.", 20000,
         [("Anti-HCV", None, None, None)]),

        ("VDRL / Syphilis Rapid Test", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Non-treponemal reagin antibody test for syphilis screening.", 12000,
         [("VDRL", None, None, None), ("Titre (if reactive)", None, None, None)]),

        ("Widal Test (Typhoid / Enteric Fever)", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Agglutination test for Salmonella typhi and S. paratyphi antibodies.", 15000,
         [("S. typhi O", None, None, None), ("S. typhi H", None, None, None),
          ("S. paratyphi AO", None, None, None), ("S. paratyphi AH", None, None, None)]),

        ("Rheumatoid Factor (RF)", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Detects IgM antibodies associated with rheumatoid arthritis.", 20000,
         [("Rheumatoid Factor", "IU/mL", 0.0, 14.0)]),

        ("PSA (Prostate Specific Antigen)", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Measures total and free PSA for prostate cancer screening.", 50000,
         [("Total PSA", "ng/mL", 0.0, 4.0), ("Free PSA", "ng/mL", None, None), ("Free/Total PSA Ratio", "%", None, None)]),

        ("Beta-hCG (Serum Pregnancy Test)", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Quantitative measurement of beta-hCG for early pregnancy detection.", 35000,
         [("Beta-hCG", "mIU/mL", 0.0, 5.0)]),

        ("Dengue NS1 + IgM / IgG Combo", "Serology", "Serum (Plain — Red/Yellow Top)",
         "Combined rapid test covering both diagnostic windows of Dengue fever.", 30000,
         [("Dengue NS1 Antigen", None, None, None), ("Dengue IgM", None, None, None), ("Dengue IgG", None, None, None)]),

        # ── MICROBIOLOGY ──────────────────────────────────────────────────────
        ("Urine Culture & Sensitivity (C&S)", "Microbiology", "Urine (Midstream Clean Catch — sterile container)",
         "Gold standard for diagnosing urinary tract infection.", 30000,
         [("Colony Count", "CFU/mL", None, None), ("Organism Identified", None, None, None),
          ("Antibiotic Sensitivity", None, None, None)]),

        ("Stool Microscopy & Culture", "Microbiology", "Stool (Fresh — sterile container, <2 hrs old)",
         "Macroscopic and microscopic examination of stool for pathogens.", 20000,
         [("Consistency", None, None, None), ("Colour", None, None, None),
          ("RBCs", "/HPF", 0.0, 0.0), ("WBCs / Pus Cells", "/HPF", 0.0, 3.0),
          ("Ova / Cysts", None, None, None), ("Occult Blood", None, None, None),
          ("Organism Isolated", None, None, None), ("Antibiotic Sensitivity", None, None, None)]),

        ("H. pylori Antigen Test (Stool)", "Microbiology", "Stool (Fresh — sterile container)",
         "Detects H. pylori antigen in stool; also used post-eradication.", 25000,
         [("H. pylori Antigen", None, None, None)]),

        ("AFB Smear – Sputum (TB Screening)", "Microbiology", "Sputum (Early Morning — 3 consecutive samples preferred)",
         "Ziehl-Neelsen stained smear detecting acid-fast bacilli.", 15000,
         [("AFB Grade", None, None, None), ("No. of Bacilli per Field", None, None, None)]),

        ("COVID-19 Antigen Rapid Test", "Microbiology", "Nasopharyngeal / Oropharyngeal Swab",
         "Point-of-care assay detecting SARS-CoV-2 nucleocapsid antigen.", 15000,
         [("SARS-CoV-2 Antigen", None, None, None)]),

        ("Influenza A & B Rapid Test", "Microbiology", "Nasopharyngeal Swab",
         "Rapid test differentiating Influenza A from Influenza B.", 25000,
         [("Influenza A Antigen", None, None, None), ("Influenza B Antigen", None, None, None)]),

        ("CSF Analysis (Cerebrospinal Fluid)", "Microbiology", "CSF (Lumbar Puncture — 3 labelled tubes)",
         "Comprehensive CSF analysis to distinguish types of meningitis.", 35000,
         [("Appearance", None, None, None), ("Opening Pressure", "cmH₂O", 7.0, 18.0),
          ("Protein", "g/L", 0.15, 0.45), ("Glucose", "mmol/L", 2.5, 4.5),
          ("WBCs", "cells/µL", 0.0, 5.0), ("RBCs", "cells/µL", 0.0, 0.0),
          ("Gram Stain", None, None, None), ("Culture & Sensitivity", None, None, None),
          ("India Ink (Cryptococcus)", None, None, None)]),

        ("Semen Analysis – Basic (Macroscopic + Count)", "Microbiology",
         "Semen (Masturbation — 2–7 day abstinence, collected on-site)",
         "Basic WHO-standard semen analysis.", 30000,
         [("Volume", "mL", 1.5, None), ("pH", None, 7.2, 8.0),
          ("Sperm Concentration", "x10⁶/mL", 16.0, None), ("Total Sperm Count", "x10⁶", 39.0, None),
          ("Total Motility (PR + NP)", "%", 40.0, None), ("Progressive Motility (PR)", "%", 32.0, None)]),

        # ── IMMUNOLOGY ────────────────────────────────────────────────────────
        ("CD4 Count", "Immunology", "Whole Blood (EDTA)",
         "Primary indicator of immune status in HIV-infected individuals.", 35000,
         [("CD4 Absolute Count", "cells/µL", 500.0, 1500.0), ("CD4 %", "%", 28.0, 57.0)]),

        ("CD4 / CD8 Ratio", "Immunology", "Whole Blood (EDTA)",
         "Measures CD4+ and CD8+ T-lymphocyte counts and ratio.", 50000,
         [("CD4 Count", "cells/µL", 500.0, 1500.0), ("CD8 Count", "cells/µL", 200.0, 900.0),
          ("CD4/CD8 Ratio", None, 1.0, 3.5)]),

        ("HIV Viral Load", "Immunology", "Plasma (EDTA)",
         "Quantifies HIV-1 RNA copies in plasma using PCR.", 120000,
         [("HIV-1 RNA", "copies/mL", None, None), ("Log10 Viral Load", "log copies/mL", None, None)]),

        # ── ENDOCRINOLOGY ─────────────────────────────────────────────────────
        ("Hormonal Profile – Reproductive", "Endocrinology",
         "Serum (Plain — Red/Yellow Top, early morning, Day 2–5 of cycle for females)",
         "Six-hormone panel investigating reproductive and fertility disorders.", 80000,
         [("LH", "mIU/mL", None, None), ("FSH", "mIU/mL", None, None),
          ("Prolactin", "ng/mL", None, None), ("Oestradiol (E2)", "pg/mL", None, None),
          ("Progesterone", "ng/mL", None, None), ("Testosterone (Total)", "ng/dL", None, None)]),

        ("Cortisol (AM)", "Endocrinology", "Serum (Plain — Red/Yellow Top, collected 8:00–9:00 AM)",
         "Measures morning peak serum cortisol for HPA axis assessment.", 55000,
         [("Cortisol (AM)", "nmol/L", 171.0, 536.0)]),

        # ── TUMOUR MARKERS ────────────────────────────────────────────────────
        ("CA-125 (Cancer Antigen 125)", "Tumour Markers", "Serum (Plain — Red/Yellow Top)",
         "Glycoprotein elevated in ovarian epithelial cancer.", 90000,
         [("CA-125", "U/mL", 0.0, 35.0)]),

        ("Carcinoembryonic Antigen (CEA)", "Tumour Markers", "Serum (Plain — Red/Yellow Top)",
         "Used primarily in monitoring colorectal cancer.", 90000,
         [("CEA", "ng/mL", 0.0, 2.5)]),

        ("Alpha-Fetoprotein (AFP)", "Tumour Markers", "Serum (Plain — Red/Yellow Top)",
         "Elevated in hepatocellular carcinoma and germ cell tumours.", 85000,
         [("AFP", "ng/mL", 0.0, 10.0)]),

        # ── TOXICOLOGY ────────────────────────────────────────────────────────
        ("Urine Drug Screen (Multi-Panel)", "Toxicology",
         "Urine (Random — collected under observation if medico-legal)",
         "Immunoassay screening for multiple classes of commonly abused substances.", 50000,
         [("Cannabis (THC)", None, None, None), ("Cocaine", None, None, None),
          ("Opiates", None, None, None), ("Amphetamines", None, None, None),
          ("Benzodiazepines", None, None, None), ("Alcohol (Ethanol)", None, None, None)]),

        ("Blood Alcohol Level (BAC)", "Toxicology",
         "Whole Blood (Fluoride/Oxalate — Grey Top) or Serum",
         "Measures ethanol concentration in blood for clinical and forensic use.", 25000,
         [("Ethanol", "mg/dL", 0.0, None)]),
    ]

    conn   = connect()
    cursor = conn.cursor()
    tests_added = components_added = 0

    for test_name, category_name, sample_type, description, price, components in COMMON_TESTS:
        category_id = get_or_create_category(cursor, category_name)
        cursor.execute("SELECT id, deleted_at FROM saas_tests WHERE test_name = ?", (test_name,))
        row = cursor.fetchone()
        if row:
            test_id, deleted_at = row
            if deleted_at is not None:
                continue
            cursor.execute("""
                UPDATE saas_tests
                SET category_id = COALESCE(category_id, ?),
                    sample_type = COALESCE(sample_type, ?),
                    description = COALESCE(description, ?)
                WHERE id = ?
            """, (category_id, sample_type, description, test_id))
        else:
            cursor.execute("""
                INSERT INTO saas_tests (test_name, category_id, sample_type, description, price)
                VALUES (?, ?, ?, ?, ?)
            """, (test_name, category_id, sample_type, description, price))
            test_id = cursor.lastrowid
            tests_added += 1

        for comp_name, unit, ref_min, ref_max in components:
            cursor.execute(
                "SELECT id FROM saas_test_components WHERE test_id = ? AND component_name = ?",
                (test_id, comp_name)
            )
            if not cursor.fetchone():
                cursor.execute("""
                    INSERT INTO saas_test_components
                        (test_id, component_name, unit, reference_min, reference_max)
                    VALUES (?, ?, ?, ?, ?)
                """, (test_id, comp_name, unit, ref_min, ref_max))
                components_added += 1

    conn.commit()
    conn.close()
    print(f"[OK] Seeded {tests_added} new tests and {components_added} new components!")


# ═════════════════════════════════════════════════════════════════════════════
# SEED: DUMMY DATA
# ═════════════════════════════════════════════════════════════════════════════
def _hash(password):
    return hashlib.sha256(password.encode()).hexdigest()


# Default account passwords are NOT stored in this repository.
# Official builds ship database/seed_credentials.py (git-ignored) with a dict
# SEED_PASSWORDS = {"admin": "...", ...}. Without it, each install gets a
# random password per account, written to FIRST_LOGIN.txt next to the
# database so the person installing can sign in and then change it.
try:
    from database.seed_credentials import SEED_PASSWORDS as _SEED_PASSWORDS
except ImportError:
    _SEED_PASSWORDS = {}

_FIRST_LOGIN_PATH = _DB_PATH.parent / "FIRST_LOGIN.txt"


def _seed_password(username: str) -> str:
    """Password for a seeded account: from seed_credentials.py if present,
    otherwise random — recorded in FIRST_LOGIN.txt."""
    if username in _SEED_PASSWORDS:
        return _SEED_PASSWORDS[username]
    import secrets
    password = secrets.token_urlsafe(9)
    with open(_FIRST_LOGIN_PATH, "a", encoding="utf-8") as f:
        f.write(f"{username}: {password}\n")
    return password


def seed_organization():
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM saas_organizations")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return
    cursor.execute("""
        INSERT INTO saas_organizations (name, email, phone, website, address, lab_reg_no)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        "Demo Medical Laboratory",
        "lab@example.com",
        "+256 700 000000",
        "www.example.com",
        "Kampala, Uganda",
        "LAB/REG/0000"
    ))
    conn.commit()
    conn.close()
    print("[OK] Organization seeded!")


def seed_staff():
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM saas_staff")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    staff = [
        ("admin",          _hash(_seed_password("admin")),   "admin"),
        ("sarah.nakato",   _hash(_seed_password("sarah.nakato")), "lab_tech"),
        ("john.okello",    _hash(_seed_password("john.okello")), "lab_tech"),
        ("grace.akello",   _hash(_seed_password("grace.akello")), "lab_tech"),
        ("moses.tumwine",  _hash(_seed_password("moses.tumwine")), "receptionist"),
    ]
    cursor.executemany(
        "INSERT OR IGNORE INTO saas_staff (username, password, role) VALUES (?, ?, ?)", staff
    )
    conn.commit()
    conn.close()
    print("[OK] Staff accounts seeded!")


def seed_patients():
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM saas_patients")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    patients = [
        ("Aisha Nansubuga",    28, "Female", "+256701001001", "CM90123456A", None, 58.0,  "Ntinda, Kampala",       "David Ssali",    "+256701002001"),
        ("Robert Opolot",      45, "Male",   "+256701001002", "CM78234567B", None, 82.0,  "Jinja Road, Kampala",   "Jane Opolot",    "+256701002002"),
        ("Prossy Nakirya",     33, "Female", "+256701001003", None,          None, 64.0,  "Entebbe, Uganda",       "Paul Nakirya",   "+256701002003"),
        ("Emmanuel Okwir",     52, "Male",   "+256701001004", "CM71345678C", None, 91.0,  "Gulu, Uganda",          "Mary Okwir",     "+256701002004"),
        ("Fatuma Nakigozi",    19, "Female", "+256701001005", None,          None, 52.0,  "Kawempe, Kampala",      "Ali Nakigozi",   "+256701002005"),
        ("Henry Waiswa",       61, "Male",   "+256701001006", "CM63456789D", None, 77.0,  "Mbale, Uganda",         "Rose Waiswa",    "+256701002006"),
        ("Irene Atim",         37, "Female", "+256701001007", None,          None, 69.0,  "Arua, Uganda",          "Denis Atim",     "+256701002007"),
        ("Joseph Mugerwa",     29, "Male",   "+256701001008", "CM95678901E", None, 74.0,  "Nansana, Kampala",      "Sarah Mugerwa",  "+256701002008"),
        ("Ketty Namutebi",     41, "Female", "+256701001009", None,          None, 61.0,  "Masaka, Uganda",        "Peter Namutebi", "+256701002009"),
        ("Leonard Ssemakula",  55, "Male",   "+256701001010", "CM69789012F", None, 88.0,  "Wakiso, Uganda",        "Agnes Ssemakula","+256701002010"),
        ("Miriam Acheng",      24, "Female", "+256701001011", None,          None, 55.0,  "Lira, Uganda",          "Tom Acheng",     "+256701002011"),
        ("Nathan Byarugaba",   48, "Male",   "+256701001012", "CM76890123G", None, 79.0,  "Mbarara, Uganda",       "Joyce Byarugaba","+256701002012"),
        ("Olivia Nakamatte",   31, "Female", "+256701001013", None,          None, 63.0,  "Mukono, Uganda",        "Fred Nakamatte", "+256701002013"),
        ("Patrick Ssebugwawo", 67, "Male",   "+256701001014", "CM57901234H", None, 70.0,  "Soroti, Uganda",        "Rita Ssebugwawo","+256701002014"),
        ("Queen Nabaggala",    22, "Female", "+256701001015", None,          None, 49.0,  "Kireka, Kampala",       "Sam Nabaggala",  "+256701002015"),
    ]
    cursor.executemany("""
        INSERT OR IGNORE INTO saas_patients
            (full_name, age, gender, phone, nin, passport, weight,
             address, next_of_kin, next_of_kin_phone)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, patients)
    conn.commit()
    conn.close()
    print("[OK] 15 patients seeded!")


def seed_inventory():
    conn = connect()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM saas_inventory_items")
    if cursor.fetchone()[0] > 0:
        conn.close()
        return

    items = [
        # (name, description, category, unit, unit_cost, qty_in_stock, reorder_level, supplier, batch, expiry)
        ("EDTA Vacutainer Tubes (Purple)",   "3mL K2-EDTA tubes for CBC and haematology tests",
         "Consumable",  "pieces", 800,   250, 50,  "Medipal Uganda Ltd",   "BT-EDTA-240301", "2026-03-01"),
        ("Plain Red-Top Vacutainer Tubes",   "5mL plain serum tubes for chemistry/serology",
         "Consumable",  "pieces", 750,   300, 60,  "Medipal Uganda Ltd",   "BT-RED-240301",  "2026-03-01"),
        ("Fluoride Grey-Top Tubes",          "2mL sodium fluoride tubes for glucose tests",
         "Consumable",  "pieces", 850,   120, 30,  "Medipal Uganda Ltd",   "BT-FLU-240301",  "2026-03-01"),
        ("Citrate Blue-Top Tubes",           "2.7mL 3.2% sodium citrate for coagulation",
         "Consumable",  "pieces", 900,    80, 20,  "Medipal Uganda Ltd",   "BT-CIT-240301",  "2026-03-01"),
        ("Malaria RDT Kit (Carestrem)",      "HRP2/pLDH combo RDT for P. falciparum",
         "Test Kit",    "pieces", 3500,   60, 15,  "UNHLS Supply Chain",   "RDT-MAL-240601", "2025-12-31"),
        ("HIV Rapid Test Kit (Determine)",   "HIV 1&2 antibody detection strip",
         "Test Kit",    "pieces", 4000,   80, 20,  "UNHLS Supply Chain",   "HIV-DET-240601", "2025-12-31"),
        ("HbA1c Reagent Cartridge",          "POCT HbA1c cartridge for diabetes monitoring",
         "Reagent",     "pieces", 12000,  40, 10,  "Roche Diagnostics UG", "HBA-240201",     "2025-09-30"),
        ("CBC Reagent Pack (3-Part)",        "Diluent + lyse pack for 3-part CBC analyser",
         "Reagent",     "vials",  85000,   8,  2,  "Sysmex East Africa",   "CBC3-REA-240101","2025-06-30"),
        ("Urine Dipstick Strips (10 param)", "10-parameter urine reagent strips",
         "Test Kit",    "boxes",  45000,  15,  3,  "Medipal Uganda Ltd",   "DIP-240401",     "2026-04-01"),
        ("Gloves (Nitrile, Medium)",         "Powder-free nitrile examination gloves",
         "PPE",         "boxes",  22000,  30,  8,  "Uganda Medical Stores","GLV-NIT-2024",   "2027-01-01"),
        ("Lancets (Safety)",                 "Single-use retractable safety lancets",
         "Consumable",  "pieces",  150,  500, 100, "Medipal Uganda Ltd",   "LAN-2024-03",    "2026-12-31"),
        ("Widal Test Antigen Kit",           "Salmonella typhi/paratyphi agglutination kit",
         "Test Kit",    "vials",  35000,  10,  3,  "Biopharma Uganda",     "WID-240301",     "2025-11-30"),
        ("HBsAg Rapid Test Kit",             "Hepatitis B surface antigen rapid strip",
         "Test Kit",    "pieces", 5500,   50, 10,  "UNHLS Supply Chain",   "HBS-240501",     "2025-12-31"),
        ("Stool Container (Wide Mouth)",     "Screw-cap sterile stool collection container",
         "Consumable",  "pieces",  350,  200, 40,  "Medipal Uganda Ltd",   "STC-2024",       "2027-06-01"),
        ("Sterile Urine Cup (60mL)",         "Wide-mouth sterile urine collection cup",
         "Consumable",  "pieces",  300,  250, 50,  "Medipal Uganda Ltd",   "UC-2024",        "2027-06-01"),
        ("Microscope Slides (Plain)",        "Pre-cleaned frosted-end glass slides",
         "Consumable",  "boxes",  18000,  20,  5,  "Medipal Uganda Ltd",   "SLD-2024",       "2030-01-01"),
        ("Immersion Oil",                    "100x microscopy immersion oil (100mL)",
         "Reagent",     "bottles",25000,   5,  2,  "Biopharma Uganda",     "OIL-2024",       "2027-12-31"),
        ("ESR Tubes (Westergren)",           "Disposable Westergren sedimentation tubes",
         "Consumable",  "pieces",  900,   60, 15,  "Medipal Uganda Ltd",   "ESR-2024",       "2026-08-01"),
        ("CRP Latex Test Kit",               "Latex agglutination kit for C-reactive protein",
         "Test Kit",    "vials",  28000,  12,  3,  "Biopharma Uganda",     "CRP-240401",     "2025-10-31"),
        ("Liquid Quality Control Serum",     "Tri-level QC serum for chemistry analyser",
         "Reagent",     "vials",  95000,   6,  2,  "Roche Diagnostics UG", "QC-SER-240201",  "2025-08-31"),
    ]
    cursor.executemany("""
        INSERT INTO saas_inventory_items
            (name, description, category, unit, unit_cost,
             quantity_in_stock, reorder_level, supplier, batch_number, expiry_date)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, items)
    conn.commit()
    conn.close()
    print(f"[OK] {len(items)} inventory items seeded!")


# ═════════════════════════════════════════════════════════════════════════════
# ORCHESTRATION — call this once at app startup
# ═════════════════════════════════════════════════════════════════════════════
def init_db():
    create_tables()
    seed_tests()
    seed_organization()
    seed_staff()
    seed_patients()
    seed_inventory()
    seed_chart_of_accounts()
    seed_dental_procedures()
    seed_dental_drugs()
    seed_dental_demo()


if __name__ == "__main__":
    init_db()
