# Licensing

This describes the licensing server API the app expects. The server is not part
of this repository; `API_URL` in `setup/wizard.py` and `api_url` in
`config.json` point to it (placeholders: `https://license.example.com/api`).

KODATA LAB is licensed **per machine**. A license key (`XXXX-XXXX-XXXX-XXXX`)
belongs to a plan (devices, duration) and has an expiry date. The licensing
server is the source of truth; the app keeps an encrypted local copy so it can
run offline for a short grace period.

## Lifecycle

```
 First install                       Every start
 ─────────────                       ───────────
 Setup wizard                        license/validator.py
   ├─ choose plan → pay (PesaPal)      ├─ read local record (machine-bound encryption)
   ├─ or "Already paid? Enter key"     ├─ machine fingerprint must match
   └─ POST /license/activate           ├─ online: POST /license/verify
        binds this machine             │     active  → save new expiry, open app
                                       │     expired → lock screen + "Renew / Pay Now"
                                       │     invalid → lock screen
                                       └─ offline: open with warning for up to
                                             grace_days (7) since last verify;
                                             locked if the expiry has passed
```

## Server endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET  /api/plans` | Plans shown in the wizard (filtered by `product`) |
| `GET  /api/license/lookup` | Check a key before activation |
| `POST /api/license/activate` | Bind a machine to a key (idempotent) |
| `POST /api/license/verify` | Periodic check; returns `active` / `expired` / `invalid` |
| `POST /api/payment/initiate` | Start a PesaPal payment; `upgrade_from_key` renews an existing key |

Errors are returned as JSON with an HTTP 4xx status; the app reads the body so
an expired key is reported as *expired*, not as *server unreachable*.

## Manual payments (cash / bank / mobile money)

For customers who pay KODATA directly instead of through PesaPal:

1. On the licensing server, issue (or update) the customer's key with an
   expiry of *today + the paid period* (e.g. 10 months) and note the payment.
2. Give the customer the key. In the setup wizard they choose
   **"Already paid KODATA directly? → Enter License Key"** — no online payment.
3. When the period ends the app locks. The lock screen offers
   **Renew / Pay Now**, which opens the plans in renewal mode; paying extends
   the **same** key. If they pay manually again, extend the key's expiry on the
   server — the app unlocks the next time it starts online.

## Renewal

- Renewal payments send `upgrade_from_key`, so the server extends the existing
  key from its current expiry (unused time is kept) instead of issuing a new one.
- When the local copy has expired, the app asks the server before locking, so a
  payment or an admin extension made since the last start unlocks it.

## Local license record

`app_license.db` (next to the app, never committed) holds the key, machine id
and expiry, encrypted with a key derived from the machine fingerprint
(`license/encryption.py`). Copying it to another computer does not work.
