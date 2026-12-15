"""Per-user provider credentials, separate from shared call and archive data."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

VARIABLES = {"OpenRouter": "OPENROUTER_API_KEY", "AssemblyAI": "ASSEMBLYAI_API_KEY", "Deepgram": "DEEPGRAM_API_KEY"}


def key_file(provider):
    return Path.home() / ".belfort" / "credentials" / VARIABLES[provider]


def get(provider):
    try:
        return key_file(provider).read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return os.getenv(VARIABLES[provider], "").strip()


def save(provider, value):
    if not isinstance(value, str) or not 1 <= len(value) <= 512 or any(not 33 <= ord(c) <= 126 for c in value):
        raise ValueError("Enter a key without spaces or line breaks.")
    path = key_file(provider)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = NamedTemporaryFile(dir=path.parent, delete=False)
    try:
        with temp:
            temp.write(value.encode("ascii"))
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)
