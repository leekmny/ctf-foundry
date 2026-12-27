"""Temporary, loopback-free integration checks using the local artifact builder."""

import hashlib
import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app import artifact_store, database, service
from app.main import app
from app.token_factory import derive_token, token_hash


@pytest.fixture
def empty(tmp_path, monkeypatch):
    monkeypatch.setenv("CTFFOUNDRY_DB_PATH", str(tmp_path / "state" / "portal.db"))
    monkeypatch.setenv("CTFFOUNDRY_ARTIFACT_DIR", str(tmp_path / "artifacts"))
    with TestClient(app) as client:
        yield client


@pytest.fixture
def portal(empty):
    assert service.rebuild(2026) == {"rebuilt": 20, "seed": 2026}
    return empty


def send(client, token, cid="WEB-01"):
    return client.post("/api/submissions", json={"challenge_id": cid, "token": token})


def stats(client):
    return client.get("/api/stats/progress").json()


def test_empty_portal_and_first_build(empty):
    assert service.current_seed() is None
    assert empty.get("/api/challenges").json() == {"items": []}
    assert stats(empty)["total"] == 0
    assert empty.get("/api/challenges/WEB-01").status_code == 404
    assert not service.verify_integrity()["ok"]
    response = empty.post("/api/factory/rebuild", json={"seed": 0})
    assert response.json() == {"rebuilt": 20, "seed": 0}
    assert service.current_seed() == 0
    check = service.verify_integrity()
    assert check["ok"] and check["database_ok"] and check["artifacts_ok"]
    assert check["challenges_loaded"] == check["artifacts_checked"] == 20


def test_catalog_all_tracks_and_safe_choice_projection(portal):
    items = portal.get("/api/challenges").json()["items"]
    assert len(items) == 20 and not any(c["completed"] for c in items)
    assert not any(c["guidance_viewed"] for c in items)
    for track in ("WEB", "FORENSICS", "REVERSING", "CRYPTO"):
        rows = portal.get("/api/challenges", params={"track": track}).json()["items"]
        assert len(rows) == 5 and all(item["track"] == track for item in rows)
    assert portal.get("/api/challenges?track=unknown").status_code == 422
    for item in items:
        prefix = "/api/challenges/" + item["id"]
        detail = portal.get(prefix).json()
        assert detail["concept_guide"] and detail["challenge"]["guidance_viewed"]
        assert len(detail["exercise"]["choices"]) == 4
        assert all(set(choice) == {"label"} for choice in detail["exercise"]["choices"])
        assert "ctf{" not in json.dumps(detail) and "token_hash" not in json.dumps(
            detail
        )
        artifact = portal.get(prefix + "/artifact")
        assert artifact.status_code == 200
        assert item["artifact_filename"] in artifact.headers["content-disposition"]
        assert artifact.headers["content-type"] == "application/zip"
        assert (
            artifact.content
            == (database.artifact_dir() / item["artifact_filename"]).read_bytes()
        )
        with zipfile.ZipFile(io.BytesIO(artifact.content)) as zf:
            assert zf.testzip() is None
    assert "token_hash" not in json.dumps(items)


def test_checks_and_progress_use_hashes_only(portal):
    right = derive_token(2026, "WEB-01")
    wrong = "시뮬레이션용 오답"
    failed = send(portal, wrong)
    assert failed.json() == {
        "challenge_id": "WEB-01",
        "accepted": False,
        "message": "checked",
    }
    assert stats(portal)["completed"] == 0
    with patch("app.service.verify_token", wraps=service.verify_token) as verify:
        assert send(portal, right).json()["accepted"]
        assert verify.call_count == 1
    assert send(portal, right).json()["accepted"]
    assert not send(portal, wrong).json()["accepted"]
    assert stats(portal) == {
        "seed": 2026,
        "total": 20,
        "completed": 1,
        "by_track": {"WEB": 1, "FORENSICS": 0, "REVERSING": 0, "CRYPTO": 0},
    }
    with database.connection() as db:
        identifiers = db.execute(
            "SELECT submitted_hash FROM submissions ORDER BY id"
        ).fetchall()
        assert [row[0] for row in identifiers] == [
            token_hash(s) for s in (wrong, right, right, wrong)
        ]
        dump = "\n".join(db.iterdump())
        assert right not in dump and wrong not in dump
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_select_by_label_and_manual_entry_share_global_cooldown(portal, monkeypatch):
    now = [100_000.0]
    monkeypatch.setattr(service, "clock", lambda: now[0])
    base = "/api/challenges/WEB-01"
    exercise = artifact_store.read_exercise(portal.get(base + "/artifact").content)
    expected = derive_token(2026, "WEB-01")
    with patch("app.service.verify_token", wraps=service.verify_token) as verify:
        for option in exercise["choices"]:
            answer = portal.post(base + "/select", json={"label": option["label"]})
            assert answer.json()["accepted"] == (option["token"] == expected)
        assert verify.call_count == 4
    assert (
        portal.post(base + "/select", json={"label": "not a choice"}).status_code == 422
    )
    for _ in range(56):
        assert send(portal, "unrelated", "FOR-02").status_code == 200
    assert send(portal, expected).status_code == 429
    limited = portal.post(
        base + "/select", json={"label": exercise["choices"][0]["label"]}
    )
    assert limited.status_code == 429 and limited.headers["retry-after"] == "60"
    service.reset_progress()
    assert send(portal, expected).status_code == 429
    now[0] += 60.0
    assert send(portal, expected).status_code == 200


def test_rate_limit_is_transactional_across_workers(portal):
    with ThreadPoolExecutor(max_workers=6) as pool:
        answers = list(pool.map(lambda _: send(portal, "demo"), range(66)))
    assert [r.status_code for r in answers].count(200) == 60
    assert [r.status_code for r in answers].count(429) == 6


@pytest.mark.parametrize("seed", [-1, 2**31, True, None, 1.0, "2", {}])
def test_invalid_seeds_do_not_change_state(empty, seed):
    response = empty.post("/api/factory/rebuild", json={"seed": seed})
    assert response.status_code == 422 and response.json()["error"]["code"]
    assert service.current_seed() is None


def test_validation_and_local_origin(empty):
    for value in (None, 42, True, "", "     ", "x" * 257):
        assert send(empty, value).status_code == 422
    assert send(empty, "demo", "missing").status_code == 404
    assert (
        empty.post(
            "/api/submissions",
            content=b"private",
            headers={"content-type": "application/json"},
        ).status_code
        == 422
    )
    assert empty.post("/api/submissions", content=b"x" * 10000).status_code == 413
    response = empty.post(
        "/api/factory/rebuild",
        json={"seed": 2026},
        headers={"origin": "https://example.invalid"},
    )
    assert response.status_code == 403
    assert (
        empty.get("/api/challenges", headers={"host": "outside.example"}).status_code
        == 400
    )
    assert service.current_seed() is None


@pytest.mark.parametrize(
    "body,expected",
    [
        (b'{"seed":2026,"seed":2027}', 422),
        (b'{"seed":"\\ud800"}', 422),
        (b'{"seed":0,"other":null}', 422),
        (b'{"seed":1e309}', 422),
        (b"[" * 1500 + b"]" * 1500, 422),
        (b"x" * 10_000, 413),
    ],
)
def test_fail_closed_on_ambiguous_or_malformed_inputs(empty, body, expected):
    headers = {"content-type": "application/json", "content-length": "1"}
    response = empty.post("/api/factory/rebuild", content=body, headers=headers)
    assert response.status_code == expected
    assert service.current_seed() is None


def test_conflicting_first_build_does_not_touch_user_files(empty):
    directory = database.artifact_dir()
    directory.mkdir()
    path = directory / "CRY-05.zip"
    path.write_bytes(b"learner-owned")
    result = empty.post("/api/factory/rebuild", json={"seed": 2026})
    assert result.status_code == 409
    assert list(directory.iterdir()) == [path] and path.read_bytes() == b"learner-owned"
    assert service.current_seed() is None and stats(empty)["total"] == 0


def test_overlapping_builds_keep_a_consistent_release(portal):
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(service.rebuild, (17, 18, 19)))
    assert all(result["rebuilt"] == 20 for result in results)
    assert service.verify_integrity()["ok"]
    assert len(list(database.artifact_dir().iterdir())) == 20
    selected = service.current_seed()
    assert selected in {17, 18, 19}
    assert send(portal, derive_token(selected, "WEB-01")).json()["accepted"]


def test_catalog_load_failure_returns_safe_service_error(portal, monkeypatch):
    from app import artifact_builder

    def bad_catalog(seed):
        raise ValueError("sensitive local path")

    monkeypatch.setattr(artifact_builder, "build_all", bad_catalog)
    response = portal.post("/api/factory/rebuild", json={"seed": 123})
    assert response.status_code == 503 and "sensitive" not in response.text
    assert service.current_seed() == 2026


def test_idempotent_rebuild_and_seed_change(portal):
    correct = derive_token(2026, "REV-04")
    assert send(portal, correct, "REV-04").json()["accepted"]
    portal.get("/api/challenges/WEB-01")
    directory = database.artifact_dir()
    before = {path.name: path.read_bytes() for path in directory.iterdir()}
    assert len(before) == 20
    unrelated = directory / "notes.txt"
    unrelated.write_bytes(b"memo")
    route = "/api/factory/rebuild"
    assert portal.post(route, json={"seed": 2026}).status_code == 200
    assert all((directory / name).read_bytes() == data for name, data in before.items())
    assert stats(portal)["completed"] == 1
    with database.connection() as db:
        assert db.execute("SELECT COUNT(*) FROM submissions").fetchone()[0] == 1
        assert (
            db.execute("SELECT SUM(guidance_viewed) FROM learner_progress").fetchone()[
                0
            ]
            == 1
        )
    assert portal.post(route, json={"seed": 2027}).json() == {
        "seed": 2027,
        "rebuilt": 20,
    }
    assert stats(portal)["completed"] == 0 and service.current_seed() == 2027
    assert all((directory / name).read_bytes() != data for name, data in before.items())
    assert unrelated.read_bytes() == b"memo"
    assert not send(portal, correct, "REV-04").json()["accepted"]
    assert send(portal, derive_token(2027, "REV-04"), "REV-04").json()["accepted"]
    assert service.reset_progress()["reset"] == 20
    assert stats(portal)["completed"] == 0 and service.current_seed() == 2027


def test_missing_artifact_restored_and_modified_archive_preserved(portal):
    file = database.artifact_dir() / "FOR-01.zip"
    data = file.read_bytes()
    path = "/api/challenges/FOR-01/artifact"
    file.unlink()
    assert portal.get(path).status_code == 404
    result = service.verify_integrity()
    assert not result["artifacts_ok"] and result["database_ok"]
    service.rebuild(2026)
    assert file.read_bytes() == data
    file.write_bytes(b"personal notes")
    assert portal.get(path).status_code == 409
    assert portal.get("/api/challenges/FOR-01").status_code == 409
    assert portal.post("/api/factory/rebuild", json={"seed": 2027}).status_code == 409
    assert service.verify_integrity()["invalid_ids"] == ["FOR-01"]
    assert file.read_bytes() == b"personal notes"
    assert service.current_seed() == 2026


def test_integrity_uses_only_stored_archives_after_build(portal):
    from app.solver import solve_package

    with (
        patch(
            "app.service.derive_token",
            side_effect=AssertionError("unexpected derivation"),
        ),
        patch("app.solver.solve_package", wraps=solve_package) as solve,
    ):
        assert service.verify_integrity()["ok"]
        assert solve.call_count == 20
    with database.connection(write=True) as db:
        db.execute("UPDATE challenges SET token_hash=? WHERE id='FOR-01'", ("a" * 64,))
    result = service.verify_integrity()
    assert result["artifacts_ok"] and not result["database_ok"]
    assert result["invalid_ids"] == ["FOR-01"]


@pytest.mark.parametrize(
    "code,body,expected",
    [
        (200, b'{"status":"ok"}', True),
        (200, b'{"status":"offline"}', False),
        (302, b'{"status":"ok"}', False),
        (200, b"[]", False),
        (200, b"?" * 4097, False),
        (503, b"error", False),
    ],
)
def test_local_health_check_never_uses_a_redirect_or_environment_proxy(
    empty, code, body, expected
):
    with patch("app.service.HTTPConnection") as client:
        conn = client.return_value
        response = conn.getresponse.return_value
        response.status, response.read.return_value = code, body
        health = empty.get("/api/health").json()
        assert health == {
            "status": "ok",
            "challenges_loaded": 0,
            "sandbox_reachable": expected,
        }
        client.assert_called_once_with("127.0.0.1", 8108, timeout=0.5)
        conn.request.assert_called_once_with(
            "GET", "/api/health", headers={"Connection": "close"}
        )
        conn.close.assert_called_once()


def test_health_timeout_does_not_break_portal(empty):
    with patch("app.service.HTTPConnection") as client:
        client.return_value.request.side_effect = TimeoutError
        assert empty.get("/api/health").json()["sandbox_reachable"] is False
        client.return_value.close.assert_called_once()


def test_unsafe_download_path_and_wrong_hash_rejected(portal, tmp_path):
    original = tmp_path / "outside.zip"
    original.write_bytes(b"private-test")
    with database.connection(write=True) as db:
        db.execute(
            "UPDATE challenges SET artifact_filename=?,artifact_sha256=? WHERE id='WEB-01'",
            ("../outside.zip", hashlib.sha256(original.read_bytes()).hexdigest()),
        )
        db.execute("UPDATE challenges SET token_hash=? WHERE id='WEB-02'", ("0" * 64,))
    response = portal.get("/api/challenges/WEB-01/artifact")
    assert response.status_code == 409 and "private-test" not in response.text
    result = service.verify_integrity()
    assert not result["ok"] and set(result["invalid_ids"]) == {"WEB-01", "WEB-02"}


def test_invalid_stored_digest_types_never_reach_constant_time_comparison(portal):
    with database.connection(write=True) as db:
        db.execute("UPDATE challenges SET token_hash=zeroblob(64) WHERE id='WEB-01'")
        db.execute("DELETE FROM learner_progress WHERE challenge_id='FOR-02'")
    status = service.verify_integrity()
    assert not status["database_ok"] and status["artifacts_ok"]
    assert status["artifacts_checked"] == 20
    assert set(status["invalid_ids"]) == {"FOR-02", "WEB-01"}
    assert send(portal, "test-only").status_code == 409


def test_deferred_sqlite_commit_failure_restores_files_and_progress(portal):
    directory = database.artifact_dir()
    before = {path.name: path.read_bytes() for path in directory.iterdir()}
    assert send(portal, derive_token(2026, "WEB-01")).json()["accepted"]
    # The trigger creates a deferred FK violation. It fails only at COMMIT,
    # after the file publication block has installed all new ZIPs.
    with database.connection(write=True) as db:
        db.execute("""CREATE TABLE commit_probe(
            challenge_id TEXT REFERENCES challenges(id) DEFERRABLE INITIALLY DEFERRED
        )""")
        db.execute("""CREATE TRIGGER fail_commit AFTER UPDATE ON factory_state
            BEGIN INSERT INTO commit_probe(challenge_id) VALUES('missing'); END""")
    response = portal.post("/api/factory/rebuild", json={"seed": 2027})
    assert response.status_code == 503
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == before
    assert stats(portal)["completed"] == 1 and service.current_seed() == 2026
    assert service.verify_integrity()["ok"]


def test_failed_deployment_restores_previous_release_and_db(portal, monkeypatch):
    directory = database.artifact_dir()
    before = {path.name: path.read_bytes() for path in directory.iterdir()}
    assert send(portal, derive_token(2026, "WEB-01")).json()["accepted"]
    install = artifact_store._install
    seen = []

    def fail_third(*args):
        seen.append(args[0])
        if len(seen) == 3:
            raise OSError("simulated write failure")
        return install(*args)

    monkeypatch.setattr(artifact_store, "_install", fail_third)
    result = portal.post("/api/factory/rebuild", json={"seed": 2027})
    assert result.status_code == 503
    assert "simulated" not in result.text
    assert {path.name: path.read_bytes() for path in directory.iterdir()} == before
    assert stats(portal)["completed"] == 1 and service.current_seed() == 2026
    assert service.verify_integrity()["ok"]
