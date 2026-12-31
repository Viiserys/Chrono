# -*- coding: utf-8 -*-
"""Stüdyoda kullanılan elektronik parçalar. zk: üzerinde durduğu kartın yüksekliği."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QPolygonF

from kronometre import segment_poligonlari
from studyo import (ALTIN, BEYAZ, CAM, CELIK, CELIK_MAT, FR4, GRAFIT, KALIP, KIRMIZI, LEHIM,
                    MASKE, MAVI, SERAMIK, SIYAH, SIYAH_PARLAK, Malzeme)



def kart(s, x, y, w, h, z, r=6, delikler=()):
    """Baskı devre: kenarında ince cam elyafı, üstünde lehim maskesi."""
    s.kutu(x, y, w, h, z - 0.3, FR4, r=r, pah=0.3)
    s.kutu(x + 0.5, y + 0.5, w - 1, h - 1, z, MASKE, r=r, pah=0.3)
    for cx, cy, dr in delikler:
        s.silindir(cx, cy, dr * 1.75, z + 0.35, LEHIM, pah=0.4)
        s.silindir(cx, cy, dr, 0.0, Malzeme("#0a0a0b", 0.9), oy=True)


def pasif(s, x, y, zk, dik=False, tip="r", b=1.0):
    """0402/0603 direnç ya da kondansatör; x,y merkez."""
    u, e = 6.4 * b, 3.4 * b
    w, h = (e, u) if dik else (u, e)
    s.kutu(x - w / 2 - 0.7, y - h / 2 - 0.7, w + 1.4, h + 1.4, zk + 0.35, LEHIM, r=0.6, pah=0.3)
    s.kutu(x - w / 2, y - h / 2, w, h, zk + 2.3 * b, LEHIM, r=0.5, pah=0.5)
    k = 0.56
    gw, gh = (w, h * k) if dik else (w * k, h)
    s.kutu(x - gw / 2, y - gh / 2, gw, gh, zk + 2.5 * b, SERAMIK if tip == "c" else Malzeme("#15161a", 0.35),
           r=0.2, pah=0.35)


def sirali(s, x, y, zk, n, ax, ay, dik=False, tip="r", b=1.0):
    for i in range(n):
        t = tip if len(tip) == 1 else tip[i % len(tip)]
        pasif(s, x + ax * i, y + ay * i, zk, dik, t, b)


def yonga(s, x, y, w, h, zk, bacak, yazi=(), px=4.2, boy=5.5, uz=4.2, yanlar="hepsi"):
    """Bacaklı tümleşik devre (QFP / SOIC)."""
    def bir(px_, py_, yatay, yon):
        en = 1.25
        if yatay:                                    # sol / sağ kenar
            s.kutu(px_ if yon > 0 else px_ - uz - 1.4, py_ - en, uz + 1.4, 2 * en, zk + 0.4, LEHIM, r=0.5, pah=0.3)
            s.boru([(px_ - yon * 1, py_), (px_ + yon * uz * 0.45, py_), (px_ + yon * uz * 0.72, py_), (px_ + yon * uz, py_)],
                   0.85, [zk + boy * 0.55, zk + boy * 0.5, zk + 0.9, zk + 0.8], LEHIM)
        else:
            s.kutu(px_ - en, py_ if yon > 0 else py_ - uz - 1.4, 2 * en, uz + 1.4, zk + 0.4, LEHIM, r=0.5, pah=0.3)
            s.boru([(px_, py_ - yon * 1), (px_, py_ + yon * uz * 0.45), (px_, py_ + yon * uz * 0.72), (px_, py_ + yon * uz)],
                   0.85, [zk + boy * 0.55, zk + boy * 0.5, zk + 0.9, zk + 0.8], LEHIM)
    for i in range(bacak):
        t = (i + 0.5) / bacak
        if yanlar in ("hepsi", "yatay"):
            bir(x, y + 2 + (h - 4) * t, True, -1)
            bir(x + w, y + 2 + (h - 4) * t, True, 1)
        if yanlar in ("hepsi", "dikey"):
            bir(x + 2 + (w - 4) * t, y, False, -1)
            bir(x + 2 + (w - 4) * t, y + h, False, 1)
    s.kutu(x, y, w, h, zk + boy, KALIP, r=0.9, pah=1.1)
    s.silindir(x + 5, y + 5, 1.7, zk + boy - 0.5, Malzeme("#2e2f34", 0.3), oy=True)
    for i, m in enumerate(yazi):
        s.yazi(x + w / 2, y + h / 2 + (i - (len(yazi) - 1) / 2) * px * 1.35 + px * 0.36, m, px, "#9ea1a8",
               kalin=False, hiza="orta", kalinlik=-0.05)


def bga(s, x, y, w, h, zk):
    """Artix-7: ince alt taban, kalıp gövde, lazer markalama."""
    s.kutu(x - 2, y - 2, w + 4, h + 4, zk + 1.6, Malzeme("#1d3a2a", 0.4), r=1, pah=0.4)
    s.kutu(x, y, w, h, zk + 7, KALIP, r=1.4, pah=1.4)
    s.silindir(x + 9, y + 9, 2.6, zk + 6.4, Malzeme("#2c2d32", 0.28), oy=True)
    c, gri = x + w / 2, "#b4b7bd"
    s.yazi(c, y + h * 0.40, "ARTIX-7", 14.5, gri, hiza="orta", kalinlik=-0.06)
    s.yazi(c, y + h * 0.56, "XC7A35T", 9.5, gri, kalin=False, hiza="orta", kalinlik=-0.06)
    s.yazi(c, y + h * 0.69, "CPG236  2651", 7, gri, kalin=False, hiza="orta", kalinlik=-0.06)
    s.yazi(c, y + h * 0.86, "KRONOMETRE", 7.6, gri, hiza="orta", kalinlik=-0.06)


def dokunmatik(s, x, y, w, zk, basili, tepe=None):
    """6x6 tact düğme: plastik taban, metal kapak, dört perçin, yuvarlak tuş."""
    c = x + w / 2, y + w / 2
    for sx in (-1, 1):
        for sy in (-0.62, 0.62):
            s.kutu(c[0] + sx * (w / 2 + 1.4) - 2.6, c[1] + sy * w / 2 - 1.8, 5.2, 3.6, zk + 0.8, LEHIM, r=0.6, pah=0.4)
    s.kutu(x, y, w, w, zk + 7, SIYAH, r=1.6, pah=0.8)
    s.kutu(x + 1.2, y + 1.2, w - 2.4, w - 2.4, zk + 8.6, CELIK_MAT, r=2.4, pah=0.7)
    for sx in (-1, 1):
        for sy in (-1, 1):
            s.kubbe(c[0] + sx * w * 0.36, c[1] + sy * w * 0.36, 1.9, zk + 8.4, 0.9, CELIK)
    r = w * 0.285
    s.silindir(c[0], c[1], r + 1.3, zk + 7.4, SIYAH, oy=True)
    s.silindir(c[0], c[1], r, zk + (10.6 if basili else 14.5), tepe or SIYAH_PARLAK, pah=1.6)


def kayar_anahtar(s, x, y, w, h, zk, acik, kol=GRAFIT):
    """Kaydırmalı anahtar; kol yukarıdaysa 1."""
    s.kutu(x, y, w, h, zk + 15, SIYAH, r=1.4, pah=1.0)
    yx, yy, yw, yh = x + w * 0.21, y + h * 0.10, w * 0.58, h * 0.80
    s.kutu(yx - 1, yy - 1, yw + 2, yh + 2, zk + 14.2, SIYAH, r=1.4, oy=True)
    s.kutu(yx, yy, yw, yh, zk + 7, Malzeme("#08080a", 0.55), r=1, oy=True)
    kh = yh * 0.50
    ky = yy + (0.6 if acik else yh - kh - 0.6)
    s.kutu(yx + 0.7, ky, yw - 1.4, kh, zk + 25, kol, r=1.2, pah=1.3)
    for i in range(4):                               # parmak tırtıkları
        s.kutu(yx + 2.6, ky + kh * (0.22 + i * 0.17), yw - 5.2, 1.5, zk + 26, kol, r=0.7, pah=0.7)


def pin_basligi(s, x, y, n, zk, dik=True, ara=9.5):
    """Erkek pin sırası."""
    w, h = (9.5, ara * n) if dik else (ara * n, 9.5)
    s.kutu(x, y, w, h, zk + 8, SIYAH, r=0.8, pah=0.6)
    for i in range(n):
        cx, cy = (x + w / 2, y + ara * (i + 0.5)) if dik else (x + ara * (i + 0.5), y + h / 2)
        s.kutu(cx - 1.5, cy - 1.5, 3, 3, zk + 21, ALTIN, r=0.5, pah=1.0)


def jumper(s, x, y, w, h, zk):
    s.kutu(x, y, w, h, zk + 24, MAVI, r=1.6, pah=1.2)
    s.kutu(x + w * 0.28, y + 4, w * 0.44, h - 8, zk + 22.6, MAVI, r=1.4, oy=True)


def pmod_soketi(s, x, y, w, h, zk, sol):
    """2x6 dişi Pmod soketi: siyah gövde, karta lehimli altın pinler."""
    n = 6
    ara = (h - 12) / n
    for i in range(n):
        cy = y + 6 + ara * (i + 0.5)
        for k in (0, 1):
            px = (x + w + 6 + k * 11) if sol else (x - 6 - k * 11)
            s.silindir(px, cy, 3.6, zk + 0.4, ALTIN, pah=0.4)
            s.kubbe(px, cy, 2.5, zk + 0.3, 2.6, LEHIM)
            kenar = x + w if sol else x
            s.boru([(px, cy), (kenar, cy)], 1.15, [zk + 2.4 + k * 7, zk + 5 + k * 8], ALTIN)
    s.kutu(x, y, w, h, zk + 23, SIYAH, r=1.0, pah=0.8)
    for i in range(1, n):
        s.kutu(x + 0.5, y + 6 + ara * i - 0.35, w - 1, 0.7, zk + 22.4, SIYAH, r=0.2, oy=True)


def usb_a(s, x, y, w, h, zk):
    """USB-A yuvası: metal kılıf, yay dilleri, kıvrım çizgisi."""
    s.kutu(x, y, w, h, zk + 40, CELIK, r=2.2, pah=1.8)
    for sx in (0.27, 0.73):
        cx = x + w * sx
        s.kutu(cx - 9.5, y + 8, 19, 46, zk + 39.3, CELIK, r=3, oy=True)
        s.kutu(cx - 8, y + 9.5, 16, 41, zk + 40.6, CELIK, r=2.4, pah=1.0)
        s.kutu(cx - 5.5, y + 16, 11, 7, zk + 38.2, CELIK, r=2, oy=True)
    s.kutu(x + w / 2 - 0.5, y + 58, 1.0, 22, zk + 39.0, Malzeme("#3b3d42", 0.5, 1.0), r=0.3, oy=True)
    s.kutu(x + w / 2 - 6, y + 70, 12, 8, zk + 39.3, CELIK, r=1.4, oy=True)
    for sx in (-1, 1):
        s.kutu(x + (w if sx > 0 else -4), y + h * 0.62, 4, 12, zk + 3, CELIK, r=1, pah=0.8)


def mikro_usb(s, x, y, w, h, zk):
    s.kutu(x - 3, y + h * 0.45, w + 6, h * 0.35, zk + 1, LEHIM, r=1, pah=0.5)
    s.kutu(x, y, w, h, zk + 11, CELIK, r=3, pah=1.8)
    s.kutu(x - 1, y - 1.5, w + 2, 5, zk + 12, CELIK, r=2, pah=1.3)
    for sx in (0.3, 0.7):
        s.kutu(x + w * sx - 4, y + h * 0.45, 8, 9, zk + 10.3, CELIK, r=1, oy=True)


def vga(s, x, y, w, h, zk):
    """VGA konnektörü ve takılı fişi. x,y,w,h bütün takımın alanı."""
    gy = y + h * 0.42
    s.kutu(x, gy, w, y + h - gy, zk + 40, SIYAH, r=1.6, pah=1.2)
    s.kutu(x + 6, gy + 34, w - 12, y + h - gy - 40, zk + 39.2, SIYAH, r=1.4, oy=True)
    for i in range(9):                               # arkadaki kanallar
        s.kutu(x + 26 + i * (w - 58) / 8, gy + 40, 6, y + h - gy - 50, zk + 35, SIYAH, r=0.8, oy=True)
    s.kutu(x + 3, gy - 6, w - 6, 12, zk + 42, CELIK_MAT, r=2, pah=1.2)              # flanş
    for cx in (x + 20, x + w - 20):                  # altıgen vida yuvaları
        s.kutu(cx - 8, gy - 16, 16, 24, zk + 36, CELIK, r=3, pah=3.4)
        s.boru([(cx, gy - 40), (cx, gy - 14)], 6.6, zk + 27, Malzeme("#2a2c31", 0.4))
        for i in range(5):
            s.boru([(cx - 6, gy - 37 + i * 5), (cx + 6, gy - 37 + i * 5)], 0.9, zk + 33, Malzeme("#2a2c31", 0.4))
    s.kutu(x + 40, gy - 18, w - 80, 16, zk + 38, CELIK, r=3, pah=2.2)                # D kılıfı
    f = Malzeme("#1b4fb6", 0.33, tane=0.015)
    s.kutu(x + 32, y, w - 64, gy - y - 8, zk + 42, f, r=7, pah=4.2)                  # fiş gövdesi
    for i in range(4):
        s.kutu(x + 44, y + 9 + i * 7, 12, 2.6, zk + 41, f, r=1.2, oy=True)
        s.kutu(x + w - 56, y + 9 + i * 7, 12, 2.6, zk + 41, f, r=1.2, oy=True)
    s.yazi(x + w / 2, y + 29, "VGA", 17, "#e8eefb", hiza="orta")


def bezier(p0, p1, p2, p3, n=70):
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        yield (a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1])


def ekran7(s, x, y, w, h, zk, haneler, hw, hh, hy, t, boy=15, noktalar=()):
    """Çok haneli 7 segment modülü; sönük segmentler süt beyazı plastik."""
    s.kutu(x, y, w, h, zk + boy, Malzeme("#c9cbcc", 0.5, tane=0.02), r=1.2, pah=0.7)
    s.kutu(x + 2, y + 2, w - 4, h - 4, zk + boy + 0.3, Malzeme("#111214", 0.24), r=0.8, pah=0.4)

    def ciz(p):
        for hx in haneler:
            for k in segment_poligonlari(hx, hy, hw, hh, t, 0.7).values():
                p.drawPolygon(k)
        for cx, cy, r in noktalar:
            p.drawEllipse(QPointF(cx, cy), r, r)
    s.baski(ciz, "#34373b", kalinlik=-0.12, puruz=0.4)


def led_smd(s, cx, cy, zk, dik=True, b=1.0):
    """Sönük 0603 LED: lehimli iki uç, yarı saydam mercek."""
    w, h = (4.6 * b, 9.6 * b) if dik else (9.6 * b, 4.6 * b)
    s.kutu(cx - w / 2 - 0.8, cy - h / 2 - 0.8, w + 1.6, h + 1.6, zk + 0.4, LEHIM, r=0.8, pah=0.3)
    s.kutu(cx - w / 2, cy - h / 2, w, h, zk + 1.6, Malzeme("#a9a698", 0.5), r=0.4, pah=0.4)
    k = 0.58
    gw, gh = (w, h * k) if dik else (w * k, h)
    s.kutu(cx - gw / 2, cy - gh / 2, gw, gh, zk + 3.6, Malzeme("#7d8078", 0.22), r=0.9, pah=1.2)


def rgb_led(s, cx, cy, zk, b=10.4):
    """Sönük WS2812B (siyah kılıflı): yuvarlak çukurda saydam reçine, dört lehim ucu."""
    for sx in (-1, 1):
        for sy in (-0.28, 0.28):
            s.kutu(cx + sx * (b / 2 + 0.2) - 0.9, cy + sy * b - 1.0, 1.8, 2.0, zk + 0.8, LEHIM, r=0.3, pah=0.3)
    s.kutu(cx - b / 2, cy - b / 2, b, b, zk + 3.6, Malzeme("#1c1d20", 0.36), r=0.9, pah=0.6)
    s.silindir(cx, cy, b * 0.40, zk + 3.0, Malzeme("#3a3d41", 0.18), oy=True)
    s.silindir(cx + 0.6, cy + 0.4, 1.0, zk + 3.1, Malzeme("#c9a24e", 0.3, 1.0), pah=0.2)
    s.kutu(cx - b / 2 + 0.6, cy + b / 2 - 2.0, 1.4, 1.4, zk + 3.5, Malzeme("#8a8d90", 0.5), r=0.2, oy=True)


def kristal(s, x, y, w, h, zk, yazi=""):
    s.kutu(x - 2, y - 2, w + 4, h + 4, zk + 1.4, CELIK_MAT, r=min(w, h) / 2 + 1, pah=0.5)
    s.kutu(x, y, w, h, zk + 8, CELIK, r=min(w, h) / 2, pah=2.0)
    if yazi:
        s.yazi(x + w / 2, y + h / 2 + 2, yazi, 5, "#4c4f55", kalin=False, hiza="orta", kalinlik=0)


def bobin(s, x, y, b, zk, yazi="2R2"):
    s.kutu(x, y, b, b, zk + 8, Malzeme("#2f3135", 0.55, tane=0.09), r=2.4, pah=1.4)
    s.yazi(x + b / 2, y + b / 2 + 2.4, yazi, 6.6, "#b9bcc2", hiza="orta", kalinlik=0)


def tantal(s, x, y, w, h, zk):
    s.kutu(x - 2, y + 1, w + 4, h - 2, zk + 1.6, LEHIM, r=0.5, pah=0.5)
    s.kutu(x, y, w, h, zk + 7, Malzeme("#c08a2e", 0.45), r=0.8, pah=0.8)
    s.kutu(x + 1, y + 0.6, 2.6, h - 1.2, zk + 7.1, Malzeme("#5b3b12", 0.5), r=0.3, pah=0.2)


def izler(s, alan, yollar, engeller=(), n=240, tohum=3):
    """Lehim maskesi altındaki bakır: verilen veri yolları + sık, 45 derece kıvrılan izler."""
    x0, y0, x1, y1 = alan
    rng = random.Random(tohum)
    vialar = []

    def ciz(p):
        p.setBrush(Qt.NoBrush)
        kalem = QPen(QColor(255, 255, 255), 1.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        for noktalar, (kx, ky), adet in yollar:
            p.setPen(kalem)
            for i in range(adet):
                k = (i - (adet - 1) / 2)
                yol = QPainterPath(QPointF(noktalar[0][0] + kx * k, noktalar[0][1] + ky * k))
                for a, b in _pahli([(a + kx * k, b + ky * k) for a, b in noktalar])[1:]:
                    yol.lineTo(a, b)
                p.drawPath(yol)
        for _ in range(n):
            x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
            yon = rng.choice(((1, 0), (0, 1), (-1, 0), (0, -1)))
            adet, uz = rng.choice((1, 1, 2, 3, 4)), rng.uniform(14, 90)
            capraz, son, yan = rng.uniform(4, 22), rng.uniform(8, 70), rng.choice((-1, 1))
            p.setPen(QPen(QColor(255, 255, 255, rng.randint(120, 230)), rng.choice((0.8, 0.8, 1.0, 1.8)),
                          Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            for i in range(adet):
                ox, oy = (0, i * 2.6) if yon[0] else (i * 2.6, 0)
                nk = [(x + ox, y + oy)]
                nk.append((nk[0][0] + yon[0] * uz, nk[0][1] + yon[1] * uz))
                yv = (yan, 0) if yon[1] else (0, yan)
                nk.append((nk[1][0] + (yon[0] + yv[0]) * capraz, nk[1][1] + (yon[1] + yv[1]) * capraz))
                nk.append((nk[2][0] + yon[0] * son, nk[2][1] + yon[1] * son))
                p.drawPolyline(QPolygonF([QPointF(a, b) for a, b in nk]))
                vialar.extend((nk[0], nk[-1]))
    s.bakir(ciz, x=x0, y=y0, w=x1 - x0, h=y1 - y0)

    def bos(q):
        return (x0 + 4 < q[0] < x1 - 4 and y0 + 4 < q[1] < y1 - 4
                and not any(a - 2 < q[0] < c + 2 and b - 2 < q[1] < d + 2 for a, b, c, d in engeller))
    vialar = [q for q in vialar if bos(q)]
    s.bakir(lambda p: [p.drawEllipse(QPointF(*q), 1.9, 1.9) for q in vialar], x=x0, y=y0, w=x1 - x0, h=y1 - y0)
    s.baski(lambda p: [p.drawEllipse(QPointF(*q), 0.75, 0.75) for q in vialar], "#0b0c0d", kalinlik=-0.8,
            puruz=0.8, x=x0, y=y0, w=x1 - x0, h=y1 - y0)


def _pahli(nk, c=7):
    """Dik köşeleri 45 derece kırar."""
    sonuc = [nk[0]]
    for a, b, d in zip(nk, nk[1:], nk[2:]):
        for u in (a, d):
            boy = math.hypot(u[0] - b[0], u[1] - b[1]) or 1
            k = min(c, boy / 2) / boy
            sonuc.append((b[0] + (u[0] - b[0]) * k, b[1] + (u[1] - b[1]) * k))
    return sonuc + [nk[-1]]
