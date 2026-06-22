from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file="../.env")

    api_key: str
    model_id: str
    base_url: str
    dashscope_api_key: str


settings = Settings()
