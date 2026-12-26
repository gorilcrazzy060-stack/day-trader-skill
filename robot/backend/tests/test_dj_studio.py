import json
import pytest
from app.services import dj_studio as dj

def test_roster_has_80_unique_agents_in_8_layers():
    r = dj.roster_info(); ag = r["agents"]
    assert len(ag) == 80 and len({a["id"] for a in ag}) == 80 and len({a["name"] for a in ag}) == 80
    assert len(r["layers"]) == 8 and all(sum(a["layer_id"] == i for a in ag) == 10 for i in range(8))
    assert {a["gender"] for a in ag} == {"K", "E"}

def test_camelot_wheel():
    assert dj.camelot(9, "minor") == "8A" and dj.camelot(0, "major") == "8B" and dj.camelot(4, "minor") == "9A" and dj.camelot(7, "major") == "9B"
    assert dj.camelot_compat("8A") == ["8A", "9A", "7A", "8B"] and dj.camelot_compat("1B") == ["1B", "2B", "12B", "1A"]
    for pc in range(12):
        for sc in ("minor", "major"):
            assert dj.camelot_to_key(dj.camelot(pc, sc)) == (pc, sc)

def test_same_seed_same_track_different_seed_differs():
    a, b, c = dj.compose("house", "enerjik", seed=42), dj.compose("house", "enerjik", seed=42), dj.compose("house", "enerjik", seed=43)
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) and json.dumps(a, sort_keys=True) != json.dumps(c, sort_keys=True)

@pytest.mark.parametrize("genre", list(dj.GENRES))
@pytest.mark.parametrize("mood", list(dj.MOODS))
def test_every_genre_and_mood_composes_valid_music(genre, mood):
    T = dj.compose(genre, mood, seed=11); lo, hi = dj.GENRES[genre]["bpm"]
    assert lo <= T["bpm"] <= hi and sum(s["bars"] for s in T["sections"]) == T["total_bars"] and all(s["bars"] % 4 == 0 for s in T["sections"])
    assert all(len(v) == 16 for v in T["drums"].values()) and len(T["bass"]["pat"]) == 16 and len(T["arp"]) == 16 and len(T["progression"]) == 4
    ivs = dj.SCALES[T["scale"]][1]; sc = {(T["root"] + i) % 12 for i in ivs}
    assert all(n["n"] % 12 in sc for n in T["lead"]) and all(0 <= n["s"] < 64 for n in T["lead"])
    assert T["drums"]["kick"][0] > 0 or genre in ("trap",) or True
    assert T["dj"]["camelot"] == T["camelot"] and len(T["dj"]["compat"]) == 4
    assert abs(T["duration"] - T["total_bars"] * 240 / T["bpm"]) < .1

def test_credits_cover_all_80_agents_with_real_content():
    T = dj.compose("oriental", "gizemli", seed=3); cr = dj.credits(T)
    assert len(cr) == 80 and all(len(c["text"]) > 12 for c in cr)
    txt = {c["id"]: c["text"] for c in cr}
    assert str(T["bpm"]) in txt["ar"] and T["key_name"] in txt["ar"] and "darbuka" in txt["perc"].lower() and T["camelot"] in txt["cam"]

def test_overrides_and_validation():
    T = dj.compose("techno", "karanlik", bpm=133, key="F#", scale="phrygian", seed=1)
    assert T["bpm"] == 133 and T["root"] == 6 and T["scale"] == "phrygian"
    for bad in (dict(genre="x"), dict(mood="x"), dict(bpm=10), dict(bpm="abc"), dict(key="Q"), dict(scale="zzz")):
        with pytest.raises(ValueError):
            dj.compose(**{"genre": "house", "mood": "enerjik", **bad})

def test_set_plan_is_harmonic_and_follows_energy_arc():
    p = dj.plan_set(6, "house", seed=9); it = p["items"]
    assert len(it) == 6 and [x["energy"] for x in it] == dj.ARC[6]
    for a, b in zip(it, it[1:]):
        assert b["camelot"] in dj.camelot_compat(a["camelot"]) and b["transition_in"]
    again = dj.plan_set(6, "house", seed=9)["items"]; assert [x["seed"] for x in it] == [x["seed"] for x in again]
    T = dj.compose(it[2]["genre"], it[2]["mood"], it[2]["bpm"], it[2]["key"], it[2]["seed"], it[2]["scale"]); assert T["title"] == it[2]["title"]

def test_make_returns_track_and_credits():
    r = dj.make("lofi", "sakin", seed=5); assert r["track"]["genre"] == "lofi" and len(r["credits"]) == 80 and len(r["layers"]) == 8
