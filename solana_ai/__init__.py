import os
#tracing uploads every message(emails, file contents) to a third party, so it is OFF
#unless you explicitly opt in with SOLANA_TRACING=true
if os.getenv("SOLANA_TRACING", "").lower() != "true":
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGSMITH_TRACING_V2"] = "false"