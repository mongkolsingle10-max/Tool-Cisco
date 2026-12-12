"""PacketLab AI Windows Installer Wizard (.exe).

Compiled with PyInstaller --onefile --windowed embedding dist/PacketLab-AI-Portable.zip.
Installs PacketLab AI, creates Desktop & Start Menu shortcuts, registers in
Windows Add/Remove Programs, and writes an uninstaller.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import threading
import winreg
import zipfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


APP_NAME = "PacketLab AI"
APP_VERSION = "1.0.0"
PUBLISHER = "PacketLab AI"
REG_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\PacketLabAI"


def get_payload_zip() -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent / "dist"))
    cand = base / "PacketLab-AI-Portable.zip"
    if cand.exists():
        return cand
    alt = Path(__file__).resolve().parent.parent / "dist" / "PacketLab-AI-Portable.zip"
    return alt


def create_shortcut(target: Path, shortcut_path: Path, working_dir: Path, desc: str) -> None:
    shortcut_path.parent.mkdir(parents=True, exist_ok=True)
    ps = (
        f"$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut('{str(shortcut_path).replace(chr(39), chr(39)*2)}'); "
        f"$sc.TargetPath = '{str(target).replace(chr(39), chr(39)*2)}'; "
        f"$sc.WorkingDirectory = '{str(working_dir).replace(chr(39), chr(39)*2)}'; "
        f"$sc.Description = '{desc}'; "
        f"$sc.Save()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def register_uninstaller(install_dir: Path, exe_path: Path, uninstall_bat: Path) -> None:
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_KEY) as k:
        winreg.SetValueEx(k, "DisplayName", 0, winreg.REG_SZ, APP_NAME)
        winreg.SetValueEx(k, "DisplayVersion", 0, winreg.REG_SZ, APP_VERSION)
        winreg.SetValueEx(k, "Publisher", 0, winreg.REG_SZ, PUBLISHER)
        winreg.SetValueEx(k, "InstallLocation", 0, winreg.REG_SZ, str(install_dir))
        winreg.SetValueEx(k, "DisplayIcon", 0, winreg.REG_SZ, str(exe_path))
        winreg.SetValueEx(k, "UninstallString", 0, winreg.REG_SZ, f'cmd.exe /c "{uninstall_bat}"')
        winreg.SetValueEx(k, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(k, "NoRepair", 0, winreg.REG_DWORD, 1)


def perform_install(
    install_dir: Path,
    *,
    desktop_shortcut: bool = True,
    start_menu_shortcut: bool = True,
    progress_cb=None,
) -> Path:
    payload = get_payload_zip()
    if not payload.exists():
        raise FileNotFoundError(f"Installer payload missing: {payload}")

    install_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(payload, "r") as zf:
        members = zf.infolist()
        total = max(len(members), 1)
        for idx, member in enumerate(members, start=1):
            zf.extract(member, install_dir)
            if progress_cb and (idx % 20 == 0 or idx == total):
                progress_cb(int(idx * 90 / total), f"Extracting ({idx}/{total}): {member.filename[:50]}")

    exe_path = install_dir / "PacketLab-AI.exe"
    if not exe_path.exists():
        # Check one directory deeper if zip contained top-level folder
        nested = install_dir / "PacketLab-AI-Portable" / "PacketLab-AI.exe"
        if nested.exists():
            exe_path = nested

    if progress_cb:
        progress_cb(94, "Creating Windows shortcuts...")

    desktop_lnk = Path(os.environ.get("USERPROFILE", "")) / "Desktop" / f"{APP_NAME}.lnk"
    start_lnk = (
        Path(os.environ.get("APPDATA", ""))
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / APP_NAME
        / f"{APP_NAME}.lnk"
    )
    if desktop_shortcut:
        create_shortcut(exe_path, desktop_lnk, exe_path.parent, "PacketLab AI — Cisco Packet Tracer Converter")
    if start_menu_shortcut:
        create_shortcut(exe_path, start_lnk, exe_path.parent, "PacketLab AI — Cisco Packet Tracer Converter")

    uninstall_bat = install_dir / "uninstall.bat"
    uninstall_bat.write_text(
        "@echo off\n"
        f'echo Uninstalling {APP_NAME}...\n'
        f'del /f /q "{desktop_lnk}" 2>nul\n'
        f'rmdir /s /q "{start_lnk.parent}" 2>nul\n'
        f'reg delete "HKCU\\{REG_KEY}" /f >nul 2>nul\n'
        f'cd /d "%TEMP%"\n'
        f'start "" /b cmd /c "timeout /t 2 /nobreak >nul & rmdir /s /q ""{install_dir}"""\n'
        "echo Uninstall complete.\n",
        encoding="utf-8",
    )
    register_uninstaller(install_dir, exe_path, uninstall_bat)
    if progress_cb:
        progress_cb(100, "Installation complete.")
    return exe_path


class InstallerApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"{APP_NAME} {APP_VERSION} Setup")
        self.geometry("560x390")
        self.resizable(False, False)
        self.configure(bg="#E9EEF4")

        # Navy Header Banner
        header = tk.Frame(self, bg="#14263D", height=84)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(
            header,
            text=f"{APP_NAME}  v{APP_VERSION}",
            bg="#14263D",
            fg="#FFFFFF",
            font=("Segoe UI", 16, "bold"),
        ).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(
            header,
            text="Cisco Packet Tracer Exercise-to-PKT Engineering Workstation Installer",
            bg="#14263D",
            fg="#C7D7EB",
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=20)

        body = tk.Frame(self, bg="#E9EEF4", padx=22, pady=16)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="Destination Folder:", bg="#E9EEF4", fg="#14263D", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        dir_row = tk.Frame(body, bg="#E9EEF4")
        dir_row.pack(fill="x", pady=(4, 12))
        default_dir = str(Path(os.environ.get("LOCALAPPDATA", "C:\\")) / "Programs" / APP_NAME)
        self.dir_var = tk.StringVar(value=default_dir)
        tk.Entry(dir_row, textvariable=self.dir_var, font=("Segoe UI", 10)).pack(side="left", fill="x", expand=True)
        tk.Button(dir_row, text="Browse...", command=self._browse, bg="#34465C", fg="#FFFFFF", relief="flat", padx=12).pack(side="left", padx=(8, 0))

        self.var_desktop = tk.BooleanVar(value=True)
        self.var_start = tk.BooleanVar(value=True)
        self.var_launch = tk.BooleanVar(value=True)
        tk.Checkbutton(body, text="Create Desktop shortcut", variable=self.var_desktop, bg="#E9EEF4", fg="#14263D").pack(anchor="w")
        tk.Checkbutton(body, text="Create Start Menu shortcut", variable=self.var_start, bg="#E9EEF4", fg="#14263D").pack(anchor="w")
        tk.Checkbutton(body, text="Launch PacketLab AI after installation", variable=self.var_launch, bg="#E9EEF4", fg="#14263D").pack(anchor="w", pady=(0, 12))

        self.progress = ttk.Progressbar(body, maximum=100)
        self.progress.pack(fill="x", pady=(6, 4))
        self.status_var = tk.StringVar(value="Ready to install PacketLab AI.")
        tk.Label(body, textvariable=self.status_var, bg="#E9EEF4", fg="#34465C", font=("Segoe UI", 9)).pack(anchor="w")

        footer = tk.Frame(body, bg="#E9EEF4")
        footer.pack(fill="x", side="bottom", pady=(14, 0))
        self.install_btn = tk.Button(
            footer,
            text="Install",
            command=self._start_install,
            bg="#2878D0",
            fg="#FFFFFF",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            padx=22,
            pady=6,
        )
        self.install_btn.pack(side="right")
        tk.Button(
            footer,
            text="Cancel",
            command=self.destroy,
            bg="#34465C",
            fg="#FFFFFF",
            relief="flat",
            padx=16,
            pady=6,
        ).pack(side="right", padx=(0, 8))

    def _browse(self) -> None:
        d = filedialog.askdirectory(initialdir=self.dir_var.get())
        if d:
            self.dir_var.set(d)

    def _start_install(self) -> None:
        self.install_btn.config(state="disabled")
        target = Path(self.dir_var.get().strip())

        def worker():
            try:
                exe = perform_install(
                    target,
                    desktop_shortcut=self.var_desktop.get(),
                    start_menu_shortcut=self.var_start.get(),
                    progress_cb=lambda pct, msg: self.after(0, self._update_progress, pct, msg),
                )
                self.after(0, self._finish, exe)
            except Exception as exc:
                self.after(0, lambda: messagebox.showerror("Install Failed", str(exc)))
                self.after(0, lambda: self.install_btn.config(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    def _update_progress(self, pct: int, msg: str) -> None:
        self.progress["value"] = pct
        self.status_var.set(msg)

    def _finish(self, exe: Path) -> None:
        messagebox.showinfo("Installation Complete", f"{APP_NAME} has been installed to:\n{exe.parent}")
        if self.var_launch.get() and exe.exists():
            subprocess.Popen([str(exe)], cwd=str(exe.parent))
        self.destroy()


def main() -> int:
    if "/S" in sys.argv or "--silent" in sys.argv:
        default_dir = Path(os.environ.get("LOCALAPPDATA", "C:\\")) / "Programs" / APP_NAME
        perform_install(default_dir)
        return 0
    app = InstallerApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
