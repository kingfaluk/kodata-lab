# KODATA LAB

Desktop laboratory management software for medical laboratories, with an
optional **Dentistry** mode. Built with Python and CustomTkinter, packaged as a
Windows installer, and licensed per machine against a licensing server.

> This public repository is a standalone reference copy. It is not connected to
> any KODATA servers: the licensing and update URLs are placeholders
> (`example.com`) that you point at your own services.

> **Status:** proprietary commercial software by KODATA Ltd. The source is
> published for transparency and reference — see [License](#license).

---

## Features

| Area | What it does |
| --- | --- |
| **Patients** | Register, search and manage patient records |
| **Test orders** | Create orders, choose tests from the catalogue, confirm prices |
| **Payments & billing** | Full / partial payments, balances, receipts |
| **Results** | Enter, save as draft, verify and print results as PDF (with QR code) |
| **Catalogue** | 58 pre-loaded laboratory tests with components, units and ranges |
| **Inventory** | Reagent stock with automatic consumption per test |
| **Reports** | Daily / periodic operational and financial reports |
| **Accounting & payroll** | Chart of accounts, journal postings, staff payroll |
| **Staff & roles** | Role-based access (admin, lab tech, receptionist, cashier, dentist, …) |
| **Dentistry** | Dental procedures, treatments, drugs and follow-up appointments |
| **Backups** | Automatic daily SQLite backups, catch-up on next start |
| **Updates** | Checks for new releases after login and installs them |
| **Licensing** | Online activation, periodic verification, offline grace period |

See [`LAB_WORKFLOW_AND_TEST_DETAILS.txt`](LAB_WORKFLOW_AND_TEST_DETAILS.txt) for
the full laboratory workflow and the test list.

---

## Project layout

```
main.py                 Entry point: setup wizard → license check → DB init → login
main_app.py             Main window, sidebar navigation (NAV_ITEMS)
login_screen.py         Staff sign-in
permissions.py          Role → screen access rules
modules.py              Lab vs Dentistry product mode
data_service.py         Local authentication and data access helpers
backup_service.py       Scheduled SQLite backups
updater.py              Release check / download (latest.json manifest)
version.py              Single source of truth for the version number

setup/wizard.py         First-run wizard: plans, payment, license activation, renewal
license/validator.py    Startup license check (online verify + offline grace)
license/machine_id.py   Stable per-machine fingerprint (SHA-256)
license/encryption.py   Machine-bound encryption of the local license record

database/db.py          SQLite schema, migrations and seed data
ui/                     One module per screen (patients, orders, results, …)
data/                   Icons and images

lab.spec                PyInstaller build spec
installer.iss           Inno Setup installer script
LAB_CLOUD_MYSQL.sql     MySQL schema for the cloud edition
docs/                   Licensing and release guides
```

---

## Running from source

Requirements: **Python 3.12** with Tk (on Windows this is included).

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (Linux/macOS: source .venv/bin/activate)
pip install -r requirements.txt
python main.py
```

On first run the setup wizard opens and needs a licensing server to activate
against. Set these placeholders to your own services first:

| Setting | File | Default |
| --- | --- | --- |
| `API_URL` | `setup/wizard.py` | `https://license.example.com/api` |
| `api_url` | `config.json` | same as above |
| `UPDATE_URL` | `updater.py` | `https://updates.example.com/kodata-lab/latest.json` |

The API the app expects is described in [`docs/LICENSING.md`](docs/LICENSING.md).

### Configuration

`config.json` is created by the wizard next to the app. It is machine-specific
and **not** committed; [`config.example.json`](config.example.json) shows the
format:

| Key | Meaning |
| --- | --- |
| `api_url` | Licensing / payments API base URL |
| `product` | `lab` or `dentistry` |
| `license_key` | Activated key (written by the wizard) |
| `db_path` | Local SQLite database file |

### Default accounts

On a new database the app creates a set of staff accounts (`admin`, lab
technicians, reception, and dentistry demo users). **Their passwords are not
in this repository.**

- Official builds ship a private `database/seed_credentials.py`.
- Without it, every account gets a **random password**, written to
  `FIRST_LOGIN.txt` next to the database. Sign in as `admin`, change the
  passwords, then delete that file.

To set your own defaults, copy
[`database/seed_credentials.example.py`](database/seed_credentials.example.py)
to `database/seed_credentials.py`.

---

## Building the Windows installer

```bat
pip install pyinstaller
pyinstaller lab.spec --noconfirm
ISCC installer.iss
```

The installer is written to `Output/KODATA_LAB_Setup_<version>.exe`.
Full release steps (version bump, upload, update manifest) are in
[`docs/RELEASING.md`](docs/RELEASING.md).

---

## Data and privacy

Everything a laboratory records — patients, results, payments — stays in the
local SQLite database (`lab_saas.db`) on that machine and in its local backups.
None of it is part of this repository. The licensing server only receives the
license key and a hashed machine fingerprint.

The `.gitignore` keeps databases, backups, receipts, logs, `config.json` and
credential files out of version control. Please keep it that way.

---

## Security

If you find a security problem, please report it privately to KODATA Ltd
rather than opening a public issue.

## License

Copyright © KODATA Ltd. All rights reserved.

This source is published for reference. No licence is granted to use, copy,
modify or distribute it, or to run the software without a valid KODATA
license key.
