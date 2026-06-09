#!/usr/bin/env python3
"""
Pomodoro Timer — A desktop productivity timer built with Python + tkinter.

Features:
  - 25 min work / 5 min short break / 15 min long break (configurable)
  - Circular progress ring with countdown display
  - Auto-advance through work/break cycles
  - Long break every 4 work sessions
  - Sound notification on timer completion
  - Session dot indicators
  - Collapsible settings panel
  - Always-on-top toggle
  - Persistent configuration (JSON in %APPDATA%)
  - Responsive window with modern styling

Usage:
  python pomodoro.py
"""

from __future__ import annotations

import json
import os
import sys
from enum import Enum
from pathlib import Path

import tkinter as tk
from tkinter import ttk

# Platform-specific sound
if sys.platform == "win32":
    import winsound
else:
    winsound = None  # type: ignore[assignment]


# ═══════════════════════════════════════════════════════════════════════════════
# Enums
# ═══════════════════════════════════════════════════════════════════════════════

class TimerState(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"


class SessionType(Enum):
    WORK = "work"
    SHORT_BREAK = "short_break"
    LONG_BREAK = "long_break"


# ═══════════════════════════════════════════════════════════════════════════════
# Constants
# ═══════════════════════════════════════════════════════════════════════════════

# Color palette
ACCENT_COLORS: dict[SessionType, str] = {
    SessionType.WORK:        "#E53935",  # Red
    SessionType.SHORT_BREAK: "#43A047",  # Green
    SessionType.LONG_BREAK:  "#1E88E5",  # Blue
}
BG_COLOR     = "#FAFAFA"
CARD_BG      = "#FFFFFF"
TEXT_PRIMARY = "#212121"
TEXT_HINT    = "#9E9E9E"
RING_BG      = "#E8E8E8"
BTN_START_BG = "#4CAF50"
BTN_PAUSE_BG = "#FF9800"
BTN_RESET_BG = "#757575"
FONT_FAMILY  = "Segoe UI"

# Default durations (minutes)
DEFAULT_WORK_MINUTES          = 25
DEFAULT_SHORT_BREAK_MINUTES   = 5
DEFAULT_LONG_BREAK_MINUTES    = 15
DEFAULT_SESSIONS_BEFORE_LONG  = 4

# Canvas
CANVAS_SIZE       = 260
RING_PAD          = 18
RING_WIDTH        = 14
RING_TEXT_FONT    = (FONT_FAMILY, 44, "bold")
SESSION_FONT      = (FONT_FAMILY, 14, "bold")
STATUS_FONT       = (FONT_FAMILY, 10)
DOT_FONT          = (FONT_FAMILY, 18)

# Window
WINDOW_MIN_WIDTH  = 400
WINDOW_MIN_HEIGHT = 540
WINDOW_WIDTH      = 420
WINDOW_HEIGHT     = 600


# ═══════════════════════════════════════════════════════════════════════════════
# ConfigManager
# ═══════════════════════════════════════════════════════════════════════════════

class ConfigManager:
    """Load and save user preferences as JSON in %APPDATA%/PomodoroTimer/."""

    def __init__(self) -> None:
        self.config_dir = Path(os.environ.get("APPDATA", os.path.expanduser("~"))) / "PomodoroTimer"
        self.config_path = self.config_dir / "config.json"
        self.data: dict = {}
        self._ensure_dir()
        self.data = self._load()

    # ── internal ──────────────────────────────────────────────────────────

    def _ensure_dir(self) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def defaults() -> dict:
        return {
            "work_minutes":            DEFAULT_WORK_MINUTES,
            "short_break_minutes":     DEFAULT_SHORT_BREAK_MINUTES,
            "long_break_minutes":      DEFAULT_LONG_BREAK_MINUTES,
            "sessions_before_long":    DEFAULT_SESSIONS_BEFORE_LONG,
            "always_on_top":           False,
            "window_geometry":         "",
            "sound_enabled":           True,
        }

    def _load(self) -> dict:
        if not self.config_path.exists():
            return self.defaults()
        try:
            raw = self.config_path.read_text(encoding="utf-8")
            saved = json.loads(raw)
            # Merge with defaults so new keys always exist
            cfg = self.defaults()
            cfg.update(saved)
            return cfg
        except (json.JSONDecodeError, OSError):
            return self.defaults()

    # ── public ────────────────────────────────────────────────────────────

    def save(self) -> None:
        """Persist current config to disk."""
        self._ensure_dir()
        self.config_path.write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def set(self, key: str, value) -> None:
        self.data[key] = value
        self.save()

    def reset_to_defaults(self) -> None:
        self.data = self.defaults()
        self.save()


# ═══════════════════════════════════════════════════════════════════════════════
# PomodoroTimer
# ═══════════════════════════════════════════════════════════════════════════════

class PomodoroTimer:
    """Main Pomodoro timer application window."""

    def __init__(self) -> None:
        # ── Config ──
        self.config = ConfigManager()

        # ── Core state ──
        self.state: TimerState = TimerState.IDLE
        self.session_type: SessionType = SessionType.WORK
        self.completed_sessions: int = 0       # total *work* sessions done today
        self.remaining_seconds: int = self._duration_for(SessionType.WORK)
        self.total_seconds: int = self.remaining_seconds
        self._after_id: str | None = None

        # ── Window ──
        self.root = tk.Tk()
        self._setup_window()
        self._create_styles()

        # ── Build UI ──
        self._build_ui()

        # ── Initial UI state ──
        self._update_all_display()
        self._update_button_states()

        # ── Restore geometry ──
        geo = self.config.get("window_geometry", "")
        if geo:
            try:
                self.root.geometry(geo)
            except tk.TclError:
                pass

        # ── Always-on-top ──
        if self.config.get("always_on_top", False):
            self.root.attributes("-topmost", True)
            self._pin_var.set(True)

    # ──────────────────────────────────────────────────────────────────────
    # Window setup
    # ──────────────────────────────────────────────────────────────────────

    def _setup_window(self) -> None:
        self.root.title("Pomodoro Timer")
        self.root.minsize(WINDOW_MIN_WIDTH, WINDOW_MIN_HEIGHT)
        self.root.geometry(f"{WINDOW_WIDTH}x{WINDOW_HEIGHT}")
        self.root.configure(bg=BG_COLOR)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Center on screen
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = (sw - WINDOW_WIDTH) // 2
        y = (sh - WINDOW_HEIGHT) // 2
        self.root.geometry(f"+{x}+{y}")

        # Make window appear in taskbar properly
        try:
            self.root.attributes("-toolwindow", False)
        except tk.TclError:
            pass

    def _create_styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")  # Clam theme allows more customization

        # Configure common styles
        style.configure("TFrame", background=BG_COLOR)
        style.configure("TLabel", background=BG_COLOR, foreground=TEXT_PRIMARY, font=(FONT_FAMILY, 10))
        style.configure("Card.TFrame", background=CARD_BG)

        # Buttons
        style.configure(
            "TButton",
            font=(FONT_FAMILY, 10, "bold"),
            padding=(16, 8),
            borderwidth=0,
            focuscolor="none",
        )
        style.map("TButton", background=[("active", "#E0E0E0")])

        # Accent button variants
        style.configure(
            "Start.TButton",
            background=BTN_START_BG,
            foreground="#FFFFFF",
            font=(FONT_FAMILY, 11, "bold"),
            padding=(24, 10),
        )
        style.map("Start.TButton",
                  background=[("active", "#388E3C"), ("disabled", "#C8E6C9")])

        style.configure(
            "Pause.TButton",
            background=BTN_PAUSE_BG,
            foreground="#FFFFFF",
            font=(FONT_FAMILY, 11, "bold"),
            padding=(24, 10),
        )
        style.map("Pause.TButton",
                  background=[("active", "#F57C00"), ("disabled", "#FFE0B2")])

        style.configure(
            "Reset.TButton",
            background=BTN_RESET_BG,
            foreground="#FFFFFF",
            font=(FONT_FAMILY, 11, "bold"),
            padding=(24, 10),
        )

        # LabelFrame
        style.configure("Settings.TLabelframe", background=CARD_BG, borderwidth=1, relief="solid")
        style.configure("Settings.TLabelframe.Label", background=CARD_BG,
                        font=(FONT_FAMILY, 10, "bold"), foreground=TEXT_PRIMARY)

        # Spinbox
        style.configure("TSpinbox", fieldbackground=CARD_BG, padding=4)

    # ──────────────────────────────────────────────────────────────────────
    # UI construction
    # ──────────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        """Assemble the complete widget tree."""
        # Main scrollable container (root is fine for this size)
        self._main = ttk.Frame(self.root, padding=(20, 12, 20, 16))
        self._main.pack(fill="both", expand=True)

        self._build_header()
        self._build_timer_display()
        self._build_session_info()
        self._build_controls()
        self._build_settings()
        self._build_status_bar()

    def _build_header(self) -> None:
        """Top row: pin toggle, spacer, minimize button."""
        header = ttk.Frame(self._main)
        header.pack(fill="x", pady=(0, 8))

        self._pin_var = tk.BooleanVar(value=False)
        pin_cb = ttk.Checkbutton(
            header,
            text="📌 Always on Top",
            variable=self._pin_var,
            command=self._toggle_always_on_top,
        )
        pin_cb.pack(side="left")

        # Spacer
        ttk.Frame(header).pack(side="left", fill="x", expand=True)

        # Minimize to taskbar
        min_btn = ttk.Button(
            header,
            text="─  Minimize",
            command=lambda: self.root.iconify(),
        )
        min_btn.pack(side="right", padx=(4, 0))

        # Settings toggle
        self._settings_btn = ttk.Button(
            header,
            text="⚙ Settings",
            command=self._toggle_settings,
        )
        self._settings_btn.pack(side="right")

    def _build_timer_display(self) -> None:
        """Canvas with circular progress ring and centered countdown."""
        card = tk.Frame(self._main, bg=CARD_BG, highlightthickness=0,
                        bd=0, relief="solid")
        card.pack(pady=(4, 12))
        # subtle border via a thin highlightbackground on an outer frame
        outer = tk.Frame(self._main, bg="#E0E0E0")
        outer.pack(pady=(4, 12))
        inner = tk.Frame(outer, bg=CARD_BG)
        inner.pack(padx=1, pady=1)

        self.canvas = tk.Canvas(
            inner,
            width=CANVAS_SIZE,
            height=CANVAS_SIZE,
            bg=CARD_BG,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack()

        # Background ring (static)
        x1, y1 = RING_PAD, RING_PAD
        x2, y2 = CANVAS_SIZE - RING_PAD, CANVAS_SIZE - RING_PAD
        self.canvas.create_arc(
            x1, y1, x2, y2,
            start=90, extent=-359.99,
            width=RING_WIDTH,
            outline=RING_BG,
            style="arc",
            tags="ring_bg",
        )

        # Progress arc (dynamic — redrawn each tick)
        # Created here as a placeholder; _draw_progress_ring handles the real draw.
        self.canvas.create_arc(
            x1, y1, x2, y2,
            start=90, extent=-359.99,
            width=RING_WIDTH,
            outline=ACCENT_COLORS[SessionType.WORK],
            style="arc",
            tags="ring_progress",
        )

        # Center timer text
        cx, cy = CANVAS_SIZE // 2, CANVAS_SIZE // 2
        self._timer_text_id = self.canvas.create_text(
            cx, cy,
            text="25:00",
            font=RING_TEXT_FONT,
            fill=TEXT_PRIMARY,
            anchor="center",
        )

    def _build_session_info(self) -> None:
        """Session type label + dot indicators."""
        info_frame = ttk.Frame(self._main)
        info_frame.pack(fill="x", pady=(0, 8))

        # Session label
        self._session_label = tk.Label(
            info_frame,
            text="WORK",
            font=SESSION_FONT,
            bg=BG_COLOR,
            fg=ACCENT_COLORS[SessionType.WORK],
        )
        self._session_label.pack()

        # Dot row
        self._dots_frame = ttk.Frame(info_frame)
        self._dots_frame.pack(pady=(6, 2))

        self._dot_labels: list[tk.Label] = []
        self._sessions_before_long = self.config.get("sessions_before_long", 4)
        for i in range(self._sessions_before_long):
            dot = tk.Label(
                self._dots_frame,
                text="○",
                font=DOT_FONT,
                bg=BG_COLOR,
                fg=TEXT_HINT,
            )
            dot.pack(side="left", padx=3)
            self._dot_labels.append(dot)

        # Session count text
        self._session_count_var = tk.StringVar(value="0 sessions completed")
        count_lbl = tk.Label(
            info_frame,
            textvariable=self._session_count_var,
            font=(FONT_FAMILY, 9),
            bg=BG_COLOR,
            fg=TEXT_HINT,
        )
        count_lbl.pack()

    def _build_controls(self) -> None:
        """Start / Pause / Reset buttons."""
        ctrl = ttk.Frame(self._main)
        ctrl.pack(pady=(4, 12))

        self._start_btn = ttk.Button(
            ctrl,
            text="▶  Start",
            style="Start.TButton",
            command=self.start,
        )
        self._start_btn.pack(side="left", padx=6)

        self._pause_btn = ttk.Button(
            ctrl,
            text="⏸  Pause",
            style="Pause.TButton",
            command=self.pause,
            state="disabled",
        )
        self._pause_btn.pack(side="left", padx=6)

        self._reset_btn = ttk.Button(
            ctrl,
            text="↺  Reset",
            style="Reset.TButton",
            command=self.reset,
        )
        self._reset_btn.pack(side="left", padx=6)

    def _build_settings(self) -> None:
        """Collapsible settings panel."""
        self._settings_frame = ttk.LabelFrame(
            self._main,
            text="Settings",
            style="Settings.TLabelframe",
            padding=(16, 10, 16, 14),
        )

        # Grid of label + spinbox pairs
        fields = [
            ("Work duration (min):",      "work_minutes",        1, 60),
            ("Short break (min):",        "short_break_minutes", 1, 30),
            ("Long break (min):",         "long_break_minutes",  1, 60),
            ("Sessions before long break:", "sessions_before_long", 1, 10),
        ]

        self._spin_vars: dict[str, tk.IntVar] = {}

        for idx, (label_text, key, lo, hi) in enumerate(fields):
            lbl = ttk.Label(self._settings_frame, text=label_text)
            lbl.grid(row=idx, column=0, sticky="w", pady=3, padx=(0, 12))

            var = tk.IntVar(value=self.config.get(key))
            self._spin_vars[key] = var
            spin = ttk.Spinbox(
                self._settings_frame,
                from_=lo,
                to=hi,
                textvariable=var,
                width=6,
            )
            spin.grid(row=idx, column=1, sticky="e", pady=3)

        # Sound toggle row
        self._sound_var = tk.BooleanVar(value=self.config.get("sound_enabled", True))
        sound_cb = ttk.Checkbutton(
            self._settings_frame,
            text="🔊 Sound on completion",
            variable=self._sound_var,
        )
        sound_cb.grid(row=len(fields), column=0, columnspan=2, sticky="w", pady=(6, 2))

        # Action buttons
        btn_frame = ttk.Frame(self._settings_frame)
        btn_frame.grid(row=len(fields) + 1, column=0, columnspan=2, sticky="e", pady=(8, 0))

        ttk.Button(btn_frame, text="Reset Defaults", command=self._reset_config_defaults).pack(side="left", padx=(0, 8))
        ttk.Button(btn_frame, text="Apply", command=self._apply_settings).pack(side="right")

        # Start hidden
        self._settings_visible = False

    def _build_status_bar(self) -> None:
        """Bottom status text."""
        self._status_var = tk.StringVar(value="Ready. Press Start to begin.")
        self._status_label = ttk.Label(
            self._main,
            textvariable=self._status_var,
            font=STATUS_FONT,
            foreground=TEXT_HINT,
        )
        self._status_label.pack(side="bottom", fill="x", pady=(8, 0))

    # ──────────────────────────────────────────────────────────────────────
    # Timer engine
    # ──────────────────────────────────────────────────────────────────────

    def _start_tick(self) -> None:
        """Schedule the next tick via root.after()."""
        if self.state != TimerState.RUNNING:
            return
        self._after_id = self.root.after(1000, self._tick)

    def _stop_tick(self) -> None:
        """Cancel a pending after() callback."""
        if self._after_id is not None:
            self.root.after_cancel(self._after_id)
            self._after_id = None

    def _tick(self) -> None:
        """Heartbeat: called every 1000 ms while running."""
        self.remaining_seconds -= 1
        self._update_all_display()

        if self.remaining_seconds <= 0:
            self._timer_complete()
        else:
            self._start_tick()

    # ──────────────────────────────────────────────────────────────────────
    # State transitions (public)
    # ──────────────────────────────────────────────────────────────────────

    def start(self) -> None:
        """Start or resume the timer."""
        if self.state == TimerState.RUNNING:
            return  # already running — no-op

        if self.state == TimerState.IDLE:
            # Fresh start — ensure we're at the full duration
            self.remaining_seconds = self._duration_for(self.session_type)
            self.total_seconds = self.remaining_seconds

        self.state = TimerState.RUNNING
        self._update_button_states()
        self._update_status()
        self._start_tick()

    def pause(self) -> None:
        """Pause the running timer."""
        if self.state != TimerState.RUNNING:
            return
        self._stop_tick()
        self.state = TimerState.PAUSED
        self._update_button_states()
        self._update_status()

    def reset(self) -> None:
        """Reset the current session back to its full duration."""
        self._stop_tick()
        self.state = TimerState.IDLE
        self.remaining_seconds = self._duration_for(self.session_type)
        self.total_seconds = self.remaining_seconds
        self._update_all_display()
        self._update_button_states()
        self._update_status()

    # ──────────────────────────────────────────────────────────────────────
    # Session cycle logic
    # ──────────────────────────────────────────────────────────────────────

    def _timer_complete(self) -> None:
        """Called when remaining_seconds reaches 0."""
        self._stop_tick()
        self.state = TimerState.IDLE
        self._play_notification()

        # Advance to next session type
        self._advance_session()

        self._update_all_display()
        self._update_button_states()
        self._update_status()

    def _advance_session(self) -> None:
        """Move to the next session type based on cycle rules."""
        sessions_before_long = self.config.get("sessions_before_long", 4)

        if self.session_type == SessionType.WORK:
            # A work session just completed
            self.completed_sessions += 1
            if self.completed_sessions % sessions_before_long == 0:
                self.session_type = SessionType.LONG_BREAK
            else:
                self.session_type = SessionType.SHORT_BREAK
        else:
            # A break just ended — always go back to WORK
            self.session_type = SessionType.WORK

        self.remaining_seconds = self._duration_for(self.session_type)
        self.total_seconds = self.remaining_seconds

    # ──────────────────────────────────────────────────────────────────────
    # Display updates
    # ──────────────────────────────────────────────────────────────────────

    def _update_all_display(self) -> None:
        """Refresh every UI element that shows timer state."""
        self._update_timer_label()
        self._draw_progress_ring()
        self._update_session_label()
        self._update_session_dots()
        self._update_window_title()

    def _update_timer_label(self) -> None:
        """Format remaining_seconds as MM:SS and set canvas text."""
        mins, secs = divmod(self.remaining_seconds, 60)
        text = f"{mins:02d}:{secs:02d}"
        self.canvas.itemconfig(self._timer_text_id, text=text)

    def _draw_progress_ring(self) -> None:
        """Redraw the progress arc based on fraction remaining."""
        fraction = self.remaining_seconds / max(self.total_seconds, 1)
        extent = -359.99 * fraction

        x1, y1 = RING_PAD, RING_PAD
        x2, y2 = CANVAS_SIZE - RING_PAD, CANVAS_SIZE - RING_PAD
        color = ACCENT_COLORS[self.session_type]

        self.canvas.delete("ring_progress")
        self.canvas.create_arc(
            x1, y1, x2, y2,
            start=90,
            extent=extent,
            width=RING_WIDTH,
            outline=color,
            style="arc",
            tags="ring_progress",
        )
        # Ensure text stays on top
        self.canvas.tag_raise(self._timer_text_id)

    def _update_session_label(self) -> None:
        """Update the session-type label text and color."""
        labels = {
            SessionType.WORK:        "WORK",
            SessionType.SHORT_BREAK: "SHORT BREAK",
            SessionType.LONG_BREAK:  "LONG BREAK",
        }
        color = ACCENT_COLORS[self.session_type]
        self._session_label.config(text=labels[self.session_type], fg=color)

    def _update_session_dots(self) -> None:
        """Update dot indicators showing progress toward long break."""
        sessions_before_long = self.config.get("sessions_before_long", 4)
        completed_in_cycle = self.completed_sessions % sessions_before_long

        # If dot count changed (user changed settings), rebuild dots
        if len(self._dot_labels) != sessions_before_long:
            for d in self._dot_labels:
                d.destroy()
            self._dot_labels.clear()
            for i in range(sessions_before_long):
                dot = tk.Label(
                    self._dots_frame,
                    text="○",
                    font=DOT_FONT,
                    bg=BG_COLOR,
                    fg=TEXT_HINT,
                )
                dot.pack(side="left", padx=3)
                self._dot_labels.append(dot)

        fill_color = ACCENT_COLORS[SessionType.WORK]
        for i, dot in enumerate(self._dot_labels):
            if i < completed_in_cycle:
                dot.config(text="●", fg=fill_color)
            else:
                dot.config(text="○", fg=TEXT_HINT)

        # Update count text
        total = self.completed_sessions
        self._session_count_var.set(f"{total} session{'s' if total != 1 else ''} completed")

    def _update_window_title(self) -> None:
        """Show remaining time and session in the window title."""
        mins, secs = divmod(self.remaining_seconds, 60)
        labels = {
            SessionType.WORK:        "Work",
            SessionType.SHORT_BREAK: "Short Break",
            SessionType.LONG_BREAK:  "Long Break",
        }
        session_name = labels[self.session_type]
        self.root.title(f"{mins:02d}:{secs:02d} — {session_name} — Pomodoro Timer")

    def _update_button_states(self) -> None:
        """Enable/disable buttons based on current TimerState."""
        if self.state == TimerState.IDLE:
            self._start_btn.config(text="▶  Start", state="normal")
            self._pause_btn.config(state="disabled")
            self._reset_btn.config(state="normal")
        elif self.state == TimerState.RUNNING:
            self._start_btn.config(state="disabled")
            self._pause_btn.config(state="normal")
            self._reset_btn.config(state="normal")
        elif self.state == TimerState.PAUSED:
            self._start_btn.config(text="▶  Resume", state="normal")
            self._pause_btn.config(state="disabled")
            self._reset_btn.config(state="normal")

    def _update_status(self) -> None:
        """Update the status bar text."""
        msgs = {
            TimerState.IDLE:   "Ready. Press Start to begin.",
            TimerState.RUNNING: "Timer running… Stay focused!",
            TimerState.PAUSED:  "Paused. Press Resume to continue.",
        }
        self._status_var.set(msgs.get(self.state, ""))

    # ──────────────────────────────────────────────────────────────────────
    # Sound
    # ──────────────────────────────────────────────────────────────────────

    def _play_notification(self) -> None:
        """Play a completion sound."""
        if not self.config.get("sound_enabled", True):
            return

        if self.session_type in (SessionType.WORK, SessionType.LONG_BREAK):
            # Ascending chime (celebratory)
            notes = [(523, 150), (659, 150), (784, 300)]
        else:
            # Short break complete — simple double beep
            notes = [(523, 150), (523, 150)]

        if winsound is not None:
            for freq, dur in notes:
                try:
                    winsound.Beep(freq, dur)
                except RuntimeError:
                    # Beep may fail on some systems; ignore
                    pass
        else:
            # Non-Windows fallback: ASCII bell
            print("\a", end="", flush=True)

    # ──────────────────────────────────────────────────────────────────────
    # Settings
    # ──────────────────────────────────────────────────────────────────────

    def _toggle_settings(self) -> None:
        """Show or hide the settings panel."""
        if self._settings_visible:
            self._settings_frame.pack_forget()
            self._settings_visible = False
            self._settings_btn.config(text="⚙ Settings")
        else:
            # Place after controls, before status bar
            self._settings_frame.pack(
                fill="x",
                pady=(4, 8),
                before=self._status_label,
            )
            self._settings_visible = True
            self._settings_btn.config(text="▲ Hide Settings")

    def _apply_settings(self) -> None:
        """Read Spinbox values and persist to config."""
        for key, var in self._spin_vars.items():
            self.config.set(key, var.get())

        # Sound preference
        self.config.set("sound_enabled", self._sound_var.get())

        # Reset timer to reflect new durations (only if IDLE)
        if self.state == TimerState.IDLE:
            self.remaining_seconds = self._duration_for(self.session_type)
            self.total_seconds = self.remaining_seconds
            self._update_all_display()

        self._update_status()
        self._status_var.set("Settings applied.")

    def _reset_config_defaults(self) -> None:
        """Reset config to factory defaults and update UI."""
        self.config.reset_to_defaults()

        # Update spinboxes
        for key, var in self._spin_vars.items():
            var.set(self.config.get(key))

        self._sound_var.set(self.config.get("sound_enabled", True))

        # Reset timer
        if self.state == TimerState.IDLE:
            self.remaining_seconds = self._duration_for(self.session_type)
            self.total_seconds = self.remaining_seconds
            self._update_all_display()

        self._status_var.set("Settings reset to defaults.")

    def _toggle_always_on_top(self) -> None:
        """Toggle the window's always-on-top attribute."""
        value = self._pin_var.get()
        self.root.attributes("-topmost", value)
        self.config.set("always_on_top", value)

    # ──────────────────────────────────────────────────────────────────────
    # Helpers
    # ──────────────────────────────────────────────────────────────────────

    def _duration_for(self, session_type: SessionType) -> int:
        """Return the configured duration in seconds for a session type."""
        key_map = {
            SessionType.WORK:        "work_minutes",
            SessionType.SHORT_BREAK: "short_break_minutes",
            SessionType.LONG_BREAK:  "long_break_minutes",
        }
        minutes = self.config.get(key_map[session_type], 25)
        return max(1, int(minutes)) * 60

    # ──────────────────────────────────────────────────────────────────────
    # Lifecycle
    # ──────────────────────────────────────────────────────────────────────

    def _on_close(self) -> None:
        """Clean shutdown: stop timer, save config, destroy window."""
        self._stop_tick()
        # Save window geometry
        try:
            geo = self.root.geometry()
            self.config.set("window_geometry", geo)
        except tk.TclError:
            pass
        self.config.save()
        self.root.destroy()

    def run(self) -> None:
        """Enter the tkinter main loop."""
        self.root.mainloop()


# ═══════════════════════════════════════════════════════════════════════════════
# Entry point
# ═══════════════════════════════════════════════════════════════════════════════

def main() -> None:
    app = PomodoroTimer()
    app.run()


if __name__ == "__main__":
    main()
