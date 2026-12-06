from langgraph.errors import GraphRecursionError

from solana_ai.agent import SolanaAgent
from solana_ai.config import load_providers
from solana_ai.llm import LLMClient
from solana_ai.permissions import PermissionGate
from solana_ai.tools import registry

PROMPT = (
    "Give me my email brief: call triage_inbox, read the top 5 emails, then summarise what"
    "needs my attention in at most 7 short sentences."
)
agent = SolanaAgent(LLMClient(load_providers()), registry, PermissionGate(confirm=lambda _: False))

try:
    # stream_mode="updates" yields what each node produced, one step at a time.
    for update in agent.graph.stream(
        {"messages": [{"role": "user", "content": PROMPT}]},
        {"recursion_limit": 17},
        stream_mode="updates",
    ):
        for node, data in update.items():
            for m in data["messages"]:
                if m["role"] == "assistant" and m.get("tool_calls"):
                    print(node, "ASKS:", [(c["function"]["name"], c["function"]["arguments"]) for c in m["tool_calls"]])
                elif m["role"] == "tool":
                    print(node, "RESULT:", m["content"][:90].replace("\n", " "))
                else:
                    print(node, "SAYS:", m["content"][:150].replace("\n", " "))
except GraphRecursionError:
    print("--- hit the round limit ---")