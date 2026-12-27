"""Deterministic tokens for offline exercises. A public seed is not a login secret."""

import hashlib
import hmac

MAX_SEED = 2**31 - 1


def validate_seed(seed: int) -> int:
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise ValueError("시드는 0부터 2147483647 사이의 정수로 입력하세요.")
    return seed


def derive_token(seed: int, challenge_id: str) -> str:
    key = str(validate_seed(seed)).encode("ascii")
    digest = hmac.digest(key, challenge_id.encode("ascii"), "sha256")
    return "ctf{" + digest[:16].hex() + "}"


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def verify_token(token: str, expected_hash: str) -> bool:
    return hmac.compare_digest(token_hash(token), expected_hash)
