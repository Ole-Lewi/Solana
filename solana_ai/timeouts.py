import threading
from typing import Any, Callable


def call_with_timeout(fn: Callable[..., Any], kwargs: dict[str, Any], seconds: float) -> Any:
    """Run fn(**kwargs). Raise TimeoutError if it takes longer than `seconds`."""
    box: dict[str, Any] = {}

    def runner() -> None:
        try:
            box["value"] = fn(**kwargs)
        except BaseException as err:  # re-raised below, in the caller's thread
            box["error"] = err

    # daemon=True: a stuck thread (a hung DNS lookup, say) must not keep Python alive.
    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join(seconds)

    # IMPORTANT: everything below sits at the same indentation as "thread = ...",
    # directly inside call_with_timeout. If it is indented more, it ends up inside
    # runner() and the function silently returns None.
    if thread.is_alive():
        raise TimeoutError(f"no answer after {seconds:.0f}s")
    if "error" in box:
        raise box["error"]
    return box["value"]