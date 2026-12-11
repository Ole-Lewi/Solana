import logging
import os

from solana_ai.agent import SolanaAgent
from solana_ai import config
from solana_ai.config import load_providers
from solana_ai.llm import LLMClient
from solana_ai.permissions import PermissionGate
from solana_ai.tools import registry
from solana_ai.memory import MemoryStore
from solana_ai.voice import Voice

voice = Voice()

BRIEF_PROMPT = (
    "Give me my email brief: call triage_inbox, then read exactly the top 3 emails in one "
    "step (no more than 3), then summarise what needs my attention in at most 5 short lines. "
    "Say which ones look suspicious or automated."
)

def ask_yes_no(prompt: str) -> bool:
    print(f"\n[approval needed] {prompt}")
    return input(" Allow? [y/N]").strip().lower() in {"y", "yes"}

def main() -> None:
    level = logging.INFO if os.getenv("SOLANA_DEBUG") else logging.WARNING
    logging.basicConfig(level=level, format="[%(name)s] %(message)s")
    store = MemoryStore(config.memory_path())

    agent = SolanaAgent(
        llm=LLMClient(load_providers()),
        tools=registry,
        gate=PermissionGate(confirm=ask_yes_no),
        memory=store,
    )
    history: list[dict] = []
    print("Solana is ready. /reset clears the conversation, /memories lists notes, "
      "/forget removes them, /quit exits.")

    while True:
        try:
            text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text == "/quit":
            break
        if text == "/reset":
            history = []
            print("Conversation cleared.")
            continue
        if text == "/memories":
            notes = store.list_all()
            if not notes:
                print("No saved memories.")
            for m in notes:
                print(f"[{m.id}] {m.created} {m.text}")
            continue
        if text == "/voice":
            voice.speak_replies = not voice.speak_replies
            print("Spoken replies:", "on" if voice.speak_replies else "off")
            continue
        if text.startswith("/forget"):
            arg = text[len("/forget"):].strip()
            if arg == "all":
                if ask_yes_no(f"Delete ALL {len(store.list_all())} memories?"):
                    print(f"Deleted {store.clear()} memories.")
            elif arg.isdigit():
                print("Forgotten." if store.delete(int(arg)) else "No memory with that id.")
            else: 
                print("Usage: /forget <id> or /forget all")
            continue
        if text == "/brief":
            text = BRIEF_PROMPT #swapped in then handled like any normal message below
        if text == "/talk":
            try:
                heard = voice.listen()
            except KeyboardInterrupt:
                print("\nCancelled.")
                continue
            if not heard:
                continue
            print(f"you (voice)> {heard}")
            # Goes straight to the agent from here. It is never re-checked as a /command,
            # so a misheard "/forget all" won't delete shit.
            text = heard       
        try:
            reply, history = agent.run_turn(history, text)
        except KeyboardInterrupt:
            #Cancels this turn only. History is untouched, because run_turn never returned.
            print("\nsolana> Cancelled.")
            continue
        except RuntimeError as err:
            print (f"solana> I can't reach any model right now ({err}).")
            continue
        print(f"\nsolana> {reply}")
        if voice.speak_replies:
            voice.say(reply)