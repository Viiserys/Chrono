# -*- coding: utf-8 -*-
"""
Küçük "ürün fotoğrafı" stüdyosu: üstten bakılan nesneleri yükseklik haritası olarak
kurar; perspektif, yumuşak gölge, köşe kararması ve yansımayı hesaplayıp resme çevirir.

Uygulama bunu çalıştırırken KULLANMAZ; yalnızca gorsel/uret.py resimleri üretirken
kullanır (numpy gerekir). Bütün uzunluklar mantıksal pikseldir, S resmin büyütmesidir.
"""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen

F = np.float32


def dogrusal(renk):
    """'#rrggbb' -> doğrusal ışık değerleri."""
    c = QColor(renk)
    v = np.array([c.redF(), c.greenF(), c.blueF()], F)
    return np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4).astype(F)


class Malzeme:
    def __init__(self, renk, puruz=0.5, metal=0.0, tane=0.0, maske=False, renk_carpani=1.0):
        self.renk = dogrusal(renk)
        self.puruz, self.metal, self.tane = puruz, metal, tane
        self.maske = maske                   # lehim maskesi: rengi temadan gelir
        self.carpan = renk_carpani


# Sık kullanılan malzemeler
MASKE = Malzeme("#000000", 0.30, maske=True)
SIYAH = Malzeme("#0f1012", 0.40, tane=0.05)
SIYAH_PARLAK = Malzeme("#0d0e10", 0.16)
GRAFIT = Malzeme("#565b66", 0.32, tane=0.03)
KALIP = Malzeme("#18191c", 0.55, tane=0.07)          # yonga epoksisi
CELIK = Malzeme("#c3c7cd", 0.26, 1.0)
CELIK_MAT = Malzeme("#aeb3ba", 0.45, 1.0, tane=0.02)
LEHIM = Malzeme("#cfd2d6", 0.34, 1.0)
ALTIN = Malzeme("#e6b65a", 0.28, 1.0)
MAVI = Malzeme("#1c56c4", 0.36, tane=0.02)
KIRMIZI = Malzeme("#c8281e", 0.32)
SERAMIK = Malzeme("#a88760", 0.5)
BEYAZ = Malzeme("#e9ebe8", 0.5)
CAM = Malzeme("#040507", 0.05)
FR4 = Malzeme("#b9a878", 0.7)


def bulanik(a, r):
    """Üç kez kutu süzgeci (yaklaşık Gauss), r piksel."""
    r = max(1, int(r))
    for eksen in (0, 1):
        for _ in range(3):
            d = [(0, 0)] * a.ndim
            d[eksen] = (r + 1, r)
            c = np.cumsum(np.pad(a, d, mode="edge"), axis=eksen, dtype=np.float64)
            n = 2 * r + 1
            a = ((c[n:] - c[:-n]) if eksen == 0 else (c[:, n:] - c[:, :-n])).astype(F) / n
    return a


class Sahne:
    ISIK = (-0.52, -0.62)                    # ışığın geldiği yön (sol üst)
    ISIK_EGIM = 1.25                         # tan(ışık yüksekliği)

    def __init__(self, w, h, S, kamera=None):
        self.w, self.h, self.S = w, h, S
        self.nx, self.ny = int(w * S), int(h * S)
        # Kamera hafif önden bakar: yüksek parçaların ön yüzü görünür
        self.kx, self.ky, self.kz = kamera or (w / 2, h / 2 + 500, 2600)
        b = (self.ny, self.nx)
        self.H = np.zeros(b, F)              # yükseklik
        self.A = np.zeros(b + (3,), F)       # yüzey rengi
        self.P = np.full(b, 0.6, F)          # pürüz
        self.M = np.zeros(b, F)              # metal mi
        self.K = np.zeros(b, F)              # lehim maskesi miktarı (rengi temadan)
        self.Q = np.zeros(b, F)              # serigrafi miktarı (rengi temadan)
        self.V = np.zeros(b, F)              # nesne var mı (saydamlık)
        rng = np.random.default_rng(4)
        self.gur = rng.standard_normal(b).astype(F)

    # -- temel şekiller --
    def _pencere(self, x0, y0, x1, y1):
        S = self.S
        a, b = max(0, int(x0 * S) - 2), min(self.nx, int(math.ceil(x1 * S)) + 2)
        c, d = max(0, int(y0 * S) - 2), min(self.ny, int(math.ceil(y1 * S)) + 2)
        if a >= b or c >= d:
            return None
        X = (np.arange(a, b, dtype=F) + 0.5) / S
        Y = ((np.arange(c, d, dtype=F) + 0.5) / S)[:, None]
        return (slice(c, d), slice(a, b)), X, Y

    def _yaz(self, dilim, maske, z, mal, oy):
        H = self.H[dilim]
        yeni = maske if oy else maske & (z > H)
        self.H[dilim] = np.where(yeni, z, H)
        if mal is None:
            return
        n = 1 + mal.tane * self.gur[dilim] if mal.tane else 1.0
        self.A[dilim] = np.where(yeni[..., None], mal.renk * (n[..., None] if mal.tane else 1.0), self.A[dilim])
        self.P[dilim] = np.where(yeni, mal.puruz, self.P[dilim])
        self.M[dilim] = np.where(yeni, mal.metal, self.M[dilim])
        self.K[dilim] = np.where(yeni, mal.carpan if mal.maske else 0.0, self.K[dilim])
        self.Q[dilim] = np.where(yeni, 0.0, self.Q[dilim])
        self.V[dilim] = np.where(yeni, 1.0, self.V[dilim])

    @staticmethod
    def _pah(d, z, pah):
        """Kenara yaklaştıkça yuvarlanan üst yüzey (d<0 içerisi)."""
        if pah <= 0:
            return np.full_like(d, z)
        t = np.clip((d + pah) / pah, 0, 1)
        return z - pah * (1 - np.sqrt(np.maximum(0, 1 - t * t)))

    def kutu(self, x, y, w, h, z, mal, r=1.0, pah=0.7, oy=False, aci=0.0):
        """Köşesi yuvarlak kutu; üst yüzü z yüksekliğinde. oy=True çukur açar."""
        e = (abs(w * math.sin(aci)) + abs(h * math.sin(aci))) if aci else 0
        p = self._pencere(x - e, y - e, x + w + e, y + h + e)
        if not p:
            return
        dilim, X, Y = p
        X, Y = X - (x + w / 2), Y - (y + h / 2)
        if aci:
            X, Y = X * math.cos(aci) + Y * math.sin(aci), -X * math.sin(aci) + Y * math.cos(aci)
        qx, qy = np.abs(X) - w / 2 + r, np.abs(Y) - h / 2 + r
        d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r
        d = np.broadcast_to(d, (dilim[0].stop - dilim[0].start, dilim[1].stop - dilim[1].start))
        self._yaz(dilim, d < 0, z if oy else self._pah(d, z, pah), mal, oy)

    def silindir(self, cx, cy, r, z, mal, pah=0.8, oy=False, tirtil=0, derinlik=0.8):
        p = self._pencere(cx - r, cy - r, cx + r, cy + r)
        if not p:
            return
        dilim, X, Y = p
        X, Y = X - cx, Y - cy
        d = np.hypot(X, Y) - r
        if tirtil:
            d = d + derinlik * (0.5 + 0.5 * np.cos(tirtil * np.arctan2(Y, X)))
        self._yaz(dilim, d < 0, z if oy else self._pah(d, z, pah), mal, oy)

    def kubbe(self, cx, cy, r, z, boy, mal):
        """Taban yüksekliği z, tepe z+boy olan yumuşak tümsek (lehim, mercek)."""
        p = self._pencere(cx - r, cy - r, cx + r, cy + r)
        if not p:
            return
        dilim, X, Y = p
        t = ((X - cx) ** 2 + (Y - cy) ** 2) / (r * r)
        self._yaz(dilim, t < 1, z + boy * np.sqrt(np.maximum(0, 1 - t)), mal, False)

    def boru(self, noktalar, r, z, mal, dalga=0.0):
        """Merkezi z yüksekliğinde (ya da her nokta için z listesi) yuvarlak kablo / tel."""
        zz = z if hasattr(z, "__len__") else [z] * len(noktalar)
        for (x0, y0), (x1, y1), z0, z1 in zip(noktalar, noktalar[1:], zz, zz[1:]):
            p = self._pencere(min(x0, x1) - r, min(y0, y1) - r, max(x0, x1) + r, max(y0, y1) + r)
            if not p:
                continue
            dilim, X, Y = p
            dx, dy = x1 - x0, y1 - y0
            u2 = dx * dx + dy * dy + 1e-9
            t = np.clip(((X - x0) * dx + (Y - y0) * dy) / u2, 0, 1)
            d2 = (X - x0 - t * dx) ** 2 + (Y - y0 - t * dy) ** 2
            zc = z0 + (z1 - z0) * t
            self._yaz(dilim, d2 < r * r, zc + np.sqrt(np.maximum(0, r * r - d2)), mal, False)

    # -- düz baskı katmanları (QPainter ile maske) --
    def cizim(self, islev, x=0, y=0, w=None, h=None):
        """islev(QPainter) ile çizilen beyaz şekli 0..1 maske olarak verir: (dilim, maske)."""
        w, h, S = w or self.w, h or self.h, self.S
        a, c = int(x * S), int(y * S)
        nx, ny = min(self.nx - a, int(w * S)), min(self.ny - c, int(h * S))
        img = QImage(nx, ny, QImage.Format_Grayscale8)
        img.fill(0)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        p.scale(S, S)
        p.translate(-a / S, -c / S)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255))
        islev(p)
        p.end()
        v = np.frombuffer(img.constBits(), np.uint8).reshape(ny, img.bytesPerLine())[:, :nx]
        return (slice(c, c + ny), slice(a, a + nx)), v.astype(F) / 255

    def baski(self, islev, renk, kalinlik=0.12, puruz=0.55, **k):
        """Yüzeye boya / serigrafi basar (altındaki yükseklik korunur)."""
        dilim, m = self.cizim(islev, **k)
        if renk == "serigrafi":                      # beyaz; beyaz kartta siyah basılır
            self.A[dilim] *= 1 - m[..., None]
            self.Q[dilim] += (1 - self.Q[dilim]) * m
        elif renk == "kart":                         # serigrafinin içinden kart görünür
            self.Q[dilim] *= 1 - m
        else:
            self.A[dilim] += (dogrusal(renk) - self.A[dilim]) * m[..., None]
            self.Q[dilim] *= 1 - m
        self.P[dilim] += (puruz - self.P[dilim]) * m
        self.M[dilim] *= 1 - m
        self.K[dilim] = self.K[dilim] * (1 - m) + (m if renk == "kart" else 0)
        self.H[dilim] += kalinlik * m

    def bakir(self, islev, **k):
        """Lehim maskesinin altındaki bakır: hafif kabarık ve daha açık renk."""
        dilim, m = self.cizim(islev, **k)
        m = m * (self.K[dilim] > 0)
        self.H[dilim] += 0.42 * m
        self.K[dilim] *= 1 + 0.75 * m

    def yazi(self, x, y, metin, px, renk="serigrafi", kalin=True, hiza="sol", font="Arial", **k):
        def ciz(p):
            f = QFont(font)
            f.setPixelSize(100)                      # küçük boylarda da aynı oran
            f.setBold(kalin)
            yol = QPainterPath()
            yol.addText(0, 0, f, metin)
            b = yol.boundingRect()
            p.translate(x - (b.width() * px / 200 if hiza == "orta" else b.width() * px / 100 if hiza == "sag" else 0), y)
            p.scale(px / 100, px / 100)
            p.drawPath(yol)
        self.baski(ciz, renk, x=max(0, x - 240), y=max(0, y - px * 1.3), w=480, h=px * 2, **k)

    # -- ışık --
    def _cevre(self, rx, ry, rz, puruz):
        """Stüdyo tavanı: solda büyük, sağda dar bir ışık kutusu; yüzey pürüzlendikçe yayılır."""
        z = np.maximum(rz, 0.08)
        u, v = rx / z, ry / z
        yay = 0.05 + 0.95 * puruz

        def isik_kutusu(cx, cy, gx, gy):
            a = np.clip((gx + yay - np.abs(u - cx)) / (2 * yay), 0, 1)
            b = np.clip((gy + yay - np.abs(v - cy)) / (2 * yay), 0, 1)
            return (a * a * (3 - 2 * a)) * (b * b * (3 - 2 * b))
        guc = 1 / (1 + 1.5 * puruz)
        gok = 0.05 + 0.20 * np.clip(rz, 0, 1) - 0.10 * np.clip(ry, -1, 1)
        return (gok + 2.6 * guc * isik_kutusu(-0.62, -0.75, 0.50, 0.42)
                + 1.3 * guc * isik_kutusu(0.95, -0.25, 0.16, 0.9)).astype(F)

    def hesapla(self, ornek=14):
        """Geometriye bağlı her şeyi bir kez hesaplar; tema rengi sonra eklenir."""
        S, H = self.S, self.H
        zmax = float(H.max())

        # 1) Gölge: geniş ışığın birkaç noktasına doğru yükseklik haritasında yürü
        isik = np.zeros_like(H)
        rng = np.random.default_rng(2)
        uz = math.hypot(*self.ISIK)
        for i in range(ornek):
            r, a = 0.30 * math.sqrt((i + 0.5) / ornek), i * 2.39996 + rng.uniform(0, 0.3)
            lx, ly = self.ISIK[0] + r * math.cos(a), self.ISIK[1] + r * math.sin(a)
            boy = math.hypot(lx, ly)
            egim = self.ISIK_EGIM * uz / boy
            lx, ly = lx / boy, ly / boy
            acik = np.ones(H.shape, bool)
            t = 0.7 / S
            while t * egim < zmax:
                dx, dy = int(round(lx * t * S)), int(round(ly * t * S))
                # ışık sol üstte: komşu = H[y+dy, x+dx], dx,dy <= 0 (sağa taşanlar yok sayılır)
                if abs(dx) >= self.nx or abs(dy) >= self.ny:
                    break
                yh = slice(max(0, -dy), self.ny - max(0, dy)), slice(max(0, -dx), self.nx - max(0, dx))
                yk = slice(max(0, dy), self.ny - max(0, -dy)), slice(max(0, dx), self.nx - max(0, -dx))
                acik[yh] &= H[yk] <= H[yh] + t * egim + 0.05
                t = t * 1.13 + 0.55 / S
            isik += acik
        isik = bulanik(isik / ornek, 0.45 * S)

        # 2) Köşe kararması: çevresinden alçak kalan yerler az gök görür
        kapali = np.zeros_like(H)
        for r, g in ((1.6, 0.30), (4, 0.30), (10, 0.26), (24, 0.22)):
            kapali += g * np.clip((bulanik(H, r * S / 1.7) - H) / (r * 0.75), 0, 1)
        gok = np.clip(1 - kapali, 0.12, 1)

        # 3) Yüzey yönleri
        Hy = np.gradient(H, 1 / S, axis=0).astype(F)
        Hx = np.gradient(H, 1 / S, axis=1).astype(F)

        # 4) Perspektif: her resim pikselinin gördüğü yüzey noktası
        X0 = np.broadcast_to((np.arange(self.nx, dtype=F) + 0.5) / S, H.shape)
        Y0 = np.broadcast_to(((np.arange(self.ny, dtype=F) + 0.5) / S)[:, None], H.shape)
        n = 32                                       # boş bölgeleri atlamak için kaba en-yüksek haritası
        ky, kx = -(-self.ny // n), -(-self.nx // n)
        dolu = np.full((ky * n, kx * n), 0, F)
        dolu[:self.ny, :self.nx] = H
        kaba = dolu.reshape(ky, n, kx, n).max(axis=(1, 3))
        g = np.pad(kaba, 2, mode="edge")
        kaba = np.max([g[2 + a:2 + a + ky, 2 + b:2 + b + kx] for a in (-2, -1, 0, 1, 2) for b in (-2, -1, 0, 1, 2)], axis=0)
        ust = np.repeat(np.repeat(kaba, n, 0), n, 1)[:self.ny, :self.nx]
        kalan = np.flatnonzero(ust > 0.2)
        IY, IX = np.indices(H.shape, dtype=np.int32)
        IY, IX = IY.ravel(), IX.ravel()
        x0, y0, u = X0.ravel()[kalan], Y0.ravel()[kalan], ust.ravel()[kalan]
        Hd = H.ravel()
        z = zmax
        adim = 0.8 / S * 2.2
        while z > 0 and kalan.size:
            sec = np.flatnonzero(u >= z - adim)
            if sec.size:
                k = z / self.kz
                ix = np.clip(((x0[sec] + (self.kx - x0[sec]) * k) * S).astype(np.int32), 0, self.nx - 1)
                iy = np.clip(((y0[sec] + (self.ky - y0[sec]) * k) * S).astype(np.int32), 0, self.ny - 1)
                vur = Hd[iy * self.nx + ix] >= z
                if vur.any():
                    hedef = kalan[sec[vur]]
                    IX[hedef], IY[hedef] = ix[vur], iy[vur]
                    tut = np.ones(kalan.size, bool)
                    tut[sec[vur]] = False
                    kalan, x0, y0, u = kalan[tut], x0[tut], y0[tut], u[tut]
            z -= adim
        J = (IY.astype(np.int64) * self.nx + IX).reshape(H.shape)

        def al(d):
            return d.reshape((-1,) + d.shape[2:])[J]
        nx, ny = -al(Hx), -al(Hy)
        boy = np.sqrt(nx * nx + ny * ny + 1)
        nx, ny, nz = nx / boy, ny / boy, 1 / boy
        P, M, isik, gok = al(self.P), al(self.M), al(isik), al(gok)

        # 5) Dağınık ışık + yansıma
        L = np.array([self.ISIK[0], self.ISIK[1], self.ISIK_EGIM * uz], F)
        L /= np.linalg.norm(L)
        ndl = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
        vx, vy = (self.kx - X0) / self.kz, (self.ky - Y0) / self.kz
        vb = np.sqrt(vx * vx + vy * vy + 1)
        vx, vy, vz = vx / vb, vy / vb, 1 / vb
        ndv = np.clip(nx * vx + ny * vy + nz * vz, 0.02, 1)
        rx, ry, rz = 2 * ndv * nx - vx, 2 * ndv * ny - vy, 2 * ndv * nz - vz
        yansi = self._cevre(rx, ry, rz, P) * (0.35 + 0.65 * isik) * gok
        # ışığın keskin parıltısı
        hx, hy, hz = L[0] + vx, L[1] + vy, L[2] + vz
        hb = np.sqrt(hx * hx + hy * hy + hz * hz)
        ndh = np.clip((nx * hx + ny * hy + nz * hz) / hb, 0, 1)
        us = 2 / np.maximum(P, 0.06) ** 3
        yansi += isik * ndl * np.minimum(3.0, (us + 2) / 14) * ndh ** us
        self.dagit = (1.55 * ndl * isik + 0.36 * gok * (0.6 + 0.4 * nz)).astype(F)
        self.yansi = yansi.astype(F)
        self.fr = (0.045 + 0.5 * (1 - ndv) ** 5).astype(F)
        self.Ag, self.Kg, self.Qg, self.Mg, self.Vg = al(self.A), al(self.K), al(self.Q), M, al(self.V)
        # Masadaki gölge (nesnenin olmadığı yerler)
        self.golge = (0.62 * (1 - isik) + 0.45 * (1 - gok)).astype(F)

    def resim(self, maske_rengi="#0f4a8c", serigrafi="#eef0ec", poz=1.0):
        """Tema rengini katıp QImage (ARGB32) verir."""
        r = dogrusal(maske_rengi)
        A = self.Ag + dogrusal(serigrafi) * self.Qg[..., None] + r * self.Kg[..., None]         # maskenin kendi rengi siyahtır, baskılar üstüne biner
        M = self.Mg[..., None]
        isik = A * (1 - M) * self.dagit[..., None]
        yan = self.yansi[..., None] * (self.fr[..., None] * (1 - M) + A * M)
        c = np.maximum(0, (isik + yan) * poz)
        c = (c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14)          # filmik ton eğrisi
        c = np.where(c <= 0.0031308, 12.92 * c, 1.055 * np.maximum(c, 1e-6) ** (1 / 2.4) - 0.055)
        V = self.Vg[..., None]
        alfa = V + (1 - V) * np.clip(self.golge, 0, 0.62)[..., None]
        ham = np.empty(self.Vg.shape + (4,), np.uint8)
        ham[..., :3] = np.clip(c[..., ::-1] * V * 255 + 0.5, 0, 255)          # ön çarpımlı BGRA
        ham[..., 3] = np.clip(alfa[..., 0] * 255 + 0.5, 0, 255)
        img = QImage(ham.tobytes(), self.nx, self.ny, self.nx * 4, QImage.Format_ARGB32_Premultiplied)
        return img.copy()
