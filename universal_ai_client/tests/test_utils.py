"""Tests for utils.normalize_error and retry behavior"""
import asyncio
import pytest
from universal_ai_client.universal_ai_client.utils import normalize_error, RetryError, retry_with_backoff


def test_normalize_error_simple():
    try:
        raise ValueError("bad")
    except Exception as e:
        ne = normalize_error(e)
        assert ne["type"] == "ValueError"
        assert "bad" in ne["message"]
        assert ne["transient"] in (True, False)


@pytest.mark.asyncio
async def test_retry_with_backoff_eventual_success():
    calls = {"n": 0}

    async def flaky():
        calls["n"] += 1
        if calls["n"] < 2:
            raise Exception("fail")
        return "ok"

    res = await retry_with_backoff(flaky, retries=3, initial_delay=0.01, max_delay=0.02)
    assert res == "ok"


@pytest.mark.asyncio
async def test_retry_with_backoff_failure():
    async def always_fail():
        raise Exception("nope")

    with pytest.raises(RetryError):
        await retry_with_backoff(always_fail, retries=2, initial_delay=0.01, max_delay=0.02)
