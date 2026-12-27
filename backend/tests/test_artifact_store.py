"""Isolated publication tests with small, inert ZIPs."""

import io
import json
import os
import zipfile

import pytest

from app import artifact_store as store
from app.token_factory import derive_token


def exercise():
    return {
        "prompt": "항목을 하나 고르세요.",
        "choices": [
            {"label": f"항목 {n}", "token": derive_token(n, "WEB-01")} for n in range(4)
        ],
    }


def archive(data, name="exercise.json"):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr(name, json.dumps(data, ensure_ascii=False))
    return out.getvalue()


def test_exercise_projection_omits_private_choices():
    task = store.read_exercise(archive(exercise()))
    assert task == exercise()
    public = store.public_exercise(task)
    assert [item["label"] for item in public["choices"]] == [
        f"항목 {n}" for n in range(4)
    ]
    assert "token" not in json.dumps(public) and "ctf{" not in json.dumps(public)


@pytest.mark.parametrize(
    "problem", ["empty", "duplicate", "missing", "oversize", "embedded"]
)
def test_exercise_validation(problem):
    task = exercise()
    if problem == "empty":
        task["choices"] = []
    if problem == "duplicate":
        task["choices"][1]["label"] = task["choices"][0]["label"]
    if problem == "missing":
        del task["choices"][1]["token"]
    if problem == "oversize":
        task["prompt"] = "가" * 20_000
    if problem == "embedded":
        task["choices"][0]["label"] = derive_token(10, "WEB-01")
    with pytest.raises(store.FoundryError):
        store.read_exercise(archive(task))


@pytest.mark.parametrize(
    "name", ["../WEB-01.zip", "WEB-01.zip:other", "x.zip", "WEB-02.zip", None]
)
def test_only_exact_registered_artifact_names(tmp_path, name):
    with pytest.raises(store.FoundryError):
        store.artifact_path(tmp_path, "WEB-01", name)


def test_hardlinked_or_invalid_artifacts_are_never_followed(tmp_path):
    source = tmp_path / "unrelated"
    source.write_bytes(archive(exercise()))
    path = tmp_path / "WEB-01.zip"
    os.link(source, path)
    with pytest.raises(store.FoundryError):
        store.read_file(path)
    assert path.read_bytes() == source.read_bytes()


def test_all_changed_files_restored_even_on_commit_failure(tmp_path):
    first, second = tmp_path / "WEB-01.zip", tmp_path / "WEB-02.zip"
    original, new = b"first archive", b"next archive"
    first.write_bytes(original)
    unrelated = tmp_path / "my-notes.txt"
    unrelated.write_bytes(b"before")
    plan = [
        store.Change(first, original, new),
        store.Change(second, None, new),
    ]
    with pytest.raises(RuntimeError, match="test commit failure"), store.publish(plan):
        assert first.read_bytes() == second.read_bytes() == new
        raise RuntimeError("test commit failure")
    assert first.read_bytes() == original
    assert not second.exists()
    assert unrelated.read_bytes() == b"before"
    assert set(tmp_path.iterdir()) == {first, unrelated}


def test_replacement_race_preserves_unrelated_edits(tmp_path):
    target = tmp_path / "WEB-01.zip"
    target.write_bytes(b"edited by learner")
    with (
        pytest.raises(store.FoundryError),
        store.publish([store.Change(target, b"previous", b"next")]),
    ):
        pytest.fail("replacement should stop before commit")
    assert target.read_bytes() == b"edited by learner"
