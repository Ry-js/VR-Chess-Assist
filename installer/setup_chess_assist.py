"""Install Chess Assist for the current Windows user."""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
import tkinter as tk
from tkinter import messagebox, ttk

APP_NAME = "Chess Assist"
APP_VERSION = "1.1.3"
INSTALL_DIR_NAME = "ChessAssist"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ChessAssist"


def payload_zip():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "ChessAssist-payload.zip")


def install_dir():
    base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return os.path.join(base, "Programs", INSTALL_DIR_NAME)


def start_menu_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Roaming")
    path = os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs")
    os.makedirs(path, exist_ok=True)
    return path


def desktop_dir():
    return os.path.join(os.path.expanduser("~"), "Desktop")


def shortcut(link_path, target, workdir, description):
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(%s);"
        "$s.TargetPath = %s;"
        "$s.WorkingDirectory = %s;"
        "$s.Description = %s;"
        "$s.IconLocation = %s;"
        "$s.Save()"
    ) % (
        _ps_quote(link_path),
        _ps_quote(target),
        _ps_quote(workdir),
        _ps_quote(description),
        _ps_quote(target + ",0"),
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", script],
        check=True,
        capture_output=True,
        text=True,
    )


def _ps_quote(value):
    return "'" + value.replace("'", "''") + "'"


def write_uninstall_entry(target_dir, exe_path, setup_copy):
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(key, "Publisher", 0, winreg.REG_SZ, "Chess Assist")
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, target_dir)
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, exe_path)
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, '"%s" --uninstall' % setup_copy)
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)


def remove_uninstall_entry():
    import winreg

    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except FileNotFoundError:
        pass


def uninstall():
    target = install_dir()
    for link in (
        os.path.join(start_menu_dir(), "Chess Assist.lnk"),
        os.path.join(desktop_dir(), "Chess Assist.lnk"),
    ):
        try:
            os.remove(link)
        except OSError:
            pass
    remove_uninstall_entry()
    if os.path.isdir(target):
        shutil.rmtree(target, ignore_errors=True)
    return 0


def install(progress):
    archive = payload_zip()
    if not os.path.isfile(archive):
        raise RuntimeError("The installer payload is missing.")
    target = install_dir()
    progress("Removing any previous program files...", 0.05)
    if os.path.isdir(target):
        try:
            shutil.rmtree(target)
        except OSError as exc:
            raise RuntimeError(
                "Close Chess Assist and run Setup again. Windows could not replace the existing install.\n%s"
                % exc
            ) from exc
    os.makedirs(target, exist_ok=True)
    progress("Copying Chess Assist...", 0.15)
    with zipfile.ZipFile(archive) as zf:
        members = zf.infolist()
        total = max(1, len(members))
        for index, member in enumerate(members, start=1):
            zf.extract(member, target)
            if index == total or index % 25 == 0:
                progress("Copying Chess Assist... %d%%" % int(index * 100 / total), 0.15 + 0.7 * index / total)
    exe_path = os.path.join(target, "ChessAssist.exe")
    if not os.path.isfile(exe_path):
        # Payload may contain a top-level ChessAssist folder.
        nested = os.path.join(target, "ChessAssist", "ChessAssist.exe")
        if os.path.isfile(nested):
            exe_path = nested
            target = os.path.dirname(nested)
        else:
            raise RuntimeError("ChessAssist.exe was not found after extraction.")
    progress("Creating shortcuts...", 0.9)
    shortcut(
        os.path.join(start_menu_dir(), "Chess Assist.lnk"),
        exe_path,
        target,
        APP_NAME,
    )
    desktop = desktop_dir()
    if os.path.isdir(desktop):
        shortcut(
            os.path.join(desktop, "Chess Assist.lnk"),
            exe_path,
            target,
            APP_NAME,
        )
    setup_copy = os.path.join(install_dir(), "ChessAssist-Setup.exe")
    if getattr(sys, "frozen", False):
        try:
            shutil.copy2(sys.executable, setup_copy)
        except OSError:
            setup_copy = sys.executable
    else:
        setup_copy = os.path.abspath(__file__)
    write_uninstall_entry(target, exe_path, setup_copy)
    progress("Chess Assist is installed.", 1.0)
    return exe_path


class SetupWindow:
    def __init__(self, root):
        self.root = root
        root.title("Chess Assist Setup %s" % APP_VERSION)
        root.configure(bg="#241e19")
        root.geometry("520x280")
        root.resizable(False, False)
        tk.Label(
            root,
            text="Chess Assist Setup %s" % APP_VERSION,
            bg="#241e19",
            fg="#f3eadf",
            font=("Segoe UI", 16),
        ).pack(anchor="w", padx=18, pady=(16, 6))
        tk.Label(
            root,
            text="This installs Chess Assist for your Windows account.\nNo administrator password is required.",
            bg="#241e19",
            fg="#cbbba8",
            font=("Segoe UI", 10),
            justify="left",
        ).pack(anchor="w", padx=18)
        self.status = tk.StringVar(value="Ready to install.")
        tk.Label(
            root,
            textvariable=self.status,
            bg="#241e19",
            fg="#f3eadf",
            font=("Segoe UI", 9),
            wraplength=480,
            justify="left",
        ).pack(anchor="w", padx=18, pady=(14, 6))
        self.bar = ttk.Progressbar(root, length=480, mode="determinate", maximum=100)
        self.bar.pack(padx=18, pady=4)
        self.launch = tk.BooleanVar(value=True)
        tk.Checkbutton(
            root,
            text="Start Chess Assist when setup finishes",
            variable=self.launch,
            bg="#241e19",
            fg="#f3eadf",
            selectcolor="#2e2721",
            activebackground="#241e19",
            activeforeground="#f3eadf",
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=18, pady=(10, 0))
        buttons = tk.Frame(root, bg="#241e19")
        buttons.pack(fill="x", padx=18, pady=16)
        self.install_btn = tk.Button(
            buttons,
            text="Install",
            command=self._install,
            bg="#6a4e34",
            fg="#f3eadf",
            relief="flat",
            padx=14,
            pady=4,
        )
        self.install_btn.pack(side="right")
        tk.Button(
            buttons,
            text="Cancel",
            command=root.destroy,
            bg="#3c322a",
            fg="#f3eadf",
            relief="flat",
            padx=14,
            pady=4,
        ).pack(side="right", padx=(0, 8))

    def _progress(self, message, fraction):
        self.status.set(message)
        self.bar["value"] = max(0, min(100, int(float(fraction) * 100)))
        self.root.update_idletasks()
        self.root.update()

    def _install(self):
        self.install_btn.configure(state="disabled")
        try:
            exe_path = install(self._progress)
        except Exception as exc:
            messagebox.showerror("Chess Assist Setup", str(exc))
            self.install_btn.configure(state="normal")
            return
        # Starting the app is the finish step. Do not leave a setup dialog
        # behind the app or behind other windows.
        if self.launch.get():
            subprocess.Popen([exe_path], cwd=os.path.dirname(exe_path))
            self.root.destroy()
            return
        self._show_finish()
        self.root.destroy()

    def _show_finish(self):
        # A normal message box can open behind other apps after a long install.
        # MB_TOPMOST keeps this finish window above those windows.
        self.root.lift()
        hwnd = self.root.winfo_id()
        ctypes.windll.user32.MessageBoxW(
            hwnd,
            "Chess Assist is installed.",
            "Chess Assist Setup %s" % APP_VERSION,
            0x00000040 | 0x00010000 | 0x00040000,
        )


def _log(message):
    path = os.path.join(tempfile.gettempdir(), "chessassist-setup.log")
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(message + "\n")
    except OSError:
        pass


def main():
    _log("start argv=%s frozen=%s" % (sys.argv, getattr(sys, "frozen", False)))
    if "--uninstall" in sys.argv:
        return uninstall()
    if "--silent" in sys.argv:
        try:
            _log("payload %s exists=%s" % (payload_zip(), os.path.isfile(payload_zip())))
            install(lambda message, _fraction: _log(message))
            _log("silent install finished")
        except Exception as exc:
            _log("silent install failed: %s" % exc)
            return 1
        return 0
    root = tk.Tk()
    SetupWindow(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
