"""Build deterministic synthetic evidence. Solvers see only the supplied evidence bytes."""

import csv
import io
import random
import re
import struct
import zipfile
import zlib

LIMIT = 65_536


def check(condition):
    if not condition:
        raise ValueError("실습 자료의 형식이나 항목 수를 확인하세요.")


def unique(items):
    candidates = list(items)
    check(len(candidates) == 1)
    return candidates[0]


def csv_bytes(header, records):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(records)
    return out.getvalue().encode("ascii")


def read_csv(data, header, count):
    reader = csv.reader(io.StringIO(data.decode("ascii")), strict=True)
    check(next(reader, None) == list(header))
    records = []
    for row in reader:
        check(len(records) < count and len(row) == len(header))
        check(all(0 < len(value) <= 48 for value in row))
        records.append(row)
    check(len(records) == count)
    return records


def labels(rng, prefix):
    return [f"{prefix}-{n}" for n in rng.sample(range(1000, 9999), 4)]


def _lesson(challenge_id):
    if not isinstance(challenge_id, str) or not re.fullmatch(
        r"(FOR|REV)-0[1-5]", challenge_id
    ):
        raise ValueError("등록되지 않은 실습입니다.")
    if challenge_id.startswith("FOR"):
        from .forensics import LESSONS
    else:
        from .logic import LESSONS
    return LESSONS[challenge_id]


def generate(
    challenge_id: str, rng: random.Random
) -> tuple[dict[str, bytes], str, list[str], str]:
    build, _ = _lesson(challenge_id)
    files, answer, options, question, notes = build(rng)
    check(len(set(options)) == len(options) == 4 and answer in options)
    check(all(re.fullmatch(r"[A-Z0-9-]{1,20}", option) for option in options))
    instructions = "\n\n".join([f"{challenge_id}  |  실습 기록", question, *notes])
    files["field_notes.txt"] = (instructions + "\n").encode("utf-8")
    check(all(0 < len(data) <= LIMIT for data in files.values()))
    return files, answer, [value for value in options if value != answer], question


def solve(challenge_id: str, files: dict[str, bytes]) -> str:
    """Read only bounded inputs. No seed, file extraction, program loader or host commands."""
    _, analyze = _lesson(challenge_id)
    check(isinstance(files, dict))
    try:
        return analyze(
            {
                name: content
                for name, content in files.items()
                if isinstance(content, bytes) and 0 < len(content) <= LIMIT
            }
        )
    except (
        KeyError,
        ValueError,
        IndexError,
        struct.error,
        csv.Error,
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        EOFError,
        zlib.error,
        OverflowError,
        NotImplementedError,
    ) as exc:
        raise ValueError(
            "실습 자료가 누락되었거나 구조 또는 무결성 검사를 통과하지 못했습니다."
        ) from exc
