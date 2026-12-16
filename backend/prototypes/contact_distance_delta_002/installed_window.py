"""One shared inspector per Flutter launcher, backed by the private runtime."""
import os
from pathlib import Path
import sys
import threading


def private_tk():
    runtime = Path(sys.executable).resolve().parent
    os.environ['TCL_LIBRARY'] = str(runtime / 'tcl/tcl8.6')
    os.environ['TK_LIBRARY'] = str(runtime / 'tcl/tk8.6')
    import tkinter as tk
    return tk


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--shared', required=True)
    args = parser.parse_args()
    tk = private_tk()
    from prototypes.contact_distance_delta_002.app import create_app, enable_dpi
    from prototypes.contact_distance_delta_002.shared_view import SharedViewController
    enable_dpi()
    root = tk.Tk()
    view = create_app(root, SharedViewController(args.shared))

    def show():
        root.deiconify()
        root.lift()
        root.focus_force()

    def control():
        # EOF of the launching radar closes only its own inspector.
        try:
            while os.read(0, 64):
                root.after(0, show)
        except OSError:
            pass
        try:
            root.after(0, view.close)
        except (RuntimeError, tk.TclError):
            pass

    def ready():
        threading.Thread(target=control, daemon=True).start()
        print('ready', flush=True)

    root.after_idle(ready)
    root.mainloop()


if __name__ == '__main__':
    main()
