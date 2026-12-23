from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "My API"
    log_level: str = "INFO"
    database_url: str = "sqlite:///app.db"
    secret_key: str                       # no default: the app does not start without it
    access_token_minutes: int = 15        # short: it cannot be taken back
    refresh_token_days: int = 7           # long: kept in the database, can be taken back
    upload_dir: str = "uploads"           # files from users go here, never into the code folders
    avatar_max_bytes: int = 1_000_000     # 1 MB
    login_attempts: int = 5               # failed logins per minute for one name from one address
    actions_per_minute: int = 30          # new actions per minute for one user


settings = Settings()
