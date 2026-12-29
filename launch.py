"""Start or stop just this checkout's J.A.R.V.I.S. server on Windows."""

import json
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

import psutil

ROOT = Path(__file__).resolve().parent
URL = "http://127.0.0.1:8765/"
OLLAMA = "http://127.0.0.1:11434/api/tags"
LOG = ROOT / "data/server.log"
PID = ROOT / "data/server.pid"
client = build_opener(ProxyHandler({}))


def online(url):
    try:
        with client.open(Request(url, headers={"X-Jarvis": "1"}), timeout=2) as resp:
            result = json.load(resp)
        return (
            "models" in result
            if url == OLLAMA
            else "mode" in result and "tts" in result
        )
    except (OSError, ValueError):
        return False


def wait(url, timeout):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if online(url):
            return True
        time.sleep(0.4)
    return False


def stop():
    if PID.exists():
        try:
            proc = psutil.Process(int(PID.read_text()))
            # Never kill an unrelated process on a reused PID or port.
            if str(ROOT / "jarvis.py") in proc.cmdline() and Path(proc.cwd()) == ROOT:
                proc.terminate()
                proc.wait(timeout=10)
                print("J.A.R.V.I.S. stopped. Ollama is still available.")
                return
        except (ValueError, psutil.NoSuchProcess):
            pass
    print("No managed process is running.")


def start():
    LOG.parent.mkdir(exist_ok=True)
    with LOG.open("ab") as log:
        opts = {
            "cwd": ROOT,
            "creationflags": subprocess.CREATE_NO_WINDOW,
            "stdin": subprocess.DEVNULL,
            "stdout": log,
            "stderr": log,
        }
        if not online(OLLAMA):
            try:
                subprocess.Popen(["ollama", "serve"], **opts)
                wait(OLLAMA, 12)
            except FileNotFoundError:
                print("Ollama is unavailable. Starting local commands.")
        status = URL + "api/status"
        if not online(status):
            subprocess.Popen(
                [sys.executable, "-X", "utf8", str(ROOT / "jarvis.py")], **opts
            )
            if not wait(status, 45):
                sys.exit("Startup failed. Check data/server.log and run Setup.cmd.")
    if "--no-browser" not in sys.argv:
        webbrowser.open(URL)
    print("J.A.R.V.I.S.  " + URL)


if __name__ == "__main__":
    stop() if "--stop" in sys.argv else start()
