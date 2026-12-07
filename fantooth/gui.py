import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from .audio import calibrate, listen_continuous, send_bytes, send_file, unpack_file_blob
from .config import ModemConfig

BG = "#141820"
CARD = "#1c222d"
FG = "#e6edf3"
MUTED = "#8b949e"
ACCENT = "#3b82f6"
ACCENT_HOVER = "#2563eb"
INPUT_BG = "#0f131a"
BORDER = "#2d3543"


class WhisperLinkApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("WhisperLink — Near-Ultrasonic Data Transfer")
        self.root.geometry("760x620")
        self.root.minsize(680, 560)
        self.root.configure(bg=BG)

        self._stop_event: threading.Event | None = None
        self._listen_thread: threading.Thread | None = None
        self._busy = False

        self._setup_styles()
        self._build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _setup_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")

        style.configure(".", background=BG, foreground=FG, font=("Segoe UI", 10))
        style.configure("Card.TFrame", background=CARD)
        style.configure("TLabel", background=BG, foreground=FG)
        style.configure("Card.TLabel", background=CARD, foreground=FG)
        style.configure("Muted.TLabel", background=CARD, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Header.TLabel", background=BG, foreground=FG, font=("Segoe UI", 15, "bold"))
        style.configure("Sub.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))

        style.configure(
            "Accent.TButton",
            background=ACCENT,
            foreground="#ffffff",
            borderwidth=0,
            padding=(14, 7),
            font=("Segoe UI", 10, "bold"),
        )
        style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", BORDER)])

        style.configure(
            "Secondary.TButton",
            background=BORDER,
            foreground=FG,
            borderwidth=0,
            padding=(12, 6),
        )
        style.map("Secondary.TButton", background=[("active", "#3b4556")])

        style.configure("TNotebook", background=BG, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=CARD,
            foreground=MUTED,
            padding=(16, 8),
            borderwidth=0,
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", ACCENT)],
            foreground=[("selected", "#ffffff")],
        )

        style.configure("TCheckbutton", background=CARD, foreground=FG)
        style.configure("TCombobox", fieldbackground=INPUT_BG, background=CARD, foreground=FG)
        style.configure("TEntry", fieldbackground=INPUT_BG, foreground=FG, insertcolor=FG)
        style.configure("Horizontal.TScale", background=CARD, troughcolor=INPUT_BG)

    def _build_ui(self) -> None:
        header = ttk.Frame(self.root, padding=(18, 14, 18, 6))
        header.pack(fill="x")
        ttk.Label(header, text="WhisperLink", style="Header.TLabel").pack(side="left")
        ttk.Label(
            header,
            text="Near-ultrasonic 8-FSK acoustic data transfer (18.0–20.1 kHz)",
            style="Sub.TLabel",
        ).pack(side="left", padx=(12, 0), pady=(4, 0))

        self._build_settings_bar()

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill="both", expand=True, padx=18, pady=(10, 8))

        self.send_tab = ttk.Frame(notebook, style="Card.TFrame", padding=16)
        self.recv_tab = ttk.Frame(notebook, style="Card.TFrame", padding=16)
        self.cal_tab = ttk.Frame(notebook, style="Card.TFrame", padding=16)

        notebook.add(self.send_tab, text="  Send  ")
        notebook.add(self.recv_tab, text="  Receive  ")
        notebook.add(self.cal_tab, text="  Calibrate  ")

        self._build_send_tab()
        self._build_recv_tab()
        self._build_cal_tab()

        status_bar = ttk.Frame(self.root, padding=(18, 4, 18, 10))
        status_bar.pack(fill="x")
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(status_bar, textvariable=self.status_var, style="Sub.TLabel").pack(side="left")

    def _build_settings_bar(self) -> None:
        bar = ttk.Frame(self.root, style="Card.TFrame", padding=(14, 10))
        bar.pack(fill="x", padx=18, pady=(4, 0))

        self.tones_var = tk.StringVar(value="8-FSK (Fast)")
        self.base_freq_var = tk.StringVar(value="18000")
        self.symbol_ms_var = tk.StringVar(value="35")
        self.volume_var = tk.DoubleVar(value=0.5)
        self.key_var = tk.StringVar(value="")
        self.compress_var = tk.BooleanVar(value=True)

        row1 = ttk.Frame(bar, style="Card.TFrame")
        row1.pack(fill="x")

        ttk.Label(row1, text="Mode:", style="Card.TLabel").pack(side="left")
        ttk.Combobox(
            row1,
            textvariable=self.tones_var,
            values=("8-FSK (Fast)", "4-FSK (Balanced)", "2-FSK (Long Range)"),
            state="readonly",
            width=18,
        ).pack(side="left", padx=(6, 14))

        ttk.Label(row1, text="Base Hz:", style="Card.TLabel").pack(side="left")
        ttk.Entry(row1, textvariable=self.base_freq_var, width=7).pack(side="left", padx=(6, 14))

        ttk.Label(row1, text="Symbol ms:", style="Card.TLabel").pack(side="left")
        ttk.Entry(row1, textvariable=self.symbol_ms_var, width=5).pack(side="left", padx=(6, 14))

        ttk.Label(row1, text="Volume:", style="Card.TLabel").pack(side="left")
        ttk.Scale(row1, from_=0.1, to=1.0, variable=self.volume_var, length=100).pack(
            side="left", padx=(6, 0)
        )

        row2 = ttk.Frame(bar, style="Card.TFrame")
        row2.pack(fill="x", pady=(8, 0))

        ttk.Label(row2, text="Encryption Key (optional):", style="Card.TLabel").pack(side="left")
        self.key_entry = ttk.Entry(row2, textvariable=self.key_var, show="*", width=26)
        self.key_entry.pack(side="left", padx=(8, 8))

        self.show_key_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            row2,
            text="Show",
            variable=self.show_key_var,
            command=lambda: self.key_entry.configure(show="" if self.show_key_var.get() else "*"),
        ).pack(side="left", padx=(0, 18))

        ttk.Checkbutton(row2, text="Compress (zlib)", variable=self.compress_var).pack(side="left")

    def _build_send_tab(self) -> None:
        ttk.Label(self.send_tab, text="Text Message", style="Card.TLabel").pack(anchor="w")

        self.msg_text = scrolledtext.ScrolledText(
            self.send_tab,
            height=7,
            bg=INPUT_BG,
            fg=FG,
            insertbackground=FG,
            relief="flat",
            font=("Consolas", 10),
            padx=10,
            pady=8,
        )
        self.msg_text.pack(fill="both", expand=True, pady=(6, 10))

        btn_row = ttk.Frame(self.send_tab, style="Card.TFrame")
        btn_row.pack(fill="x", pady=(0, 14))
        self.send_msg_btn = ttk.Button(
            btn_row, text="Send Message", style="Accent.TButton", command=self._on_send_message
        )
        self.send_msg_btn.pack(side="left")
        ttk.Button(
            btn_row,
            text="Clear",
            style="Secondary.TButton",
            command=lambda: self.msg_text.delete("1.0", "end"),
        ).pack(side="left", padx=(8, 0))

        ttk.Separator(self.send_tab).pack(fill="x", pady=(4, 14))

        ttk.Label(self.send_tab, text="File Transfer (Chunked)", style="Card.TLabel").pack(anchor="w")
        file_row = ttk.Frame(self.send_tab, style="Card.TFrame")
        file_row.pack(fill="x", pady=(6, 0))

        self.file_path_var = tk.StringVar()
        ttk.Entry(file_row, textvariable=self.file_path_var).pack(side="left", fill="x", expand=True)
        ttk.Button(
            file_row, text="Browse...", style="Secondary.TButton", command=self._browse_file
        ).pack(side="left", padx=(8, 8))
        self.send_file_btn = ttk.Button(
            file_row, text="Send File", style="Accent.TButton", command=self._on_send_file
        )
        self.send_file_btn.pack(side="left")

    def _build_recv_tab(self) -> None:
        top = ttk.Frame(self.recv_tab, style="Card.TFrame")
        top.pack(fill="x", pady=(0, 10))

        self.listen_btn = ttk.Button(
            top, text="Start Listening", style="Accent.TButton", command=self._toggle_listen
        )
        self.listen_btn.pack(side="left")

        ttk.Button(
            top, text="Clear Log", style="Secondary.TButton", command=self._clear_rx_log
        ).pack(side="left", padx=(8, 16))

        ttk.Label(top, text="Save files to:", style="Card.TLabel").pack(side="left")
        self.out_dir_var = tk.StringVar(value=str(Path.cwd() / "received"))
        ttk.Entry(top, textvariable=self.out_dir_var).pack(side="left", fill="x", expand=True, padx=(6, 6))
        ttk.Button(
            top, text="Browse...", style="Secondary.TButton", command=self._browse_out_dir
        ).pack(side="left")

        self.rx_log = scrolledtext.ScrolledText(
            self.recv_tab,
            state="disabled",
            bg=INPUT_BG,
            fg=FG,
            relief="flat",
            font=("Consolas", 10),
            padx=10,
            pady=8,
        )
        self.rx_log.pack(fill="both", expand=True)

    def _build_cal_tab(self) -> None:
        top = ttk.Frame(self.cal_tab, style="Card.TFrame")
        top.pack(fill="x", pady=(0, 10))

        self.cal_btn = ttk.Button(
            top,
            text="Run Frequency Sweep (17.5–20.5 kHz)",
            style="Accent.TButton",
            command=self._on_calibrate,
        )
        self.cal_btn.pack(side="left")
        ttk.Label(
            top,
            text="Measures your speaker-to-microphone response across the ultrasonic band.",
            style="Muted.TLabel",
        ).pack(side="left", padx=(12, 0))

        self.cal_output = scrolledtext.ScrolledText(
            self.cal_tab,
            state="disabled",
            bg=INPUT_BG,
            fg=FG,
            relief="flat",
            font=("Consolas", 10),
            padx=10,
            pady=8,
        )
        self.cal_output.pack(fill="both", expand=True)

    def _get_config(self) -> ModemConfig:
        tones_label = self.tones_var.get()
        tones = 8 if tones_label.startswith("8") else 4 if tones_label.startswith("4") else 2
        try:
            base_freq = float(self.base_freq_var.get())
            symbol_ms = float(self.symbol_ms_var.get())
        except ValueError as exc:
            raise ValueError("Base Hz and Symbol ms must be valid numbers.") from exc

        return ModemConfig(
            tones=tones,
            base_freq=base_freq,
            symbol_duration=max(0.01, symbol_ms / 1000.0),
            amplitude=float(self.volume_var.get()),
        )

    def _get_key(self) -> str | None:
        val = self.key_var.get().strip()
        return val or None

    def _set_status(self, text: str) -> None:
        self.root.after(0, lambda: self.status_var.set(text))

    def _append_rx(self, text: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {text}\n"

        def _write() -> None:
            self.rx_log.configure(state="normal")
            self.rx_log.insert("end", line)
            self.rx_log.see("end")
            self.rx_log.configure(state="disabled")

        self.root.after(0, _write)

    def _clear_rx_log(self) -> None:
        self.rx_log.configure(state="normal")
        self.rx_log.delete("1.0", "end")
        self.rx_log.configure(state="disabled")

    def _browse_file(self) -> None:
        path = filedialog.askopenfilename(title="Select file to transmit")
        if path:
            self.file_path_var.set(path)

    def _browse_out_dir(self) -> None:
        path = filedialog.askdirectory(title="Select output directory")
        if path:
            self.out_dir_var.set(path)

    def _set_send_enabled(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        self.root.after(0, lambda: self.send_msg_btn.configure(state=state))
        self.root.after(0, lambda: self.send_file_btn.configure(state=state))

    def _on_send_message(self) -> None:
        msg = self.msg_text.get("1.0", "end").strip()
        if not msg:
            messagebox.showwarning("WhisperLink", "Please enter a message to send.")
            return
        try:
            cfg = self._get_config()
        except ValueError as exc:
            messagebox.showerror("Invalid Settings", str(exc))
            return

        key = self._get_key()
        compress = self.compress_var.get()
        self._set_send_enabled(False)
        self._set_status(f"Sending message ({cfg.tones}-FSK)...")

        def worker() -> None:
            try:
                n = send_bytes(msg.encode("utf-8"), cfg, compress=compress, passphrase=key)
                self._set_status(f"Sent message ({n} frame(s)).")
            except Exception as exc:
                self._set_status("Send failed.")
                self.root.after(0, lambda: messagebox.showerror("Send Error", str(exc)))
            finally:
                self._set_send_enabled(True)

        threading.Thread(target=worker, daemon=True).start()

    def _on_send_file(self) -> None:
        path = Path(self.file_path_var.get().strip())
        if not path.is_file():
            messagebox.showwarning("WhisperLink", "Please select a valid file.")
            return
        try:
            cfg = self._get_config()
        except ValueError as exc:
            messagebox.showerror("Invalid Settings", str(exc))
            return

        key = self._get_key()
        compress = self.compress_var.get()
        self._set_send_enabled(False)
        self._set_status(f"Sending file {path.name}...")

        def worker() -> None:
            try:
                n = send_file(path, cfg, compress=compress, passphrase=key)
                self._set_status(f"Sent {path.name} ({n} chunk(s)).")
            except Exception as exc:
                self._set_status("File send failed.")
                self.root.after(0, lambda: messagebox.showerror("Send Error", str(exc)))
            finally:
                self._set_send_enabled(True)

        threading.Thread(target=worker, daemon=True).start()

    def _toggle_listen(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()
            self._stop_event = None
            self.listen_btn.configure(text="Start Listening")
            self._set_status("Stopped listening.")
            self._append_rx("Stopped listening.")
            return

        try:
            cfg = self._get_config()
        except ValueError as exc:
            messagebox.showerror("Invalid Settings", str(exc))
            return

        out_dir = Path(self.out_dir_var.get().strip() or "received")
        out_dir.mkdir(parents=True, exist_ok=True)
        key = self._get_key()

        stop_event = threading.Event()
        self._stop_event = stop_event
        self.listen_btn.configure(text="Stop Listening")
        self._set_status(
            f"Listening ({cfg.tones}-FSK, {cfg.frequencies[0]:.0f}–{cfg.frequencies[-1]:.0f} Hz)..."
        )
        self._append_rx(f"Listening ({cfg.tones}-FSK)...")

        def on_message(data: bytes, is_file: bool) -> None:
            if is_file:
                name, content = unpack_file_blob(data)
                dest = out_dir / name
                dest.write_bytes(content)
                self._append_rx(f"FILE SAVED: {dest} ({len(content)} bytes)")
            else:
                self._append_rx(f"MESSAGE: {data.decode('utf-8', errors='replace')}")

        def worker() -> None:
            try:
                listen_continuous(
                    on_message,
                    config=cfg,
                    passphrase=key,
                    on_chunk=lambda got, total: self._append_rx(f"Receiving chunk {got}/{total}..."),
                    stop_event=stop_event,
                )
            except Exception as exc:
                self._append_rx(f"ERROR: {exc}")
                self.root.after(0, lambda: self.listen_btn.configure(text="Start Listening"))
                self._stop_event = None
                self._set_status("Listener error.")

        self._listen_thread = threading.Thread(target=worker, daemon=True)
        self._listen_thread.start()

    def _on_calibrate(self) -> None:
        try:
            cfg = self._get_config()
        except ValueError as exc:
            messagebox.showerror("Invalid Settings", str(exc))
            return

        self.cal_btn.configure(state="disabled")
        self._set_status("Running ultrasonic frequency sweep...")

        def worker() -> None:
            try:
                results = calibrate(config=cfg)
                lines = ["Frequency   | Level     | Response", "-" * 48]
                for freq, db in results:
                    bar = "#" * max(0, int((db + 90) / 3))
                    lines.append(f"{freq:7.0f} Hz  | {db:6.1f} dB | {bar}")
                text = "\n".join(lines)

                def _show() -> None:
                    self.cal_output.configure(state="normal")
                    self.cal_output.delete("1.0", "end")
                    self.cal_output.insert("1.0", text)
                    self.cal_output.configure(state="disabled")

                self.root.after(0, _show)
                self._set_status("Calibration complete.")
            except Exception as exc:
                self._set_status("Calibration failed.")
                self.root.after(0, lambda: messagebox.showerror("Calibration Error", str(exc)))
            finally:
                self.root.after(0, lambda: self.cal_btn.configure(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    def _on_close(self) -> None:
        if self._stop_event is not None:
            self._stop_event.set()
        self.root.destroy()


def launch_gui() -> int:
    root = tk.Tk()
    WhisperLinkApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(launch_gui())
