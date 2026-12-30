"""Confirm the active Wi-Fi profile before changing its autoconnect priority."""
import shlex
import subprocess

SCRIPT = r"""
set -eu
export LC_ALL=C
nmcli device status
read -rp 'Connected Wi-Fi interface: ' dev
[[ $(nmcli -g GENERAL.TYPE device show "$dev") == wifi ]]
id=$(nmcli -g GENERAL.CON-UUID device show "$dev")
profile() { nmcli -g "$1" connection show uuid "$id"; }
ssid=$(profile 802-11-wireless.ssid)
[[ -n "$ssid" && -z $(profile connection.permissions) ]]
[[ $(profile 802-11-wireless-security.psk-flags) == 0* ]]
echo "Set autoconnect priority to 999 for $ssid"
read -rp 'Type the SSID to confirm: ' answer
[[ "$answer" == "$ssid" ]]
sudo nmcli connection modify uuid "$id" connection.autoconnect yes connection.autoconnect-priority 999
nmcli -f connection.id,connection.autoconnect,connection.autoconnect-priority connection show uuid "$id"
"""

if __name__ == "__main__":
    raise SystemExit(subprocess.call(["ssh.exe", "-t", "-o", "ConnectTimeout=8",
                                     "Jetson-Orin-Nano", "bash -c " + shlex.quote(SCRIPT)]))
