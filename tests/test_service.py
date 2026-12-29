from __future__ import annotations

import plistlib
import shutil
import subprocess
import sys

import pytest

from chatportage.accounts import service

ARGV = ["/opt/my tools/python", "-m", "chatportage", "accounts", "watch"]


def test_launch_agent():
    assert plistlib.loads(service.launch_agent(ARGV))["ProgramArguments"] == ARGV


def test_systemd_unit_quotes_spaces():
    assert 'ExecStart="/opt/my tools/python" "-m"' in service.systemd_unit(ARGV)


def test_windows_script_quotes_names():
    script = service.windows_script("it's", [r"C:\My Tools\pythonw.exe", *ARGV[1:]])
    assert "'it''s'" in script and "-Argument '-m chatportage accounts watch'" in script


@pytest.mark.skipif(sys.platform != "win32" or not shutil.which("powershell"), reason="Windows only")
def test_windows_script_parses():
    script = service.windows_script("chatportage", ARGV)
    check = (
        "$e=$null; [void][Management.Automation.Language.Parser]::ParseInput("
        "[Console]::In.ReadToEnd(),[ref]$null,[ref]$e); $e.Count"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-Command", check], input=script, capture_output=True, text=True)
    assert out.stdout.strip() == "0"
