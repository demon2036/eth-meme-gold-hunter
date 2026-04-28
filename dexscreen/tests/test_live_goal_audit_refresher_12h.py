from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace


def load_refresher_module():
    path = Path(__file__).resolve().parents[1] / "output" / "live_goal_audit_refresher_12h.py"
    spec = importlib.util.spec_from_file_location("live_goal_audit_refresher_12h", path)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_env_prefixes_project_root_without_duplicating_existing_prefix(monkeypatch, tmp_path) -> None:
    module = load_refresher_module()
    project_root = tmp_path / "project"
    monkeypatch.setenv("PYTHONPATH", f"{project_root.resolve()}:/tmp/existing")

    env = module.build_env(project_root)

    assert env["PYTHONPATH"] == f"{project_root.resolve()}:/tmp/existing"


def test_run_once_executes_audit_script_from_project_root_and_logs_output(monkeypatch, tmp_path) -> None:
    module = load_refresher_module()
    project_root = tmp_path / "project"
    script = tmp_path / "update_live_goal_completion_audit.py"
    log_path = tmp_path / "logs" / "live_goal_audit_refresher_12h.log"
    captured: dict[str, object] = {}

    def fake_run(cmd, *, text, capture_output, cwd, env):
        captured["cmd"] = cmd
        captured["text"] = text
        captured["capture_output"] = capture_output
        captured["cwd"] = cwd
        captured["env"] = env
        return SimpleNamespace(returncode=0, stdout='{"ok": true}\n', stderr="")

    monkeypatch.setattr(module.subprocess, "run", fake_run)

    rc = module.run_once(project_root=project_root, script=script, log_path=log_path)

    assert rc == 0
    assert captured["cmd"] == [module.sys.executable, str(script)]
    assert captured["cwd"] == str(project_root)
    assert str(project_root.resolve()) == str(captured["env"]["PYTHONPATH"]).split(":")[0]
    log_text = log_path.read_text(encoding="utf-8")
    assert "exit=0" in log_text
    assert '{"ok": true}' in log_text
