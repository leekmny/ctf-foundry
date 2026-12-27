"""Deterministic in-memory compiler. Only the deployment service writes artifacts."""

import hashlib
import hmac
import json
import random
import re
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from .content import investigation, practices, web
from .token_factory import derive_token, token_hash, validate_seed

CATALOG = Path(__file__).resolve().parents[2] / "challenges" / "catalog.json"
TRACKS = {"WEB": "WEB", "FOR": "FORENSICS", "REV": "REVERSING", "CRY": "CRYPTO"}
SOURCES = {"WEB": web, "FOR": investigation, "REV": investigation, "CRY": practices}


def catalog() -> list[dict]:
    raw = json.loads(CATALOG.read_text(encoding="utf-8"))
    expected = [f"{prefix}-{i:02}" for prefix in TRACKS for i in range(1, 6)]
    if not isinstance(raw, list) or len(raw) != len(expected):
        raise ValueError("카탈로그에는 실습 20개가 필요합니다.")
    for item, cid in zip(raw, expected, strict=True):
        prefix = cid[:3]
        if (
            not isinstance(item, dict)
            or item.get("id") != cid
            or item.get("track") != TRACKS[prefix]
            or item.get("artifact_filename") != cid + ".zip"
            or item.get("sandbox_route")
            != ("/sandbox/" + cid if prefix == "WEB" else None)
            or item.get("tier") not in ("INTRO", "INTERMEDIATE", "ADVANCED")
            or not all(
                isinstance(item.get(k), str) and item[k].strip()
                for k in ("title", "summary", "security_domain", "concept_guide")
            )
        ):
            raise ValueError("모듈 정보가 카탈로그 형식과 일치하지 않습니다.")
    return raw


def _pack(files):
    output = BytesIO()
    with ZipFile(output, "w", compression=ZIP_STORED) as archive:
        for name, body in sorted(files.items()):
            if (
                not re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,79}", name)
                or not 0 < len(body) <= 65536
            ):
                raise ValueError("모듈 파일의 이름과 크기를 확인하세요.")
            info = ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, body)
    return output.getvalue()


def _compile(seed, spec):
    cid = spec["id"]
    rng = random.Random(
        hashlib.sha256(f"exercise-v1:{cid}:{seed}".encode("ascii")).digest()
    )
    files, answer, others, prompt = SOURCES[cid[:3]].generate(cid, rng)
    if len(others) != 3 or len({answer, *others}) != 4 or not prompt.strip():
        raise ValueError("정답 하나와 서로 다른 선택지 네 개가 필요합니다.")
    token = derive_token(seed, cid)
    choices = [{"label": answer, "token": token}]
    for index, label in enumerate(others):
        receipt = hmac.digest(
            str(seed).encode("ascii"),
            f"practice:{cid}:{index}".encode("ascii"),
            "sha256",
        )[:16]
        choices.append({"label": label, "token": "ctf{" + receipt.hex() + "}"})
    rng.shuffle(choices)
    exercise = {"id": cid, "title": spec["title"], "prompt": prompt, "choices": choices}
    files["exercise.json"] = json.dumps(exercise, ensure_ascii=False, indent=2).encode(
        "utf-8"
    )
    files["guide.txt"] = (
        f"{cid}  |  {spec['title']}\n\n{prompt}\n\n{spec['concept_guide']}\n\n"
        "자료를 읽고 결과를 구하세요. exercise.json의 label 중 해당하는 결과를 찾은 다음, "
        "같은 행의 token을 포털에 제출하세요. 포털의 결과 선택으로도 제출할 수 있습니다. "
        "실습 자료는 합성 데이터입니다. 자료 안의 코드를 실행하지 마세요.\n"
    ).encode()
    return {**spec, "token_hash": token_hash(token), "content": _pack(files)}


def build_all(seed: int = 2026) -> list[dict]:
    validate_seed(seed)
    return [_compile(seed, spec) for spec in catalog()]
