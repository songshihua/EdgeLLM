"""Convenience launcher for the lab only. No keys are saved to disk."""
import os
import secrets
import subprocess
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
for name in ("DEVICE_KEY","REVIEW_KEY","ERP_KEY"):
    os.environ[name]=secrets.token_hex(20)
print("复核令牌",os.environ["REVIEW_KEY"],flush=True)
print("采集令牌",os.environ["DEVICE_KEY"],flush=True)
print("本次启动有效，请勿分享控制台内容。",flush=True)
with subprocess.Popen([sys.executable,"erp.py"]) as erp:
    try:
        with subprocess.Popen([sys.executable,"app.py",*sys.argv[1:]]) as desk:
            try:
                while desk.poll() is None:
                    try:
                        erp.wait(1)
                        raise SystemExit("模拟接收端已退出，请检查 9182 端口")
                    except subprocess.TimeoutExpired:
                        pass
                raise SystemExit(desk.returncode)
            finally:
                if desk.poll() is None:
                    desk.terminate()
    except KeyboardInterrupt:
        pass
    finally:
        if erp.poll() is None:
            erp.terminate()
