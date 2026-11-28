# Releasing a new version

1. **Bump the version** in `version.py` (the only place it is set).
2. **Build** on Windows:
   ```bat
   pyinstaller lab.spec --noconfirm
   ISCC /DMyAppVersion=<version> installer.iss
   ```
   Official builds must have the private `database/seed_credentials.py` in
   place (see the README, *Default accounts*).
3. **Test** the installer on a clean machine: install, activate, sign in.
4. **Publish** to the update folder
   your update host (the folder `UPDATE_URL` in `updater.py` points to):
   - `KODATA_LAB_Setup_<version>.exe`
   - `latest.json`:
     ```json
     {
       "version": "<version>",
       "url": "https://updates.example.com/kodata-lab/KODATA_LAB_Setup_<version>.exe",
       "notes": "What changed in this release."
     }
     ```
5. Installed apps check `latest.json` after login and offer the update.
   Diagnostics are written to `updater.log` next to the app.

## Backups

Daily SQLite backups are on by default and stored in `backups/`. If the app was
closed at the scheduled time, it backs up on the next start.

## Lab vs Dentistry

Both products are the same application and database. The product is chosen
in the setup wizard (`product` in `config.json`); Lab-only screens are hidden
in Dentistry mode.
