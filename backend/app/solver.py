"""Reference solutions inspect inert evidence. No seed or answer database is needed."""

import json
import re
import struct
import zipfile
import zlib
from io import BytesIO

from .content import investigation, practices, web

SOURCES = {"WEB": web, "FOR": investigation, "REV": investigation, "CRY": practices}


def _members(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 1024 * 1024:
        raise ValueError("실습 자료 크기를 확인하세요.")
    result = {}
    with zipfile.ZipFile(BytesIO(raw)) as bundle:
        entries = bundle.infolist()
        if not 3 <= len(entries) <= 12:
            raise ValueError
        for item in entries:
            name = item.filename
            if (
                not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,79}", name)
                or item.orig_filename != name
                or name in result
                or not 0 < item.file_size <= 65536
                or item.compress_type != zipfile.ZIP_STORED
                or item.flag_bits & 1
            ):
                raise ValueError
            with bundle.open(item) as stream:
                content = stream.read(65537)
            if len(content) != item.file_size:
                raise ValueError
            result[name] = content
    return result


def solve_package(raw: bytes, expected_id: str | None = None) -> dict:
    try:
        files = _members(raw)
        problem = json.loads(files.pop("exercise.json").decode("utf-8"))
        files.pop("guide.txt")
        cid = problem["id"]
        if not re.fullmatch("(WEB|FOR|REV|CRY)-0[1-5]", cid) or (
            expected_id and cid != expected_id
        ):
            raise ValueError
        answer = SOURCES[cid[:3]].solve(cid, files)
        choices = problem["choices"]
        if not isinstance(choices, list) or len(choices) != 4:
            raise ValueError
        labels = {}
        for entry in choices:
            label, token = entry["label"], entry["token"]
            if (
                not isinstance(label, str)
                or not label.isprintable()
                or not 0 < len(label) <= 512
                or not re.fullmatch(r"ctf\{[0-9a-f]{32}\}", token)
            ):
                raise ValueError
            labels[label] = token
        if len(labels) != 4 or len(set(labels.values())) != 4:
            raise ValueError
        return {"id": cid, "label": answer, "token": labels[answer]}
    except (
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        ValueError,
        RecursionError,
        RuntimeError,
        OverflowError,
        EOFError,
        zipfile.BadZipFile,
        zlib.error,
        struct.error,
    ) as exc:
        raise ValueError("문제 형식이나 분석 자료를 확인하세요.") from exc
