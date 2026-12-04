from typing import Literal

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
