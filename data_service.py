"""
data_service.py
================
Thin glue layer between the UI screens (ui/*.py) and the local SQLite
database (database/db.py). Provides two module-level singletons:

    db    — generic get/post/put/delete CRUD wrapper used by every screen
    auth  — local username/password login against saas_staff

This product is single-computer / offline-only (see setup/wizard.py and
license/validator.py for the separate licensing system, which talks to the
remote API only for activation, not for app data). There is no remote data
API, so _api_is_up() always returns False and auth always runs in "local"
mode — that's expected, not a degraded state.

Table-name normalisation
-------------------------
Some screens call db.get("patients"), others call db.get("saas_patients").
Every real table in database/db.py is "saas_"-prefixed, so any name that
doesn't already start with "saas_" is prefixed automatically. This lets
every screen use whichever form it was written with.
"""
import hashlib
import sqlite3
import sys
import os

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from database.db import (
    connect,
    DB_NAME,
    SOFT_DELETE_TABLES,
    soft_delete,
    hard_delete,
)


def _table(name: str) -> str:
    return name if name.startswith("saas_") else f"saas_{name}"


def _table_exists(conn, table: str) -> bool:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


class _DB:
    """Generic CRUD wrapper used by every ui/*.py screen via data_service.db."""

    def get(self, table_name: str) -> list:
        table = _table(table_name)
        conn = connect()
        try:
            if not _table_exists(conn, table):
                return []
            conn.row_factory = sqlite3.Row
            if table in SOFT_DELETE_TABLES:
                cur = conn.execute(f"SELECT * FROM {table} WHERE deleted_at IS NULL")
            else:
                cur = conn.execute(f"SELECT * FROM {table}")
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    def post(self, table_name: str, payload: dict) -> dict:
        table = _table(table_name)
        conn = connect()
        try:
            cols = list(payload.keys())
            col_str = ", ".join(cols)
            placeholders = ", ".join("?" for _ in cols)
            cur = conn.execute(
                f"INSERT INTO {table} ({col_str}) VALUES ({placeholders})",
                [payload[c] for c in cols],
            )
            conn.commit()
            result = dict(payload)
            result["id"] = cur.lastrowid
            return result
        finally:
            conn.close()

    def put(self, table_name: str, row_id, payload: dict) -> bool:
        table = _table(table_name)
        conn = connect()
        try:
            set_clause = ", ".join(f"{k} = ?" for k in payload.keys())
            cur = conn.execute(
                f"UPDATE {table} SET {set_clause} WHERE id = ?",
                list(payload.values()) + [row_id],
            )
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def delete(self, table_name: str, row_id) -> bool:
        """Soft-deletes when the table supports it (almost always); hard-deletes
        otherwise (child/log tables with no deleted_at column, e.g. result_items,
        order_inventory_usage). See database/db.py for why hard_delete() is
        FK-safe even then."""
        table = _table(table_name)
        if table in SOFT_DELETE_TABLES:
            return soft_delete(table, row_id)
        return hard_delete(table, row_id)


class _Auth:
    """Local-only auth against saas_staff. No remote session — this product
    doesn't have a server component for app data, only for license checks."""

    def __init__(self):
        self.user = None
        self.mode = "local"

    def login(self, username: str, password: str) -> dict:
        username = (username or "").strip().lower()
        conn = connect()
        try:
            row = conn.execute(
                "SELECT id, username, password, role FROM saas_staff "
                "WHERE LOWER(username) = ? AND deleted_at IS NULL",
                (username,),
            ).fetchone()
        finally:
            conn.close()

        if not row:
            return {"success": False, "error": "Invalid username or password.", "mode": "local"}

        uid, uname, stored_hash, role = row
        hashed = hashlib.sha256(password.encode()).hexdigest()
        if stored_hash != hashed and stored_hash != password:
            return {"success": False, "error": "Invalid username or password.", "mode": "local"}

        self.user = {"id": uid, "username": uname, "role": role}
        self.mode = "local"
        return {"success": True, "user": self.user, "mode": "local"}

    def logout(self) -> None:
        self.user = None


db = _DB()
auth = _Auth()


def init_db_service():
    """Called once after a successful login. The db singleton is already
    live before login (the setup wizard needs it too), so this just hands
    back the same instance for main_app.py to thread through."""
    return db


def _api_is_up() -> bool:
    """No remote business-data API exists for this offline single-computer
    product (only the separate license-activation API does). Always False —
    this is the expected steady state, not an error."""
    return False
