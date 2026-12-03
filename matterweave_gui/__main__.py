"""Launch the browser workbench, or the existing Tk analysis interface."""

import sys


def main():
    if '--desktop' not in sys.argv[1:]:
        from .webserver import main as browser_main
        return browser_main()
    sys.argv.remove('--desktop')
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
