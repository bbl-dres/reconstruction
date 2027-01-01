"""Drawn picture of a roof of plain clay tiles that shows no repeat.

A small picture (1 to 3 m) repeats many times on one roof, and every cluster of dark tiles becomes a pattern that is seen from far. Here the picture is about 8 m wide,
no tile comes twice, and tones are spread evenly: no patch is darker than the next one. Clouds of dirt larger than about 0.5 m are left out for the same reason.

    from roof_tiles import plain_tiles
    TEX = {'XX Roof tile': (lambda: plain_tiles('#6f5549', {'#594a42': 3, '#64524a': 2}, odd={'#8a5a40': .05}), 8.16, 8.40)}     width = across * tile, height = up * course
Without a repeat also in the web model: "picturesAtLeast" in web_config.json keeps the picture large enough (150 pixels per metre)."""
import numpy as np
from PIL import Image

hexa = lambda c: np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], float) if isinstance(c, str) else np.array(c, float)


def spread(shape, seed, turns=24):
    """Numbers 0 .. 1, each once, in random order but evenly spread: the mean of every patch of about 3 x 3 is near .5, across the edges as well."""
    a = np.random.default_rng(seed).random(shape); f = np.hypot(np.fft.fftfreq(shape[0])[:, None], np.fft.fftfreq(shape[1])[None]); keep = 1 - np.exp(-(f / .22) ** 4)
    for _ in range(turns): a = np.fft.ifft2(np.fft.fft2(a) * keep).real; a = np.argsort(np.argsort(a.ravel())).reshape(shape) / (a.size - 1)
    return a


def apart(shape, n, seed, tries=14):
    """n places on the grid of tiles, each far from the others, across the edges as well: of `tries` random places the one farthest from all earlier ones is taken."""
    r = np.random.default_rng(seed); S = np.array(shape); P = np.zeros((0, 2), int)
    for _ in range(n): q = np.stack([r.integers(0, S[0], tries), r.integers(0, S[1], tries)], 1); d = np.abs(q[:, None] - P[None]); d = np.minimum(d, S - d); P = np.vstack([P, q[(d ** 2).sum(2).min(1).argmax() if len(P) else 0]])
    return P


def tones(shape, palette, odd=None, vary=.05, seed=1):
    """Colour of every tile. palette {colour: share}: usual tiles, chosen by brightness; odd {colour: share of all tiles}: single mossy, orange or sooty tiles, never two in one place."""
    c = sorted(palette, key=lambda k: hexa(k) @ [.3, .59, .11]); w = np.cumsum([palette[k] for k in c]) / sum(palette.values()); v = spread(shape, seed); out = np.array([hexa(k) for k in c])[np.minimum(np.searchsorted(w, v), len(c) - 1)] * (1 + vary * (2 * spread(shape, seed + 1) - 1))[..., None]
    n = [round(s * shape[0] * shape[1]) for s in (odd or {}).values()]; r = np.random.default_rng(seed + 2); k = r.permutation(np.repeat(np.arange(len(n)), n)); at = apart(shape, len(k), seed + 3)
    for (j, i), c in zip(at, k): out[j, i] = hexa(list(odd)[c]) * (1 + vary * r.uniform(-1, 1))
    return out


def plain_tiles(mean, palette, odd=None, tile=.17, course=.15, across=48, up=56, end=.045, joint=.55, shadow=.45, vary=.05, grain=4, size=1536, seed=1):
    """Plain tiles with a rounded lower end, laid in bond; `up` is even. end: depth of the rounding in metres; joint, shadow: darkness of the gaps and below the edges; mean: mean colour of the picture (the colour of the material)."""
    assert up % 2 == 0; w = round(2 * size / across); h = round(w * course / tile); W, H = w * across, h * up; C = tones((up, across), palette, odd, vary, seed); y, x = np.mgrid[0:H, 0:W]; j, v = y // h, (y % h).astype('f4'); px = w / tile
    def row(q): t = x + (q % 2) * (w // 2); return C[q % up, t // w % across].astype('f4'), np.abs(t % w - w / 2).astype('f4') / (w / 2)                                                # colour and distance from the middle of the tile of row q
    c0, u0 = row(j); c1, u1 = row(j + 1); edge = h - end * px * (1 - np.sqrt(np.clip(1 - u0 ** 2, 0, 1))); d = (edge - v) / px; on = d > 0; gap = 1 - .0035 / (tile / 2)
    c = np.where(on[..., None], c0 * (1.06 - .10 * v / h)[..., None], c1 * .88); c[on & (d < .008)] *= .86; c[~on & (d > -.022)] *= shadow + .2; c[~on & (d > -.008)] *= shadow / (shadow + .2); c[on & (u0 > gap)] *= joint; c[~on & (u1 > gap)] *= joint + .1
    c[on & (v < .010 * px)] *= .84; r = np.random.default_rng(seed + 9); im = Image.fromarray(np.clip(c, 0, 255).astype('uint8')).resize((size, round(size * H / W)), Image.LANCZOS); a = np.asarray(im, 'f4'); a = a + r.normal(0, grain, a.shape[:2])[..., None]
    return Image.fromarray(np.clip(a + hexa(mean) - a.mean((0, 1)), 0, 255).astype('uint8'))


def repeat(picture, width, blur=.4):
    """How much of a repeat is seen from far: spread of the brightness (0 .. 255) after everything smaller than `blur` metres is gone. Below 1.0 nobody sees it; 2 and more shows on a large roof."""
    a = np.asarray(picture.convert('L'), float); s = blur * a.shape[1] / width; f = lambda n: np.fft.fftfreq(n); g = np.exp(-2 * np.pi ** 2 * s ** 2 * (f(a.shape[0])[:, None] ** 2 + f(a.shape[1])[None] ** 2)); return float(np.fft.ifft2(np.fft.fft2(a) * g).real.std())
