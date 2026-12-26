"""Uygulamanın İçerik Stüdyosu senaryosunu BİLGİSAYARDA otomatik kaydeder: dikey (9:16) MP4 + Türkçe seslendirme.
Gereken: Python 3.10+, `pip install playwright edge-tts`, `playwright install chromium`, ffmpeg (PATH'te). Uygulama çalışıyor olmalı.
Örnek: python tools/video_cek.py --user ADMIN --password PAROLA --kind day
       python tools/video_cek.py --user ADMIN --password PAROLA --kind series --ep 2 --out seri3.mp4
Sesi edge-tts (internet gerekir) üretir; kurulu değilse video sessiz çıkar ve uyarılır. Çıktıdaki rakamlar uygulamanın SANAL hesabındandır;
yayınlarken videoda ve açıklamada bunu belirtin. Yatırım tavsiyesi değildir."""
import argparse, asyncio, json, os, shutil, subprocess, sys, tempfile, time, urllib.request


def api(base, path, token=None, body=None):
    req = urllib.request.Request(base + "/v1/terminal" + path, data=json.dumps(body).encode() if body is not None else None, headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def dur(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


async def tts(text, path, voice):
    import edge_tts
    await edge_tts.Communicate(text, voice).save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000"); ap.add_argument("--user", required=True); ap.add_argument("--password", required=True)
    ap.add_argument("--kind", default="day", choices=["day", "series"]); ap.add_argument("--ep", type=int, default=0)
    ap.add_argument("--out", default="ajan-video.mp4"); ap.add_argument("--voice", default="tr-TR-EmelNeural")
    a = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg bulunamadı. Kurun ve PATH'e ekleyin.")
    tok = api(a.url, "/auth/login", body={"username": a.user, "password": a.password})["token"]
    plan = api(a.url, f"/content/plan?kind={a.kind}&ep={a.ep}", tok)
    if not plan["compliance"]["ok"]:
        sys.exit("Uyum ajanı metinde yasaklı ifade buldu, kayıt yapılmadı: " + ", ".join(plan["compliance"]["flagged"]))
    work = tempfile.mkdtemp(prefix="gatvid_"); scenes = plan["scenes"]; durs, mp3s = [], []
    try:
        import edge_tts  # noqa: F401
        have_tts = True
    except ImportError:
        have_tts = False; print("UYARI: edge-tts kurulu değil, video sessiz olacak (pip install edge-tts).")
    for i, s in enumerate(scenes):
        d = float(s["sec"]); p = os.path.join(work, f"s{i}.mp3")
        if have_tts:
            try:
                asyncio.run(tts(s["say"], p, a.voice)); d = max(d, dur(p) + 0.4); mp3s.append(p)
            except Exception as e:  # noqa: BLE001
                print("UYARI: seslendirme alınamadı:", e); have_tts = False; mp3s = []
        durs.append(d)
    from playwright.sync_api import sync_playwright
    W, H = 720, 1280
    with sync_playwright() as pw:
        b = pw.chromium.launch(); ctx = b.new_context(viewport={"width": W, "height": H}, record_video_dir=work, record_video_size={"width": W, "height": H}, device_scale_factor=1)
        pg = ctx.new_page(); t_start = time.time()
        pg.add_init_script(f"window.STU_MUTE=true;window.STU_DUR={json.dumps(durs)};")
        pg.goto(a.url + "/app/"); pg.wait_for_timeout(800)
        pg.locator("input").nth(0).fill(a.user); pg.locator("input").nth(1).fill(a.password); pg.get_by_role("button", name="Giriş yap").click(); pg.wait_for_timeout(3000)
        pg.evaluate("location.hash='#/studio'"); pg.wait_for_timeout(1500)
        if a.kind == "series":
            pg.select_option("#stu-k", "series"); pg.select_option("#stu-e", str(a.ep)); pg.wait_for_timeout(1500)
        pg.click("#stu-rec"); pg.wait_for_timeout(500); pg.click("#stu-go"); t_go = time.time()
        pg.wait_for_timeout(int((sum(durs) + len(durs) * 0.6 + 2.5) * 1000))
        vid = pg.video.path(); ctx.close(); b.close()
    off = max(0.0, t_go - t_start - 0.1); total = sum(durs) + len(durs) * 0.6 + 1.5
    cmd = ["ffmpeg", "-y", "-ss", f"{off:.2f}", "-t", f"{total:.2f}", "-i", vid]
    if mp3s:
        parts = []; flt = ""
        for i, (m, d) in enumerate(zip(mp3s, durs)):
            cmd += ["-i", m]; flt += f"[{i + 1}:a]apad=pad_dur={d + 0.6:.2f},atrim=0:{d + 0.6:.2f}[a{i}];"
        flt += "".join(f"[a{i}]" for i in range(len(mp3s))) + f"concat=n={len(mp3s)}:v=0:a=1[aout]"
        cmd += ["-filter_complex", flt, "-map", "0:v", "-map", "[aout]"]
    cmd += ["-vf", "scale=1080:1920:flags=lanczos", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", a.out]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit("ffmpeg hatası:\n" + r.stderr[-800:])
    print(f"Hazır: {a.out} ({total:.0f} sn, dikey 1080x1920, {'sesli' if mp3s else 'SESSİZ'})")
    print("Başlık/açıklama için uygulamada İçerik Stüdyosu → Kopyala. Videoda sanal hesap uyarısı var; kazanç vaadi vermeyin.")
    shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
