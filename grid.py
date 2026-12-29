"""Read-only, click-through pointer guide for all monitors."""

import sys
import tkinter as tk

import win32api
import win32con as wc
import win32gui as gui

COLS, ROWS = 10, 6


def monitors():
    return sorted(
        [r for _, _, r in win32api.EnumDisplayMonitors()], key=lambda r: (r[0], r[1])
    )


def cell(number, screens):
    screen, pos = divmod(number - 1, ROWS * COLS)
    if not 0 <= screen < len(screens):
        raise ValueError("That cell is outside the screen.")
    x, y, right, bottom = screens[screen]
    row, col = divmod(pos, COLS)
    return x + int((col + 0.5) * (right - x) / COLS), y + int(
        (row + 0.5) * (bottom - y) / ROWS
    )


def show(parent):
    import ctypes

    import psutil

    dpi = ctypes.windll.user32.SetThreadDpiAwarenessContext
    dpi.argtypes = [ctypes.c_void_p]
    dpi.restype = ctypes.c_void_p
    dpi(-4)
    root = tk.Tk()
    root.withdraw()
    rects = monitors()
    for index, (x, y, right, bottom) in enumerate(rects):
        width, height = right - x, bottom - y
        win = tk.Toplevel(root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-transparentcolor", "#010101", "-topmost", True)
        win.geometry(f"{width}x{height}+0+0")
        canvas = tk.Canvas(win, bg="#010101", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        for i in range(ROWS * COLS):
            number = index * COLS * ROWS + i + 1
            cx, cy = cell(number, rects)
            a, b = cx - x, cy - y
            canvas.create_rectangle(
                a - width / (2 * COLS),
                b - height / (2 * ROWS),
                a + width / (2 * COLS),
                b + height / (2 * ROWS),
                outline="#32bde8",
            )
            canvas.create_rectangle(
                a - 23, b - 15, a + 23, b + 15, fill="#0c2238", outline="#46e5ff"
            )
            canvas.create_text(
                a, b, text=str(number), font=("Segoe UI", 13, "bold"), fill="white"
            )
        win.update_idletasks()
        hwnd = gui.GetParent(win.winfo_id())
        gui.SetWindowLong(
            hwnd,
            wc.GWL_EXSTYLE,
            gui.GetWindowLong(hwnd, wc.GWL_EXSTYLE)
            | wc.WS_EX_TRANSPARENT
            | wc.WS_EX_NOACTIVATE
            | wc.WS_EX_TOOLWINDOW
            | wc.WS_EX_LAYERED,
        )
        win.deiconify()
        gui.SetWindowPos(
            hwnd,
            wc.HWND_TOPMOST,
            x,
            y,
            width,
            height,
            wc.SWP_NOACTIVATE | wc.SWP_SHOWWINDOW,
        )

    def check():
        if not psutil.pid_exists(parent):
            root.destroy()
        else:
            root.after(1000, check)

    root.after(45000, root.destroy)
    root.after(1000, check)
    root.mainloop()


if __name__ == "__main__":
    show(int(sys.argv[1]))
