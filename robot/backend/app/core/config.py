from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Global AI Trading Core"
    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://trading:trading_dev_only@localhost:5432/trading"
    cors_origins: str = "http://localhost:3000"
    default_exchange: str = "binance"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


settings = Settings()
