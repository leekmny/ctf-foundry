"""Validate registered files and deploy them without replacing the whole directory."""

import hashlib
import io
import json
import os
import re
import stat
import tempfile
import zipfile
import zlib
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .database import artifact_dir

MAX_ARTIFACT = 8 * 1024 * 1024
MAX_EXERCISE = 32 * 1024
IDS = frozenset(
    f"{prefix}-{n:02d}" for prefix in ("WEB", "FOR", "REV", "CRY") for n in range(1, 6)
)
TOKEN = re.compile(r"ctf\{[0-9a-f]{32}\}")


class FoundryError(ValueError):
    def __init__(
        self, message: str, code="INVALID_ARTIFACT", status=409, *, retry_after=None
    ):
        self.message = message
        self.code = code
        self.status = status
        self.retry_after = retry_after
        super().__init__(message)


def digest(data: bytes):
    return hashlib.sha256(data).hexdigest()


def root_directory(*, create=False):
    path = artifact_dir()
    for parent in (path, *path.parents):
        try:
            info = parent.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(info.st_mode) or _reparse(info):
            raise FoundryError("실습 파일 폴더는 링크가 아닌 로컬 디렉터리여야 합니다.")
    if create:
        path.mkdir(exist_ok=True, parents=True)
    return path


def _reparse(info):
    return getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT


def artifact_path(root: Path, challenge_id: str, filename: str) -> Path:
    if challenge_id not in IDS or filename != f"{challenge_id}.zip":
        raise FoundryError("등록된 실습 파일명을 확인하세요.")
    path = root / filename
    if path.is_symlink() or path.resolve().parent != root.resolve():
        raise FoundryError("실습 폴더 안의 일반 파일만 열 수 있습니다.")
    return path


def read_file(path: Path) -> bytes:
    try:
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or _reparse(info)
            or info.st_nlink != 1
            or not 0 < info.st_size <= MAX_ARTIFACT
        ):
            raise FoundryError("실습 파일 형식과 크기를 확인하세요.")
        flags = (
            os.O_RDONLY
            | getattr(os, "O_NOFOLLOW", 0)
            | getattr(os, "O_BINARY", 0)
            | getattr(os, "O_NONBLOCK", 0)
        )
        with os.fdopen(os.open(path, flags), "rb") as source:
            if not os.path.samestat(info, os.fstat(source.fileno())):
                raise FoundryError("확인 중 실습 파일이 변경되었습니다.")
            data = source.read(MAX_ARTIFACT + 1)
        if len(data) != info.st_size:
            raise FoundryError("확인 중 실습 파일이 변경되었습니다.")
        return data
    except FileNotFoundError as exc:
        raise FoundryError(
            "실습 파일이 없습니다. 현재 시드로 다시 빌드하세요.",
            "ARTIFACT_MISSING",
            404,
        ) from exc


def read_exercise(data: bytes) -> dict:
    """Read one bounded JSON member in memory. Never extract any archive path."""
    try:
        if not 0 < len(data) <= MAX_ARTIFACT:
            raise ValueError
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members = [
                entry
                for entry in archive.infolist()
                if entry.filename == "exercise.json"
            ]
            if len(members) != 1 or not 0 < members[0].file_size < MAX_EXERCISE:
                raise ValueError
            with archive.open(members[0]) as member:
                raw = member.read(MAX_EXERCISE)
        if len(raw) >= MAX_EXERCISE:
            raise ValueError
        item = json.loads(raw.decode("utf-8"))
        prompt, choices = item["prompt"], item["choices"]
        if not isinstance(prompt, str) or not prompt.strip() or TOKEN.search(prompt):
            raise ValueError
        if not isinstance(choices, list) or len(choices) != 4:
            raise ValueError
        labels, tokens = set(), set()
        for option in choices:
            label, token = option["label"], option["token"]
            if (
                not isinstance(label, str)
                or not label.strip()
                or len(label) > 512
                or TOKEN.search(label)
                or not isinstance(token, str)
                or not TOKEN.fullmatch(token)
            ):
                raise ValueError
            labels.add(label)
            tokens.add(token)
        if len(tokens) != len(labels) or len(labels) != 4:
            raise ValueError
        json.dumps(item, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return {"prompt": prompt, "choices": choices}
    except (
        ValueError,
        TypeError,
        KeyError,
        EOFError,
        RuntimeError,
        zlib.error,
        zipfile.BadZipFile,
    ) as exc:
        raise FoundryError("실습 문제의 형식이나 무결성을 확인하세요.") from exc


def public_exercise(exercise: dict) -> dict:
    return {
        "prompt": exercise["prompt"],
        "choices": [{"label": choice["label"]} for choice in exercise["choices"]],
    }


@dataclass(frozen=True)
class Change:
    path: Path
    previous: bytes | None
    content: bytes


def _install(path: Path, content: bytes, previous: bytes | None):
    """Stage on the destination filesystem. New names are created exclusively."""
    with tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".build-", delete=False
    ) as temp:
        staged = Path(temp.name)
        try:
            temp.write(content)
            temp.flush()
            os.fsync(temp.fileno())
        except BaseException:
            temp.close()
            staged.unlink(missing_ok=True)
            raise
    try:
        if previous is None:
            os.link(staged, path)
        elif read_file(path) == previous:
            os.replace(staged, path)
        else:
            raise FoundryError("변경된 파일을 보존했습니다.", "ARTIFACT_CONFLICT")
    finally:
        staged.unlink(missing_ok=True)


@contextmanager
def publish(changes: list[Change]):
    """The caller holds the SQLite writer lock through both installation and commit."""
    applied = []
    try:
        for change in changes:
            _install(change.path, change.content, change.previous)
            applied.append(change)
        yield
    except BaseException:
        failed = False
        for change in reversed(applied):
            try:
                if change.previous is None:
                    if read_file(change.path) != change.content:
                        raise FoundryError("파일이 변경되었습니다.")
                    change.path.unlink()
                else:
                    _install(change.path, change.previous, change.content)
            except (OSError, FoundryError):
                failed = True
        if failed:
            raise FoundryError(
                "일부 파일을 복원하지 못했습니다. 무결성을 점검하세요.",
                "RESTORE_FAILED",
                503,
            )
        raise
