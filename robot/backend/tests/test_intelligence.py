from datetime import datetime, timezone, timedelta
from app.intelligence.source_verification import canonicalize_url, get_domain, assess_verification, text_hash
from app.intelligence.news_intelligence import score_sentiment, match_symbols, parse_feed_entries


def test_canonicalize_https_and_domain():
    url = canonicalize_url("https://www.example.com/news/story/?utm_source=x#top")
    assert url == "https://www.example.com/news/story?utm_source=x"
    assert get_domain(url) == "example.com"


def test_reject_http_and_private_ip():
    try:
        canonicalize_url("http://example.com/feed")
        assert False
    except ValueError:
        pass
    try:
        canonicalize_url("https://127.0.0.1/feed")
        assert False
    except ValueError:
        pass


def test_verification_requires_independent_sources():
    recent = datetime.now(timezone.utc) - timedelta(hours=1)
    status, confidence = assess_verification(recent, 0.9, [])
    assert status == "unverified"
    assert confidence < 0.5
    status, confidence = assess_verification(recent, 0.9, ["second.example"])
    assert status == "corroborated"
    assert confidence >= 0.5


def test_old_news_is_stale():
    old = datetime.now(timezone.utc) - timedelta(days=5)
    status, confidence = assess_verification(old, 1.0, ["other.example"])
    assert status == "stale"
    assert confidence == 0.0


def test_sentiment_and_symbol_matching():
    label, score = score_sentiment("Company beats estimates and reports strong growth", "")
    assert label == "positive"
    assert score > 0
    assert match_symbols("Apple (AAPL) beats estimates", "", ["AAPL", "AA", "MSFT"]) == ["AAPL"]
    assert len(text_hash("same title", "first summary")) == 64


def test_parse_rss_and_atom_dates():
    rss = b"""<rss version='2.0'><channel><item><title>ASELS growth</title><link>https://example.com/a</link><description>Strong results</description><pubDate>Fri, 30 Oct 2026 10:00:00 GMT</pubDate></item></channel></rss>"""
    items = parse_feed_entries(rss, 10)
    assert len(items) == 1
    assert items[0]["title"] == "ASELS growth"
    assert items[0]["published_at"].tzinfo is not None

    atom = b"""<feed xmlns='http://www.w3.org/2005/Atom'><entry><title>AAPL update</title><link rel='alternate' href='https://example.com/b'/><updated>2026-10-30T10:00:00Z</updated><summary>Quarterly report</summary></entry></feed>"""
    items = parse_feed_entries(atom, 10)
    assert items[0]["link"] == "https://example.com/b"
    assert items[0]["published_at"].year == 2026
