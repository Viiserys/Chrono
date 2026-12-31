# -*- coding: utf-8 -*-
"""
Uygulamanın gerçekçi görsellerini hesaplayıp gorsel/cikti/ klasörüne yazar:
Basys 3 kartı, küçük kronometre, geçmiş penceresi ve logo. Hepsi buradaki kodla üretilir, dışarıdan
hiçbir resim kullanılmaz.

Kullanım:  python gorsel/uret.py [kart|mini|gecmis|logo] [--taslak]
Ardından:  python ikon_uret.py   (logo -> kronometre.ico)
"""
import os
import sys

BURASI = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [BURASI, os.path.dirname(BURASI)]

import parcalar as pr                                                         # noqa: E402
from PySide6.QtCore import QPointF, QRectF, Qt                                # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen     # noqa: E402
from studyo import (ALTIN, CAM, CELIK, CELIK_MAT, GRAFIT, KIRMIZI, LEHIM, MASKE, MAVI,   # noqa: E402
                    SIYAH, SIYAH_PARLAK, Malzeme, Sahne)

import kronometre as uyg                                                      # noqa: E402

CIKTI = os.path.join(BURASI, "cikti")
TASLAK = "--taslak" in sys.argv
Z = 6.0                                      # kart yüzeyinin masadan yüksekliği


def kaydet(img, ad, olcek, saydamlik=None, kalite=91):
    """Resmi son boyuta küçültüp (kenar yumuşatma) yazar. Büyük kart resimleri yer
    tutmasın diye renk JPEG, bütün temalarda aynı olan saydamlık ayrı PNG olur."""
    if olcek != 1:
        img = img.scaled(round(img.width() * olcek), round(img.height() * olcek),
                         Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    os.makedirs(CIKTI, exist_ok=True)
    img = img.convertToFormat(QImage.Format_ARGB32)
    yol = os.path.join(CIKTI, ad)
    if ad.endswith(".jpg"):
        if saydamlik:
            alfa = img.convertToFormat(QImage.Format_Alpha8)
            alfa.reinterpretAsFormat(QImage.Format_Grayscale8)
            alfa.save(os.path.join(CIKTI, saydamlik), "PNG")
        img.convertToFormat(QImage.Format_RGB32).save(yol, "JPG", kalite)
    else:
        img.save(yol, "PNG")
    print(ad, img.width(), "x", img.height(), os.path.getsize(yol) // 1024, "KB", flush=True)


def temalar():
    return ("mavi",) if TASLAK else tuple(uyg.TEMALAR)


# ----------------------------------------------------------------------------
# Basys 3
# ----------------------------------------------------------------------------

def basys(S, acik):
    """acik=True: anahtarlar yukarı, düğmeler bırakılmış; False: tersi.
    Uygulama her parçayı durumuna göre bu iki resimden birinden keser."""
    K = uyg.KartPenceresi
    s = Sahne(K.KW, K.KH, S)
    B = K.KART
    r = {ad: b[0] for ad, b in K.BLOKLAR.items()}
    lx = [K._led_x(i) for i in range(16)]

    delik = [(x, y, 5.2) for x in (B.x() + 17, B.right() - 17) for y in (B.y() + 17, B.bottom() - 13)]
    pr.kart(s, B.x(), B.y(), B.width(), B.height(), Z, 5, delik)

    # Bakır izler
    yollar = [(n, (kx * 0.95, ky * 0.95), 6) for n, (kx, ky) in K.YOLLAR.values()]
    for i in range(16):                              # LED ve anahtarlara tek tek iz
        yollar.append((((495 + (7.5 - i) * 1.3, 330), (495 + (7.5 - i) * 1.3, 372 - abs(7.5 - i) * 0.1),
                        (lx[i] + 9, 374 + (abs(7.5 - i)) * 0.7), (lx[i] + 9, 404)), (0, 0), 1))
    engel = [(q.x(), q.y(), q.right(), q.bottom()) for q in r.values()] + [(200, 376, 830, 504)]
    pr.izler(s, (B.x() + 4, B.y() + 4, B.right() - 4, B.bottom() - 4), yollar, engel, 230)

    # Serigrafi
    y_ = s.yazi
    alan = dict(x=B.x(), y=B.y(), w=B.width(), h=B.height())

    def cizgiler(p):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255), 0.9))
        for q in (r["ekran"].adjusted(-3, -3, 3, 3), QRectF(281, 108, 54, 54), QRectF(633, 167, 52, 50),
                  r["guc"].adjusted(-3, -3, 3, 3), QRectF(164, 74, 30, 50), r["mod"].adjusted(-1, -1, 1, 1),
                  r["prog"].adjusted(-3, -3, 3, 3), K.CIP.adjusted(-7, -7, 7, 7)):
            p.drawRect(q)
        for ad in ("btnc", "btnl", "btnr", "btnu", "btnd"):
            p.drawRect(r[ad].adjusted(-3, -3, 3, 3))
        for i in range(16):
            p.drawRect(QRectF(lx[i] - 19.2, 405.5, 38.4, 73))
        for ust, alt, _ in K.GRUPLAR:
            if ust != alt:
                p.drawLine(QPointF(lx[ust] - 17, 482.5), QPointF(lx[alt] + 17, 482.5))
        p.setBrush(QColor(255, 255, 255))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(432, 338, 142, 30), 3, 3)
    s.baski(cizgiler, "serigrafi", **alan)
    s.yazi(503, 361.5, "BASYS 3", 25, "kart", hiza="orta", font="Arial Black", kalin=False)
    for ust, alt, metin in K.GRUPLAR:
        y_((lx[ust] + lx[alt]) / 2, 492.5, metin, 7.6, hiza="orta")
    for i in range(16):
        y_(lx[i] - 6, 402.5, f"SW{i}", 6.4, hiza="orta")
        y_(lx[i] - 6.5, 378, f"LD{i}", 5.4, kalin=False, hiza="sag")
    y_(682, 262, "HEDEF +", 8.6), y_(682, 362, "HEDEF -", 8.6)
    y_(607, 338.5, "SIFIRLA", 8.2, hiza="orta"), y_(709, 338.5, "MOLA", 8.2, hiza="orta")
    y_(658, 246, "BTNU (T18)", 5.6, kalin=False, hiza="orta"), y_(716, 290, "BTNR (T17)", 5.6, kalin=False, hiza="orta")
    y_(604, 290, "BTNL (W19)", 5.6, kalin=False, hiza="orta")
    y_(209, 298, "DISP1", 7), y_(235, 154.5, "SW16 GÜÇ", 7, hiza="orta")
    y_(259, 88, "ON", 6.6), y_(259, 138, "OFF", 6.6), y_(179, 134, "JP2", 6.6, hiza="orta")
    y_(340, 80, "J4 USB-JTAG", 7), y_(727, 140, "JP1", 7, hiza="orta"), y_(765, 126, "PROG", 7.6, hiza="orta")
    y_(806, 116, "DONE", 6.6, hiza="orta"), y_(141, 120, "PWR", 6.2)
    y_(152, 126, "JA", 9), y_(152, 264, "JXADC", 9), y_(799, 126, "JB", 9), y_(799, 264, "JC", 9)
    y_(708, 206, "GEÇMİŞ: VGA", 7), y_(708, 216, "TEMA: PROG", 7)
    for k, (a, b) in enumerate(((206, 228), (206, 240), (206, 252))):
        y_(a, b, ("FPGA KRONOMETRE", "Artix-7 çalışma kartı", "Rev. F   2026")[k], (9.6, 6.8, 6.8)[k], kalin=k == 0)

    # Yongalar ve küçük parçalar
    pr.yonga(s, 287, 114, 42, 42, Z, 12, ("FTDI", "FT2232HQ", "2643-C"), 5.4)
    pr.yonga(s, 640, 174, 36, 36, Z, 10, ("PIC24FJ", "128GB106"), 4.8)
    pr.yonga(s, 566, 196, 26, 20, Z, 5, ("S25FL", "032P"), 4.6, yanlar="yatay")
    pr.yonga(s, 214, 172, 22, 22, Z, 6, ("LTC", "3633"), 4.6)
    pr.kristal(s, 588, 226, 26, 11, Z, "100.000")
    pr.kristal(s, 344, 118, 24, 10, Z, "12.000")
    pr.bobin(s, 250, 170, 17, Z, "1R0"), pr.bobin(s, 250, 192, 17, Z, "2R2")
    pr.tantal(s, 276, 172, 16, 9, Z), pr.tantal(s, 276, 186, 16, 9, Z), pr.tantal(s, 276, 200, 16, 9, Z)
    ko = K.CIP
    pr.sirali(s, ko.x() + 6, ko.y() - 13, Z, 9, 9.4, 0, True, "c", 0.85)
    pr.sirali(s, ko.x() - 15, ko.y() + 28, Z, 7, 0, 7, False, "ccr", 0.85)
    pr.sirali(s, ko.right() + 15, ko.y() + 44, Z, 6, 0, 7, False, "ccr", 0.85)
    pr.sirali(s, ko.x() + 8, ko.bottom() + 22, Z, 4, 9, 0, True, "r", 0.85)
    pr.sirali(s, ko.x() + 66, ko.bottom() + 16, Z, 4, 8, 0, True, "c", 0.85)
    pr.sirali(s, 344, 138, Z, 4, 9, 0, True, "rrc"), pr.sirali(s, 344, 152, Z, 4, 9, 0, True, "r")
    pr.sirali(s, 206, 206, Z, 6, 8, 0, True, "ccr"), pr.sirali(s, 206, 266, Z, 14, 11, 0, True, "r")
    pr.sirali(s, 206, 280, Z, 7, 11, 0, True, "r")
    pr.sirali(s, 692, 176, Z, 4, 9, 0, True, "rc"), pr.sirali(s, 600, 178, Z, 4, 8, 0, True, "cr")
    pr.sirali(s, 590, 246, Z, 3, 9, 0, True, "c")
    pr.sirali(s, 434, 316, Z, 5, 9, 0, True, "r"), pr.sirali(s, 540, 316, Z, 4, 9, 0, True, "rc")
    for i in range(16):
        pr.pasif(s, lx[i] + 10, 386, Z, True, "r", 0.85)
        pr.led_smd(s, lx[i], 385, Z)
    pr.led_smd(s, 148, 106, Z), pr.led_smd(s, 806, 98, Z)

    # Pmod soketleri
    pr.pmod_soketi(s, 98, 131, 58, 98, Z, True), pr.pmod_soketi(s, 98, 269, 58, 98, Z, True)
    pr.pmod_soketi(s, 812, 131, 58, 98, Z, False), pr.pmod_soketi(s, 812, 269, 58, 98, Z, False)

    # Konnektörler
    q = r["jtag"]
    pr.mikro_usb(s, q.x() + 4, q.y(), q.width() - 8, q.height() - 4, Z)
    q = r["vga"]
    kablo = list(pr.bezier((q.right() - 40, 26), (690, 6), (790, 46), (896, 30)))
    s.boru(kablo, 6.4, [Z + 30 - 20 * min(1, i / 40) for i in range(len(kablo))], Malzeme("#1b1c1f", 0.38))
    for i in range(6):                               # fişin kablo koruması
        a = kablo[3 + i * 2]
        s.silindir(a[0], a[1], 8.6 - i * 0.3, Z + 37 - i * 0.9, Malzeme("#1a4aa8", 0.4), pah=3)
    pr.vga(s, q.x(), q.y(), q.width(), q.height(), Z)
    s.yazi(q.center().x(), q.y() + 95, "GEÇMİŞ", 10.5, "#c9ccd2", hiza="orta")
    q = r["klavye"]
    pr.usb_a(s, q.x(), q.y(), q.width(), q.height(), Z)
    s.yazi(q.center().x(), q.bottom() - 9, "KLAVYE", 8, "#33363c", hiza="orta", kalinlik=-0.1)

    # Güç, JP2, JP1, PROG
    pr.pin_basligi(s, 174, 77, 4, Z, ara=10.5)
    pr.jumper(s, 171, 88, 15.5, 30, Z)
    q = r["guc"]
    pr.kayar_anahtar(s, q.x(), q.y(), q.width(), q.height(), Z, acik)
    q = r["mod"]
    pr.pin_basligi(s, q.center().x() - 4.75, q.y(), 6, Z, ara=9.6)
    pr.jumper(s, q.center().x() - 8, q.y() + (1 if acik else 27), 16, 29, Z)
    q = r["prog"]
    pr.dokunmatik(s, q.x() + 2, q.y() + 2, q.width() - 4, Z, not acik, KIRMIZI)

    for ad in ("btnc", "btnl", "btnr", "btnu", "btnd"):
        q = r[ad]
        pr.dokunmatik(s, q.x(), q.y(), q.width(), Z, not acik)
    for i in range(16):
        pr.kayar_anahtar(s, lx[i] - 18, 407, 36, 70, Z, acik)

    q = r["ekran"]
    h = K._haneler()
    pr.ekran7(s, q.x(), q.y(), q.width(), q.height(), Z, h, 32, 49, 312, 5.4,
              noktalar=[(x + 36.5, 358.5, 2.7) for x in h])
    pr.bga(s, ko.x(), ko.y(), ko.width(), ko.height(), Z)

    # Pmod modülleri: buzzer, potansiyometre, OLED
    for ad in ("buzzer", "pot"):
        q = r[ad]
        zm = 17
        s.kutu(q.right() - 6, q.y() + 12, 14, q.height() - 24, Z + 21, SIYAH, r=1, pah=0.8)
        for i in range(6):
            s.boru([(q.right() - 4, q.y() + 20 + i * 9), (100, q.y() + 20 + i * 9)], 1.2, Z + 14, ALTIN)
        pr.kart(s, q.x(), q.y(), q.width(), q.height(), zm, 4, [(q.x() + 7, q.y() + 7, 2.4), (q.x() + 7, q.bottom() - 7, 2.4)])
        pr.izler(s, (q.x() + 3, q.y() + 3, q.right() - 3, q.bottom() - 3), [], (), 16, tohum=len(ad))
        pr.sirali(s, q.right() - 12, q.y() + 14, zm, 3, 0, 8, True, "rc", 0.8)
    q = r["buzzer"]
    cx, cy = q.x() + 41, q.y() + 37
    s.silindir(cx, cy, 28, zm + 26, Malzeme("#18191c", 0.40, tane=0.04), pah=2.4)
    s.silindir(cx, cy, 24.5, zm + 25.3, Malzeme("#18191c", 0.45, tane=0.04), oy=True)
    s.silindir(cx, cy, 23.4, zm + 26.2, Malzeme("#1b1c20", 0.40, tane=0.04), pah=1.0)
    s.silindir(cx, cy, 4.6, zm + 8, Malzeme("#050506", 0.8), oy=True)
    s.yazi(q.x() + 41, q.bottom() - 6.5, "BUZZER", 8.6, hiza="orta")
    s.yazi(cx + 14, cy + 17, "+", 13, "#c4c7cd", hiza="orta")
    q = r["pot"]
    cx, cy = q.x() + 43, q.y() + 38
    s.kutu(cx - 21, cy - 21, 42, 42, zm + 9, CELIK_MAT, r=2, pah=1.2)

    def kademe(p):
        import math
        for i in range(len(K.HEDEFLER)):
            a = math.radians(-135 + 270 * i / (len(K.HEDEFLER) - 1))
            p.save()
            p.translate(cx, cy)
            p.rotate(math.degrees(a))
            p.drawRect(QRectF(-0.7, -35, 1.4, 5))
            p.restore()
    s.baski(kademe, "serigrafi", x=q.x(), y=q.y(), w=q.width(), h=q.height())
    s.silindir(cx, cy, 25.5, zm + 24, Malzeme("#16171a", 0.42), pah=1.6, tirtil=44, derinlik=0.9)
    s.silindir(cx, cy, 20.5, zm + 26.5, Malzeme("#26282d", 0.30), pah=2.4)
    s.yazi(cx, q.bottom() - 6, "HEDEF (SA)", 8, hiza="orta")

    # Pmod OLED
    q = QRectF(866, 246, 238, 146)
    zo = 24
    s.kutu(q.x() - 12, q.y() + 26, 20, 90, Z + 21, SIYAH, r=1, pah=0.8)
    pr.kart(s, q.x(), q.y(), q.width(), q.height(), zo, 5,
            [(q.x() + 8, q.y() + 8, 2.6), (q.right() - 8, q.y() + 8, 2.6), (q.x() + 8, q.bottom() - 8, 2.6), (q.right() - 8, q.bottom() - 8, 2.6)])
    pr.izler(s, (q.x() + 3, q.y() + 3, q.right() - 3, q.bottom() - 3), [], (), 40, tohum=8)
    s.kutu(872, 252, 226, 121, zo + 3.2, Malzeme("#1e2024", 0.3), r=1.6, pah=0.8)
    s.kutu(873, 253, 224, 119, zo + 4.0, CAM, r=1.2, pah=0.9)
    s.kutu(955, 372, 60, 7, zo + 1.2, Malzeme("#a4642a", 0.35), r=0.6, pah=0.4)
    s.yazi(q.center().x(), q.bottom() - 4.6, "PMOD OLED", 7.6, hiza="orta")
    pr.sirali(s, q.x() + 26, q.bottom() - 8, zo, 5, 9, 0, True, "rc", 0.85), pr.sirali(s, q.right() - 64, q.bottom() - 8, zo, 5, 9, 0, True, "c", 0.85)

    # Monitör
    q = r["monitor"]
    s.kutu(q.x(), q.y(), q.width(), q.height() - 14, 20, Malzeme("#1c1d21", 0.38, tane=0.03), r=6, pah=2.6)
    s.kutu(q.x() + 7, q.y() + 7, q.width() - 14, q.height() - 34, 17, Malzeme("#050506", 0.3), r=1.5, oy=True)
    s.kutu(q.x() + 8, q.y() + 8, q.width() - 16, q.height() - 36, 18, CAM, r=1, oy=True)
    s.yazi(q.center().x(), q.bottom() - 18.5, "VGA MONİTÖR", 6.4, "#8d9097", hiza="orta")
    for i in range(3):
        s.silindir(q.right() - 18 - i * 9, q.bottom() - 21, 2.2, 21, GRAFIT, pah=0.6)
    return s


def temali_uret(ad, sahne, S, son, ornek=16):
    """Bir sahneyi iki durumda (a: anahtar açık / düğme boşta, b: tersi) ve her temada üretir."""
    for durum in "ab":
        s = sahne(S, durum == "a")
        s.hesapla(8 if TASLAK else ornek)
        for tema in temalar():
            t = uyg.TEMALAR[tema]
            kaydet(s.resim(t.kart_rengi, "#15181c" if t.acik else "#eef0ec"), f"{ad}_{tema}_{durum}.jpg", son,
                   f"{ad}_saydamlik.png")


def kart_uret():
    temali_uret("kart", basys, *((2.0, 1.0) if TASLAK else (3.0, 2 / 3)))


# ----------------------------------------------------------------------------
# Küçük kronometre
# ----------------------------------------------------------------------------

def kucuk_kart(S, acik):
    K = uyg.KronometreWidget
    s = Sahne(uyg.W, uyg.H, S, kamera=(uyg.W / 2, uyg.H / 2 + 260, 1300))
    pr.kart(s, 3, 3, uyg.W - 9, uyg.H - 9, Z, 6)
    d, c = K.DISPLAY, K.CIP
    alan = (6, 6, uyg.W - 9, uyg.H - 9)
    yollar = [(((205, 28), (190, 28)), (0, 1), 6), (((222, 56), (222, 64)), (1, 0), 6),
              (((212, 56), (212, 64), (150, 64), (150, 70)), (1, 1), 6), (((205, 46), (194, 46), (194, 60), (71, 60), (71, 64)), (1, -1), 3)]
    pr.izler(s, alan, yollar, [(d.x(), d.y(), d.right(), 116), (c.x(), c.y(), c.right(), c.bottom())], 46, tohum=5)

    def cizgi(p):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255), 0.7))
        for q in (K.BTN0, K.BTN1):
            p.drawRect(q.adjusted(-2, -2, 2, 2))
        p.drawRect(c.adjusted(1, 1, -1, -1))
    s.baski(cizgi, "serigrafi")
    q = d
    haneler = [(x, y) for iki, x, y in K._rakam_konumlari() if not iki]
    iki = [(x + 4, y + dy, 2.1) for i, x, y in K._rakam_konumlari() if i for dy in (11, 23)]
    pr.ekran7(s, q.x(), q.y(), q.width(), q.height(), Z, [x for x, _ in haneler], 20, 34, haneler[0][1], 3.7, boy=11, noktalar=iki)
    s.kutu(10, 58, 178, 3.4, Z + 2.2, SIYAH, r=1.6, pah=0.5)                   # hedef çubuğunun ışık kanalı
    s.kutu(11, 58.8, 176, 1.8, Z + 1.4, SIYAH_PARLAK, r=0.8, oy=True)
    for q in (K.BTN0, K.BTN1):
        pr.dokunmatik(s, q.x() + 2, q.y() + 1, 26, Z, not acik)
    pr.yonga(s, c.x() + 7, c.y() + 7, 34, 34, Z, 9, ("ARTIX-7", "KRONO"), 6, uz=3.4)
    pr.kristal(s, 260, 13, 10, 24, Z)
    for i in range(8):
        pr.led_smd(s, 104 + i * 13, 74, Z, b=0.8)
        pr.pasif(s, 104 + i * 13, 96, Z, True, "r", 0.85)
    for x in (231, 256):
        pr.led_smd(s, x, 74, Z, b=0.95)
        pr.pasif(s, x, 96, Z, True, "r", 0.85)
    y_ = s.yazi
    y_(29, 101, "BTN0", 7, hiza="orta"), y_(71, 101, "BTN1", 7, hiza="orta")
    y_(29, 109, "BAŞLAT", 6, kalin=False, hiza="orta"), y_(71, 109, "SIFIRLA", 6, kalin=False, hiza="orta")
    y_(100, 89, "LD7", 6.4), y_(199, 89, "LD0", 6.4, hiza="sag"), y_(150, 89, "DAKİKA", 5.6, kalin=False, hiza="orta")
    y_(231, 89, "CLK", 6.4, hiza="orta"), y_(256, 89, "HOLD", 6.4, hiza="orta")
    return s


def mini_uret():
    temali_uret("mini", kucuk_kart, 6.0, 0.5)


# ----------------------------------------------------------------------------
# Geçmiş kartı: RGB LED matrisi, OLED'ler, LCD paneller, yıl göstergesi
# ----------------------------------------------------------------------------

def gecmis_karti(S, acik):
    G = uyg.GecmisPenceresi
    s = Sahne(G.GW, G.GH, S)
    w, h = G.GW - 10, G.GH - 12
    pr.kart(s, 4, 4, w, h, Z, 6, [(x, y, 5) for x in (18, w - 10) for y in (h - 9,)] + [(18, 17, 5)])
    ekranlar = G.OLED + [G.BILGI, G.GRAFIK1, G.GRAFIK2, G.LISTE]
    engel = [(q.x(), q.y(), q.right(), q.bottom()) for q in ekranlar + [G.MATRIS, G.ETIKET, G.YIL, G.GERI, G.ILERI, G.KAPAT]]
    cip = QRectF(430, 16, 40, 40)
    yollar = [(((472, 33), (606, 33), (606, 67), (888, 67), (888, 190)), (2, -2), 3),
              (((440, 56), (440, 67), (14, 67), (14, 340)), (2, 2), 3),
              (((450, 56), (450, 74)), (1, 0), 5), (((452, 350), (452, 660)), (2, 0), 4), (((888, 330), (888, 650)), (2, 0), 3),
              (((14, 345), (14, 650)), (2, 0), 3), (((60, 677), (840, 677)), (0, 2), 4)]
    for sat in range(8):                             # matrisin satır hatları
        yollar.append((((40, G.MY - 1.5 + sat * G.ADIM), (868, G.MY - 1.5 + sat * G.ADIM)), (0, 1.1), 2))
    pr.izler(s, (8, 8, w, h), yollar, engel, 190, tohum=6)

    def cizgi(p):
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255), 0.9))
        for q in (G.GERI, G.ILERI, G.KAPAT, G.YIL, cip.adjusted(-5, -5, 5, 5)):
            p.drawRect(q.adjusted(-3, -3, 3, 3) if q is not G.YIL else q.adjusted(-2.5, -2.5, 2.5, 2.5))
        p.drawRect(QRectF(G.MX - 4, G.MY - 4, 54 * G.ADIM + 5, 7 * G.ADIM + 5))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawRoundedRect(G.ETIKET, 3, 3)
    s.baski(cizgi, "serigrafi")
    y_ = s.yazi
    y_(G.ETIKET.center().x(), G.ETIKET.y() + 23.5, "ÇALIŞMA GEÇMİŞİ", 20.5, "kart", hiza="orta", font="Arial Black", kalin=False)
    y_(276, 31, "STUDY_LOG", 9.6), y_(276, 43, "53 x 7 RGB LED matrisi", 6.8, kalin=False), y_(276, 53, "Rev. F   2026", 6.8, kalin=False)
    for sat, ad in ((0, "PZT"), (2, "ÇAR"), (4, "CUM"), (6, "PAZ")):
        y_(26, G.MY + sat * G.ADIM + 9, ad, 7.4)
    y_(633, 330, "ÇALIŞMADIM", 7.6, hiza="sag")
    y_(G.GRAFIK1.x() + 1, G.GRAFIK1.y() - 6, "SON 14 GÜN (SAAT, KESİKLİ ÇİZGİ: HEDEF)", 7.8)
    y_(648, 63, "YIL -", 6.4, hiza="orta"), y_(822, 63, "YIL +", 6.4, hiza="orta"), y_(866, 63, "KAPAT", 6.4, hiza="orta")
    y_(450, 688, "BASYS 3 ÇALIŞMA KAYDI", 7.4, hiza="orta")

    # Sürücü yonga ve küçük parçalar
    pr.yonga(s, cip.x(), cip.y(), 40, 40, Z, 11, ("LED", "SÜRÜCÜ", "TLC5955"), 5.4)
    pr.kristal(s, 486, 20, 24, 10, Z, "12.000")
    pr.sirali(s, 490, 42, Z, 6, 9, 0, True, "rrc"), pr.sirali(s, 560, 42, Z, 4, 9, 0, True, "c")
    pr.sirali(s, 408, 24, Z, 5, 0, 7, False, "c", 0.85), pr.bobin(s, 380, 18, 17, Z, "4R7"), pr.bobin(s, 380, 38, 17, Z, "2R2")
    pr.tantal(s, 540, 18, 16, 9, Z), pr.tantal(s, 562, 18, 16, 9, Z), pr.tantal(s, 584, 18, 16, 9, Z)
    pr.sirali(s, 60, 686, Z, 14, 10, 0, True, "rc", 0.9), pr.sirali(s, 700, 686, Z, 14, 10, 0, True, "cr", 0.9)
    for x in (230, 560):
        pr.yonga(s, x, 676, 30, 11, Z, 5, ("74HC595",), 4.6, boy=4, uz=3, yanlar="dikey")

    # 54 x 7 RGB LED (WS2812B) ve açıklama LED'leri
    for i in range(54):
        for j in range(7):
            pr.rgb_led(s, G.MX + 6 + i * G.ADIM, G.MY + 6 + j * G.ADIM, Z)
    for x, y in G.ACIKLAMA:
        pr.rgb_led(s, x, y, Z)

    # Ekranlar: siyah çerçeve + cam (cam yüksekliği uygulamadaki CAM_Z)
    for q in ekranlar:
        kucuk = q.height() < 60
        c = 2.6 if kucuk else 4.6
        if not kucuk:
            for sx in (q.x() + 12, q.right() - 24):  # panel tutucuları
                s.kutu(sx, q.y() - 3, 12, q.height() + 6, Z + 3, CELIK_MAT, r=1, pah=0.6)
        s.kutu(q.x(), q.y(), q.width(), q.height(), G.CAM_Z + 1.6, Malzeme("#1b1c20", 0.36, tane=0.02), r=2.2, pah=1.2)
        s.kutu(q.x() + c, q.y() + c, q.width() - 2 * c, q.height() - 2 * c, G.CAM_Z, CAM, r=1.4, oy=True)

    # Yıl göstergesi ve düğmeler
    q = G.YIL
    pr.ekran7(s, q.x(), q.y(), q.width(), q.height(), Z, G._haneler(), 19, 31, q.y() + 6.5, 3.6, boy=11)
    for q, tepe in ((G.GERI, None), (G.ILERI, None), (G.KAPAT, KIRMIZI)):
        pr.dokunmatik(s, q.x() + 1, q.y() + 1, 30, Z, not acik, tepe)
    return s


def gecmis_uret():
    temali_uret("gecmis", gecmis_karti, *((2.0, 1.0) if TASLAK else (3.0, 2 / 3)))


# ----------------------------------------------------------------------------
# Logo: kronometreye dönüşmüş gerçek bir çip
# ----------------------------------------------------------------------------

def logo_sahnesi(S, kucuk):
    """128x128. Epoksi çip gövdesi, altın kaplama bacaklar, çelik kadran çerçevesi,
    tepede tırtıllı kurma kolu. Işıklı halka ve ibreyi uygulama canlı çizer."""
    s = Sahne(128, 128, S, kamera=(64, 64 + 70, 620))
    cx, cy = uyg.LOGO_MERKEZ
    n, en, uz = (3, 6.4, 13) if kucuk else (7, 2.15, 14)
    g = 41 if kucuk else 40                          # gövdenin yarı kenarı
    for i in range(n):
        t = (i + 0.5) / n * 2 - 1
        k = t * (g - 7)
        for sx in (-1, 1):
            s.boru([(cx + sx * (g - 3), cy + k), (cx + sx * (g + uz * 0.45), cy + k), (cx + sx * (g + uz), cy + k)],
                   en, [11, 10, 4], ALTIN)
        s.boru([(cx + k, cy + g - 3), (cx + k, cy + g + uz * 0.4), (cx + k, cy + g + uz * 0.85)], en, [11, 10, 4], ALTIN)
        if abs(k) > 13:
            s.boru([(cx + k, cy - g + 3), (cx + k, cy - g - uz * 0.4), (cx + k, cy - g - uz * 0.85)], en, [11, 10, 4], ALTIN)
    # Kurma kolu: boyun ve tırtıllı başlık
    s.boru([(cx, cy - g + 4), (cx, cy - g - 9)], 5.6, 15, CELIK)
    s.kutu(cx - 13, cy - g - 20, 26, 12.5, 26, CELIK, r=3.4, pah=5)
    for i in range(6):
        s.kutu(cx - 11 + i * 4.1, cy - g - 19, 1.5, 10.5, 23.6, Malzeme("#6f747c", 0.4, 1.0), r=0.7, oy=True)
    s.kutu(cx - g, cy - g, 2 * g, 2 * g, 22, Malzeme("#1b1d21", 0.42, tane=0.05), r=7, pah=3.4)
    s.silindir(cx - g + 9, cy - g + 9, 3.2, 20.6, Malzeme("#3a3c42", 0.25), oy=True)
    s.silindir(cx, cy, 35, 28, CELIK, pah=4.2)                                   # çelik çerçeve
    s.silindir(cx, cy, 29.6, 21, Malzeme("#08090b", 0.30), oy=True)             # kadran çukuru
    if not kucuk:
        def cizgiler(p):
            for i in range(60):
                p.save()
                p.translate(cx, cy)
                p.rotate(i * 6)
                buyuk = i % 5 == 0
                p.drawRect(QRectF(-0.55 if buyuk else -0.22, -18.6, 1.1 if buyuk else 0.44, 3.6 if buyuk else 1.7))
                p.restore()
        s.baski(cizgiler, "#d9dce1", kalinlik=0)
    return s


def logo_uret():
    for kucuk in (False, True):
        s = logo_sahnesi(8.0, kucuk)
        s.hesapla(20)
        kaydet(s.resim(), f"logo_{'kucuk' if kucuk else 'buyuk'}.png", 0.5 if not kucuk else 0.25)


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)
    for ad, islev in list(globals().items()):
        if ad.endswith("_uret") and (len(sys.argv) < 2 or sys.argv[1].startswith("--") or sys.argv[1] == ad[:-5]):
            islev()
