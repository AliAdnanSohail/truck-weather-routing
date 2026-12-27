import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def _check(env_overrides):
    env = {"PATH": "/usr/bin:/bin", "DJANGO_SETTINGS_MODULE": "config.settings", **env_overrides}
    return subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "WARNING"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_production_requires_a_secret_key():
    result = _check({"DJANGO_DEBUG": "false"})
    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY" in result.stderr


def test_production_settings_pass_the_deploy_check():
    result = _check({"DJANGO_DEBUG": "false", "DJANGO_SECRET_KEY": "k9$" * 20 + "aZ4!xQ"})
    assert result.returncode == 0, result.stderr
