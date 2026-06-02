"""اجرای همزمان پنل تلگرام، بله و BuilderBot — فقط از این فایل استفاده کنید."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILDERBOT_DIR = ROOT / "builderbot"
CHILD_FLAG = "BOT_PANEL_CHILD"


def _load_config() -> dict:
    with open(ROOT / "config.json", encoding="utf-8") as f:
        return json.load(f)


def _find_exe(name: str) -> str | None:
    return shutil.which(name)


def _stop(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


def _ensure_python_deps() -> None:
    try:
        import telebot  # noqa: F401
        import requests  # noqa: F401
    except ImportError:
        print("در حال نصب وابستگی‌های Python...")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
            cwd=ROOT,
            check=False,
        )


def _sync_builderbot_env(config: dict) -> dict:
    wa = config.get("whatsapp") or {}
    port = int(wa.get("port", 3000))
    api_key = str(wa.get("api_key") or "")
    env_file = BUILDERBOT_DIR / ".env"
    env_text = f"PORT={port}\nWA_API_KEY={api_key}\n"
    if not env_file.is_file() or env_file.read_text(encoding="utf-8") != env_text:
        env_file.write_text(env_text, encoding="utf-8")
    return {"PORT": str(port), "WA_API_KEY": api_key}


def _ensure_builderbot_deps() -> bool:
    node = _find_exe("node")
    npm = _find_exe("npm")
    if not node or not npm:
        print("⚠️ Node.js/npm پیدا نشد — BuilderBot (واتساپ) اجرا نمی‌شود.")
        print("   از https://nodejs.org نصب کنید و دوباره python main.py بزنید.")
        return False
    if not (BUILDERBOT_DIR / "node_modules").is_dir():
        print("در حال npm install برای BuilderBot (اولین بار)...")
        result = subprocess.run([npm, "install"], cwd=BUILDERBOT_DIR, check=False)
        if result.returncode != 0:
            print("❌ npm install ناموفق بود.")
            return False
    return True


def _child_env(base: dict) -> dict:
    return {**base, "PYTHONPATH": str(ROOT), CHILD_FLAG: "1"}


def _start_python(script: str, env: dict) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, script],
        cwd=ROOT,
        env=env,
    )


def _start_builderbot(env: dict) -> subprocess.Popen | None:
    node = _find_exe("node")
    if not node or not (BUILDERBOT_DIR / "node_modules").is_dir():
        return None
    return subprocess.Popen(
        [node, "src/app.js"],
        cwd=BUILDERBOT_DIR,
        env=env,
    )


def _wait_for_builderbot(api_url: str, timeout: float = 30.0) -> bool:
    try:
        import requests
    except ImportError:
        return False
    url = api_url.rstrip("/") + "/health"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            response = requests.get(url, timeout=2)
            if response.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def main() -> int:
    config = _load_config()
    bale_token = (config.get("bale_bot_token") or "").strip()
    wa_cfg = config.get("whatsapp") or {}
    wa_port = int(wa_cfg.get("port", 3000))
    wa_api_url = str(wa_cfg.get("api_url") or f"http://127.0.0.1:{wa_port}")

    print("=" * 50)
    print("  bot_panel — اجرای یکپارچه")
    print("=" * 50)
    print("  tbot.py      → پنل تلگرام")
    print(f"  bbot.py      → {'پنل بله' if bale_token else 'غیرفعال (توکن بله نیست)'}")
    print("  builderbot/  → واتساپ (QR در همین ترمینال)")
    print("\nCtrl+C برای توقف همه سرویس‌ها\n")

    _ensure_python_deps()
    bb_env_extra = _sync_builderbot_env(config)
    bb_ready = _ensure_builderbot_deps()

    base_env = os.environ.copy()
    py_env = _child_env(base_env)
    bb_env = {**base_env, **bb_env_extra, CHILD_FLAG: "1"}

    tbot = _start_python("tbot.py", py_env)
    bbot = _start_python("bbot.py", py_env) if bale_token else None
    builderbot = _start_builderbot(bb_env) if bb_ready else None

    if builderbot is not None:
        print(f"⏳ منتظر BuilderBot روی {wa_api_url} ...")
        if _wait_for_builderbot(wa_api_url, timeout=45):
            print("✅ BuilderBot آماده است.")
        else:
            print("⚠️ BuilderBot هنوز بالا نیامده — اگر اولین بار است QR را در لاگ ببینید.")

    running: dict[str, subprocess.Popen] = {"تلگرام": tbot}
    if bbot:
        running["بله"] = bbot

    code = 0
    bb_restart_at = 0.0

    try:
        while running:
            for name in list(running):
                proc = running[name]
                if proc.poll() is not None:
                    code = proc.returncode or code
                    print(f"❌ ربات {name} متوقف شد (کد {code})")
                    del running[name]

            if builderbot is not None and builderbot.poll() is not None:
                now = time.time()
                if now - bb_restart_at > 3:
                    exit_code = builderbot.returncode or 0
                    print(f"⚠️ BuilderBot متوقف شد (کد {exit_code}) — راه‌اندازی مجدد...")
                    builderbot = _start_builderbot(bb_env)
                    bb_restart_at = now

            if not running:
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nدر حال توقف همه سرویس‌ها...")
    finally:
        _stop(tbot)
        _stop(bbot)
        _stop(builderbot)

    return code


if __name__ == "__main__":
    raise SystemExit(main())
