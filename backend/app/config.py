import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Config:
    data_dir: Path = ROOT / "local-data"
    port: int = 8000
    env: str = "local"
    frontend: Path = ROOT / "frontend" / "dist"

    def __post_init__(self):
        if not 1 <= self.port <= 65535 or self.env not in {"local", "test"}:
            raise ValueError("Invalid local configuration")
        if self.env == "test" and self.data_dir.resolve() == (ROOT / "local-data").resolve():
            raise ValueError("Tests require an isolated directory")

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def db(self) -> Path:
        return self.data_dir / "app.db"

    @classmethod
    def from_env(cls):
        if os.getenv("HOST", "127.0.0.1") != "127.0.0.1":
            raise ValueError("Only 127.0.0.1 is allowed")
        for key in ("EXTERNAL_INTEGRATIONS_ENABLED", "PAID_CALLS_ENABLED", "PUBLISH_ENABLED"):
            if os.getenv(key, "false").lower() != "false":
                raise ValueError(f"{key} must be false in Phase 1")
        if os.getenv("AI_PROVIDER", "mock") not in {"mock", "template"}:
            raise ValueError("Only offline providers allowed")
        if os.getenv("TIMEZONE", "Asia/Tokyo") != "Asia/Tokyo":
            raise ValueError("Unsupported timezone")
        if os.getenv("MONTHLY_BUDGET_JPY", "0") != "0":
            raise ValueError("Phase 1 environment budget must be zero")
        if os.getenv("DATABASE_URL"):
            raise ValueError("Configure DATA_DIR, not a remote DATABASE_URL")
        return cls(Path(os.getenv("DATA_DIR", str(ROOT / "local-data"))).resolve(),
                   int(os.getenv("PORT", "8000")), os.getenv("APP_ENV", "local"))
