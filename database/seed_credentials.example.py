"""Copy to database/seed_credentials.py (git-ignored) and set your own
passwords to give every install fixed default logins.

If seed_credentials.py is missing, each install generates random passwords
and writes them to FIRST_LOGIN.txt next to the database instead.
"""
SEED_PASSWORDS = {
    "admin":          "change-me",
    "sarah.nakato":   "change-me",
    "john.okello":    "change-me",
    "grace.akello":   "change-me",
    "moses.tumwine":  "change-me",
    "dr.kintu":       "change-me",
    "front.dental":   "change-me",
    "cashier.dental": "change-me",
}
