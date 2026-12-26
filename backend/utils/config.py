"""应用配置 - 使用 pydantic-settings 统一管理"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # LLM
    LLM_API_URL: str = ""
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_TEMPERATURE: float = 0.3
    LLM_MAX_TOKENS: int = 4096
    LLM_MAX_WORKERS: int = 8
    # v1 新增：token-bucket 限流（2026-07-25）
    # RPM=0 或 TPM=0 → 禁用限流
    LLM_RPM_LIMIT: int = 60        # 每分钟请求数（默认 60 = 1 req/sec）
    LLM_TPM_LIMIT: int = 100000    # 每分钟 token 数（默认 100K = 1667 tokens/sec）

    # 数据库（MySQL）
    DB_HOST: str = "192.168.3.21"
    DB_PORT: int = 3306
    DB_USER: str = "business_diagnose_user"
    DB_PASSWORD: str = "business_diagnose_pwd"
    DB_NAME: str = "business_diagnose_v3"

    # 应用
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8080
    DEBUG: bool = False

    # JWT
    JWT_SECRET: str = "change-me-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_HOURS: int = 24

    # HMAC 审计
    AUDIT_HMAC_KEY: str = "change-me-audit"

    # CORS（局域网访问：默认允许 localhost + 127.0.0.1 常用端口）
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:8000,http://127.0.0.1:8000"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def llm_available(self) -> bool:
        return bool(self.LLM_API_KEY and self.LLM_API_URL)

    @property
    def db_url(self) -> str:
        """SQLAlchemy MySQL 连接 URL（PyMySQL 驱动）"""
        return (
            f"mysql+pymysql://{self.DB_USER}:{self.DB_PASSWORD}"
            f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
            f"?charset=utf8mb4"
        )


settings = Settings()
