import json
from dataclasses import dataclass
from typing import Any, Callable

from solana_ai.registry import Risk, Tool

MAX_SHOWN_CHARS = 2000
DENIED_MESSAGE = "The user denied this action. Do not retry it; tell the user it was not done."

def wrap_untrusted(text: str, source: str) -> str:
    safe = text.replace("</untrusted_content>", "[/untrusted_content]")
    return f'<untrusted_content source="{source}">\{safe}\n</untrusted_content>'

@dataclass(frozen=True)
class Decision:
    kind: str           # "allow", "ask" or "deny"
    prompt: str = ""    # what to show the human (for "ask")
    reason: str = ""    # why it was refused (for "deny")

@dataclass
class PermissionGate:
    confirm: Callable[[str], bool]
    tainted: bool =False

    def reset_turn(self) -> None:
        self.tainted = False

    def record_result(self, tool: Tool) -> None:
        if tool.untrusted_output:
            self.tainted = True

    def check(self, tool: Tool, args: dict[str, Any], tainted: bool | None = None) -> Decision:
        """Decide only; never prompts. The agent graph pauses and asks a human itself.
        'tainted' lets the caller say what the taint WILL be when this call runs."""
        tainted = self.tainted if tainted is None else tainted
        needs_approval = tool.risk is not Risk.AUTO or (tool.confirm_if_tainted and tainted)
        if not needs_approval:
            return Decision("allow")
        shown = json.dumps(args, ensure_ascii=False)
        if len(shown) > MAX_SHOWN_CHARS:
            #Hidden text could be exactly the harmful part, so refuse instead of truncating.
            return Decision("deny", reason="These arguments are too long to review safely. Ask for a shorter version.")
        prompt = f"Solana wants to run {tool.name} with {shown}"
        if tainted:
            prompt += "\n WARNING: outside content was read this turn. Approve only if YOU asked for this."
        return Decision("ask", prompt=prompt)

    def authorize(self, tool: Tool, args: dict[str, Any]) -> tuple[bool, str]:
        """The old blocking behaviour, kept so existing code and tests still work."""
        decision = self.check(tool, args)
        if decision.kind == "allow":
            return True, ""
        if decision.kind == "deny":
            return False, decision.reason
        if self.confirm(decision.prompt):
            return True, ""
        return False, DENIED_MESSAGE