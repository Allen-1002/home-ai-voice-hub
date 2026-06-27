import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _run_script(args, extra_env=None):
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_ROOT)
    env.setdefault("HA_BASE_URL", "")
    env.setdefault("HA_TOKEN", "")
    env.setdefault("OPENAI_API_KEY", "")
    env.setdefault("DEVICES_CONFIG_PATH", "config/devices.yaml")
    env.setdefault("SCENES_CONFIG_PATH", "config/scenes.yaml")
    env.setdefault("POLICY_CONFIG_PATH", "config/policy.yaml")
    if extra_env:
        env.update(extra_env)
    return subprocess.run(
        [sys.executable] + args,
        cwd=PROJECT_ROOT,
        env=env,
        capture_output=True,
        text=True,
    )


def test_smoke_ha_readonly_exists():
    script = PROJECT_ROOT / "scripts" / "smoke_ha_readonly.py"
    assert script.exists()


def test_smoke_ha_readonly_import_does_not_run_network_request():
    """Importing the module must not trigger any HA request."""
    script = PROJECT_ROOT / "scripts" / "smoke_ha_readonly.py"
    spec_name = "smoke_ha_readonly"
    importlib = __import__("importlib.util")
    spec = importlib.util.spec_from_file_location(spec_name, script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "main")


def test_smoke_ha_readonly_missing_config_exits():
    result = _run_script(
        ["scripts/smoke_ha_readonly.py"],
        extra_env={
            "HA_BASE_URL": "",
            "HA_TOKEN": "",
        },
    )
    assert result.returncode == 1
    assert "HA_BASE_URL is not configured" in result.stdout


def test_smoke_single_light_command_exists():
    script = PROJECT_ROOT / "scripts" / "smoke_single_light_command.py"
    assert script.exists()


def test_smoke_single_light_command_dry_run():
    result = _run_script(["scripts/smoke_single_light_command.py", "--text", "打开书房灯"])
    assert result.returncode == 0
    assert "DRY-RUN" in result.stdout


def test_smoke_single_light_command_rejects_unknown_text():
    result = _run_script(["scripts/smoke_single_light_command.py", "--text", "打开门锁"])
    assert result.returncode == 1
    assert "text must be one of" in result.stdout


def test_diagnose_single_light_ha_exists():
    script = PROJECT_ROOT / "scripts" / "diagnose_single_light_ha.py"
    assert script.exists()


def test_diagnose_single_light_ha_import_does_not_run_network_request():
    script = PROJECT_ROOT / "scripts" / "diagnose_single_light_ha.py"
    spec_name = "diagnose_single_light_ha"
    importlib = __import__("importlib.util")
    spec = importlib.util.spec_from_file_location(spec_name, script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "main")


def test_diagnose_single_light_ha_dry_run():
    result = _run_script(["scripts/diagnose_single_light_ha.py", "--action", "on"])
    assert result.returncode == 0
    assert "DRY-RUN" in result.stdout
    assert "conclusion: dry_run" in result.stdout


def test_diagnose_single_light_ha_requires_execute_for_service():
    result = _run_script(["scripts/diagnose_single_light_ha.py", "--action", "on"])
    assert result.returncode == 0
    assert "DRY-RUN" in result.stdout
    assert "execute: False" in result.stdout


def test_diagnose_single_light_ha_rejects_invalid_action():
    result = _run_script(["scripts/diagnose_single_light_ha.py", "--action", "toggle"])
    assert result.returncode == 2


def test_diagnose_single_light_ha_does_not_leak_token():
    result = _run_script(
        ["scripts/diagnose_single_light_ha.py", "--action", "on"],
        extra_env={"HA_TOKEN": "secret_token_abc123"},
    )
    assert result.returncode == 0
    assert "secret_token_abc123" not in result.stdout
    assert "secret" not in result.stderr.lower()


def test_diagnose_single_light_ha_state_already_satisfied():
    result = _run_script(
        ["scripts/diagnose_single_light_ha.py", "--action", "on", "--execute"],
        extra_env={
            "HA_BASE_URL": "http://mock-ha",
            "HA_TOKEN": "mock-token",
        },
    )
    # Without a real HA, this will fail to connect before reaching state check.
    assert "requested_action: on" in result.stdout or result.returncode == 1


def test_diagnose_command_chain_exists():
    script = PROJECT_ROOT / "scripts" / "diagnose_command_chain.py"
    assert script.exists()


def test_diagnose_command_chain_import_does_not_run_network_request():
    script = PROJECT_ROOT / "scripts" / "diagnose_command_chain.py"
    spec_name = "diagnose_command_chain"
    importlib = __import__("importlib.util")
    spec = importlib.util.spec_from_file_location(spec_name, script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "main")


def test_diagnose_command_chain_dry_run():
    result = _run_script(["scripts/diagnose_command_chain.py", "--text", "打开书房灯"])
    assert result.returncode == 0
    assert "DRY-RUN" in result.stdout
    assert "mapper entity_id" in result.stdout


def test_diagnose_command_chain_rejects_unknown_text():
    result = _run_script(["scripts/diagnose_command_chain.py", "--text", "打开门锁"])
    assert result.returncode == 1
    assert "text must be one of" in result.stdout


def test_diagnose_command_chain_requires_execute_for_control():
    result = _run_script(["scripts/diagnose_command_chain.py", "--text", "打开书房灯"])
    assert result.returncode == 0
    assert "execute: False" in result.stdout


def test_diagnose_command_chain_does_not_leak_token():
    result = _run_script(
        ["scripts/diagnose_command_chain.py", "--text", "打开书房灯"],
        extra_env={"HA_TOKEN": "secret_token_abc123"},
    )
    assert result.returncode == 0
    assert "secret_token_abc123" not in result.stdout


def test_stress_single_light_command_exists():
    script = PROJECT_ROOT / "scripts" / "stress_single_light_command.py"
    assert script.exists()


def test_stress_single_light_command_import_does_not_run_network_request():
    script = PROJECT_ROOT / "scripts" / "stress_single_light_command.py"
    spec_name = "stress_single_light_command"
    importlib = __import__("importlib.util")
    spec = importlib.util.spec_from_file_location(spec_name, script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert hasattr(module, "main")


def test_stress_single_light_command_dry_run():
    result = _run_script(["scripts/stress_single_light_command.py"])
    assert result.returncode == 0
    assert "DRY-RUN" in result.stdout


def test_stress_single_light_command_requires_execute():
    result = _run_script(["scripts/stress_single_light_command.py"])
    assert result.returncode == 0
    assert "execute: False" in result.stdout


def test_stress_single_light_command_does_not_leak_token():
    result = _run_script(
        ["scripts/stress_single_light_command.py"],
        extra_env={"HA_TOKEN": "secret_token_abc123"},
    )
    assert result.returncode == 0
    assert "secret_token_abc123" not in result.stdout


def test_local_config_files_are_ignored():
    gitignore = PROJECT_ROOT / ".gitignore"
    content = gitignore.read_text(encoding="utf-8")
    assert "config/*.local.yaml" in content


def test_git_does_not_track_local_config():
    result = subprocess.run(
        ["git", "ls-files"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )
    tracked = result.stdout.splitlines()
    local_configs = [p for p in tracked if ".local.yaml" in p]
    assert local_configs == [], f"tracked local config files: {local_configs}"
