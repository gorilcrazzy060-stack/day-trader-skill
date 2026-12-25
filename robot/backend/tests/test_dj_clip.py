import base64
import math
import struct

import pytest

from app.services import dj_clip


def _sine_wav(seconds: float, rate: int = 22050) -> bytes:
    n = int(seconds * rate)
    pcm = b"".join(struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / rate))) for i in range(n))
    hdr = b"RIFF" + struct.pack("<I", 36 + len(pcm)) + b"WAVE"
    hdr += b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16)
    return hdr + b"data" + struct.pack("<I", len(pcm)) + pcm


def test_wav_seconds_reads_header():
    assert dj_clip.wav_seconds(_sine_wav(3.0)) == pytest.approx(3.0, abs=0.01)


def test_wav_seconds_rejects_non_wav():
    with pytest.raises(ValueError):
        dj_clip.wav_seconds(b"not a wav file at all, definitely longer than forty-four bytes")


def test_build_rejects_bad_format_and_short_clip():
    with pytest.raises(ValueError):
        dj_clip.build_mp4(_sine_wav(4.0), "x", "#38bdf8", "square")
    with pytest.raises(ValueError):
        dj_clip.build_mp4(_sine_wav(1.0), "x", "#38bdf8", "short")


def test_build_mp4_produces_mp4_container():
    try:
        dj_clip._ffmpeg()
    except RuntimeError:
        pytest.skip("ffmpeg yok")
    r = dj_clip.build_mp4_b64(base64.b64encode(_sine_wav(3.0)).decode(), "Test Klip", "#22c55e", "youtube")
    mp4 = base64.b64decode(r["mp4_b64"])
    assert b"ftyp" in mp4[:32]
    assert r["format"] == "youtube" and r["seconds"] == pytest.approx(3.0, abs=0.01)
