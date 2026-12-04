import time
import pytest

from solana_ai.timeouts import call_with_timeout

def test_returns_the_value():
    assert call_with_timeout(lambda x: x * 2, {"x": 4}, 2) == 8

def test_reraises_errors_from_the_function():
    def boom():
        raise ValueError("bad")
    with pytest.raises(ValueError):
        call_with_timeout(boom, {}, 2)

def test_times_out_on_a_stuck_call():
    #The sleeping thread is abandoned; the caller gets control back after 0.2s.
    with pytest.raises(TimeoutError):
        call_with_timeout(lambda: time.sleep(5), {}, 0.2)