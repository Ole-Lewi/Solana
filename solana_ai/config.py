import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class ProviderConfig:
    name: str
    base_url: str
    model: str
    api_key: str = field(repr=False)

def _read_provider(prefix: str, name: str) -> ProviderConfig | None:
    base_url = os.getenv(f"{prefix}_BASE_URL")
    model = os.getenv(f"{prefix}_MODEL")
    if not base_url or not model:
        return None
    api_key = os.getenv(f"{prefix}_API_KEY") or "none"
    return ProviderConfig(name, base_url, model, api_key)

def load_providers() -> list[ProviderConfig]:
    found = [
        _read_provider("PRIMARY", "primary"),
        _read_provider("FALLBACK", "fallback"),
    ]
    providers = [p for p in found if p is not None]
    if not providers:
        raise RuntimeError("No LLM provider configures. Check your .env file.")
    return providers

def allowed_roots() -> list[Path]:
    raw = os.getenv("SOLANA_ALLOWED_ROOTS")
    if raw:
        return [Path(r).expanduser().resolve() for r in raw.split(os.pathsep) if r.strip()]
    return [Path.home().resolve() / "Documents"]

def notes_dir() -> Path:
    raw = os.getenv("SOLANA_NOTES_DIR")
    return Path(raw).expanduser() if raw else Path.home() / "SolanaNotes"

def gmail_credentials() -> tuple[str, str]:
    address = os.getenv("GMAIL_ADDRESS")
    password = os.getenv("GMAIL_APP_PASSWORD")
    if not address or not password:
        raise RuntimeError("Gmail is not configured. Set GMAIL_ADDRESS and GMAIL_APP_PASSWORD in .env.")
    return address, password

def vip_senders() -> set[str]:
    #Comma-separated full addresses or whole domains (starting with @), e.g
    #SOLANA_VIP_SENDERS=boss@work.com, @school.edu
    raw = os.getenv("SOLANA_VIP_SENDERS", "")
    return {item.strip().lower() for item  in raw.split(",") if item.strip()}
    
def memory_path() -> Path:
    #Outside the repo on purpose: private data must never be commited to git.
    raw = os.getenv("SOLANA_MEMORY_PATH")
    return Path(raw).expanduser() if raw else Path.home() / ".solana" / "memory.db"

def whisper_model() -> str:
    # "tiny" is lighter and faster; "base" is more accurate. Switch via .env if your laptop struggles.
    return os.getenv("SOLANA_WHISPER_MODEL", "base")

def voice_language() -> str | None:
    lang = os.getenv("SOLANA_VOICE_LANG", "en")
    return None if lang.lower() == "auto" else lang # None lets Whisper detect the language

def voice_vad() -> bool:
    # "0" turns off the speech detector (vad_filter). Useful when it drops quiet speech.
    return os.getenv("SOLANA_VOICE_VAD", "1") != "0"