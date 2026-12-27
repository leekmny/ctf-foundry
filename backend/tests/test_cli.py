import json
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.fixture
def runner(tmp_path, monkeypatch):
    db = tmp_path / "ctf.db"
    artifacts = tmp_path / "exercises"
    monkeypatch.setenv("CTFFOUNDRY_DB_PATH", str(db))
    monkeypatch.setenv("CTFFOUNDRY_ARTIFACT_DIR", str(artifacts))

    def invoke(*args, code=0, solver=False):
        program = (
            [str(Path(__file__).resolve().parents[2] / "solve.py")]
            if solver
            else ["-m", "app.cli"]
        )
        r = subprocess.run(
            [sys.executable, *program, *map(str, args)],
            check=False,
            capture_output=True,
            timeout=30,
        )
        assert r.returncode == code, r.stderr.decode("utf-8", errors="replace")
        assert b"Traceback" not in r.stderr
        return json.loads(r.stdout) if r.stdout else None

    return invoke, artifacts


def test_build_solve_and_reset(runner):
    run, folder = runner
    from app import service

    first = run("build-all", "--seed", 7)
    assert first == {"rebuilt": 20, "seed": 7}
    assert len(list(folder.glob("*.zip"))) == 20
    assert run("--all", solver=True)["solved"] == 20
    result = run("--id", "WEB-01", "--show-token", solver=True)
    assert service.submit("WEB-01", result["items"][0]["token"])["accepted"]
    again = run("build-all", "--seed", 2026, "--keep-current")
    assert first == again
    assert service.progress()["completed"] == 1
    assert run("verify-health", "--local-only")["artifacts_checked"] == 20
    run("reset", code=2)
    assert service.progress()["completed"] == 1
    assert run("reset", "--yes")["reset"] == 20
    assert service.progress()["completed"] == 0
    assert "token" not in run("--id", "WEB-01", solver=True)["items"][0]
    run("--all", "--show-token", solver=True, code=2)


def test_failure_and_repair(runner):
    run, folder = runner
    assert not run("verify-health", "--local-only", code=1)["ok"]
    run("build-all", "--seed", -1, code=2)
    assert not folder.exists()
    run("build-all")
    zip_path = folder / "CRY-05.zip"
    body = zip_path.read_bytes()
    zip_path.unlink()
    assert "CRY-05" in run("verify-health", "--local-only", code=1)["invalid_ids"]
    run("--all", solver=True, code=2)
    run("build-all")
    assert zip_path.read_bytes() == body
