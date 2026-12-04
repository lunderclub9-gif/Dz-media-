from dz_news_radar.normalization import canonicalize_url, content_fingerprint


def test_canonicalize_url_removes_tracking_and_fragment():
    assert canonicalize_url(
        "HTTPS://Example.COM/story?id=42&utm_source=facebook#comments"
    ) == "https://example.com/story?id=42"


def test_canonicalize_url_rejects_relative_url():
    try:
        canonicalize_url("/local/story")
    except ValueError:
        pass
    else:
        raise AssertionError("Expected ValueError for relative URL")


def test_fingerprint_is_stable_and_case_insensitive():
    assert content_fingerprint("Headline", "Summary") == content_fingerprint("headline", "summary")
