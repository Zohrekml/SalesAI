from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openai_api_key: str
    openai_base_url: str | None = None
    telegram_bot_token: str
    database_url: str
    redis_url: str = "redis://localhost:6379/0"
    public_base_url: str = "http://localhost:8000"
    chat_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    jwt_secret_key: str = "dev-secret-change-me"

    arvan_access_key: str = ""
    arvan_secret_key: str = ""
    arvan_bucket_name: str = "testimage"
    arvan_region: str = "ir-thr-at1"
    arvan_endpoint_url: str = "https://s3.ir-thr-at1.arvanstorage.ir"


settings = Settings()
