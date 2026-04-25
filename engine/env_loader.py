"""
Tiny .env loader to avoid hard dependency on python-dotenv.
"""

import os
from pathlib import Path


def load_local_env(start_path: str):
    current = Path(start_path).resolve()
    cwd = Path.cwd().resolve()
    candidate_paths = []

    def add_candidate(path: Path):
        if path not in candidate_paths:
            candidate_paths.append(path)

    for base in [current, *current.parents, cwd, *cwd.parents]:
        add_candidate(base / ".env")
        add_candidate(base / ".venv" / ".env")

    virtual_env = os.getenv("VIRTUAL_ENV", "").strip()
    if virtual_env:
        venv_path = Path(virtual_env).resolve()
        add_candidate(venv_path / ".env")

    for env_path in candidate_paths:
        if not env_path.exists():
            continue

        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
        return str(env_path)

    return ""
