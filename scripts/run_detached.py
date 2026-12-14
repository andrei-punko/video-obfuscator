#!/usr/bin/env python3
"""Start a long-running CLI command detached from the current terminal.

Full interview videos take tens of minutes to hours.  This helper starts
``python -m video_obfuscator <args>`` as a detached background process, writes
stdout/stderr to a log file, and returns immediately.  The process keeps
running after the terminal (or an agent shell) that started it is closed.

Usage (from the project root):

    .venv\\Scripts\\python.exe scripts\\run_detached.py --log work\\logs\\video.log -- analyze "video.mp4"
    .venv\\Scripts\\python.exe scripts\\run_detached.py --log work\\logs\\batch.log -- batch --ocr-fps 1
    .venv\\Scripts\\python.exe scripts\\run_detached.py --pid-file work\\logs\\batch.pid --log work\\logs\\batch.log -- batch --only interview

On Windows the child is created with DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
| CREATE_NO_WINDOW; on POSIX it uses start_new_session=True.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Run video_obfuscator detached with output redirected to a log file.")
    parser.add_argument("--log", required=True, help="log file path, relative to project root or absolute")
    parser.add_argument("--pid-file", default=None, help="optional file to write the child PID to")
    parser.add_argument("--python", default=sys.executable, help="Python interpreter (default: current venv Python)")
    parser.add_argument("args", nargs=argparse.REMAINDER, help="arguments for 'python -m video_obfuscator ...'")
    ns = parser.parse_args()
    args = list(ns.args)
    if args and args[0] == "--":
        args = args[1:]
    if not args:
        parser.error("no video_obfuscator arguments given after --")

    log_path = Path(ns.log)
    if not log_path.is_absolute():
        log_path = PROJECT_ROOT / log_path
    log_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ns.python, "-m", "video_obfuscator", *args]

    kwargs: dict = dict(cwd=str(PROJECT_ROOT), stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT, close_fds=True)
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED | NEW_GROUP | NO_WINDOW
    else:
        kwargs["start_new_session"] = True

    # The child inherits a duplicate of the log handle and keeps it open after
    # this launcher exits; closing our copy is safe.
    with open(log_path, "ab", buffering=0) as log_file:
        proc = subprocess.Popen(cmd, stdout=log_file, **kwargs)
    pid_path = None
    if ns.pid_file:
        pid_path = Path(ns.pid_file)
        if not pid_path.is_absolute():
            pid_path = PROJECT_ROOT / pid_path
        pid_path.parent.mkdir(parents=True, exist_ok=True)
        pid_path.write_text(str(proc.pid), encoding="ascii")
    print(f"[detached] pid={proc.pid}")
    print(f"[detached] log={log_path}")
    if pid_path:
        print(f"[detached] pid_file={pid_path}")
    print("[detached] command: " + " ".join(cmd))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
