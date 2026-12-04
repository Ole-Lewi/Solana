import threading
from typing import Any, Callable

def call_with_timeout(fn: Callable[..., Any], kwargs: dict[str, Any], seconds: float) -> Any:
    """Run fn(**kwargs). Raise TimeoutError if it takes longer than 'seconds'."""
    box: dict[str, Any] = {}

    def runner() -> None:
        try:
            box["value"] = fn(**kwargs)
        except BaseException as err:
            box["error"] = err

        #deamon=True: a struck thread (like a hung DNS lookup) must not keep Python alive
        #when you quit. A stuck thread cannot be killed; you simply stop waiting for it.
        thread = threading.Thread(target=runner, daemon=True)
        thread.start()
        thread.join(seconds)
        if thread.is_alive():
            raise TimeoutError(f"no answer after {seconds:.0f}s")
        if "error" in box:
            raise box["error"]
        return box["value"]