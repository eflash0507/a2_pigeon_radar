"""Sélection locale partagée par le prototype et Test distance, sans dépendance image."""
import ctypes
from ctypes import wintypes as wt


def enable_dpi():
    user = ctypes.windll.user32
    user.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    user.WindowFromPoint.argtypes = [wt.POINT]
    user.WindowFromPoint.restype = wt.HWND
    user.GetAncestor.argtypes = [wt.HWND, wt.UINT]
    user.GetAncestor.restype = wt.HWND


def owner(rect):
    """Avoid reading the wrong window after minimizing, moving or covering it."""
    user = ctypes.windll.user32
    x, y, w, h = rect
    handles = {user.GetAncestor(user.WindowFromPoint(wt.POINT(x+i, y+j)), 2)
               for i in (1, w//2, w-2) for j in (1, h//2, h-2)}
    return handles.pop() if len(handles) == 1 else None


def selection(start, end, square):
    a, b = start
    c, d = end
    if square:
        side = min(abs(c-a), abs(d-b))
        c, d = a + (side if c >= a else -side), b + (side if d >= b else -side)
    return min(a, c), min(b, d), abs(c-a), abs(d-b)


def pick(root, square, done):
    import tkinter as tk
    root.withdraw()
    overlay = tk.Toplevel(root)
    overlay.overrideredirect(True)
    overlay.attributes("-topmost", True)
    overlay.attributes("-alpha", .38)
    x, y, w, h = [ctypes.windll.user32.GetSystemMetrics(k) for k in range(76, 80)]
    overlay.geometry(f"{w}x{h}+{x}+{y}")
    canvas = tk.Canvas(overlay, bg="#080c15", highlightthickness=0, cursor="crosshair")
    canvas.pack(fill="both", expand=True)
    help_text = ("Encadre le disque de la minicarte, flèche au centre" if square else
                 "Encadre l’arc de vol et les deux nombres en entier")
    canvas.create_text(root.winfo_screenwidth()//2-x, 48-y, fill="white",
                       text=help_text + "     •     Échap pour annuler", font=("Segoe UI", 16, "bold"))
    box = canvas.create_rectangle(0, 0, 0, 0, outline="#4de0b0", width=4)
    start = None

    def pressed(e):
        nonlocal start
        start = (e.x_root, e.y_root)

    def drag(e):
        if start is not None:
            i, j, a, b = selection(start, (e.x_root, e.y_root), square)
            canvas.coords(box, i-x, j-y, i+a-x, j+b-y)

    def finish(e=None):
        rect = selection(start, (e.x_root, e.y_root), square) if start and e else None
        overlay.destroy()
        root.after(100, lambda: done(rect))

    canvas.bind("<ButtonPress-1>", pressed)
    canvas.bind("<B1-Motion>", drag)
    canvas.bind("<ButtonRelease-1>", finish)
    overlay.bind("<Escape>", lambda e: finish())
    overlay.protocol("WM_DELETE_WINDOW", finish)
    overlay.focus_force()
