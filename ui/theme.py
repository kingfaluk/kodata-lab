"""Shared CustomTkinter visual system for KODATA LAB and KODATA DENTAL.

Kept deliberately aligned with the Pharmacy application so every KODATA
desktop product uses the same spacing, surfaces, typography, and navigation.
"""
import customtkinter as ctk

SIDEBAR_BG = "#080f1e"
SIDEBAR_FG = "#eef2ff"
SIDEBAR_MUTED = "#9aa5c7"
SIDEBAR_SEL_BG = "#00a884"
SIDEBAR_HOVER = "#101a2e"
SIDEBAR_WIDTH = 230

COLOR_DANGER = "#ff4b6e"
COLOR_WARNING = "#f59e0b"
COLOR_SUCCESS = "#00d4aa"
COLOR_INFO = "#00d4aa"
RADIUS = 14
RADIUS_SMALL = 9

ctk.set_default_color_theme("green")


def page_bg():
    return ("#f4f6fb", "#080f1e")


def card_bg():
    return ("#ffffff", "#0e1828")


def card_fg():
    return ("#0f172a", "#eef2ff")


def muted_fg():
    return ("#64748b", "#9aa5c7")


def border():
    return ("#e2e8f0", "#1c2740")


def highlight_bg():
    return ("#e6fbf6", "#0f2a24")


def danger_bg():
    return ("#fff0f2", "#2a141c")


def input_bg():
    return ("#f8f9fa", "#101a2e")


def darken(hex_color, amount=20):
    value = hex_color.lstrip("#")
    red, green, blue = (int(value[i:i + 2], 16) for i in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(
        max(0, red - amount), max(0, green - amount), max(0, blue - amount))


def font_normal(size=13):
    return ctk.CTkFont(
        family="Segoe UI", size=max(12, size), weight="bold")


def font_bold(size=13):
    return ctk.CTkFont(
        family="Segoe UI", size=max(12, size), weight="bold")


def font_heading(size=17):
    return ctk.CTkFont(
        family="Segoe UI", size=max(20, size), weight="bold")


def font_large(size=24):
    return ctk.CTkFont(
        family="Segoe UI", size=max(26, size), weight="bold")
