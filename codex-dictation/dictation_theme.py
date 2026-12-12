import os
from tkinter import ttk

INK = "#142e3f"
MUTED = "#506575"
GREEN = "#006d5c"
PAPER = "#f3f6f7"
FAMILY = "맑은 고딕" if os.name == "nt" else "Noto Sans CJK KR"
FONT = (FAMILY, -15)
HEAVY = (FAMILY, -15, "bold")
CLOCK = ("Consolas" if os.name == "nt" else "DejaVu Sans Mono", -14)


def theme(root):
    root.configure(background=PAPER)
    root.option_add("*Font", FONT)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(
        ".", background=PAPER, foreground=INK, font=FONT, bordercolor="#cbd6dc"
    )
    style.configure(
        "TButton",
        font=HEAVY,
        padding=(11, 7),
        background="white",
        relief="flat",
        width=0,
    )
    style.map(
        "TButton",
        background=[("active", "#e3eeee")],
        foreground=[("disabled", "#70818b")],
    )
    style.configure(
        "Go.TButton",
        background=GREEN,
        foreground="white",
        bordercolor=GREEN,
        lightcolor=GREEN,
        darkcolor=GREEN,
    )
    style.map(
        "Go.TButton",
        background=[("disabled", "#557b75"), ("active", "#005044")],
        foreground=[("disabled", "white")],
    )
    style.configure(
        "Treeview", rowheight=42, fieldbackground="white", background="white"
    )
    style.configure(
        "Treeview.Heading", font=HEAVY, background="#eff4f6", padding=(5, 7)
    )
    style.map(
        "Treeview",
        background=[("selected", "#d5f3ea")],
        foreground=[("selected", "#005346")],
    )
    style.configure("TEntry", padding=6)
    style.configure("TCombobox", padding=5, arrowsize=16)
    style.configure(
        "Horizontal.TProgressbar", background=GREEN, troughcolor="#dde5e9", thickness=4
    )
