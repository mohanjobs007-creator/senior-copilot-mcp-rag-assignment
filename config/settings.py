from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class _Base(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


class AlarmApiSettings(_Base):
    alarm_api_base_url: str
    alarm_api_token: SecretStr
    request_timeout_s: float = 5.0
    max_retries: int = 3


class TicketingApiSettings(_Base):
    ticketing_api_url: str
    ticketing_api_token: SecretStr


class McpSettings(_Base):
    mcp_server_url: str


class LlmSettings(_Base):
    llm_provider: str
    llm_model: str
    llm_api_key: SecretStr


class RagSettings(_Base):
    document_path: str = "./rag/documents"
    vector_store_url: str = "./.chroma"
    embedding_model: str = "all-MiniLM-L6-v2"
    retrieval_min_score: float = 0.35
