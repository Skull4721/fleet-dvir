import os
from dataclasses import dataclass, field


def _list(value: str) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()]


@dataclass(frozen=True)
class Settings:
    database_url: str = field(
        default_factory=lambda: os.environ.get(
            "DATABASE_URL", "postgresql+psycopg://dvir:dvir@localhost:5432/dvir"
        )
    )
    jwt_secret: str = field(default_factory=lambda: os.environ.get("JWT_SECRET", ""))
    token_minutes: int = field(default_factory=lambda: int(os.environ.get("TOKEN_MINUTES", "480")))
    password_iterations: int = field(
        default_factory=lambda: int(os.environ.get("PASSWORD_ITERATIONS", "600000"))
    )
    cors_origins: list[str] = field(
        default_factory=lambda: _list(os.environ.get("CORS_ORIGINS", "http://localhost:5173"))
    )

    def __post_init__(self) -> None:
        if len(self.jwt_secret) < 32:
            raise RuntimeError(
                "JWT_SECRET must be set to a random string of at least 32 characters "
                "(e.g. `python -c \"import secrets; print(secrets.token_urlsafe(48))\"`)."
            )


settings = Settings()
