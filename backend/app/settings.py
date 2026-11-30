from functools import lru_cache

from pydantic import AliasChoices, BaseModel, ConfigDict, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class RuntimeSettings(BaseModel):
    """Mutable model endpoints plus the credentials required to use them."""

    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_model: str = ""
    embedding_dimensions: int = 1024
    chat_api_key: str = ""
    chat_base_url: str = ""
    chat_model: str = ""
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "knowledgeops-documents"

    model_config = ConfigDict(extra="forbid")


class Settings(BaseSettings):
    chat_api_key: str = Field(default="", validation_alias=AliasChoices("CHAT_API_KEY", "OPENAI_API_KEY"))
    chat_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("CHAT_BASE_URL", "OPENAI_BASE_URL"),
    )
    chat_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices("CHAT_MODEL", "OPENAI_MODEL"),
    )

    embedding_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("EMBEDDING_API_KEY", "DASHSCOPE_API_KEY"),
    )
    embedding_base_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_BASE_URL", "DASHSCOPE_BASE_URL"),
    )
    embedding_model: str | None = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_MODEL", "DASHSCOPE_EMBEDDING_MODEL"),
    )
    embedding_dimensions: int | None = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_DIMENSIONS", "DASHSCOPE_EMBEDDING_DIMENSIONS"),
    )

    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "knowledgeops-documents"

    settings_admin_password: str = ""

    allowed_origins: str = (
        "https://wml.ailoong.net.cn,"
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174"
    )

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @property
    def origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    @property
    def runtime(self) -> RuntimeSettings:
        return RuntimeSettings(
            embedding_api_key=self.embedding_api_key,
            embedding_base_url=self.embedding_base_url or "https://dashscope.aliyuncs.com/compatible-mode/v1",
            embedding_model=self.embedding_model or "text-embedding-v4",
            embedding_dimensions=self.embedding_dimensions or 1024,
            chat_api_key=self.chat_api_key,
            chat_base_url=self.chat_base_url or "https://api.deepseek.com",
            chat_model=self.chat_model or "deepseek-V4-flash",
            supabase_url=self.supabase_url,
            supabase_service_role_key=self.supabase_service_role_key,
            supabase_storage_bucket=self.supabase_storage_bucket,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
