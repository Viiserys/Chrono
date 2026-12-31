# -*- coding: utf-8 -*-
"""
Uygulama logosundan kronometre.ico dosyasını üretir (exe ve kısayol simgesi).
Logo kronometre.py içindeki logo_resmi() ile çizilir; burada yalnızca .ico'ya paketlenir.

Kullanım: python ikon_uret.py [tema]   ->  kronometre.ico (16..256 px)
Temalar : yesil, mavi (varsayılan), kirmizi, mor, turkuaz, siyah, neon, beyaz
"""
import os
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from PySide6.QtGui import QGuiApplication

from kronometre import TEMALAR, logo_resmi

BOYUTLAR = (16, 20, 24, 32, 40, 48, 60, 64, 80, 96, 128, 256)


def png_bayt(resim):
    veri = QByteArray()
    tampon = QBuffer(veri)
    tampon.open(QIODevice.WriteOnly)
    resim.save(tampon, "PNG")
    tampon.close()
    return bytes(veri)


def ico_yaz(yol, tema):
    """Çok boyutlu .ico: başlık + dizin + PNG olarak gömülü resimler."""
    pngler = [(b, png_bayt(logo_resmi(b, tema))) for b in BOYUTLAR]
    baslik = struct.pack("<HHH", 0, 1, len(pngler))
    dizin, veri = b"", b""
    konum = 6 + 16 * len(pngler)
    for boyut, png in pngler:
        b = 0 if boyut == 256 else boyut          # 256, dizinde 0 olarak yazılır
        dizin += struct.pack("<BBBBHHII", b, b, 0, 0, 1, 32, len(png), konum)
        veri += png
        konum += len(png)
    with open(yol, "wb") as f:
        f.write(baslik + dizin + veri)


if __name__ == "__main__":
    app = QGuiApplication(sys.argv)               # çizim altyapısı için gerekli
    ad = sys.argv[1] if len(sys.argv) > 1 else "mavi"
    if ad not in TEMALAR:
        sys.exit("Bilinmeyen tema: " + ad + ". Seçenekler: " + ", ".join(TEMALAR))
    hedef = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kronometre.ico")
    ico_yaz(hedef, TEMALAR[ad])
    print("yazıldı:", hedef)
