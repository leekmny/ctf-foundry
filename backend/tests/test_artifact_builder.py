import io
import json
import zipfile
from collections import Counter

import pytest

from app.artifact_builder import build_all, catalog
from app.solver import solve_package
from app.token_factory import token_hash


def test_catalog_and_reproducible_portable_archives():
    specs = catalog()
    assert Counter(r["track"] for r in specs) == dict.fromkeys(
        ["WEB", "FORENSICS", "REVERSING", "CRYPTO"], 5
    )
    assert len({r["id"] for r in specs}) == len(specs) == 20
    builds = build_all(2026)
    assert builds == build_all(2026)
    assert len({r["token_hash"] for r in builds}) == 20
    for item, other in zip(builds, build_all(2027), strict=True):
        assert item["content"] != other["content"]
        assert item["token_hash"] != other["token_hash"]
        assert item["artifact_filename"] == item["id"] + ".zip"
        with zipfile.ZipFile(io.BytesIO(item["content"])) as bundle:
            assert not bundle.testzip()
            assert len(bundle.namelist()) >= 3
            assert all(
                not name.startswith((".", "/")) and "/" not in name
                for name in bundle.namelist()
            )
            problem = json.loads(bundle.read("exercise.json"))
            assert problem["id"] == item["id"]
            assert len({c["token"] for c in problem["choices"]}) == 4
            assert all(
                k not in problem
                for k in ("answer", "seed", "solution", "correct", "token_hash")
            )
            assert all(
                entry.date_time == (2026, 1, 1, 0, 0, 0) for entry in bundle.infolist()
            )


@pytest.mark.parametrize("seed", [0, 42, 2026, 2147483647])
def test_solve_all_from_artifacts_alone(seed):
    for item in build_all(seed):
        result = solve_package(item["content"], item["id"])
        assert result["id"] == item["id"]
        assert result["label"] and token_hash(result["token"]) == item["token_hash"]


@pytest.mark.parametrize("bad", [True, 1.5, None, "", -1, 2147483648])
def test_invalid_seed(bad):
    with pytest.raises(ValueError):
        build_all(bad)


def test_reject_bad_archive_and_inconsistent_metadata():
    first = build_all(42)[0]
    with pytest.raises(ValueError):
        solve_package(first["content"], "WEB-03")
    with pytest.raises(ValueError):
        solve_package(first["content"][:50])
    for path, content in [
        ("../exercise.json", b"{}"),
        ("exercise.json", b"not json"),
        ("test.txt", b"_" * 1048577),
    ]:
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as out:
            out.writestr(path, content)
        with pytest.raises(ValueError):
            solve_package(stream.getvalue())
