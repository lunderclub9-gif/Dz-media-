from __future__ import annotations

import hashlib
import re
import unicodedata
from datetime import UTC, datetime
from typing import Any


STOPWORDS = {
    "الذي", "التي", "هذا", "هذه", "ذلك", "تلك", "على", "الى", "إلى", "من", "في", "عن",
    "مع", "بعد", "قبل", "بين", "كما", "كان", "كانت", "يكون", "تكون", "قال", "أكد",
    "خلال", "حول", "ضمن", "عبر", "اليوم", "أمس", "غدا", "غداً", "هناك", "حيث",
    "the", "and", "for", "with", "from", "that", "this", "are", "was", "were",
    "dans", "pour", "avec", "sur", "les", "des", "une", "un", "est", "sont",
    "aux", "par", "qui", "que", "dans", "apres", "avant", "selon", "entre",
}


def title_tokens(value: str) -> set[str]:
    text = unicodedata.normalize("NFKD", value or "").lower()
    text = "".join(char for char in text if not unicodedata.combining(char))
    text = re.sub(r"[\u064b-\u065f\u0670]", "", text)
    text = text.translate(str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي"}))
    tokens = re.findall(r"[a-z0-9\u0621-\u064a]{3,}", text)
    return {token for token in tokens if token not in STOPWORDS}


def parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def suggest_event_clusters(
    articles: list[dict[str, Any]],
    *,
    window_hours: int = 72,
    threshold: float = 0.35,
    limit: int = 20,
) -> list[dict[str, Any]]:
    items = []
    for article in articles[:200]:
        tokens = title_tokens(article.get("title", ""))
        if len(tokens) >= 2:
            items.append((article, tokens, parse_datetime(article.get("published_at") or article.get("discovered_at"))))

    parent = list(range(len(items)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(left: int, right: int) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[root_right] = root_left

    edge_scores: dict[tuple[int, int], float] = {}
    for left in range(len(items)):
        left_article, left_tokens, left_date = items[left]
        for right in range(left + 1, len(items)):
            right_article, right_tokens, right_date = items[right]
            if left_article["source_id"] == right_article["source_id"]:
                continue
            if left_date and right_date and abs((left_date - right_date).total_seconds()) > window_hours * 3600:
                continue
            shared = left_tokens & right_tokens
            if len(shared) < 2:
                continue
            union_tokens = left_tokens | right_tokens
            jaccard = len(shared) / len(union_tokens)
            overlap = len(shared) / min(len(left_tokens), len(right_tokens))
            score = round((0.65 * jaccard) + (0.35 * overlap), 4)
            if score >= threshold:
                union(left, right)
                edge_scores[(left, right)] = score

    groups: dict[int, list[int]] = {}
    for index in range(len(items)):
        groups.setdefault(find(index), []).append(index)

    suggestions = []
    for indexes in groups.values():
        if len(indexes) < 2:
            continue
        group_articles = [items[index][0] for index in indexes]
        source_count = len({article["source_id"] for article in group_articles})
        if source_count < 2:
            continue
        scores = [
            score for (left, right), score in edge_scores.items()
            if left in indexes and right in indexes
        ]
        if not scores:
            continue
        ordered = sorted(
            group_articles,
            key=lambda article: article.get("published_at") or article.get("discovered_at") or "",
            reverse=True,
        )
        title_candidate = max(group_articles, key=lambda article: len(title_tokens(article.get("title", ""))))
        ids = sorted(article["id"] for article in group_articles)
        suggestion_key = hashlib.sha256(",".join(map(str, ids)).encode("ascii")).hexdigest()[:16]
        suggestions.append({
            "suggestion_key": suggestion_key,
            "title_candidate": title_candidate["title"],
            "article_ids": ids,
            "article_count": len(group_articles),
            "source_count": source_count,
            "score": round(sum(scores) / len(scores), 3),
            "shared_terms": sorted(set.intersection(*(items[index][1] for index in indexes))),
            "articles": [
                {
                    "id": article["id"],
                    "title": article["title"],
                    "source_id": article["source_id"],
                    "source_name": article["source_name"],
                    "published_at": article.get("published_at") or article.get("discovered_at"),
                    "url": article["canonical_url"],
                }
                for article in ordered
            ],
            "warning": "تشابه العناوين اقتراح أولي فقط؛ راجع الحدث والعلاقات يدوياً قبل الاعتماد.",
        })
    suggestions.sort(key=lambda group: (group["score"], group["source_count"], group["article_count"]), reverse=True)
    return suggestions[:limit]
