from typing import Annotated, Literal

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


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=500)


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    slug: str | None = Field(default=None, min_length=2, max_length=80, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    description: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class ArticleCategoryUpdate(BaseModel):
    category_id: int | None = Field(default=..., ge=1)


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
    category_name: str | None = None
    category_slug: str | None = None


class IngestionResult(BaseModel):
    run_id: int
    status: str
    feeds_checked: int
    articles_added: int
    errors: list[str]


class FeedCheckRequest(BaseModel):
    url: HttpUrl



class EventCreate(BaseModel):
    title: str = Field(min_length=5, max_length=240)
    summary: str | None = Field(default=None, max_length=2000)


class EventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=5, max_length=240)
    summary: str | None = Field(default=None, max_length=2000)
    status: Literal["open", "monitoring", "closed"] | None = None


class EventArticleCreate(BaseModel):
    article_id: int = Field(ge=1)
    relation_type: Literal["independent", "syndicated", "official_statement", "context"] = "context"
    match_reason: str | None = Field(default=None, max_length=500)


class DraftCreate(BaseModel):
    event_id: int | None = Field(default=None, ge=1)
    title: str = Field(min_length=3, max_length=240)
    body: str = Field(min_length=20, max_length=30000)
    content_type: Literal["news", "analysis", "opinion", "statement", "correction"] = "news"
    language: Literal["ar", "fr", "en"] = "ar"


class DraftUpdate(BaseModel):
    event_id: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=3, max_length=240)
    body: str | None = Field(default=None, min_length=20, max_length=30000)
    content_type: Literal["news", "analysis", "opinion", "statement", "correction"] | None = None
    language: Literal["ar", "fr", "en"] | None = None


class DraftSourceCreate(BaseModel):
    article_id: int = Field(ge=1)
    usage_note: str | None = Field(default=None, max_length=500)


class DraftReviewCreate(BaseModel):
    decision: Literal["approved", "rejected", "changes_requested"]
    reviewer_name: str = Field(default="local-editor", min_length=2, max_length=100)
    notes: str | None = Field(default=None, max_length=2000)


class PublishDraftRequest(BaseModel):
    draft_id: int = Field(ge=1)
    slug: str = Field(min_length=3, max_length=180, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    excerpt: str | None = Field(default=None, max_length=600)


class AISummarizeRequest(BaseModel):
    article_ids: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=5)
    language: Literal["ar", "fr", "en"] = "ar"

    @field_validator("article_ids")
    @classmethod
    def unique_article_ids(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("article_ids must be unique")
        return value


class AIDraftRequest(BaseModel):
    article_ids: list[Annotated[int, Field(ge=1)]] = Field(min_length=1, max_length=5)
    content_type: Literal["news", "analysis", "opinion", "statement", "correction"] = "news"
    language: Literal["ar", "fr", "en"] = "ar"
    instruction: str = Field(default="", max_length=2000)

    @field_validator("article_ids")
    @classmethod
    def unique_article_ids(cls, value):
        if len(set(value)) != len(value):
            raise ValueError("article_ids must be unique")
        return value


class AuthSetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9._-]+$")
    password: str = Field(min_length=12, max_length=128)


class AuthLoginRequest(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    password: str = Field(min_length=1, max_length=128)


class AuthChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class BackupRestoreRequest(BaseModel):
    confirmation: Literal["RESTORE"]
