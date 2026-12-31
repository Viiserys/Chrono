# -*- coding: utf-8 -*-
"""
README'deki ekran görüntülerini üretir ve ekran/ klasörüne yazar.

Uydurma örnek kayıtlarla geçici bir klasörde çalışır; gerçek calisma_kaydi.csv
ve durum.json dosyalarına dokunmaz.

Kullanım: python gorsel/ekran_goruntusu.py
"""
import json
import math
import os
import random
import sys
import tempfile
from datetime import date, timedelta

os.environ["QT_SCALE_FACTOR"] = "1.5"
KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KOK)

from PySide6.QtCore import Qt                                                 # noqa: E402
from PySide6.QtGui import QColor, QPainter, QPixmap                           # noqa: E402
from PySide6.QtWidgets import QApplication                                    # noqa: E402

import kronometre as uyg                                                      # noqa: E402

EKRAN = os.path.join(KOK, "ekran")
ZEMIN = QColor(30, 34, 42)


def ornek_veri(klasor):
    r, bugun = random.Random(12), date.today()
    satirlar = ["tarih,toplam_saniye,oturum_sayisi"]
    for i in range(560, 0, -1):
        gun, mevsim = bugun - timedelta(days=i), .62 + .3 * math.sin(i / 38)
        if r.random() < (.55 if gun.weekday() >= 5 else .86) * (.72 + .4 * mevsim):
            satirlar.append(f"{gun},{int(r.triangular(1500, 27000, 9000 + 9000 * mevsim))},{r.randint(1, 4)}")
    satirlar.append(f"{bugun},7260,1")
    with open(os.path.join(klasor, "calisma_kaydi.csv"), "w", encoding="utf-8") as f:
        f.write("\n".join(satirlar) + "\n")
    with open(os.path.join(klasor, "durum.json"), "w", encoding="utf-8") as f:
        json.dump({"tema": "mavi", "hedef_saat": 5, "mola_calisma_dk": 60, "mola_dk": 5}, f)


def cek(pencere):
    """Pencerenin görüntüsü, piksel boyutunda ve saydam zeminli."""
    pencere.setAttribute(Qt.WA_DontShowOnScreen)
    pencere.show()
    QApplication.processEvents()
    pm = pencere.grab()
    pm.setDevicePixelRatio(1)
    return pm


def yan_yana(resimler, sutun, bosluk=24):
    g, y = resimler[0].width(), resimler[0].height()
    satir = -(-len(resimler) // sutun)
    pm = QPixmap(sutun * (g + bosluk) + bosluk, satir * (y + bosluk) + bosluk)
    pm.fill(ZEMIN)
    p = QPainter(pm)
    for i, resim in enumerate(resimler):
        p.drawPixmap(bosluk + i % sutun * (g + bosluk), bosluk + i // sutun * (y + bosluk), resim)
    p.end()
    return pm


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    os.makedirs(EKRAN, exist_ok=True)
    uyg.OdakModu._profil = staticmethod(lambda yeni=None: None)               # Windows ayarına dokunma
    uyg.buzzer_cal = lambda *a: None
    with tempfile.TemporaryDirectory() as klasor:
        ornek_veri(klasor)
        uyg.CSV_YOLU = os.path.join(klasor, "calisma_kaydi.csv")
        uyg.DURUM_YOLU = os.path.join(klasor, "durum.json")
        uyg.YEDEK_KLASORU = os.path.join(klasor, "yedek")
        w = uyg.KronometreWidget()
        w.tepsi.hide()
        w._tema_ayarla("mavi")
        w.krono.baslat()
        w.krono.oturum = 5025.1
        cek(w.kart).save(os.path.join(EKRAN, "kart.png"))
        w.gecmis_ac()
        cek(w.gecmis).save(os.path.join(EKRAN, "gecmis.png"))
        w.gecmis.hide()
        temalar = []
        for ad in uyg.TEMALAR:
            w._tema_ayarla(ad)
            temalar.append(cek(w))
        yan_yana(temalar, 2).save(os.path.join(EKRAN, "temalar.png"))
        uyg.logo_resmi(256, uyg.TEMALAR["mavi"]).save(os.path.join(EKRAN, "logo.png"))
        w.krono.duraklat()
    print("yazıldı:", EKRAN)


if __name__ == "__main__":
    main()
