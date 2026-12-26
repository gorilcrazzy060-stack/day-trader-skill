import pytest

from app.services import dj_produce as dp
from app.services import dj_studio as dj


@pytest.mark.parametrize("genre", list(dj.GENRES))
def test_short_window_stays_inside_track_and_under_60s(genre):
    T = dj.compose(genre, "enerjik", seed=5)
    start, length = dp.short_window(T)
    total = T["total_bars"] * dp.bar_sec(T)
    assert 0 <= start < total
    assert 5 <= length <= 60
    assert start + length <= total + 0.01


def test_short_starts_before_first_drop():
    T = dj.compose("techno", "karanlik", seed=3)
    start, _ = dp.short_window(T)
    drop = next(s for s in dp.sections_timed(T) if s["kind"] == "drop")
    assert start <= drop["start"] and drop["start"] - start <= 2 * dp.bar_sec(T) + 1e-6


def test_chapters_begin_at_zero_and_are_increasing():
    T = dj.compose("house", "coskulu", seed=8)
    ch = dp.chapters(T)
    assert ch[0][0] == "0:00"
    secs = [int(t.split(":")[0]) * 60 + int(t.split(":")[1]) for t, _ in ch]
    assert secs == sorted(secs) and len(set(secs)) == len(secs)
    assert len(ch) == len(T["sections"])


def test_publish_pack_has_eight_agents_and_valid_titles():
    T = dj.compose("trance", "enerjik", seed=21)
    p = dp.publish_pack(T)
    assert len(p["agents"]) == 8 and {a["key"] for a in p["agents"]} == {k for k, *_ in dp.YAYIN_AJANLAR}
    assert all(a["line"] for a in p["agents"])
    assert len(p["titles"]["youtube"]) <= 100 and p["titles"]["short"].endswith("#shorts")
    assert len(p["tags"]) <= 15 and len(set(p["tags"])) == len(p["tags"])
    assert "sample" in p["description"] and "telifli" in p["description"]


def test_publish_pack_is_deterministic_for_same_seed():
    a = dp.publish_pack(dj.compose("dnb", "enerjik", seed=44))
    b = dp.publish_pack(dj.compose("dnb", "enerjik", seed=44))
    assert a == b


def test_every_genre_has_a_color():
    assert set(dj.GENRES) <= set(dp.GENRE_HEX)


def test_publish_api_payload_roundtrip_and_validation():
    r = dp.publish("trance", "enerjik", seed=77)
    assert r["track"]["seed"] == 77 and r["publish"]["titles"]["youtube"]
    assert len(r["roster"]) == 8 and all(a["key"] and a["name"] for a in r["roster"])
    assert dp.publish("trance", "enerjik", seed=77)["publish"] == r["publish"]
    with pytest.raises(ValueError):
        dp.publish("house", "enerjik", short_sec=120)
    with pytest.raises(ValueError):
        dp.publish("yok", "enerjik")
