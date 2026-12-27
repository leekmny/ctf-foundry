"""Interoperability tests for the documented deterministic exercise format."""

import hashlib
import hmac
from unittest.mock import patch

import pytest

from app.token_factory import derive_token, token_hash, verify_token


def test_format_and_known_algorithm():
    value = derive_token(2026, "WEB-01")
    expected = hmac.digest(b"2026", b"WEB-01", "sha256")[:16].hex()
    assert value == "ctf{" + expected + "}"
    assert token_hash(value) == hashlib.sha256(value.encode("utf-8")).hexdigest()
    assert derive_token(2026, "WEB-01") == value
    assert derive_token(2027, "WEB-01") != value
    assert derive_token(2026, "WEB-02") != value


def test_verification_compares_two_fixed_size_digests():
    token = derive_token(0, "FOR-01")
    expected = token_hash(token)
    with patch(
        "app.token_factory.hmac.compare_digest", wraps=hmac.compare_digest
    ) as compare:
        assert verify_token(token, expected)
        assert not verify_token("다른 입력", expected)
        assert compare.call_count == 2
        for call in compare.call_args_list:
            assert len(call.args[0]) == len(call.args[1]) == 64
            assert token not in call.args


@pytest.mark.parametrize("seed", [True, -1, 2**31, 1.5, "2026", None])
def test_invalid_seed_types(seed):
    with pytest.raises(ValueError):
        derive_token(seed, "WEB-01")
