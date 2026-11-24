"""Launch the local MatterWeave desktop workspace."""

import sys


def main():
    try:
        import tkinter as tk
    except ImportError:
        print("MatterWeave GUI needs Tk. Install python3-tk with your operating system's "
              "package manager, or use a Python distribution with Tk. "
              "The engine CLI works without Tk.", file=sys.stderr)
        return 2
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        print(f"Cannot open a desktop window: {exc}. Run from a graphical desktop session.", file=sys.stderr)
        return 2
    from .app import App
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
