"""Request the existing Bluetooth power-on from a local Home Assistant host."""

import ipaddress
import json
import re
import shlex
import subprocess


def request_wake(host: str, console_ip: str, *, check: bool = False, full: bool = False) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", host):
        raise ValueError("PS5_HA_SSH_HOST must be an SSH host alias")

    ip = shlex.quote(str(ipaddress.IPv4Address(console_ip)))
    command = 'wake-only-check' if check else ('wake' if full else 'wake-only')
    body = shlex.quote(json.dumps({'command': command}))
    # 'wake' presses the HA wake button, whose full startup also launches the
    # Store/Y2JB tile; 'wake-only' only powers the console on. The service call
    # behind 'wake' returns once the button press is acknowledged, which can
    # take most of its 60 s timeout, so the relay wait grows with it.
    curl_time, ssh_time = (70, 75) if full else (8, 15)
    # The existing add-on owns the Supervisor connection. The SSH side accepts
    # only this fixed command and checks that both tools target the same console.
    remote = (
        f"jq -e --arg ip {ip} '.enabled == true and .console_ip == $ip' "
        "/config/ps5_startup.json >/dev/null && "
        f"curl -fsS --max-time {curl_time} -H \"Authorization: Bearer $SUPERVISOR_TOKEN\" "
        f"-H 'Content-Type: application/json' -d {body} "
        "http://supervisor/addons/local_rp_ps5/stdin"
    )
    try:
        result = subprocess.run(
            ['ssh', '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes',
             '-o', 'ConnectTimeout=4', host, remote],
            capture_output=True, text=True, timeout=ssh_time, check=True,
        )
        if json.loads(result.stdout).get('result') != 'ok':
            raise ValueError('unexpected Supervisor reply')
    except (OSError, subprocess.SubprocessError, ValueError, AttributeError) as exc:
        raise RuntimeError('Home Assistant did not acknowledge the wake request; check the Pi and PS5 Control app') from exc
