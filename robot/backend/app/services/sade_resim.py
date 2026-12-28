"""İşlem kanalının resimleri: koyu zemin, tek fiyat çizgisi, giriş / TP / SL. Karakter, logo ve ajan oyu yoktur.
Çizgi gerçek mum kapanışlarıdır; fiyat verisi yoksa resim yalnız seviyeleri gösterir."""
from __future__ import annotations

import io

from app.services.market_card import font, now
from app.services.trade_messages import price

W, M = 1080, 64
BG, LINE, INK, MUTED, UP, DOWN, REF = "#0f1621", "#263142", "#f3f6fa", "#97a5b8", "#2fae66", "#e5564d", "#5b9bf0"


def _new(h: int, left: str, right: str = ""):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(im)
    d.text((M, h - 44), left, font=font(26, 500), fill=MUTED, anchor="ls")
    d.text((W - M, h - 44), right or now().strftime("%d.%m.%Y %H:%M"), font=font(26, 500), fill=MUTED, anchor="rs")
    return im, d


def _png(im) -> bytes:
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def _chart(c: list[float], tags: list[tuple], w: int, h: int, line_tags: bool = True):
    """Kapanış çizgisi; seviyeler kesik çizgi, adları sağda. Uzak seviye çizgiyi ezmesin: adı kenarda okla durur."""
    from PIL import Image, ImageDraw
    S = 2
    im = Image.new("RGB", (w * S, h * S), BG)
    d = ImageDraw.Draw(im)
    f = font(26 * S, 700)
    gut = max((d.textlength(f"↑ {t}", font=f) for t, _, _ in tags), default=0) + 28 * S
    a, b = max(c), min(c)
    k = (a - b or a * .01) * .8
    far = {t: "↑ " if v > a + k else "↓ " for t, v, _ in tags if v > a + k or v < b - k}
    vals = [a, b, *(v for t, v, _ in tags if t not in far)]
    mx, mn = max(vals), min(vals)
    pad = (mx - mn or mx * .01 or 1) * .08
    Y = lambda v: (min(max((mx + pad - v) / (mx - mn + 2 * pad), .03), .97)) * h * S  # noqa: E731
    x1 = w * S - gut
    for t, v, col in tags:
        if t in far:
            continue
        for x in range(0, int(x1), 18 * S):
            d.line((x, Y(v), min(x + 10 * S, x1), Y(v)), fill=col, width=2 * S)
    pts = [(x1 * i / max(1, len(c) - 1), Y(v)) for i, v in enumerate(c)]
    if len(pts) > 1:
        d.line(pts, fill=INK, width=3 * S, joint="curve")
    x, y = pts[-1]
    d.ellipse((x - 7 * S, y - 7 * S, x + 7 * S, y + 7 * S), fill=INK, outline=BG, width=2 * S)
    at = sorted([Y(v), far.get(t, "") + t] for t, v, _ in tags)
    for i in range(1, len(at)):                     # adlar üst üste binmez, çizgiler yerinde kalır
        at[i][0] = max(at[i][0], at[i - 1][0] + 34 * S)
    over = max(0, at[-1][0] + 18 * S - h * S) if at else 0
    for i in range(len(at) - 1, -1, -1):
        at[i][0] = min(at[i][0], h * S - 18 * S if i == len(at) - 1 else at[i + 1][0] - 34 * S) if over else at[i][0]
        d.text((x1 + 22 * S, at[i][0]), at[i][1], font=f, fill=INK, anchor="lm")
    return im.resize((w, h), Image.LANCZOS)


def trade(side: str, symbol: str, name: str, status: str, cells: list[tuple], tags: list[tuple], closes: list[float] | None, foot: str, big: tuple | None = None) -> bytes:
    """cells: [(ad, değer, renk)] alttaki üç sayı. big: sağ üstte sonuç (yazı, renk)."""
    im, d = _new(1000 if closes else 520, foot)
    col = {"BUY": UP, "SELL": DOWN}.get(side, MUTED)
    f = font(40, 800)
    w = d.textlength(side, font=f) + 48
    d.rounded_rectangle((M, 60, M + w, 128), 12, fill=col)
    d.text((M + w / 2, 94), side, font=f, fill="#0b1018" if side != "SELL" else "#ffffff", anchor="mm")
    size = 60
    room = W - M - (M + w + 28) - (d.textlength(big[0], font=font(56, 800)) + 30 if big else 0)
    while size > 30 and d.textlength(symbol, font=font(size, 800)) > room:
        size -= 4
    d.text((M + w + 28, 94), symbol, font=font(size, 800), fill=INK, anchor="lm")
    if big:
        d.text((W - M, 94), big[0], font=font(56, 800), fill=big[1], anchor="rm")
    d.text((M, 188), " · ".join(x for x in (name, status) if x), font=font(32, 500), fill=MUTED, anchor="ls")
    y = 236
    if closes:
        im.paste(_chart(closes, tags, W - 2 * M, 460), (M, y))
        y += 490
    d.line((M, y, W - M, y), fill=LINE, width=2)
    for i, (t, v, c) in enumerate(cells):
        x = M + i * (W - 2 * M) / 3
        d.text((x, y + 56), t, font=font(30, 500), fill=MUTED, anchor="ls")
        d.text((x, y + 114), v, font=font(46, 800), fill=INK, anchor="ls")
        d.rectangle((x, y + 134, x + 44, y + 140), fill=c)
    return _png(im)


def table(head: str, rows: list[tuple[str, str, str]]) -> bytes:
    """Piyasa listesi: ad, fiyat, günlük değişim."""
    h = 78
    im, d = _new(240 + h * len(rows), "Yüzde, günlük değişimdir")
    d.text((M, 112), head, font=font(48, 800), fill=INK, anchor="ls")
    for i, (n, p, ch) in enumerate(rows):
        y = 150 + h * i
        d.line((M, y, W - M, y), fill=LINE, width=2)
        d.text((M, y + h / 2), n, font=font(34, 600), fill=INK, anchor="lm")
        d.text((W - M - 230, y + h / 2), p, font=font(34, 600), fill=INK, anchor="rm")
        c = UP if ch.startswith("+") else DOWN if ch.startswith("-") else MUTED
        d.text((W - M, y + h / 2), ch, font=font(34, 700), fill=INK if ch else MUTED, anchor="rm")
        if ch:
            d.rounded_rectangle((W - M - 200, y + h / 2 - 9, W - M - 182, y + h / 2 + 9), 4, fill=c)
    return _png(im)
