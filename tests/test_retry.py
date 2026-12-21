import pytest

from bolbot.engine.retry import RetryPolicy


def test_backoff_is_two_four_eight() -> None:
    policy = RetryPolicy(max_attempts=5)
    assert [policy.delay_after(attempt) for attempt in (1, 2, 3)] == [2, 4, 8]


def test_backoff_is_capped() -> None:
    assert RetryPolicy(max_attempts=20, max_delay=30).delay_after(12) == 30


def test_attempts_are_limited() -> None:
    policy = RetryPolicy(max_attempts=3)
    assert [policy.allows_retry(attempt) for attempt in (1, 2, 3)] == [
        True,
        True,
        False,
    ]


def test_nonsense_is_refused() -> None:
    with pytest.raises(ValueError, match="max_attempts"):
        RetryPolicy(max_attempts=0)
    with pytest.raises(ValueError, match="counted from 1"):
        RetryPolicy(max_attempts=1).delay_after(0)
