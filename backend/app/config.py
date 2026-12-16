import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "docs" / "legal_docs"
MAX_UPLOAD = 12 * 1024 * 1024


@dataclass(frozen=True)
class Settings:
    database: Path
    endpoint: str
    model: str
    api_key: str = ""

    @classmethod
    def load(cls):
        with (ROOT / "settings.toml").open("rb") as file:
            llm = tomllib.load(file)["llm"]
        return cls(
            Path(os.getenv("LAW_MORPH_DB", ROOT / "data" / "library.sqlite3")),
            os.getenv("LAW_MORPH_LLM_URL", llm["endpoint"]).rstrip("/"),
            os.getenv("LAW_MORPH_MODEL", llm["model"]),
            os.getenv("LAW_MORPH_API_KEY", ""),
        )
