"""Common paths and OpenSSH options for the Windows lesson launchers."""
import ipaddress
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT / "QwenEdge"
WORK = ROOT / "work"
HOST = "Jetson-Orin-Nano"


def ssh_command(command, *, usb=True):
    ssh = Path(os.environ["SystemRoot"]) / "System32/OpenSSH/ssh.exe"
    args = [str(ssh), "-T", "-o", "StrictHostKeyChecking=yes", "-o", "ConnectTimeout=12"]
    if usb:
        address = ipaddress.IPv4Address(os.getenv("JETSON_USB_HOST", "192.168.55.1"))
        args.extend(["-o", f"HostName={address}"])
    return [*args, HOST, command]
