import hashlib
import platform
import uuid


def _windows_machine_guid() -> str:
    """Stable per-install identifier (HKLM\\SOFTWARE\\Microsoft\\Cryptography
    \\MachineGuid). Unlike uuid.getnode(), this doesn't shift when a VPN
    connects/disconnects, Wi-Fi/Ethernet toggles, or a virtual adapter
    (Docker, Hyper-V) comes up — all of which can change which MAC address
    Windows reports first, silently breaking the license fingerprint on a
    machine that hasn't actually changed."""
    import winreg
    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE,
        r"SOFTWARE\Microsoft\Cryptography",
        0,
        winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
    ) as key:
        return winreg.QueryValueEx(key, "MachineGuid")[0]


def get_machine_id() -> str:
    try:
        if platform.system() == "Windows":
            raw = f"{_windows_machine_guid()}{platform.processor()}{platform.node()}"
        else:
            raw = f"{uuid.getnode()}{platform.processor()}{platform.node()}"
    except Exception:
        # Registry read failed for some reason — fall back rather than
        # crash the license check entirely.
        raw = f"{uuid.getnode()}{platform.processor()}{platform.node()}"
    return hashlib.sha256(raw.encode()).hexdigest()
