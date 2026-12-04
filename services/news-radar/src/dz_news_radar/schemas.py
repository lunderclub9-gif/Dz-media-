from pydantic import BaseModel, Field, HttpUrl, field_validator


class SourceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    feed_url: HttpUrl
    language: str = Field(default="unknown", min_length=2, max_length=12)
    category: str = Field(default="general", min_length=2, max_length=80)

    @field_validator("feed_url")
    @classmethod
    def require_http_scheme(cls, value: HttpUrl) -> HttpUrl:
        if value.scheme not in {"http", "https"}:
            raise ValueError("Only HTTP(S) feed URLs are supported")
        return value


class SourceUpdate(BaseModel):
    enabled: bool


class SourceRead(BaseModel):
    id: int
    name: str
    feed_url: str
    language: str
    category: str
    enabled: bool
    last_fetched_at: str | None
    last_error: str | None
    created_at: str


class ArticleRead(BaseModel):
    id: int
    source_id: int
    source_name: str
    canonical_url: str
    title: str
    summary: str | None
    published_at: str | None
    discovered_at: str
    language: str
    status: str


class IngestionResult(BaseModel):
    run_id: int
    status: str
    feeds_checked: int
    articles_added: int
    errors: list[str]


class FeedCheckRequest(BaseModel):
    url: HttpUrl

