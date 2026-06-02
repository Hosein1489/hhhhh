import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

if __name__ == "__main__" and os.environ.get("BOT_PANEL_CHILD") != "1":
    print("➡️  برای اجرای کامل (تلگرام + بله + واتساپ) از این دستور استفاده کنید:")
    print(f"    python {ROOT / 'main.py'}")
    raise SystemExit(subprocess.call([sys.executable, str(ROOT / "main.py")]))

os.environ.setdefault("ADMIN_BOT_MODE", "telegram")

from panel import run

if __name__ == "__main__":
    run()
