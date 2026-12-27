import ast
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import sandbox_app
from app.content import web


@pytest.mark.parametrize("index", range(1, 6))
def test_scenarios_have_one_valid_observation_and_no_token(index):
    route = f"/sandbox/WEB-{index:02}"
    with TestClient(sandbox_app.app) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        content = client.get(route).json()
        assert len(content["choices"]) == 4
        assert content["prompt"] and content["title"]
        results = []
        for choice in content["choices"]:
            res = client.post(route, json={"choice_id": choice["id"]})
            assert res.status_code == 200 and res.json()["feedback"]
            assert "ctf{" not in res.text
            if res.json()["correct"]:
                results.append(res.json()["result"])
        assert len(results) == 1 and results[0] in {
            c["label"] for c in content["choices"]
        }
        assert client.get(route).json() == content


def test_sandbox_request_code_never_touches_host(tmp_path, monkeypatch):
    from contextlib import ExitStack
    from unittest.mock import patch

    with TestClient(sandbox_app.app) as client, ExitStack() as stack:
        for name in (
            "builtins.open",
            "pathlib.Path.open",
            "os.system",
            "subprocess.Popen",
            "socket.create_connection",
        ):
            stack.enter_context(patch(name, side_effect=AssertionError("host access")))
        for i in range(1, 6):
            route = f"/sandbox/WEB-{i:02}"
            option = client.get(route).json()["choices"][0]["id"]
            assert client.post(route, json={"choice_id": option}).status_code == 200
    for source in [web.__file__, sandbox_app.__file__]:
        module = ast.parse(Path(source).read_text(encoding="utf-8"))
        calls = {
            ast.unparse(n.func) for n in ast.walk(module) if isinstance(n, ast.Call)
        }
        assert not calls.intersection(
            {"open", "eval", "exec", "os.system", "subprocess.run", "__import__"}
        )


def test_no_arbitrary_context_or_server_side_fetch():
    with TestClient(sandbox_app.app) as client:
        for invalid in ["../document", "WEB-99", "CRY-01", "FOR-01", "WEB-01%2Fdata"]:
            assert client.get("/sandbox/" + invalid).status_code == 404
        path = "/sandbox/WEB-01"
        for body in [
            {},
            {"choice_id": "../outside"},
            {"choice_id": "A", "extra": "ignored"},
            {"choice_id": True},
        ]:
            response = client.post(path, json=body)
            assert 400 <= response.status_code < 500
        assert client.post(path, json={"choice_id": "X" * 9000}).status_code == 413
        assert (
            client.post(
                path,
                json={"choice_id": "A"},
                headers={"origin": "https://example.invalid"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                path, content=b"{", headers={"content-type": "application/json"}
            ).status_code
            == 422
        )
        assert client.get("/api/challenges").status_code == 404


def test_concurrent_clients_have_isolated_ephemeral_tables():
    with TestClient(sandbox_app.app) as client:

        def invoke(_):
            return client.post("/sandbox/WEB-01", json={"choice_id": "A"}).json()

        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(invoke, range(16)))
        assert len(responses) == 16 and all(r == responses[0] for r in responses)
