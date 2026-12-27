"""Implementation review exercises. Students check published policy and test vectors."""

import hmac
import json
import re

PROMPTS = {
    "CRY-01": "동일한 키를 쓰는 여러 작업자가 동시에 요청을 보냅니다. 키별 논스 발급 기록을 영구 보관하고 한 번에 한 번호만 예약하며, 저장소 오류 시 작업을 중단하는 배포안을 고르세요.",
    "CRY-02": "파일 저장 서비스의 승인 프로필은 AES-GCM 또는 ChaCha20-Poly1305입니다. 관리되는 AEAD 인터페이스를 사용하고 인증 태그를 확인한 뒤에만 내용을 전달하는 항목을 찾으세요.",
    "CRY-03": "이번 세션 정책은 OS 보안 난수로 생성한 32바이트 이상의 세션 전용 토큰을 요구합니다. 운영용 표준 API를 사용하고 모든 조건을 만족하는 발급 기록을 찾으세요.",
    "CRY-04": "교육기관의 서명 정책은 표준 제공자가 생성한 서명 전용 3072비트 이상 RSA 키, PSS, SHA-256입니다. 등록 요청 중 이 기관의 모든 조건과 일치하는 항목을 고르세요.",
    "CRY-05": "공개 테스트 벡터의 sample_key_hex와 message_hex를 각각 바이트로 읽습니다. 표준 HMAC-SHA256으로 결과를 계산해 상수시간 비교했을 때 일치하는 테스트 기록을 고르세요.",
}


# Each document states its local acceptance rule in full. No real key material
# or credentials are involved. Randomness here makes reproducible fixtures only.
def _records(cid, rng):
    if cid == "CRY-01":
        base = {
            "scope": "per-key",
            "store": "durable",
            "reservation": "atomic",
            "on_error": "stop",
        }
        return {}, [
            base,
            dict(base, store="volatile"),
            dict(base, scope="per-worker"),
            dict(base, reservation="unconfirmed"),
        ]
    if cid == "CRY-02":
        base = {
            "interface": "AEAD",
            "provider": "managed",
            "profile": rng.choice(["AES-GCM", "ChaCha20-Poly1305"]),
            "release": "after-tag-check",
        }
        return {}, [
            base,
            dict(base, interface="checksum"),
            dict(base, provider="unregistered"),
            dict(base, release="manual-review"),
        ]
    if cid == "CRY-03":
        base = {
            "purpose": "session",
            "source": "os",
            "api": rng.choice(["secrets.token_bytes", "os.urandom"]),
            "bytes": rng.choice([32, 48, 64]),
        }
        return {}, [
            base,
            dict(base, bytes=16),
            dict(base, purpose="test"),
            dict(base, source="fixture", api="test-vector"),
        ]
    if cid == "CRY-04":
        base = {
            "provider": "standard",
            "purpose": "signature",
            "key": "RSA",
            "bits": rng.choice([3072, 4096]),
            "padding": "PSS",
            "hash": "SHA-256",
        }
        return {}, [
            base,
            dict(base, purpose="encryption", padding="OAEP"),
            dict(base, hash="SHA-384"),
            dict(base, provider="pending-review"),
        ]
    if cid == "CRY-05":
        key = rng.randbytes(32)
        messages = [rng.randbytes(24) for _ in range(4)]
        data = {
            "sample_key_hex": key.hex(),
            "message_hex": messages[0].hex(),
            "note": "상호운용 시험용 공개 예시입니다. 운영 환경에 사용하지 마세요.",
        }
        return data, [
            {"tag_hex": hmac.digest(key, m, "sha256").hex()} for m in messages
        ]
    raise ValueError("지원하지 않는 설정 검토입니다.")


def _matches(cid, data, row):
    if cid == "CRY-01":
        return (
            row["scope"] == "per-key"
            and row["store"] == "durable"
            and row["reservation"] == "atomic"
            and row["on_error"] == "stop"
        )
    if cid == "CRY-02":
        return (
            row["interface"] == "AEAD"
            and row["provider"] == "managed"
            and row["profile"] in ("AES-GCM", "ChaCha20-Poly1305")
            and row["release"] == "after-tag-check"
        )
    if cid == "CRY-03":
        return (
            row["purpose"] == "session"
            and row["source"] == "os"
            and row["api"] in ("secrets.token_bytes", "os.urandom")
            and type(row["bytes"]) is int
            and row["bytes"] >= 32
        )
    if cid == "CRY-04":
        return (
            row["provider"] == "standard"
            and row["purpose"] == "signature"
            and row["key"] == "RSA"
            and type(row["bits"]) is int
            and row["bits"] >= 3072
            and row["padding"] == "PSS"
            and row["hash"] == "SHA-256"
        )
    if cid == "CRY-05":
        key = bytes.fromhex(data["sample_key_hex"])
        message = bytes.fromhex(data["message_hex"])
        return hmac.compare_digest(
            hmac.digest(key, message, "sha256"), bytes.fromhex(row["tag_hex"])
        )
    raise ValueError("지원하지 않는 정책입니다.")


def generate(cid, rng):
    data, rows = _records(cid, rng)
    codes = [f"LAB-{n:04}" for n in rng.sample(range(1000, 10000), 4)]
    data["records"] = [
        dict(row, code=code) for row, code in zip(rows, codes, strict=True)
    ]
    rng.shuffle(data["records"])
    notes = (
        "검토 지침\n\n" + PROMPTS[cid] + "\n\n검토할 파일은 records.json입니다. "
        "모든 조건을 충족하는 한 행의 code를 사용하세요. 공개된 모의 기록만 포함합니다.\n"
    )
    return (
        {
            "records.json": json.dumps(data, ensure_ascii=False, indent=2).encode(
                "utf-8"
            ),
            "field_notes.txt": notes.encode("utf-8"),
        },
        codes[0],
        codes[1:],
        PROMPTS[cid],
    )


def solve(cid, files):
    data = json.loads(files["records.json"].decode("utf-8"))
    if not isinstance(data["records"], list) or len(data["records"]) != 4:
        raise ValueError("검토할 레코드가 누락됐습니다.")
    matches = [row["code"] for row in data["records"] if _matches(cid, data, row)]
    if len(matches) != 1 or not re.fullmatch(r"LAB-[0-9]{4}", matches[0]):
        raise ValueError("정책과 일치하는 한 건을 확인하세요.")
    return matches[0]
