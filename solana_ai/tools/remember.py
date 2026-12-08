from solana_ai import config
from solana_ai.memory import MemoryStore
from solana_ai.registry import Risk, registry

def get_store() -> MemoryStore:
    #read the path at call time, so tests can point it at a temporary database.
    return MemoryStore(config.memory_path())

#CONFIRM: every save shows you the exact text first. memory shapes every future
#conversation, so it is never saved silently.
@registry.register(risk=Risk.CONFIRM)
def remember(text: str) -> str:
    """Save one short fact about the user to long-term memory. Use ONLY when the user explicitly asks you to remember something. text is the fact, written as a short sentence."""
    return get_store().add(text)