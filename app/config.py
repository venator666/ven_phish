from pathlib import Path
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8080
    BASE_URL: str = "http://localhost:8080"
    DASHBOARD_USER: str = "admin"
    DASHBOARD_PASS: str = "changeme"
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    WA_SERVICE_PATH: str = "./wa_service"
    CAPTURE_INTERVAL_MS: int = 3000
    DATA_DIR: str = "./data"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }

    def ensure_dirs(self) -> None:
        base = Path(self.DATA_DIR)
        for d in ["logs", "camshots"]:
            (base / d).mkdir(parents=True, exist_ok=True)

settings = Settings()
settings.ensure_dirs()
