"""SectorVein one-click launcher with signal handling (SIGINT/SIGTERM/SIGHUP/SIGBREAK) & PPID Watchdog.

Features:
- Pre-flight port-conflict detection with occupier PID/name reporting & automatic free-port fallback
- Dynamic Vite proxy (VITE_API_TARGET) + strictPort binding
- Browser opened detached via explorer.exe (Windows) / webbrowser (POSIX) so closing browser NEVER stops services
- Graceful shutdown on SIGINT, SIGTERM, SIGHUP, SIGBREAK (Ctrl+C / Ctrl+Break / terminal hangup)
- Dual PPID Watchdog (in-process parent monitor + detached companion watchdog process) so closing the
  terminal window [X] or force-killing the shell automatically terminates all backend & frontend process trees.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
VENV_PYTHON = BACKEND_DIR / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
VENV_UVICORN = BACKEND_DIR / ".venv" / ("Scripts/uvicorn.exe" if os.name == "nt" else "bin/uvicorn")
DB_PATH = BACKEND_DIR / "data" / "investment.db"


def is_pid_alive(pid: int) -> bool:
    """Return True if a process with the given PID is currently active."""
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
        if not handle:
            # ERROR_ACCESS_DENIED (5) means the process exists with higher privilege
            return kernel32.GetLastError() == 5
        try:
            exit_code = ctypes.c_ulong()
            if kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return exit_code.value == STILL_ACTIVE
            return False
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def kill_process_tree(pid: int) -> None:
    """Force-terminate a process and all its descendant processes (e.g. cmd -> npm -> node)."""
    if pid <= 0:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return
    try:
        os.killpg(os.getpgid(pid), signal.SIGTERM)
        time.sleep(0.4)
        os.killpg(os.getpgid(pid), signal.SIGKILL)
    except Exception:
        try:
            os.kill(pid, signal.SIGKILL)
        except Exception:
            pass


def run_watchdog_mode(watch_pids: list[int], target_pids: list[int], poll_interval: float = 0.4) -> int:
    """Detached PPID Watchdog: once any watched parent/launcher PID exits, kill target service trees & exit."""
    watched = [p for p in watch_pids if p > 0]
    targets = [p for p in target_pids if p > 0]
    if not watched or not targets:
        return 0

    while True:
        # Exit immediately if all targets have already stopped normally
        if not any(is_pid_alive(t) for t in targets):
            return 0
        # If any watched launcher/terminal parent PID died, tear down all service trees immediately
        if any(not is_pid_alive(w) for w in watched):
            for t in targets:
                kill_process_tree(t)
            return 0
        time.sleep(poll_interval)


def _test_port_bindable(port: int) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _get_port_occupier(port: int) -> tuple[int, str] | None:
    """Return (pid, process_name) if TCP port is listening, else None."""
    if os.name == "nt":
        try:
            cmd = (
                f"$c = Get-NetTCPConnection -State Listen -LocalPort {port} -ErrorAction SilentlyContinue "
                f"| Select-Object -First 1; "
                f"if ($c) {{ $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue; "
                f"Write-Output ($c.OwningProcess.ToString() + '|' + $(if($p){{$p.ProcessName}}else{{'unknown'}})) }}"
            )
            res = subprocess.run(
                ["powershell", "-NoLogo", "-NoProfile", "-Command", cmd],
                capture_output=True,
                text=True,
                timeout=4,
                check=False,
            )
            line = (res.stdout or "").strip()
            if "|" in line:
                pid_str, name = line.split("|", 1)
                return int(pid_str), name.strip() or "unknown"
        except Exception:
            pass
    if not _test_port_bindable(port):
        return (0, "unknown")
    return None


def resolve_available_port(
    preferred: int,
    service_name: str,
    *,
    exclude: set[int] | None = None,
    strict: bool = False,
) -> int:
    excluded = exclude or set()
    first_occ: tuple[int, str] | None = None
    for offset in range(51):
        cand = preferred + offset
        if cand in excluded:
            continue
        occ = _get_port_occupier(cand)
        if occ is None and _test_port_bindable(cand):
            if offset > 0 and first_occ is not None:
                who = f"{first_occ[1]} (PID {first_occ[0]})" if first_occ[0] > 0 else "another process"
                print(
                    f"  [Port] {service_name} preferred port {preferred} is occupied by {who}; "
                    f"auto-selected free port {cand}.",
                    flush=True,
                )
            return cand
        if offset == 0:
            first_occ = occ
            if strict:
                who = f"{occ[1]} (PID {occ[0]})" if (occ and occ[0] > 0) else "another process"
                raise RuntimeError(
                    f"{service_name} port {preferred} is already in use by {who}. "
                    f"Free the port, pass --{service_name.lower()}-port <port>, or omit --strict-port."
                )
    raise RuntimeError(f"Could not find a free port for {service_name} near {preferred}.")


def _open_browser_detached(url: str) -> None:
    """Open URL completely detached from terminal process tree so closing browser never affects services."""
    if os.name == "nt":
        subprocess.Popen(
            ["explorer.exe", url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
    else:
        webbrowser.open(url)


def _normalize_argv(argv: list[str]) -> list[str]:
    """Accept both PowerShell-style (-ResetDb, -BackendPort) and GNU-style (--reset-db, --backend-port) flags."""
    mapping = {
        "-resetdb": "--reset-db",
        "-skipbrowser": "--skip-browser",
        "-strictport": "--strict-port",
        "-backendport": "--backend-port",
        "-frontendport": "--frontend-port",
        "-watchppid": "--watch-ppid",
    }
    return [mapping.get(tok.lower(), tok) for tok in argv]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SectorVein local dev launcher (Signals + PPID Watchdog)")
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--frontend-port", type=int, default=5173)
    parser.add_argument("--strict-port", action="store_true")
    parser.add_argument("--reset-db", action="store_true")
    parser.add_argument("--skip-browser", action="store_true")
    parser.add_argument("--watch-ppid", type=int, default=0, help="Parent shell PID to monitor")
    # Internal companion watchdog mode
    parser.add_argument("--watchdog", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--watch-pids", type=int, nargs="*", default=[], help=argparse.SUPPRESS)
    parser.add_argument("--target-pids", type=int, nargs="*", default=[], help=argparse.SUPPRESS)
    return parser


def _spawn_companion_watchdog(watch_pids: list[int], target_pids: list[int]) -> subprocess.Popen | None:
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--watchdog",
        "--watch-pids",
        *[str(p) for p in watch_pids if p > 0],
        "--target-pids",
        *[str(p) for p in target_pids if p > 0],
    ]
    kwargs: dict = {
        "cwd": str(REPO_ROOT),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.CREATE_NO_WINDOW
        )
    else:
        kwargs["start_new_session"] = True
    try:
        return subprocess.Popen(cmd, **kwargs)
    except Exception:
        return None


def main(raw_argv: list[str] | None = None) -> int:
    # Ensure clean UTF-8 output on Windows consoles
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass

    args = build_parser().parse_args(_normalize_argv(sys.argv[1:] if raw_argv is None else raw_argv))

    if args.watchdog:
        return run_watchdog_mode(args.watch_pids, args.target_pids)

    print("", flush=True)
    print("==========================================================", flush=True)
    print("  SectorVein · 产业链投研图谱工作台 (Dev Launcher)", flush=True)
    print("==========================================================", flush=True)

    if not VENV_PYTHON.exists() or not VENV_UVICORN.exists():
        print(
            f"[Error] Backend virtualenv not found at {BACKEND_DIR / '.venv'}. "
            "Please create it and run: pip install -r backend/requirements.txt",
            file=sys.stderr,
            flush=True,
        )
        return 1

    if not (FRONTEND_DIR / "node_modules").exists():
        print("[Setup] Installing frontend npm dependencies...", flush=True)
        npm_cmd = ["cmd.exe", "/c", "npm", "install"] if os.name == "nt" else ["npm", "install"]
        res = subprocess.run(npm_cmd, cwd=str(FRONTEND_DIR), check=False)
        if res.returncode != 0:
            print("[Error] npm install failed.", file=sys.stderr, flush=True)
            return 1

    if args.reset_db:
        print("[ColdStart] Removing existing SQLite database for clean cold start...", flush=True)
        for path in (DB_PATH, Path(f"{DB_PATH}-wal"), Path(f"{DB_PATH}-shm")):
            if path.exists():
                try:
                    path.unlink()
                    print(f"  Removed: {path}", flush=True)
                except OSError as exc:
                    print(
                        f"[Error] Failed to remove {path} ({exc}). Stop existing backend processes before using --reset-db.",
                        file=sys.stderr,
                        flush=True,
                    )
                    return 1

    print("[Gate] Validating seed_ascend.json...", flush=True)
    gate = subprocess.run(
        [str(VENV_PYTHON), str(REPO_ROOT / "scripts" / "validate_seed.py"), str(BACKEND_DIR / "data" / "seed_ascend.json")],
        cwd=str(REPO_ROOT),
        check=False,
    )
    if gate.returncode != 0:
        print("[Error] seed_ascend.json failed validation. Aborting startup.", file=sys.stderr, flush=True)
        return 1

    try:
        backend_port = resolve_available_port(args.backend_port, "Backend", strict=args.strict_port)
        frontend_port = resolve_available_port(
            args.frontend_port,
            "Frontend",
            exclude={backend_port},
            strict=args.strict_port,
        )
    except RuntimeError as exc:
        print(f"[Error] {exc}", file=sys.stderr, flush=True)
        return 1

    backend_url = f"http://127.0.0.1:{backend_port}"
    frontend_url = f"http://127.0.0.1:{frontend_port}"

    stop_event = threading.Event()
    stop_reason: list[str] = []

    def _handle_signal(signum: int, _frame) -> None:
        try:
            sig_name = signal.Signals(signum).name
        except ValueError:
            sig_name = str(signum)
        if not stop_reason:
            stop_reason.append(f"received {sig_name}")
        stop_event.set()

    # Register POSIX & Windows termination signals (SIGINT, SIGTERM, SIGHUP, SIGBREAK)
    registered_signals: list[str] = []
    for sig_name in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
        sig_obj = getattr(signal, sig_name, None)
        if sig_obj is not None:
            try:
                signal.signal(sig_obj, _handle_signal)
                registered_signals.append(sig_name)
            except (ValueError, OSError):
                pass

    # In-process PPID Watchdog thread: monitors parent terminal/shell PID
    watch_ppid = args.watch_ppid if args.watch_ppid > 0 else os.getppid()

    def _ppid_watchdog_loop() -> None:
        while not stop_event.is_set():
            if watch_ppid > 0 and not is_pid_alive(watch_ppid):
                if not stop_reason:
                    stop_reason.append(f"parent PID {watch_ppid} exited")
                stop_event.set()
                return
            stop_event.wait(0.5)

    ppid_thread = threading.Thread(target=_ppid_watchdog_loop, name="ppid-watchdog", daemon=True)
    ppid_thread.start()

    backend_proc: subprocess.Popen | None = None
    frontend_proc: subprocess.Popen | None = None
    watchdog_proc: subprocess.Popen | None = None

    try:
        print(f"[1/2] Starting FastAPI backend on {backend_url} ...", flush=True)
        backend_kwargs: dict = {"cwd": str(REPO_ROOT)}
        if os.name == "nt":
            backend_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
        else:
            backend_kwargs["start_new_session"] = True

        backend_proc = subprocess.Popen(
            [
                str(VENV_UVICORN),
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(backend_port),
                "--app-dir",
                str(BACKEND_DIR),
            ],
            **backend_kwargs,
        )

        # Wait for backend health (fail-fast if backend exits or signal arrives)
        health_ready = False
        for _ in range(30):
            if stop_event.is_set():
                break
            if backend_proc.poll() is not None:
                raise RuntimeError(
                    f"Backend process exited unexpectedly with code {backend_proc.returncode} while binding {backend_url}."
                )
            time.sleep(0.5)
            try:
                with urllib.request.urlopen(f"{backend_url}/api/health", timeout=2) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    if data.get("status") == "ok":
                        print(
                            f"  Backend healthy: version={data.get('version')}, "
                            f"themes={data.get('themes_count')}, entities={data.get('entities_count')}",
                            flush=True,
                        )
                        health_ready = True
                        break
            except Exception:
                pass
        if not stop_event.is_set() and not health_ready:
            raise RuntimeError(f"Backend failed to become healthy on {backend_url} within 15 seconds.")

        if not stop_event.is_set():
            print(f"[2/2] Starting Vite frontend on {frontend_url} (proxy -> {backend_url}) ...", flush=True)
            fe_env = os.environ.copy()
            fe_env["VITE_API_TARGET"] = backend_url
            fe_kwargs: dict = {"cwd": str(FRONTEND_DIR), "env": fe_env}
            if os.name == "nt":
                fe_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
                fe_cmd = [
                    "cmd.exe",
                    "/c",
                    "npm",
                    "run",
                    "dev",
                    "--",
                    "--port",
                    str(frontend_port),
                    "--strictPort",
                ]
            else:
                fe_kwargs["start_new_session"] = True
                fe_cmd = [
                    "npm",
                    "run",
                    "dev",
                    "--",
                    "--port",
                    str(frontend_port),
                    "--strictPort",
                ]
            frontend_proc = subprocess.Popen(fe_cmd, **fe_kwargs)

            # Spawn detached companion PPID Watchdog so even if terminal [X] kills dev.py abruptly,
            # both backend & frontend trees are guaranteed to be cleaned up automatically.
            watch_list = [os.getpid()]
            if watch_ppid > 0:
                watch_list.append(watch_ppid)
            watchdog_proc = _spawn_companion_watchdog(watch_list, [backend_proc.pid, frontend_proc.pid])

            ui_ready = False
            for _ in range(30):
                if stop_event.is_set():
                    break
                if frontend_proc.poll() is not None:
                    raise RuntimeError(
                        f"Frontend Vite process exited unexpectedly with code {frontend_proc.returncode} while binding {frontend_url}."
                    )
                time.sleep(0.5)
                try:
                    with urllib.request.urlopen(f"{frontend_url}/", timeout=2) as resp:
                        if resp.status == 200:
                            ui_ready = True
                            break
                except Exception:
                    pass
            if not stop_event.is_set() and not ui_ready:
                raise RuntimeError(f"Frontend Vite server failed to respond on {frontend_url} within 15 seconds.")

        if not stop_event.is_set():
            print("", flush=True)
            print(f"  SectorVein ready: {frontend_url}/", flush=True)
            print(f"  API Docs:         {backend_url}/docs", flush=True)
            print(f"  Signals:          {', '.join(registered_signals)} + PPID Watchdog (ppid={watch_ppid})", flush=True)
            print("  关闭浏览器不会停止服务；按 Ctrl+C 或关闭本命令行窗口将自动停止全部服务。", flush=True)
            print("", flush=True)

            if not args.skip_browser:
                _open_browser_detached(f"{frontend_url}/")

            while not stop_event.is_set():
                if backend_proc.poll() is not None:
                    stop_reason.append(f"backend exited ({backend_proc.returncode})")
                    break
                if frontend_proc and frontend_proc.poll() is not None:
                    stop_reason.append(f"frontend exited ({frontend_proc.returncode})")
                    break
                stop_event.wait(0.25)

        return 0
    except RuntimeError as exc:
        print(f"[Error] {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        reason_text = f" ({stop_reason[0]})" if stop_reason else ""
        print(f"\n[Shutdown] Stopping SectorVein services{reason_text}...", flush=True)
        if frontend_proc is not None:
            kill_process_tree(frontend_proc.pid)
        if backend_proc is not None:
            kill_process_tree(backend_proc.pid)
        if watchdog_proc is not None and watchdog_proc.poll() is None:
            kill_process_tree(watchdog_proc.pid)
        print("[Shutdown] All SectorVein services stopped.", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
