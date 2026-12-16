"""Растеризация PDF и имитация качества: скан/PNG, фото на телефон, скан внутри PDF.
Все геометрические искажения задаются матрицей H; bbox токенов пересчитываются той же матрицей."""
from __future__ import annotations
import io, math
import numpy as np, cv2, fitz
from PIL import Image

# уровень качества 0 (чистый) .. 4 (плохой)
PNG_P = dict(dpi=[150, 130, 112, 96, 82], rot=[0.0, 0.4, 0.8, 1.2, 2.0], blur=[0.0, 0.4, 0.7, 1.0, 1.4],
             noise=[0, 2, 4, 7, 10], jpeg=[None, 92, 80, 65, 50], contrast=[1.0, 1.0, 0.95, 0.9, 0.85])
PHOTO_P = dict(persp=[0.012, 0.025, 0.04, 0.06, 0.08], rot=[2, 4, 7, 10, 14], blur=[0.5, 0.8, 1.2, 1.6, 2.2],
               noise=[3, 5, 8, 12, 16], shadow=[0.10, 0.2, 0.3, 0.4, 0.5], jpeg=[90, 82, 72, 62, 52])

def rasterize(pdf: bytes, dpi: float) -> np.ndarray:
    doc = fitz.open(stream=pdf, filetype="pdf")
    pix = doc[0].get_pixmap(dpi=dpi, alpha=False)
    return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, 3).copy()

def map_tokens(tokens, scale, H=None):
    """pt -> px (scale), затем гомография H (3x3) или None. Возвращает новые токены с bbox и quad."""
    out = []
    for t in tokens:
        x0, y0, x1, y1 = [c * scale for c in t["bbox"]]
        pts = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], np.float32)
        if H is not None:
            pts = cv2.perspectiveTransform(pts[None], H.astype(np.float64))[0]
        nt = dict(t)
        nt["bbox"] = [round(float(pts[:, 0].min()), 1), round(float(pts[:, 1].min()), 1),
                      round(float(pts[:, 0].max()), 1), round(float(pts[:, 1].max()), 1)]
        nt["quad"] = [round(float(v), 1) for v in pts.reshape(-1)]
        out.append(nt)
    return out

def _jpeg_roundtrip(img, q):
    ok, buf = cv2.imencode(".jpg", img[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, int(q)])
    return cv2.imdecode(buf, cv2.IMREAD_COLOR)[:, :, ::-1]

def _noise(img, sigma, nrng):
    if sigma <= 0:
        return img
    n = nrng.normal(0, sigma, img.shape[:2]).astype(np.float32)[:, :, None]
    return np.clip(img.astype(np.float32) + n, 0, 255)

def _rot_H(w, h, deg, scale=1.0, tx=0, ty=0):
    M = cv2.getRotationMatrix2D((w / 2, h / 2), deg, scale)
    H = np.vstack([M, [0, 0, 1]]); H[0, 2] += tx; H[1, 2] += ty
    return H

def scan_like(pdf, tokens, size_pt, level, rng, nrng):
    """Скан/PNG: растр с небольшим поворотом, шумом, JPEG-артефактами. Возвращает (img RGB uint8, tokens px, scale)."""
    dpi = int(round(PNG_P["dpi"][level] * rng.uniform(0.95, 1.05)))
    img = rasterize(pdf, dpi)
    h, w = img.shape[:2]; scale = dpi / 72
    ang = rng.uniform(-1, 1) * PNG_P["rot"][level]
    H = _rot_H(w, h, ang, 1.0, rng.uniform(-3, 3) * level, rng.uniform(-3, 3) * level) if level else None
    if H is not None:
        img = cv2.warpPerspective(img, H, (w, h), flags=cv2.INTER_LINEAR, borderValue=(250, 250, 250))
    s = PNG_P["blur"][level]
    if s > 0:
        img = cv2.GaussianBlur(img, (0, 0), s)
    f = img.astype(np.float32)
    c = PNG_P["contrast"][level]
    f = (f - 128) * c + 128 + (rng.uniform(-12, 12) if level else 0)
    if level >= 2 and rng.random() < 0.3:   # серый скан
        f = np.repeat(f.mean(axis=2, keepdims=True), 3, axis=2)
    f = _noise(np.clip(f, 0, 255), PNG_P["noise"][level], nrng).astype(np.uint8)
    q = PNG_P["jpeg"][level]
    if q:
        f = _jpeg_roundtrip(f, q)
    return f, map_tokens(tokens, scale, H), scale

def _lowfreq(h, w, nrng, cells=6):
    a = nrng.normal(0, 1, (cells, max(2, int(cells * w / h)))).astype(np.float32)
    return cv2.resize(a, (w, h), interpolation=cv2.INTER_CUBIC)

def photo(pdf, tokens, size_pt, level, rng, nrng):
    """Фото на телефон: бумага на столе, перспектива, поворот, тени, блик, расфокус, шум, JPEG."""
    Wp, Hp = size_pt
    landscape = Wp > Hp
    fw, fh = (2000, 1500) if landscape else (1200, 1600)
    dpi = 160 if landscape else 150; scale = dpi / 72
    src = rasterize(pdf, dpi); sh, sw = src.shape[:2]
    P = PHOTO_P
    m = (rng.uniform(0.03, 0.05) + 0.008 * level) if landscape else (rng.uniform(0.05, 0.09) + 0.01 * level)
    s = min(fw * (1 - 2 * m) / sw, fh * (1 - 2 * m) / sh)
    cx = fw / 2 + rng.uniform(-0.03, 0.03) * fw; cy = fh / 2 + rng.uniform(-0.03, 0.03) * fh
    th = math.radians(rng.uniform(-1, 1) * P["rot"][level])
    corners = np.array([[0, 0], [sw, 0], [sw, sh], [0, sh]], np.float32)
    off = (corners - [sw / 2, sh / 2]) * s
    R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]], np.float32)
    dst = off @ R.T + [cx, cy]
    dst += nrng.uniform(-1, 1, dst.shape).astype(np.float32) * P["persp"][level] * min(fw, fh)
    H = cv2.getPerspectiveTransform(corners, dst.astype(np.float32))
    paper = cv2.warpPerspective(src, H, (fw, fh), flags=cv2.INTER_AREA if s < 0.7 else cv2.INTER_LINEAR, borderValue=(0, 0, 0))
    mask = cv2.warpPerspective(np.full((sh, sw), 255, np.uint8), H, (fw, fh), flags=cv2.INTER_LINEAR)
    mask = (mask.astype(np.float32) / 255)[:, :, None]
    # фон-стол
    base = np.array(rng.choice([(110, 80, 55), (60, 60, 65), (150, 140, 125), (40, 45, 50), (185, 175, 160), (90, 110, 95)]), np.float32)
    bg = base * (1 + 0.12 * _lowfreq(fh, fw, nrng, 5)[:, :, None]) + nrng.normal(0, 4, (fh, fw, 1)).astype(np.float32)
    # тень от листа
    shm = cv2.GaussianBlur(np.roll(mask[:, :, 0], (12, 10), (0, 1)), (0, 0), 18)[:, :, None]
    bg = bg * (1 - 0.45 * shm * (1 - mask))
    tint = np.array([1.0, rng.uniform(0.95, 1.0), rng.uniform(0.86, 1.0)], np.float32) * rng.uniform(0.92, 1.0)  # тёплый белый
    img = paper.astype(np.float32) * tint * mask + bg * (1 - mask)
    # освещение: градиент + пятна тени + виньетка
    yy, xx = np.mgrid[0:fh, 0:fw].astype(np.float32)
    a = rng.uniform(0, 2 * math.pi)
    grad = ((xx - fw / 2) * math.cos(a) + (yy - fh / 2) * math.sin(a)) / max(fw, fh)
    I = 1 + grad * rng.uniform(0.1, 0.45) * (0.4 + level * 0.3)
    for _ in range(rng.choice([0, 1, 1, 2])):
        bx, by, br = rng.uniform(0, fw), rng.uniform(0, fh), rng.uniform(0.2, 0.5) * max(fw, fh)
        I -= P["shadow"][level] * np.exp(-((xx - bx) ** 2 + (yy - by) ** 2) / (2 * (br / 2) ** 2))
    I -= 0.25 * (((xx - fw / 2) / fw) ** 2 + ((yy - fh / 2) / fh) ** 2)
    img *= np.clip(I, 0.3, 1.25)[:, :, None]
    if level >= 2 and rng.random() < 0.4:   # блик
        bx, by = rng.uniform(0.2, 0.8) * fw, rng.uniform(0.2, 0.8) * fh
        g = np.exp(-(((xx - bx) / (0.18 * fw)) ** 2 + ((yy - by) / (0.10 * fh)) ** 2))
        img += (g * rng.uniform(40, 90) * mask[:, :, 0])[:, :, None]
    img = np.clip(img, 0, 255).astype(np.uint8)
    # расфокус / смаз
    if level >= 3 and rng.random() < 0.4:
        L = rng.choice([5, 7, 9]); k = np.zeros((L, L), np.float32); k[L // 2, :] = 1 / L
        Mrot = cv2.getRotationMatrix2D((L / 2 - 0.5, L / 2 - 0.5), rng.uniform(0, 180), 1)
        img = cv2.filter2D(img, -1, cv2.warpAffine(k, Mrot, (L, L)) / max(1e-6, cv2.warpAffine(k, Mrot, (L, L)).sum()))
    img = cv2.GaussianBlur(img, (0, 0), P["blur"][level] * rng.uniform(0.8, 1.2))
    img = _noise(img, P["noise"][level], nrng).astype(np.uint8)
    img = _jpeg_roundtrip(img, P["jpeg"][level])
    return img, map_tokens(tokens, scale, H), (fw, fh)

def png_bytes(img):
    b = io.BytesIO(); Image.fromarray(img).save(b, "PNG", optimize=False, compress_level=3); return b.getvalue()

def jpg_bytes(img, q):
    b = io.BytesIO(); Image.fromarray(img).save(b, "JPEG", quality=int(q), optimize=True); return b.getvalue()

def image_pdf(img, size_pt, q=80):
    doc = fitz.open(); page = doc.new_page(width=size_pt[0], height=size_pt[1])
    page.insert_image(page.rect, stream=jpg_bytes(img, q))
    out = doc.tobytes(garbage=3, deflate=True); doc.close(); return out
