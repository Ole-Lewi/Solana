import json
from dataclasses import dataclass
from typing import Any, Callable

from solana_ai.registry import Risk, Tool

MAX_SHOWN_CHARS = 2000

def wrap_untrusted(text: str, source: str) -> str:
    safe = text.replace("</untrusted_content>", "[/untrusted_content]")
    return f'<untrusted_content source="{source}">\{safe}\n</untrusted_content>'

@dataclass
class PermissionGate:
    confirm: Callable[[str], bool]
    tainted: bool =False

    def reset_turn(self) -> None:
        self.tainted = False

    def record_result(self, tool: Tool) -> None:
        if tool.untrusted_output:
            self.tainted = True

    def authorize(self, tool: Tool, args: dict[str, Any]) -> tuple[bool, str]:
        needs_approval = tool.risk is not Risk.AUTO or (tool.confirm_if_tainted and self.tainted)
        if not needs_approval:
            return True, ""
        shown = json.dumps(args, ensure_ascii=False)
        if len(shown) > MAX_SHOWN_CHARS:
            #Hidden text could be exactly the harmful part, so refuse instead of truncating.
            return False, "These arguments are too long to review safety. Ask for a shorter version."
        prompt = f"Solana wants to run {tool.name} with {shown}"
        if self.tainted:
            prompt += "\n WARNING: outside content was read this turn. Approve only if YOU asked for this."
        if self.confirm(prompt):
            return True, ""
        return False, "the user denied this action. Do not retry it; tell the user it was not done."