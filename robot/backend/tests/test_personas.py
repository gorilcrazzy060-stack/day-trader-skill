import os

os.environ.setdefault("DATA_MODE", "simulated")
os.environ["STUDIO_AUTO"] = "0"; os.environ["NEWSROOM"] = "0"; os.environ["FLOOR"] = "0"

from app.services import market_story as ms, newsroom, personas, studio_crew as sc, video_render as vr


def test_every_newsroom_agent_has_a_turkish_person():
    names = set()
    for team, lst in (("yt", newsroom.YT), ("tt", newsroom.TT)):
        for a in lst:
            p = personas.get(f"{team}.{a[0]}"); assert p["gender"] in "KE" and " " in p["name"]; names.add(p["name"])
    assert len(names) == len(newsroom.YT) + len(newsroom.TT)          # herkesin adı farklı
    assert {personas.get(k)["gender"] for k in personas.PEOPLE} == {"K", "E"}


def test_voices_differ_by_person_and_gender():
    a, b = personas.get("narrator"), personas.get("host_m")
    assert a["voice"] != b["voice"] and (a["rate"], a["pitch"]) != (b["rate"], b["pitch"]) or a["voice"] != b["voice"]


def test_story_has_greeting_and_no_virtual_account_in_intro():
    br = ms.build("kripto"); host = personas.get("narrator"); lines, ph = sc.frame_story(br, host)
    assert len(lines) == len(ph) and lines[0][2].startswith(("Merhaba, ben " + host["first"], "Selam, ben " + host["first"]))
    assert lines[-1][2] == "Yatırım tavsiyesi değildir."
    assert "sanal" not in (br["hook"] + lines[0][2]).lower() and "sanal" not in sc.VIDEO_FOOTER.lower()


def test_avatar_mouth_opens():
    from PIL import ImageChops
    p = personas.get("narrator"); closed = vr._avatar(p, 0.0, 0.0); wide = vr._avatar(p, 1.0, 0.0)
    assert ImageChops.difference(closed.convert("RGB"), wide.convert("RGB")).getbbox() is not None


def test_mood_makes_voice_faster_and_livelier():
    h = personas.get("narrator"); up = personas.moodize(h, 3.0); dn = personas.moodize(h, -3.0)
    r = lambda x: int(x["rate"].strip("+%"))
    assert r(h) >= 12 and r(up) > r(dn) > r(h) - 1 and up["joy"] > dn["joy"]
    assert "hemen" in personas.greeting_mood(h, "Bitcoin", 3.0).lower()
