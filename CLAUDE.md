# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## How to run

```bash
python pomodoro.py
```

The app uses Python 3.13.5 from Anaconda (`E:\ProgramData\anaconda3\python.exe`). No external dependencies — only stdlib `tkinter`, `json`, `winsound`.

## Architecture

Single-file desktop GUI app (~880 lines). Two classes + two enums + a `main()` entry point:

| Symbol | Role |
|---|---|
| `TimerState` enum | `IDLE` → `RUNNING` → `PAUSED` (3-state machine) |
| `SessionType` enum | `WORK` / `SHORT_BREAK` / `LONG_BREAK` |
| `ConfigManager` | Load/save JSON to `%APPDATA%/PomodoroTimer/config.json` |
| `PomodoroTimer` | Main app window: builds UI, owns timer engine and session cycle |

## State machine

```
IDLE ──start()──▶ RUNNING ──pause()──▶ PAUSED
  ▲                  │                    │
  └──reset()─────────┘     start() ───────┘
```

- `start()`: IDLE → RUNNING (fresh) or PAUSED → RUNNING (resume). No-op if already RUNNING.
- `pause()`: RUNNING → PAUSED (cancels scheduled tick). No-op otherwise.
- `reset()`: any → IDLE (cancels tick, resets remaining time to full duration of current session type).
- `_timer_complete()`: triggered internally when `remaining_seconds` hits 0 — stops tick, plays sound, calls `_advance_session()`.

## Timer engine

Uses `root.after(1000, callback)` — single-threaded, non-blocking. No `threading` or `asyncio`.

- `_start_tick()` schedules `_tick` 1s later. Only schedules if `state == RUNNING`.
- `_tick()` decrements `remaining_seconds`, redraws UI, then either reschedules or calls `_timer_complete()`.
- `_stop_tick()` cancels the pending callback via `root.after_cancel()`.

## Session cycle

Work → Short Break → Work → Short Break → … → Long Break (every 4th work completion) → Work → …

`_advance_session()` toggles between WORK and break. `completed_sessions` counts completed work sessions; `completed_sessions % sessions_before_long == 0` triggers a long break.

## Configuration persistence

`ConfigManager` stores JSON at `%APPDATA%/PomodoroTimer/config.json`. Keys:
- `work_minutes`, `short_break_minutes`, `long_break_minutes`, `sessions_before_long`
- `always_on_top` (bool), `window_geometry` (str), `sound_enabled` (bool)

`ConfigManager._load()` merges saved JSON with defaults so new keys survive upgrades.
Save triggers: Settings → Apply, Settings → Reset Defaults, always-on-top toggle, window close.

## Platform

- **Windows**: `winsound.Beep()` for notification sounds.
- **Other platforms**: `winsound` is `None`; falls back to ASCII bell `\a`.
- Theme: `ttk.Style` with `clam` theme for cross-platform consistent button styling.
