from pydantic import Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Onde a página abre: http://localhost:8000.
    port: int = Field(8000, ge=1, le=65535)
    # A mesma DB_PORT é lida pelo docker-compose.yml.
    db_port: int = 5432
    # Se vier preenchida, vale por inteiro e a DB_PORT é ignorada.
    database_url: str = ""

    model_config = {"env_file": ".env", "env_ignore_empty": True}

    @model_validator(mode="after")
    def _build_database_url(self) -> "Settings":
        if not self.database_url:
            self.database_url = f"postgresql+psycopg://racing:racing@localhost:{self.db_port}/racing_line"
        return self


settings = Settings()
