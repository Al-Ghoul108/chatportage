"""Start the sync at login: Task Scheduler, launchd or systemd."""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

from ..paths import home

NAME = "chatportage"
LABEL = "io.github.chatportage"


def command() -> list[str]:
    python = Path(sys.executable)
    windowless = python.with_name("pythonw.exe")
    if sys.platform == "win32" and windowless.exists():
        python = windowless
    return [str(python), "-m", "chatportage", "accounts", "watch"]


def windows_script(name: str, argv: list[str]) -> str:
    def quote(text: str) -> str:
        return "'" + text.replace("'", "''") + "'"

    arguments = subprocess.list2cmdline(argv[1:])
    return "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            f"$action = New-ScheduledTaskAction -Execute {quote(argv[0])} -Argument {quote(arguments)}",
            '$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\\$env:USERNAME"',
            # Restarts the job if it ever stops; IgnoreNew makes this a no-op while it runs.
            "$again = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)",
            "$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable "
            "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero)",
            f"Register-ScheduledTask -TaskName {quote(name)} -Action $action -Trigger $logon,$again "
            "-Settings $settings -Force | Out-Null",
            f"Start-ScheduledTask -TaskName {quote(name)}",
        ]
    )


def launch_agent(argv: list[str]) -> bytes:
    return plistlib.dumps(
        {
            "Label": LABEL,
            "ProgramArguments": argv,
            "RunAtLoad": True,
            "KeepAlive": True,
            "ProcessType": "Background",
            "ThrottleInterval": 30,
        }
    )


def systemd_unit(argv: list[str]) -> str:
    quoted = " ".join('"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%") + '"' for a in argv)
    return (
        "[Unit]\nDescription=chatportage account sync\n\n"
        f"[Service]\nExecStart={quoted}\nRestart=on-failure\nRestartSec=30\n\n"
        "[Install]\nWantedBy=default.target\n"
    )


def _powershell(script: str) -> None:
    subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], check=True)


def install(name: str = NAME) -> str:
    if sys.platform == "win32":
        _powershell(windows_script(name, command()))
        return f"Task Scheduler task '{name}'"
    if sys.platform == "darwin":
        path = home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(launch_agent(command()))
        domain = f"gui/{os.getuid()}"
        subprocess.run(["launchctl", "bootout", f"{domain}/{LABEL}"], capture_output=True)
        subprocess.run(["launchctl", "bootstrap", domain, str(path)], check=True)
        return str(path)
    path = home() / ".config" / "systemd" / "user" / f"{NAME}.service"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(systemd_unit(command()), encoding="utf-8")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", f"{NAME}.service"], check=True)
    return str(path)


def uninstall(name: str = NAME) -> None:
    if sys.platform == "win32":
        quoted = name.replace("'", "''")
        _powershell(
            f"Stop-ScheduledTask -TaskName '{quoted}' -ErrorAction SilentlyContinue; "
            f"Unregister-ScheduledTask -TaskName '{quoted}' -Confirm:$false"
        )
    elif sys.platform == "darwin":
        subprocess.run(["launchctl", "bootout", f"gui/{os.getuid()}/{LABEL}"], capture_output=True)
        (home() / "Library" / "LaunchAgents" / f"{LABEL}.plist").unlink(missing_ok=True)
    else:
        subprocess.run(["systemctl", "--user", "disable", "--now", f"{NAME}.service"], capture_output=True)
        (home() / ".config" / "systemd" / "user" / f"{NAME}.service").unlink(missing_ok=True)
