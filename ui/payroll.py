"""Payroll for Lab/Dentistry staff, localized and styled like Pharmacy."""
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from datetime import date

import customtkinter as ctk

from database.db import DB_NAME
from data_service import auth
from ui import theme


class PayrollScreen(ctk.CTkFrame):
    def __init__(self, master, db=None):
        super().__init__(master, fg_color=theme.page_bg(), corner_radius=0)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(3, weight=1)
        self.period = tk.StringVar(value=date.today().strftime("%Y-%m"))
        self._build()
        self._load()

    def _build(self):
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=24, pady=(20, 10))
        ctk.CTkLabel(header, text="Payroll", font=theme.font_heading(20),
                     text_color=theme.COLOR_INFO).pack(side="left")
        ctk.CTkEntry(header, textvariable=self.period, width=110,
                     placeholder_text="YYYY-MM").pack(side="right", padx=(8, 0))
        ctk.CTkButton(header, text="Run Payroll", command=self._run_payroll,
                      fg_color=theme.COLOR_SUCCESS).pack(side="right")

        self.cards = ctk.CTkFrame(self, fg_color="transparent")
        self.cards.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 12))
        for column in range(4):
            self.cards.columnconfigure(column, weight=1)
        self.k_staff = self._card(0, "Employees", "0", "#0066FF")
        self.k_gross = self._card(1, "Gross Payroll", "UGX 0", theme.COLOR_SUCCESS)
        self.k_deductions = self._card(2, "Deductions", "UGX 0", theme.COLOR_WARNING)
        self.k_net = self._card(3, "Net Payroll", "UGX 0", theme.COLOR_DANGER)

        note = ctk.CTkLabel(
            self, text="Double-click an employee to set salary, allowance and deduction.",
            text_color=theme.muted_fg(), anchor="w")
        note.grid(row=2, column=0, sticky="ew", padx=24, pady=(0, 6))

        frame = ctk.CTkFrame(self, fg_color=theme.card_bg(), corner_radius=theme.RADIUS)
        frame.grid(row=3, column=0, sticky="nsew", padx=24, pady=(0, 20))
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        columns = ("employee", "role", "base", "allowance", "deduction", "gross", "net")
        self.tree = ttk.Treeview(frame, columns=columns, show="headings")
        for key, label, width in (
            ("employee", "Employee", 190), ("role", "Role", 130),
            ("base", "Base Salary", 115), ("allowance", "Allowance", 100),
            ("deduction", "Deduction", 100), ("gross", "Gross Pay", 115),
            ("net", "Net Pay", 115),
        ):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=width, anchor="e" if key not in ("employee", "role") else "w")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=8)
        scroll.grid(row=0, column=1, sticky="ns", padx=(0, 8), pady=8)
        self.tree.bind("<Double-1>", self._edit_profile)

    def _card(self, column, title, value, color):
        card = ctk.CTkFrame(self.cards, fg_color=color, corner_radius=theme.RADIUS)
        card.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 6, 0))
        ctk.CTkLabel(card, text=title, text_color="white",
                     font=theme.font_normal(10)).pack(anchor="w", padx=16, pady=(12, 2))
        label = ctk.CTkLabel(card, text=value, text_color="white",
                             font=theme.font_large(20))
        label.pack(anchor="w", padx=16, pady=(0, 12))
        return label

    def _rows(self):
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in conn.execute("""
                SELECT s.id, s.username, s.role,
                       COALESCE(p.base_salary,0) base_salary,
                       COALESCE(p.allowance,0) allowance,
                       COALESCE(p.deduction,0) deduction
                FROM saas_staff s
                LEFT JOIN saas_payroll_profiles p ON p.staff_id=s.id
                WHERE s.deleted_at IS NULL ORDER BY s.username
            """)]
        finally:
            conn.close()

    def _load(self):
        self.tree.delete(*self.tree.get_children())
        rows = self._rows()
        gross_total = deduction_total = net_total = 0
        for row in rows:
            gross = row["base_salary"] + row["allowance"]
            net = max(0, gross - row["deduction"])
            gross_total += gross
            deduction_total += row["deduction"]
            net_total += net
            self.tree.insert("", "end", iid=str(row["id"]), values=(
                row["username"], row["role"].replace("_", " ").title(),
                f"UGX {row['base_salary']:,.0f}", f"UGX {row['allowance']:,.0f}",
                f"UGX {row['deduction']:,.0f}", f"UGX {gross:,.0f}", f"UGX {net:,.0f}",
            ))
        self.k_staff.configure(text=str(len(rows)))
        self.k_gross.configure(text=f"UGX {gross_total:,.0f}")
        self.k_deductions.configure(text=f"UGX {deduction_total:,.0f}")
        self.k_net.configure(text=f"UGX {net_total:,.0f}")

    def _edit_profile(self, _event=None):
        selected = self.tree.selection()
        if not selected:
            return
        staff_id = int(selected[0])
        row = next((item for item in self._rows() if item["id"] == staff_id), None)
        if not row:
            return
        base = simpledialog.askfloat("Payroll", "Base salary (UGX):",
                                     initialvalue=row["base_salary"], minvalue=0, parent=self)
        if base is None:
            return
        allowance = simpledialog.askfloat("Payroll", "Allowance (UGX):",
                                          initialvalue=row["allowance"], minvalue=0, parent=self)
        if allowance is None:
            return
        deduction = simpledialog.askfloat("Payroll", "Deduction (UGX):",
                                          initialvalue=row["deduction"], minvalue=0, parent=self)
        if deduction is None:
            return
        conn = sqlite3.connect(DB_NAME)
        try:
            conn.execute("""
                INSERT INTO saas_payroll_profiles
                    (staff_id,base_salary,allowance,deduction)
                VALUES (?,?,?,?)
                ON CONFLICT(staff_id) DO UPDATE SET
                    base_salary=excluded.base_salary,
                    allowance=excluded.allowance,
                    deduction=excluded.deduction,
                    updated_at=CURRENT_TIMESTAMP
            """, (staff_id, base, allowance, deduction))
            conn.commit()
        finally:
            conn.close()
        self._load()

    def _run_payroll(self):
        period = self.period.get().strip()
        try:
            date.fromisoformat(period + "-01")
        except ValueError:
            messagebox.showwarning("Payroll", "Period must use YYYY-MM.", parent=self)
            return
        rows = self._rows()
        conn = sqlite3.connect(DB_NAME)
        try:
            existing = conn.execute(
                "SELECT id FROM saas_payroll_runs WHERE period=?", (period,)).fetchone()
            if existing:
                messagebox.showinfo(
                    "Payroll", f"Payroll for {period} already exists. It was not duplicated.",
                    parent=self)
                return
            gross_total = sum(row["base_salary"] + row["allowance"] for row in rows)
            net_total = sum(max(0, row["base_salary"] + row["allowance"] - row["deduction"])
                            for row in rows)
            cursor = conn.execute("""
                INSERT INTO saas_payroll_runs
                    (period,status,total_gross,total_net,created_by)
                VALUES (?,'Completed',?,?,?)
            """, (period, gross_total, net_total, (auth.user or {}).get("id")))
            run_id = cursor.lastrowid
            for row in rows:
                gross = row["base_salary"] + row["allowance"]
                net = max(0, gross - row["deduction"])
                conn.execute("""
                    INSERT INTO saas_payroll_items
                        (payroll_run_id,staff_id,base_salary,allowance,deduction,gross_pay,net_pay)
                    VALUES (?,?,?,?,?,?,?)
                """, (run_id, row["id"], row["base_salary"], row["allowance"],
                      row["deduction"], gross, net))
            conn.commit()
        finally:
            conn.close()
        messagebox.showinfo("Payroll", f"Payroll for {period} completed.", parent=self)
