# -*- coding: utf-8 -*-
"""
FPGA Kronometre - FPGA geliştirme kartı temalı masaüstü çalışma kronometresi.

Kurulum      : pip install PySide6
Çalıştırma   : pythonw kronometre.py      (konsol penceresi olmadan)
Tek .exe     : pip install pyinstaller
               pyinstaller --onefile --windowed --name Kronometre
                           --icon kronometre.ico --exclude-module numpy
                           --add-data "gorsel/cikti;gorsel/cikti" kronometre.py
Görseller    : pip install numpy, sonra python gorsel/uret.py  (yalnızca kartın
               görünüşü değişince; çıktı gorsel/cikti klasöründe hazır durur)

Uygulamanın yanında şunlar oluşur:
  calisma_kaydi.csv : tarih,toplam_saniye,oturum_sayisi  (elle okunabilir, bütün yıllar)
  durum.json        : pencere konumu, ayarlar ve yarım kalan oturum süresi
  yedek\\           : günlük kaydın her gün alınan kopyaları (son 30 gün)

Kısayollar: Space = başlat/duraklat (molada: molayı atla), R = sıfırla, M = mola,
            G = geçmiş, T = sonraki tema, K = Basys 3 kartı / küçük kronometre, Esc = gizle. Sağ tık = menü.
"""

import ctypes
import json
import math
import os
import random
import shutil
import struct
import sys
import threading
import time
import uuid
import winsound
from datetime import date, datetime, timedelta
from datetime import time as dtime
from functools import lru_cache

from PySide6.QtCore import QLockFile, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (QAction, QActionGroup, QBrush, QColor,
                           QDesktopServices, QFont,
                           QGuiApplication, QIcon, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHeaderView,
                               QMenu, QMessageBox, QSystemTrayIcon,
                               QTableWidget, QTableWidgetItem, QWidget)

# ----------------------------------------------------------------------------
# Sabitler
# ----------------------------------------------------------------------------

# Veri dosyaları uygulamanın (.py ya da PyInstaller .exe'sinin) yanında durur.
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

CSV_YOLU = os.path.join(APP_DIR, "calisma_kaydi.csv")
DURUM_YOLU = os.path.join(APP_DIR, "durum.json")
# Hesaplanmış gerçekçi görseller (gorsel/uret.py üretir); .exe'de içine gömülüdür.
GORSEL_KLASORU = os.path.join(getattr(sys, "_MEIPASS", APP_DIR), "gorsel", "cikti")
KILIT_YOLU = os.path.join(APP_DIR, "kronometre.lock")
YEDEK_KLASORU = os.path.join(APP_DIR, "yedek")
YEDEK_SAYISI = 30          # saklanan günlük yedek sayısı

W, H = 280, 120            # ana pencere boyutu
KAYIT_ARALIGI = 60.0       # çalışırken en geç kaç saniyede bir dosyaya yazılır
UYKU_ESIGI = 120.0         # iki ölçüm arası bundan uzunsa bilgisayar uyumuştur

EN_AZ_SANIYE = 60          # bundan az çalışılan gün "çalışılmadı" sayılır
GUNLER = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]
AYLAR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos",
         "Eylül", "Ekim", "Kasım", "Aralık"]

# 7 segment tablosu: her rakam için yanan segmentler (a=üst, g=orta)
SEGMENTLER = {
    "0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc",
    "5": "afgcd", "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg",
}

# ----------------------------------------------------------------------------
# Temalar
# ----------------------------------------------------------------------------

def karistir(a, b, oran):
    """İki rengin karışımı: oran=0 -> a, oran=1 -> b."""
    return QColor(*(round(x + (y - x) * oran) for x, y in
                    zip((a.red(), a.green(), a.blue()), (b.red(), b.green(), b.blue()))))


def saydam(renk, alfa):
    return QColor(renk.red(), renk.green(), renk.blue(), alfa)


class Tema:
    """Bir temanın bütün renkleri. Kart, display, LED'ler, matris, menü, tablo ve
    tepsi simgesi renklerini yalnızca buradan alır; yeni tema eklemek için
    TEMALAR sözlüğüne bir satır eklemek yeterlidir."""

    def __init__(self, etiket, kart, yol, bakir, serigrafi, display, vurgu, bekle, mola,
                 rampa, bos="#a8261c", modul="#0c0a08", acik=False):
        self.etiket = etiket
        self.kart1, self.kart2 = (QColor(x) for x in kart)   # PCB geçişi (açık, koyu uç)
        self.kart_rengi = karistir(self.kart1, self.kart2, 1.0 if acik else 0.55).name()   # gerçekçi görsellerde lehim maskesinin rengi
        self.yol = QColor(yol)                 # lehim maskesi altındaki yollar
        self.bakir = QColor(bakir)             # via, ped ve çerçeveler
        self.serigrafi = QColor(serigrafi)     # kart üzerindeki yazılar
        self.display = QColor(display)         # 7 segment ve gösterge rakamları
        self.isik = QColor("#0f86ff") if acik else QColor(vurgu)   # karta düşen ışık (beyaz kartta koyu)
        self.vurgu = QColor(vurgu)             # yanan LED'ler, hedef çubuğu, bugün
        self.bekle = QColor(bekle)             # duraklatıldı / bekliyor
        self.mola = QColor(mola)               # mola geri sayımı
        # Matris: 0 = çalışılmadı, 1..5 = günlük hedefe göre artan parlaklık
        self.seviyeler = [QColor(bos)] + [QColor(x) for x in rampa.split()]
        self.modul = QColor(modul)             # display ve grafik modüllerinin zemini
        self.acik = acik                       # açık renkli kart mı (koyu serigrafi)
        # Türetilen renkler
        beyaz = QColor(255, 255, 255)
        self.modul_yazi = karistir(beyaz, self.kart1, 0.08)
        self.modul_solgun = karistir(QColor(196, 200, 204), self.vurgu, 0.12)
        self.hucre_kayitsiz = karistir(self.modul, beyaz, 0.17)  # dolmamış çubuk
        self.sifir_yazi = karistir(self.seviyeler[0], beyaz, 0.42)
        self.secili = karistir(self.kart2, self.vurgu, 0.28)     # menüde seçili satır
        self.tablo_zemin = karistir(self.modul, self.kart2, 0.15 if acik else 0.4)

    def kart_ustu(self, renk):
        """Renkli yazıyı doğrudan kartın üzerinde okunur kılar (açık kartta koyultur)."""
        return karistir(renk, self.serigrafi, 0.8) if self.acik else renk


TEMALAR = {
    "yesil": Tema("Klasik Yeşil", ("#11522b", "#062c17"), "#c49646", "#d6ac54", "#ecf0e8",
                  display="#ffb000", vurgu="#3cff5a", bekle="#ffd228", mola="#50c8ff",
                  rampa="#14532b #1b7a3c #26a652 #3bd96f #a4ffb4"),
    "mavi": Tema("Mavi", ("#0f4a8c", "#051c3e"), "#7db8ea", "#b4d2ec", "#eaf3fb",
                 display="#50c8ff", vurgu="#4fd0ff", bekle="#ffd228", mola="#ffb000",
                 rampa="#084971 #046ca6 #0494e1 #6ec0fe #d4ebff", modul="#060a10"),
    "kirmizi": Tema("Kırmızı", ("#8a1a1a", "#3a0707"), "#e6a05a", "#e6b45a", "#fbeeea",
                    display="#ff3020", vurgu="#ffc23c", bekle="#ffe9cc", mola="#50c8ff",
                    rampa="#594100 #816002 #b08505 #e3ae28 #fee5b3", bos="#d0341f", modul="#0e0707"),
    "mor": Tema("Mor", ("#54248a", "#200b3c"), "#c896f0", "#e6b450", "#f3ecfa",
                display="#c88cff", vurgu="#d79bff", bekle="#ffd228", mola="#5fe6c8",
                rampa="#5d3e7c #7a4ca7 #a56be0 #cc9ffe #eee2ff", modul="#0b0710"),
    "turkuaz": Tema("Turkuaz", ("#0b6468", "#042d31"), "#7fd6cf", "#d6ac54", "#e8f6f4",
                    display="#3cf0dc", vurgu="#46f5e0", bekle="#ffd228", mola="#ff9a5a",
                    rampa="#00504c #03766f #09a198 #11d2c7 #b2f8f0", modul="#060c0c"),
    "siyah": Tema("Siyah Altın", ("#2b2b30", "#0d0d10"), "#d6a848", "#e6b450", "#f4efe2",
                  display="#ffc83c", vurgu="#ffd764", bekle="#ffffff", mola="#50c8ff",
                  rampa="#574200 #7f6201 #ad8604 #dfb127 #fbe6b3", bos="#d0341f", modul="#060606"),
    "neon": Tema("Neon Gece", ("#231447", "#080612"), "#3ce6ff", "#ff4fd8", "#efeaff",
                 display="#ff4fd8", vurgu="#3ce6ff", bekle="#ffe14a", mola="#8cff6e",
                 rampa="#004e5a #047383 #0b9db3 #00ceea #bcf3ff", modul="#07050d"),
    "beyaz": Tema("Buz Beyazı", ("#f6f8fa", "#ccd6df"), "#8fa6ba", "#b98a2c", "#16283a",
                  display="#e4f3ff", vurgu="#7cc4ff", bekle="#ffc83c", mola="#ffa04a",
                  rampa="#2b495d #3d6b8b #5793bc #86bfe7 #d3ecfe", modul="#0b1118", acik=True),
}
ESKI_RENKLER = {"kehribar": "yesil", "kirmizi": "kirmizi", "mavi": "mavi"}   # eski durum.json
TEMA = TEMALAR["yesil"]        # etkin tema; tema_sec() ile değişir


def tema_sec(ad):
    global TEMA
    TEMA = TEMALAR[ad]


def menu_stili():
    t = TEMA
    return f"""
QMenu {{ background:{t.kart2.name()}; color:{t.serigrafi.name()}; padding:4px;
        border:1px solid {t.bakir.name()};
        font-family:Consolas,'Courier New',monospace; font-size:12px; }}
QMenu::item {{ padding:4px 22px; }}
QMenu::item:selected {{ background:{t.secili.name()}; }}
QMenu::item:disabled {{ color:{t.kart_ustu(t.display).name()}; }}
QMenu::separator {{ height:1px; background:{karistir(t.kart2, t.bakir, 0.45).name()}; margin:4px 6px; }}
"""


def tablo_stili():
    """Gün listesi LCD panelin camının üstünde durur; zemini saydamdır."""
    t = TEMA
    baslik = karistir(QColor(8, 9, 12), t.vurgu, 0.16).name()
    return f"""
QTableWidget {{ background:transparent; color:{t.modul_yazi.name()}; border:none;
               font-family:Consolas,'Courier New',monospace; font-size:12px; }}
QHeaderView {{ background:transparent; }}
QHeaderView::section {{ background:{baslik}; color:{t.modul_yazi.name()}; border:none;
               border-bottom:1px solid {t.vurgu.name()}; padding:3px; font-weight:bold;
               font-family:Consolas,'Courier New',monospace; font-size:11px; }}
QScrollBar:vertical {{ background:transparent; width:9px; }}
QScrollBar::handle:vertical {{ background:{karistir(QColor(20, 22, 26), t.vurgu, 0.45).name()};
               min-height:24px; border-radius:4px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:none; }}
"""


def kutu_stili():
    """Onay penceresi (QMessageBox)."""
    t = TEMA
    return f"""
QMessageBox {{ background:{t.kart2.name()}; }}
QLabel {{ color:{t.serigrafi.name()}; background:transparent; }}
QPushButton {{ background:{t.modul.name()}; color:{t.modul_yazi.name()}; padding:5px 16px;
              border:1px solid {t.bakir.name()}; border-radius:3px; min-width:60px; }}
QPushButton:hover, QPushButton:focus {{ border:1px solid {t.vurgu.name()}; color:{t.vurgu.name()}; }}
"""


def sure_yaz(saniye):
    """Saniyeyi '3 sa 25 dk' biçiminde yazar."""
    dk = int(saniye) // 60
    return f"{dk // 60} sa {dk % 60} dk"


def seviye(saniye, hedef):
    """Günün matristeki rengi: 0 çalışılmadı; hedefin %25/%50/%75/%100 basamakları 1..5."""
    if saniye < EN_AZ_SANIYE:
        return 0
    return 1 + min(4, int(4 * saniye / hedef))


def sayi_oku(sozluk, anahtar, varsayilan, en_az, en_cok):
    """durum.json'dan sınırlar içinde bir sayı okur; bozuksa varsayılanı verir."""
    try:
        return min(en_cok, max(en_az, float(sozluk.get(anahtar, varsayilan))))
    except (TypeError, ValueError):
        return varsayilan


def atomik_yaz(yol, metin):
    """Önce geçici dosyaya yazıp sonra yer değiştirir; yazma sırasında çökme
    olsa bile eski dosya bozulmaz. Başarısızsa (ör. dosya Excel'de açık) False."""
    gecici = yol + ".tmp"
    try:
        with open(gecici, "w", encoding="utf-8", newline="") as f:
            f.write(metin)
            f.flush()
            os.fsync(f.fileno())
        os.replace(gecici, yol)
        return True
    except OSError:
        return False


# ----------------------------------------------------------------------------
# Buzzer sesleri (ses dosyası yok, dalga kodla üretilir)
# ----------------------------------------------------------------------------

# Her melodi (frekans Hz, süre sn) listesi; 0 Hz = sus
MELODILER = {
    "mola": ((2093, .08), (0, .05), (1568, .08), (0, .05), (1047, .22)),         # iner: dinlen
    "mola_bitti": ((1047, .08), (0, .05), (1568, .08), (0, .05), (2093, .18)),   # çıkar: devam
    "hedef": ((1047, .07), (1319, .07), (1568, .07), (2093, .1), (0, .05), (2093, .25)),
}
SES_DUZEYLERI = {"kisik": 0.05, "orta": 0.11, "yuksek": 0.25, "cok_yuksek": 0.45}


@lru_cache(maxsize=None)
def buzzer_wav(ad, genlik):
    """Karttaki piezo buzzer gibi kare dalga; WAV baytları olarak döner."""
    hiz, ornekler = 22050, []
    for frekans, sure in MELODILER[ad]:
        n = int(hiz * sure)
        # Kare dalga tek harmoniklerin toplamıdır; Nyquist üstü eklenmez ki cızırdamasın
        harmonikler = [h for h in range(1, 12, 2) if frekans and h * frekans < hiz / 2]
        for i in range(n):
            zarf = min(1.0, i / 90, (n - i) / 90)          # baş ve sondaki "tık"ı yumuşatır
            y = sum(math.sin(2 * math.pi * h * frekans * i / hiz) / h for h in harmonikler)
            ornekler.append(int(32767 * genlik * zarf * max(-1.0, min(1.0, y))))
    veri = struct.pack(f"<{len(ornekler)}h", *ornekler)
    return (b"RIFF" + struct.pack("<I", 36 + len(veri)) + b"WAVEfmt "
            + struct.pack("<IHHIIHH", 16, 1, 1, hiz, hiz * 2, 2, 16)
            + b"data" + struct.pack("<I", len(veri)) + veri)


def buzzer_cal(ad, duzey):
    """Melodiyi arka planda çalar; arayüz beklemez, ses aygıtı yoksa sessizce geçer."""
    def cal():
        try:
            winsound.PlaySound(buzzer_wav(ad, SES_DUZEYLERI[duzey]),
                               winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        except RuntimeError:
            pass
    threading.Thread(target=cal, daemon=True).start()


# ----------------------------------------------------------------------------
# Odak modu (Windows "Rahatsız etme")
# ----------------------------------------------------------------------------

class OdakModu:
    """Windows'un "Rahatsız etme" modunu açıp kapatır. Microsoft bunun için belgeli
    bir yol sunmuyor; ayarın kabuk içindeki COM arayüzü (IQuietHoursSettings)
    kullanılır. Bir Windows güncellemesi bunu kaldırırsa çağrılar sessizce
    başarısız olur, kronometre etkilenmez.

    Yalnızca kendi açtığı modu kapatır: kullanıcı modu önceden açmışsa ya da
    çalışırken elle değiştirmişse ona dokunmaz."""
    KAPALI = "Microsoft.QuietHoursProfile.Unrestricted"
    ACIK = "Microsoft.QuietHoursProfile.PriorityOnly"

    _son_yazma = -1.0

    def __init__(self, bizde=False):
        self.bizde = bizde               # modu biz mi açtık

    @staticmethod
    def _profil(yeni=None):
        """Etkin profili okur; yeni verilirse yazar. Olmazsa None döner."""
        def kimlik(metin):
            return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(metin).bytes_le)
        nesne = ctypes.c_void_p()
        try:
            ole = ctypes.OleDLL("ole32")
            try:
                ole.CoInitializeEx(None, 2)
            except OSError:
                pass                     # Qt bu iş parçacığında COM'u zaten başlatmış
            ole.CoCreateInstance(kimlik("f53321fa-34f8-4b7f-b9a3-361877cb94cf"), None, 4,
                                 kimlik("6bff4732-81ec-4ffb-ae67-b6c1bc29631f"),
                                 ctypes.byref(nesne))
            tablo = ctypes.cast(nesne, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
            if yeni is not None:
                # Peş peşe iki yazmada kabuk ilkini sonradan uygulayabiliyor: ara bırak
                ara = 0.08 - (time.monotonic() - OdakModu._son_yazma)
                if ara > 0:
                    time.sleep(ara)
                OdakModu._son_yazma = time.monotonic()
                ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.c_wchar_p)(tablo[4])(nesne, yeni)
                return yeni
            metin = ctypes.c_void_p()
            ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p,
                               ctypes.POINTER(ctypes.c_void_p))(tablo[3])(nesne, ctypes.byref(metin))
            sonuc = ctypes.wstring_at(metin.value) if metin.value else None
            ctypes.windll.ole32.CoTaskMemFree(metin)
            return sonuc
        except OSError:
            return None
        finally:
            if nesne:
                tablo = ctypes.cast(nesne, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
                ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(tablo[2])(nesne)     # Release

    def ac(self):
        if not self.bizde and self._profil() == self.KAPALI:
            self.bizde = self._profil(self.ACIK) is not None

    def kapat(self):
        if self.bizde:
            self.bizde = False
            if self._profil() == self.ACIK:
                self._profil(self.KAPALI)


# ----------------------------------------------------------------------------
# Günlük çalışma kaydı (CSV)
# ----------------------------------------------------------------------------

class GunlukKayit:
    """Gün -> [toplam saniye, oturum sayısı] tablosu ve CSV okuma/yazma."""

    def __init__(self, yol):
        self.yol = yol
        self.gunler = {}          # date -> [float saniye, int oturum]
        self.yuklendi = False     # dosya okunmadan üzerine asla yazılmaz
        self._yedek_gunu = None
        self.yukle()

    @staticmethod
    def _tarih_coz(metin):
        for bicim in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
            try:
                return datetime.strptime(metin, bicim).date()
            except ValueError:
                pass
        return None

    def yukle(self):
        """Dosyayı okuyup bellektekine ekler. Dosya kilitliyse yuklendi=False kalır
        ve kaydet() önce yeniden okumayı dener; eski kayıtlar hiçbir zaman ezilmez."""
        bozuk = False
        try:
            with open(self.yol, "r", encoding="utf-8-sig", errors="replace") as f:
                satirlar = f.read().splitlines()
        except FileNotFoundError:
            self.yuklendi = True             # ilk çalıştırma: henüz dosya yok
            return
        except OSError:
            return
        self.yuklendi = True
        for i, satir in enumerate(satirlar):
            # Excel Türkçe ayarlarda ';' ile kaydedebilir, ikisini de kabul et.
            parca = [x.strip().strip('"') for x in satir.replace(";", ",").split(",")]
            if not satir.strip() or (i == 0 and parca[0].lower() == "tarih"):
                continue
            gun = self._tarih_coz(parca[0])
            try:
                saniye = float(parca[1])
                oturum = int(float(parca[2])) if len(parca) > 2 and parca[2] else 0
            except (ValueError, IndexError):
                gun = None
            if gun is None or saniye < 0:
                bozuk = True
                continue
            kayit = self.gunler.setdefault(gun, [0.0, 0])
            kayit[0] += saniye
            kayit[1] += max(0, oturum)
        if bozuk:
            # Okunamayan satır var: üzerine yazmadan önce aslını yedekle.
            try:
                shutil.copy2(self.yol, self.yol + ".bak")
            except OSError:
                pass

    def yedekle(self):
        """Dosyanın o günkü ilk halini yedek klasörüne kopyalar, en eskileri siler."""
        bugun = date.today()
        if self._yedek_gunu == bugun or not os.path.exists(self.yol):
            return
        try:
            os.makedirs(YEDEK_KLASORU, exist_ok=True)
            hedef = os.path.join(YEDEK_KLASORU, f"calisma_kaydi_{bugun.isoformat()}.csv")
            if not os.path.exists(hedef):
                shutil.copy2(self.yol, hedef)
            self._yedek_gunu = bugun
            yedekler = sorted(a for a in os.listdir(YEDEK_KLASORU)
                              if a.startswith("calisma_kaydi_") and a.endswith(".csv"))
            for ad in yedekler[:-YEDEK_SAYISI]:
                os.remove(os.path.join(YEDEK_KLASORU, ad))
        except OSError:
            pass                             # yedek alınamaması kaydı engellemesin

    def kaydet(self):
        if not self.yuklendi:
            self.yukle()                     # açılışta kilitliydi: şimdi oku ve birleştir
            if not self.yuklendi:
                return False
        self.yedekle()
        satirlar = ["tarih,toplam_saniye,oturum_sayisi"]
        for gun in sorted(self.gunler):
            saniye, oturum = self.gunler[gun]
            if saniye >= 1 or oturum:
                satirlar.append(f"{gun.isoformat()},{int(saniye)},{oturum}")
        return atomik_yaz(self.yol, "\r\n".join(satirlar) + "\r\n")

    def ekle(self, gun, saniye):
        if saniye <= 0:
            return
        kayit = self.gunler.setdefault(gun, [0.0, 0])
        kayit[0] += saniye
        if kayit[1] == 0:       # süre yazılan günde en az bir oturum vardır
            kayit[1] = 1        # (gece yarısını geçen oturumun ikinci yarısı)

    def aralik_ekle(self, bas, bit):
        """[bas, bit] zaman aralığını günlere böler: gece yarısına kadar olan
        kısım önceki güne, sonrası yeni güne yazılır."""
        while bas.date() < bit.date():
            gece = datetime.combine(bas.date() + timedelta(days=1), dtime.min)
            self.ekle(bas.date(), (gece - bas).total_seconds())
            bas = gece
        self.ekle(bit.date(), (bit - bas).total_seconds())

    def yeni_oturum(self, gun):
        self.gunler.setdefault(gun, [0.0, 0])[1] += 1

    def toplam(self, gun):
        return self.gunler.get(gun, (0.0, 0))[0]

    def aralik_toplami(self, ilk, son):
        return sum(s for g, (s, _) in self.gunler.items() if ilk <= g <= son)

    def ilk_gun(self):
        calisilan = [g for g, (s, _) in self.gunler.items() if s >= 1]
        return min(calisilan) if calisilan else None

    def seriler(self, bugun):
        """(süren seri, en uzun seri): art arda çalışılan gün sayısı. Bugün henüz
        çalışılmadıysa süren seri bozulmuş sayılmaz, dünden geriye sayılır."""
        calisilan = {g for g, (s, _) in self.gunler.items() if s >= EN_AZ_SANIYE}
        gun = bugun if bugun in calisilan else bugun - timedelta(days=1)
        suren = 0
        while gun in calisilan:
            suren += 1
            gun -= timedelta(days=1)
        en_uzun = 0
        for g in calisilan:
            if g - timedelta(days=1) not in calisilan:      # bir serinin ilk günü
                n = 1
                while g + timedelta(days=n) in calisilan:
                    n += 1
                en_uzun = max(en_uzun, n)
        return suren, en_uzun


# ----------------------------------------------------------------------------
# Kronometre mantığı (arayüzden bağımsız)
# ----------------------------------------------------------------------------

class Kronometre:
    """Süreyi timer tick'i sayarak değil, monotonic saatin iki okuması
    arasındaki farkı ekleyerek hesaplar; bu yüzden uzun sürede sapma olmaz.
    Eklenen her dilim aynı anda günlük kayda da işlenir.

    Mola: aralıksız mola_calisma saniye çalışılınca mola_sure saniyelik geri sayım
    başlar. Mola boyunca kronometre durur, mola süresi çalışma sayılmaz."""

    def __init__(self, kayit, oturum=0.0, saat=time.monotonic, simdi=datetime.now):
        self.kayit = kayit
        self.oturum = float(oturum)      # ekrandaki oturum süresi (saniye)
        self.calisiyor = False
        self._saat = saat                # monotonic saat (süre ölçümü)
        self._simdi = simdi              # duvar saati (hangi güne yazılacağı)
        self._son = 0.0
        self.mola_acik = True
        self.mola_calisma = 3600.0       # kaç saniye çalışınca mola
        self.mola_sure = 300.0           # mola kaç saniye
        self.mola_sayaci = 0.0           # son moladan beri çalışılan süre
        self.son_calisma = 0.0           # en son çalışılan an (epoch saniye)
        self.mola_bitti = False          # mola doldu, kullanıcının dönmesi bekleniyor
        self._mola_bitis = None          # süren molanın bitişi (monotonic)

    @property
    def molada(self):
        return self._mola_bitis is not None

    def mola_kalan(self):
        return max(0.0, self._mola_bitis - self._saat()) if self.molada else 0.0

    def mola_gerekli(self):
        return self.calisiyor and self.mola_acik and self.mola_sayaci >= self.mola_calisma

    def mola_baslat(self):
        self.duraklat()
        self.mola_bitti = False
        self._mola_bitis = self._saat() + self.mola_sure

    def mola_doldu(self):
        """Mola süresi dolduysa molayı kapatır ve True döndürür."""
        if not self.molada or self.mola_kalan() > 0:
            return False
        self._mola_bitis = None
        self.mola_sayaci = 0.0
        self.mola_bitti = True
        return True

    def guncelle(self):
        """Son okumadan bu yana geçen süreyi oturuma ve günlük kayda ekler."""
        if not self.calisiyor:
            return
        t = self._saat()
        fark = t - self._son
        self._son = t
        if fark <= 0 or fark > UYKU_ESIGI:
            if fark >= self.mola_sure:
                self.mola_sayaci = 0.0   # uyku da dinlenme sayılır
            return                       # bilgisayar uykudaydı: o süreyi sayma
        self.oturum += fark
        self.mola_sayaci += fark
        bitis = self._simdi()
        self.son_calisma = bitis.timestamp()
        self.kayit.aralik_ekle(bitis - timedelta(seconds=fark), bitis)

    def baslat(self):
        if self.calisiyor:
            return
        if self.oturum == 0:             # sıfırdan başlıyorsa yeni oturumdur
            self.kayit.yeni_oturum(self._simdi().date())
        # Mola atlandıysa ya da zaten mola kadar ara verildiyse sayaç baştan başlar.
        if self.molada or self._simdi().timestamp() - self.son_calisma >= self.mola_sure:
            self.mola_sayaci = 0.0
        self._mola_bitis = None
        self.mola_bitti = False
        self._son = self._saat()
        self.calisiyor = True

    def duraklat(self):
        self.guncelle()
        self.calisiyor = False

    def sifirla(self):
        """Yalnızca ekrandaki oturumu sıfırlar; günlük toplam kayıtta kalır."""
        self.duraklat()
        self.oturum = 0.0


# ----------------------------------------------------------------------------
# Ortak çizim yardımcıları
# ----------------------------------------------------------------------------

def yazi_fontu(px, kalin=True, aile="Consolas"):
    f = QFont(aile)
    f.setStyleHint(QFont.Monospace if aile == "Consolas" else QFont.SansSerif)
    f.setPixelSize(px)
    f.setBold(kalin)
    return f


def yazi(p, x, y, w, h, metin, px=8, renk=None, hiza=Qt.AlignCenter, kalin=True, aile="Consolas"):
    p.setFont(yazi_fontu(px, kalin, aile))
    p.setPen(renk or TEMA.serigrafi)
    p.drawText(QRectF(x, y, w, h), hiza, metin)


@lru_cache(maxsize=16)
def gorsel(ad, w, h, saydamlik=None):
    """Hesaplanmış resmi tam w x h ekran pikseline küçültüp verir."""
    img = QImage(os.path.join(GORSEL_KLASORU, ad)).convertToFormat(QImage.Format_ARGB32)
    if saydamlik:
        img.setAlphaChannel(QImage(os.path.join(GORSEL_KLASORU, saydamlik)))
    return QPixmap.fromImage(img.convertToFormat(QImage.Format_ARGB32_Premultiplied).scaled(
        w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))


def sahne_resmi(pencere, ad, w, h, saydamlik):
    """Görseli pencerenin ekran ölçeğine göre yükler (mantıksal boyutu w x h olur)."""
    dpr = pencere.devicePixelRatioF()
    pm = QPixmap(gorsel(ad, round(w * dpr), round(h * dpr), saydamlik))
    pm.setDevicePixelRatio(dpr)
    return pm


def duzlem(p, kamera, z):
    """Çizimi, görseldeki z yüksekliğindeki yüzeyin üstüne oturtur (perspektif)."""
    kx, ky, kz = kamera
    k = z / kz
    p.translate(-kx * k / (1 - k), -ky * k / (1 - k))
    p.scale(1 / (1 - k), 1 / (1 - k))


def ikinci_durum(p, pm, r, kamera):
    """r'deki parçayı, aynı sahnenin öbür durumunu gösteren pm görselinden keser."""
    kx, ky, kz = kamera
    k = 26 / kz                                  # parçaların ortalama yüksekliğindeki kayma
    r = QRectF((r.x() - kx * k) / (1 - k), (r.y() - ky * k) / (1 - k), r.width(), r.height()).adjusted(-1, -3, 1.5, 6)
    dpr = pm.devicePixelRatio()
    x, y = math.floor(r.x() * dpr), math.floor(r.y() * dpr)
    w, h = math.ceil(r.width() * dpr), math.ceil(r.height() * dpr)
    p.save()
    p.setCompositionMode(QPainter.CompositionMode_Source)
    p.drawPixmap(QRectF(x / dpr, y / dpr, w / dpr, h / dpr), pm, QRectF(x, y, w, h))
    p.restore()


def parilti(w, h, dpr, ciz, yaricap):
    """ciz(QPainter) şeklinin bulanık ışık halesi: küçültüp büyüterek yumuşatır."""
    f = max(2.0, yaricap * dpr / 1.6)
    img = QImage(round(w * dpr), round(h * dpr), QImage.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(dpr, dpr)
    ciz(p)
    p.end()
    k1 = img.scaled(max(2, round(img.width() / f)), max(2, round(img.height() / f)),
                    Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    k2 = k1.scaled(max(2, k1.width() * 2), max(2, k1.height() * 2), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    pm = QPixmap.fromImage(k2.scaled(img.width(), img.height(), Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    pm.setDevicePixelRatio(dpr)
    return pm


def isikli_ciz(p, onbellek, anahtar, alan, dpr, ciz, yaricap):
    """Kendi ışığıyla parlayan şekil: hale + şeklin kendisi. Hale, içerik değişmedikçe
    onbellek sözlüğünde saklanır."""
    pay = yaricap * 3
    if onbellek.get(anahtar[0], (None,))[0] != anahtar:
        def kaydir(q):
            q.translate(pay - alan.x(), pay - alan.y())
            ciz(q)
        onbellek[anahtar[0]] = (anahtar, parilti(alan.width() + 2 * pay, alan.height() + 2 * pay, dpr, kaydir, yaricap))
    hale = onbellek[anahtar[0]][1]
    p.save()
    p.setCompositionMode(QPainter.CompositionMode_Plus)
    p.drawPixmap(QPointF(alan.x() - pay, alan.y() - pay), hale)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    ciz(p)
    p.setCompositionMode(QPainter.CompositionMode_Plus)
    p.setOpacity(0.28)
    p.drawPixmap(QPointF(alan.x() - pay, alan.y() - pay), hale)
    p.restore()


def led_yak(p, merkez, renk, b=1.0):
    """Yanan SMD LED: karta düşen hale ve parlak mercek."""
    p.save()
    p.setPen(Qt.NoPen)
    if not TEMA.acik:                    # beyaz kartta ışık toplanmaz, renk olarak biner
        p.setCompositionMode(QPainter.CompositionMode_Plus)
    for r, alfa in ((17 * b, 105), (8 * b, 130)):
        hale = QRadialGradient(merkez, r)
        hale.setColorAt(0, saydam(renk, alfa))
        hale.setColorAt(0.45, saydam(renk, alfa // 4))
        hale.setColorAt(1, saydam(renk, 0))
        p.setBrush(QBrush(hale))
        p.drawEllipse(merkez, r, r)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    mercek = QRadialGradient(merkez, 4.6 * b)
    mercek.setColorAt(0, QColor(255, 255, 255))
    mercek.setColorAt(0.5, karistir(renk, QColor(255, 255, 255), 0.55))
    mercek.setColorAt(1, renk)
    p.setBrush(QBrush(mercek))
    p.drawRoundedRect(QRectF(merkez.x() - 2.5 * b, merkez.y() - 3.0 * b, 5.0 * b, 6.0 * b), 1.2, 1.2)
    p.restore()


def cam_yansimasi(p, r, yaricap=2):
    """Ekran camında sol üstten vuran hafif ışık."""
    g = QLinearGradient(r.topLeft(), QPointF(r.x() + r.width() * 0.62, r.bottom()))
    g.setColorAt(0, QColor(255, 255, 255, 30))
    g.setColorAt(0.42, QColor(255, 255, 255, 9))
    g.setColorAt(0.425, QColor(255, 255, 255, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(g))
    p.drawRoundedRect(r, yaricap, yaricap)


def segment_poligonlari(x, y, w, h, t=3.6, bosluk=0.8, egik=0.13):
    """Bir 7 segment rakamının a..g segmentleri; gerçek göstergeler gibi hafif yatık."""
    y2 = t / 2
    sol, sag = x + y2, x + w - y2
    ust, orta, alt = y + y2, y + h / 2, y + h - y2

    def cokgen(*noktalar):
        return QPolygonF([QPointF(a + (orta - b) * egik, b) for a, b in noktalar])

    def yatay(cy):
        x1, x2 = sol + bosluk, sag - bosluk
        return cokgen((x1, cy), (x1 + y2, cy - y2), (x2 - y2, cy - y2), (x2, cy), (x2 - y2, cy + y2), (x1 + y2, cy + y2))

    def dikey(cx, ya, yb):
        ya, yb = ya + bosluk, yb - bosluk
        return cokgen((cx, ya), (cx + y2, ya + y2), (cx + y2, yb - y2), (cx, yb), (cx - y2, yb - y2), (cx - y2, ya + y2))

    return {"a": yatay(ust), "g": yatay(orta), "d": yatay(alt),
            "f": dikey(sol, ust, orta), "e": dikey(sol, orta, alt),
            "b": dikey(sag, ust, orta), "c": dikey(sag, orta, alt)}


LOGO_MERKEZ = (64, 71)                       # kadranın 128x128'lik logodaki yeri


def logo_resmi(boyut, tema, oran=0.8, halka=None):
    """Logo: kronometreye dönüşmüş gerçekçi bir FPGA çipi. Gövde, bacaklar ve çelik
    kadran hesaplanmış görseldir; ışıklı halka 'oran' kadar burada yanar, ibre ucunu
    gösterir. 32 pikselin altında kadranı büyük, bacakları iri sürümü kullanılır."""
    kucuk = boyut < 32
    halka = halka or tema.vurgu
    n = 256 if kucuk else max(256, min(1024, boyut * 2))             # büyük çiz, sonra küçült
    img = QImage(n, n, QImage.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawPixmap(0, 0, gorsel(f"logo_{'kucuk' if kucuk else 'buyuk'}.png", n, n))
    p.scale(n / 128, n / 128)
    duzlem(p, (64, 134, 620), 21)
    m = QPointF(*LOGO_MERKEZ)
    r, en = (20.5, 9.5) if kucuk else (23.6, 4.4)
    kutu = QRectF(m.x() - r, m.y() - r, 2 * r, 2 * r)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(karistir(QColor(26, 28, 32), halka, 0.22), en, Qt.SolidLine, Qt.FlatCap))
    p.drawEllipse(kutu)
    yay = -round(min(1.0, max(0.0, oran)) * 360 * 16)
    if yay:
        uc = Qt.FlatCap if kucuk or abs(yay) >= 5760 else Qt.RoundCap
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        for genislik, alfa in ((en + 9, 26), (en + 5, 40)) if not kucuk else ():
            p.setPen(QPen(saydam(halka, alfa), genislik, Qt.SolidLine, Qt.FlatCap))
            p.drawArc(kutu, 90 * 16, yay)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        p.setPen(QPen(halka, en, Qt.SolidLine, uc))
        p.drawArc(kutu, 90 * 16, yay)
        if not kucuk:                                                # halkanın ortasındaki parlak öz
            p.setPen(QPen(karistir(halka, QColor(255, 255, 255), 0.6), en * 0.34, Qt.SolidLine, uc))
            p.drawArc(kutu, 90 * 16, yay)
    # İbre: gölgesi, gövdesi ve çelik göbeği
    a = math.radians(oran * 360)
    yon, yan = QPointF(math.sin(a), -math.cos(a)), QPointF(math.cos(a), math.sin(a))
    boy, kok, u = (r - en / 2 + 1, 4.6, 2.4) if kucuk else (r - 3.4, 2.3, 0.7)
    ibre = QPolygonF([m - yon * (3 if kucuk else 7) + yan * kok, m + yon * boy + yan * u,
                      m + yon * boy - yan * u, m - yon * (3 if kucuk else 7) - yan * kok])
    p.setPen(Qt.NoPen)
    if not kucuk:
        p.setBrush(QColor(0, 0, 0, 110))
        p.drawPolygon(ibre.translated(1.6, 2.0))
    p.setBrush(tema.mola)
    p.drawPolygon(ibre)
    gobek = QRadialGradient(m - QPointF(1.2, 1.4), 5)
    gobek.setColorAt(0, QColor(250, 251, 253))
    gobek.setColorAt(1, QColor(128, 134, 142))
    p.setBrush(QBrush(gobek))
    p.drawEllipse(m, 5.4 if kucuk else 3.7, 5.4 if kucuk else 3.7)
    if not kucuk:                                                    # saat camı
        cam = QLinearGradient(m + QPointF(-24, -28), m + QPointF(8, 14))
        cam.setColorAt(0, QColor(255, 255, 255, 84))
        cam.setColorAt(0.55, QColor(255, 255, 255, 12))
        cam.setColorAt(1, QColor(255, 255, 255, 0))
        yol = QPainterPath()
        yol.addEllipse(m, 29, 29)
        alt = QPainterPath()
        alt.addEllipse(m + QPointF(12, 17), 33, 31)
        p.setBrush(QBrush(cam))
        p.drawPath(yol.subtracted(alt))
    p.end()
    return QPixmap.fromImage(img.scaled(boyut, boyut, Qt.IgnoreAspectRatio, Qt.SmoothTransformation))


def logo_ikonu(tema, oran=0.875, halka=None):
    """Logoyu her tepsi/pencere boyutu için ayrı ayrı çizip tek simgede toplar."""
    ikon = QIcon()
    for boyut in (16, 20, 24, 32, 40, 48, 64):
        ikon.addPixmap(logo_resmi(boyut, tema, oran, halka))
    return ikon


def tema_ornegi(tema):
    """Menüde tema adının yanındaki küçük örnek: kart rengi üzerinde display rengi."""
    pm = QPixmap(32, 32)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(tema.bakir, 2))
    p.setBrush(tema.kart1)
    p.drawRoundedRect(QRectF(2, 2, 28, 28), 6, 6)
    p.setPen(Qt.NoPen)
    p.setBrush(tema.modul)
    p.drawRoundedRect(QRectF(7, 7, 18, 18), 3, 3)
    p.setBrush(tema.display)
    p.drawRoundedRect(QRectF(11, 11, 10, 10), 2, 2)
    p.end()
    return QIcon(pm)


def gun_durumu(kayit, gun, hedef):
    """'gelecek' | 'kayitsiz' (ilk kayıttan önce) | 'bekliyor' (bugün, henüz
    çalışılmadı) | 0 (çalışılmadı) | 1..5 (hedefe göre seviye)"""
    bugun, ilk = date.today(), kayit.ilk_gun()
    if gun > bugun:
        return "gelecek"
    saniye = kayit.toplam(gun)
    if saniye < EN_AZ_SANIYE:
        if gun == bugun:
            return "bekliyor"
        if ilk is None or gun < ilk:
            return "kayitsiz"
    return seviye(saniye, hedef)


# ----------------------------------------------------------------------------
# Geçmiş penceresi
# ----------------------------------------------------------------------------

class GecmisPenceresi(QWidget):
    """Geçmiş kartı: Basys 3 ile aynı aileden bir devre kartı. Yıllık matris 7 satırlık
    gerçek RGB LED dizisidir (GitHub katkı grafiği gibi); özetler küçük OLED'lerde,
    grafikler ve gün listesi LCD panellerde, yıl 7 segment göstergede görünür."""
    GW, GH = 900, 704
    KAMERA = (450, 852, 2600)                # görsellerin çekildiği nokta
    ADIM, HUCRE = 15.0, 12.0                 # LED aralığı ve tıklama karesi
    MX, MY = 54, 200                         # ilk LED karesinin sol üst köşesi
    MATRIS = QRectF(22, 182, 856, 126)       # LED dizisinin kart üzerindeki alanı
    ETIKET = QRectF(36, 19, 226, 32)
    YIL = QRectF(676, 13, 118, 44)           # 7 segment yıl göstergesi
    GERI, ILERI = QRectF(632, 18, 32, 32), QRectF(806, 18, 32, 32)
    KAPAT = QRectF(850, 18, 32, 32)
    OLED = [QRectF(22 + (i % 4) * 216, 82 + (i // 4) * 51, 208, 35) for i in range(8)]
    BILGI = QRectF(22, 314, 520, 26)         # farenin üzerindeki günü yazan şerit ekran
    GRAFIK1, GRAFIK2 = QRectF(22, 364, 424, 138), QRectF(22, 524, 424, 140)
    LISTE = QRectF(460, 364, 418, 300)
    ACIKLAMA = [(642, 327)] + [(668 + i * 15, 327) for i in range(5)]    # renk açıklaması LED'leri
    CAM_Z, LED_Z = 14.0, 9.5                 # ekran camlarının ve LED'lerin yüksekliği

    def __init__(self, kayit, hedef_al):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.kayit = kayit
        self.hedef_al = hedef_al             # günlük hedef (saniye)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(self.GW, self.GH)
        self.setWindowTitle("Çalışma Geçmişi")
        self.setMouseTracking(True)          # matris üzerinde gezinince gün bilgisi
        self.yil = date.today().year
        self._resim = {}                     # hesaplanmış görseller (a: düğmeler boşta, b: basılı)
        self._isik = {}
        self._ledler = None                  # yanan LED'lerin hazır katmanı
        self._surukle = None
        self._basili = None                  # basılı tutulan düğme
        self._uzerinde = None                # farenin altındaki gün
        self._ozet = []
        self._son14 = []                     # (etiket, saniye, vurgulu mu)
        self._aylar = []

        self.tablo = QTableWidget(self)
        r = self._izdusum(self.LISTE.adjusted(7, 6, -7, -7))
        self.tablo.setGeometry(r.toRect())
        self.tablo.setColumnCount(4)
        self.tablo.setHorizontalHeaderLabels(["TARİH", "GÜN", "SÜRE", "HEDEF"])
        self.tablo.verticalHeader().hide()
        self.tablo.verticalHeader().setDefaultSectionSize(21)
        self.tablo.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tablo.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tablo.setSelectionMode(QAbstractItemView.NoSelection)
        self.tablo.setFocusPolicy(Qt.NoFocus)
        self.tablo.setShowGrid(False)
        self.tablo.setStyleSheet(tablo_stili())

        # Pencere açıkken çalışan süre de görünsün diye seyrek yenileme.
        self.zamanlayici = QTimer(self)
        self.zamanlayici.setInterval(30_000)
        self.zamanlayici.timeout.connect(self.yenile)

    def tema_degisti(self):
        self._resim = {}
        self.tablo.setStyleSheet(tablo_stili())
        self.yenile()

    # -- veri --
    def _yil_sinirlari(self):
        ilk = self.kayit.ilk_gun()
        bu_yil = date.today().year
        return (min(ilk.year, bu_yil) if ilk else bu_yil), bu_yil

    def yil_degistir(self, yon):
        en_az, en_cok = self._yil_sinirlari()
        yeni = min(en_cok, max(en_az, self.yil + yon))
        if yeni != self.yil:
            self.yil = yeni
            self._uzerinde = None
            self.tablo.verticalScrollBar().setValue(0)
            self.yenile()

    def _yil_araligi(self):
        """Seçili yılın kayıt tutulan kısmı: (ilk gün, son gün) ya da None."""
        ilk = self.kayit.ilk_gun() or date.today()
        bas = max(ilk, date(self.yil, 1, 1))
        bit = min(date.today(), date(self.yil, 12, 31))
        return (bas, bit) if bas <= bit else None

    def yenile(self):
        bugun = date.today()
        k = self.kayit
        hedef = self.hedef_al()
        aralik = self._yil_araligi()
        gunler = []
        if aralik:
            gunler = [aralik[0] + timedelta(days=i) for i in range((aralik[1] - aralik[0]).days + 1)]
        toplam = sum(k.toplam(g) for g in gunler)
        calisilan = sum(1 for g in gunler if k.toplam(g) >= EN_AZ_SANIYE)
        en_iyi = max(gunler, key=k.toplam, default=None)
        seri, en_uzun = k.seriler(bugun)
        hafta_basi = bugun - timedelta(days=bugun.weekday())        # Pazartesi
        if en_iyi and k.toplam(en_iyi) >= EN_AZ_SANIYE:
            en_iyi_yazi = f"{sure_yaz(k.toplam(en_iyi))} ({en_iyi.day} {AYLAR[en_iyi.month - 1][:3]})"
        else:
            en_iyi_yazi = "-"
        self._ozet = [
            ("BUGÜN", f"{sure_yaz(k.toplam(bugun))}  %{int(100 * k.toplam(bugun) / hedef)}"),
            ("BU HAFTA", sure_yaz(k.aralik_toplami(hafta_basi, bugun))),
            ("BU AY", sure_yaz(k.aralik_toplami(bugun.replace(day=1), bugun))),
            (f"{self.yil} TOPLAMI", sure_yaz(toplam)),
            (f"GÜNLÜK ORTALAMA ({len(gunler)} GÜN)", sure_yaz(toplam / len(gunler) if gunler else 0)),
            ("ÇALIŞILAN GÜN", f"{calisilan} / {len(gunler)}"),
            (f"SERİ (EN UZUN {en_uzun})", f"{seri} gün"),
            (f"{self.yil} EN İYİ GÜN", en_iyi_yazi),
        ]
        self._son14 = [(str(g.day), k.toplam(g), g == bugun) for g in
                       (bugun - timedelta(days=i) for i in range(13, -1, -1))]
        self._aylar = []
        for ay in range(1, 13):
            bas = date(self.yil, ay, 1)
            bit = date(self.yil + ay // 12, ay % 12 + 1, 1) - timedelta(days=1)
            self._aylar.append((AYLAR[ay - 1][:3], k.aralik_toplami(bas, bit),
                                (self.yil, ay) == (bugun.year, bugun.month)))

        # Liste: seçili yılın günleri, en yeni üstte; çalışılmayan günler 0 görünür.
        kaydirma = self.tablo.verticalScrollBar().value()
        self.tablo.setRowCount(len(gunler))
        for satir, gun in enumerate(reversed(gunler)):
            saniye = k.toplam(gun)
            if gun == bugun:
                renk = TEMA.vurgu
            elif saniye >= EN_AZ_SANIYE:
                renk = TEMA.modul_yazi
            else:
                renk = TEMA.sifir_yazi
            degerler = (gun.isoformat(), GUNLER[gun.weekday()], sure_yaz(saniye),
                        f"%{int(100 * saniye / hedef)}")
            for sutun, metin in enumerate(degerler):
                hucre = QTableWidgetItem(metin)
                hucre.setForeground(QBrush(renk))
                hucre.setTextAlignment(Qt.AlignCenter)
                self.tablo.setItem(satir, sutun, hucre)
        self.tablo.verticalScrollBar().setValue(kaydirma)
        self._ledler = None
        self.update()

    def showEvent(self, e):
        self.yil = date.today().year
        self.yenile()
        self.zamanlayici.start()

    def hideEvent(self, e):
        self.zamanlayici.stop()

    # -- matris geometrisi --
    def _hucre(self, gun):
        """Günün matristeki karesi: sütun = hafta, satır = haftanın günü (Pzt üstte)."""
        kayma = date(self.yil, 1, 1).weekday()
        sira = (gun - date(self.yil, 1, 1)).days + kayma
        return QRectF(self.MX + (sira // 7) * self.ADIM, self.MY + (sira % 7) * self.ADIM,
                      self.HUCRE, self.HUCRE)

    def _konumdaki_gun(self, konum):
        sutun = int((konum.x() - self.MX + 1.5) // self.ADIM)
        satir = int((konum.y() - self.MY + 1.5) // self.ADIM)
        if not 0 <= sutun < 54 or not 0 <= satir < 7:
            return None
        bas = date(self.yil, 1, 1)
        gun = bas + timedelta(days=sutun * 7 + satir - bas.weekday())
        return gun if gun.year == self.yil else None

    def _gun_durumu(self, gun):
        return gun_durumu(self.kayit, gun, self.hedef_al())

    # -- çizim --
    @classmethod
    def _izdusum(cls, r, z=CAM_Z):
        """z yüksekliğindeki dikdörtgenin pencerede göründüğü yer."""
        kx, ky, kz = cls.KAMERA
        k = z / kz
        return QRectF((r.x() - kx * k) / (1 - k), (r.y() - ky * k) / (1 - k), r.width() / (1 - k), r.height() / (1 - k))

    def _resim_al(self, durum):
        pm = self._resim.get(durum)
        if pm is None or pm.devicePixelRatio() != self.devicePixelRatioF():
            ad = next(a for a, t in TEMALAR.items() if t is TEMA)
            pm = self._resim[durum] = sahne_resmi(self, f"gecmis_{ad}_{durum}.jpg", self.GW, self.GH, "gecmis_saydamlik.png")
        return pm

    @staticmethod
    def _rgb_led_yak(p, c, durum):
        """Matristeki RGB LED: seviye arttıkça hem rengi açılır hem parlaklığı artar."""
        renk = TEMA.seviyeler[durum]
        guc = (0.55, 0.35, 0.5, 0.7, 0.9, 1.15)[durum]
        p.setPen(Qt.NoPen)
        if not TEMA.acik:
            p.setCompositionMode(QPainter.CompositionMode_Plus)
        r = 12.5
        hale = QRadialGradient(c, r)
        parlak = QColor.fromHsvF(max(0.0, renk.hsvHueF()), min(1.0, renk.hsvSaturationF() + 0.1), 1.0)
        renk = karistir(renk, parlak, 0.42)              # düşük seviye de yandığı belli olsun
        for yer, alfa in ((0, 150), (0.35, 70), (0.7, 16), (1, 0)):
            hale.setColorAt(yer, saydam(parlak, int(min(255, alfa * guc))))
        p.setBrush(QBrush(hale))
        p.drawEllipse(c, r, r)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        mercek = QRadialGradient(c - QPointF(0.6, 0.8), 4.6)
        mercek.setColorAt(0, karistir(renk, QColor(255, 255, 255), 0.25 + 0.1 * durum))
        mercek.setColorAt(0.65, renk)
        mercek.setColorAt(1, renk.darker(125))
        p.setBrush(QBrush(mercek))
        p.drawEllipse(c, 4.1, 4.1)

    def _led_katmani(self):
        """Yanan LED'ler veri değişmedikçe bir kez çizilir."""
        if self._ledler is None or self._ledler.devicePixelRatio() != self.devicePixelRatioF():
            dpr = self.devicePixelRatioF()
            pm = QPixmap(round(self.GW * dpr), round(360 * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            duzlem(p, self.KAMERA, self.LED_Z)
            gun = date(self.yil, 1, 1)
            while gun.year == self.yil:
                durum = self._gun_durumu(gun)
                if isinstance(durum, int):
                    self._rgb_led_yak(p, self._hucre(gun).center(), durum)
                gun += timedelta(days=1)
            for i, (x, y) in enumerate(self.ACIKLAMA):
                self._rgb_led_yak(p, QPointF(x, y), i)
            p.end()
            self._ledler = pm
        return self._ledler

    def _gun_yazisi(self):
        gun = self._uzerinde
        if gun is None:
            return "Bir LED'in üzerine gel: ayrıntı. Tıkla: listede göster."
        ad = f"{gun.day} {AYLAR[gun.month - 1]} {gun.year} {GUNLER[gun.weekday()]}"
        durum = self._gun_durumu(gun)
        if durum == "gelecek":
            return ad
        if durum == "kayitsiz":
            return f"{ad}: kayıt başlamadan önce"
        if durum == "bekliyor":
            return f"{ad}: bugün henüz çalışılmadı"
        if durum == 0:
            return f"{ad}: çalışılmadı"
        saniye, oturum = self.kayit.gunler[gun]
        return (f"{ad}: {sure_yaz(saniye)}, {oturum} oturum, "
                f"hedef %{int(100 * saniye / self.hedef_al())}")

    def _cubuk_ciz(self, p, kutu, veri, hedef=None):
        """LCD'deki çubuk grafik; hedef verilirse kesikli hedef çizgisi de çizilir."""
        solgun = TEMA.modul_solgun
        en_cok = max([3600.0, hedef or 0] + [s for _, s, _ in veri])
        dilim = (kutu.width() - 16) / max(1, len(veri))
        taban = kutu.bottom() - 21
        boy = kutu.height() - 21 - 23
        if hedef:
            hy = taban - boy * hedef / en_cok
            p.setPen(QPen(saydam(TEMA.bakir, 190), 1, Qt.DashLine))
            p.drawLine(QPointF(kutu.x() + 10, hy), QPointF(kutu.right() - 10, hy))
        for i, (etiket, saniye, vurgulu) in enumerate(veri):
            x = kutu.x() + 8 + i * dilim
            p.setPen(Qt.NoPen)
            if saniye >= EN_AZ_SANIYE:
                yuk = max(2.0, boy * saniye / en_cok)
                renk = TEMA.vurgu if vurgulu else TEMA.seviyeler[3]
                g = QLinearGradient(0, taban - yuk, 0, taban)
                g.setColorAt(0, renk)
                g.setColorAt(1, renk.darker(165))
                p.setBrush(QBrush(g))
                p.drawRoundedRect(QRectF(x + 5, taban - yuk, dilim - 10, yuk), 2, 2)
                yazi(p, x - 4, taban - yuk - 13, dilim + 8, 12, f"{saniye / 3600:.1f}", 10,
                     TEMA.modul_yazi if vurgulu else solgun, kalin=False)
            else:
                p.setBrush(karistir(TEMA.modul, solgun, 0.4))
                p.drawRect(QRectF(x + 5, taban - 1, dilim - 10, 1))       # 0: ince çizgi
            yazi(p, x, taban + 4, dilim, 12, etiket, 10, TEMA.vurgu if vurgulu else solgun, kalin=vurgulu)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self._resim_al("a"))
        en_az, en_cok = self._yil_sinirlari()
        dpr = self.devicePixelRatioF()
        for ad, r in (("geri", self.GERI), ("ileri", self.ILERI), ("kapat", self.KAPAT)):
            if self._basili == ad:
                ikinci_durum(p, self._resim_al("b"), r, self.KAMERA)

        # Kart üzerindeki değişken yazılar (serigrafi)
        sol, sag = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter
        p.save()
        duzlem(p, self.KAMERA, 6)
        for r, (etiket, _) in zip(self.OLED, self._ozet):
            yazi(p, r.x() + 1, r.y() - 15, r.width(), 11, etiket, 9, hiza=sol, aile="Arial")
        for ay in range(1, 13):
            yazi(p, self._hucre(date(self.yil, ay, 1)).x(), self.MY - 16, 44, 11, AYLAR[ay - 1][:3],
                 9, hiza=sol, aile="Arial")
        yazi(p, 748, 321, 130, 12, f"HEDEF ({self.hedef_al() / 3600:g} SA)", 9, hiza=sol, aile="Arial")
        yazi(p, self.GRAFIK2.x() + 1, self.GRAFIK2.y() - 15, 300, 11, f"{self.yil} AYLARI (SAAT)", 9, hiza=sol, aile="Arial")
        yazi(p, self.LISTE.x() + 1, self.LISTE.y() - 15, 300, 11, f"GÜN GÜN {self.yil}", 9, hiza=sol, aile="Arial")
        p.restore()

        # Yıl göstergesi; düğmelerin okları
        p.save()
        duzlem(p, self.KAMERA, 17.3)

        def rakamlar(q):
            q.setPen(Qt.NoPen)
            q.setBrush(karistir(TEMA.display, QColor(255, 255, 255), 0.06))
            for ch, x in zip(f"{self.yil:04d}", self._haneler()):
                parcalar = segment_poligonlari(x, self.YIL.y() + 6.5, 19, 31, 3.6, 0.6)
                for harf in SEGMENTLER[ch]:
                    q.drawPolygon(parcalar[harf])
        isikli_ciz(p, self._isik, ("yil", self.yil, TEMA.display.name(), dpr), self.YIL, dpr, rakamlar, 4.5)
        p.restore()
        for ad, r, yon in (("geri", self.GERI, -1), ("ileri", self.ILERI, 1), ("kapat", self.KAPAT, 0)):
            p.save()
            duzlem(p, self.KAMERA, 16.6 if self._basili == ad else 20.5)
            etkin = ad == "kapat" or (self.yil > en_az if yon < 0 else self.yil < en_cok)
            c = r.center()
            p.setPen(QPen(QColor(240, 242, 246, 235 if etkin else 70), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            if yon:
                p.drawPolyline(QPolygonF([c + QPointF(-1.8 * yon, -3.8), c + QPointF(2.0 * yon, 0), c + QPointF(-1.8 * yon, 3.8)]))
            else:
                p.drawLine(c + QPointF(-2.9, -2.9), c + QPointF(2.9, 2.9))
                p.drawLine(c + QPointF(-2.9, 2.9), c + QPointF(2.9, -2.9))
            p.restore()

        # RGB LED matrisi
        p.drawPixmap(0, 0, self._led_katmani())
        p.save()
        duzlem(p, self.KAMERA, self.LED_Z)
        p.setBrush(Qt.NoBrush)
        for gun, renk in ((date.today(), TEMA.bekle), (self._uzerinde, QColor(255, 255, 255))):
            if gun and gun.year == self.yil:
                r = self._hucre(gun).adjusted(-0.6, -0.6, 0.6, 0.6)
                if TEMA.acik:
                    renk = renk.darker(160) if gun == date.today() else QColor(15, 18, 24)
                for en, alfa in ((3.4, 70), (1.4, 255)):
                    p.setPen(QPen(saydam(renk, alfa), en))
                    p.drawRoundedRect(r, 2.4, 2.4)
        p.restore()

        # Ekranlar
        p.save()
        duzlem(p, self.KAMERA, self.CAM_Z)
        for r, (_, deger) in zip(self.OLED, self._ozet):
            self._cam(p, r, 3)
            yazi(p, r.x(), r.y(), r.width(), r.height(), deger, 16, TEMA.display)
            cam_yansimasi(p, r.adjusted(3, 3, -3, -3))
        self._cam(p, self.BILGI, 3)
        yazi(p, self.BILGI.x() + 10, self.BILGI.y(), self.BILGI.width() - 20, self.BILGI.height(), self._gun_yazisi(), 12,
             TEMA.modul_yazi, sol, False)
        cam_yansimasi(p, self.BILGI.adjusted(3, 3, -3, -3))
        for r, veri, hedef in ((self.GRAFIK1, self._son14, self.hedef_al()), (self.GRAFIK2, self._aylar, None)):
            self._cam(p, r, 5)
            self._cubuk_ciz(p, r, veri, hedef)
            cam_yansimasi(p, r.adjusted(5, 5, -5, -5))
        self._cam(p, self.LISTE, 5)
        cam_yansimasi(p, self.LISTE.adjusted(5, 5, -5, -5))
        p.restore()
        p.end()

    @staticmethod
    def _cam(p, r, pay):
        """Ekranın yanan yüzeyi."""
        p.setPen(Qt.NoPen)
        p.setBrush(karistir(QColor(3, 4, 7), TEMA.modul, 0.5))
        p.drawRoundedRect(r.adjusted(pay, pay, -pay, -pay), 1.5, 1.5)

    @classmethod
    def _haneler(cls):
        return [cls.YIL.x() + 9 + i * 26.5 for i in range(4)]

    # -- fare / klavye --
    def _dugme_bul(self, konum):
        for ad, r in (("geri", self.GERI), ("ileri", self.ILERI), ("kapat", self.KAPAT)):
            if r.contains(konum):
                return ad
        return None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        konum = e.position()
        gun = self._konumdaki_gun(konum)
        self._basili = self._dugme_bul(konum)
        if self._basili:
            self.update()
        elif gun:
            aralik = self._yil_araligi()
            if aralik and aralik[0] <= gun <= aralik[1]:
                hucre = self.tablo.item((aralik[1] - gun).days, 0)
                self.tablo.scrollToItem(hucre, QAbstractItemView.PositionAtTop)
        else:
            self._surukle = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._surukle is not None:
            self.move(e.globalPosition().toPoint() - self._surukle)
            return
        gun = self._konumdaki_gun(e.position())
        self.setCursor(Qt.PointingHandCursor if gun or self._dugme_bul(e.position()) else Qt.ArrowCursor)
        if gun != self._uzerinde:
            self._uzerinde = gun
            self.update()

    def leaveEvent(self, e):
        if self._uzerinde:
            self._uzerinde = None
            self.update()

    def mouseReleaseEvent(self, e):
        self._surukle = None
        basili, self._basili = self._basili, None
        if basili and self._dugme_bul(e.position()) == basili:
            if basili == "kapat":
                self.hide()
            else:
                self.yil_degistir(-1 if basili == "geri" else 1)
        self.update()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.hide()
        elif e.key() == Qt.Key_Left:
            self.yil_degistir(-1)
        elif e.key() == Qt.Key_Right:
            self.yil_degistir(1)


# ----------------------------------------------------------------------------
# Basys 3 kartı (ana ekran)
# ----------------------------------------------------------------------------

class KartPenceresi(QWidget):
    """Uygulama açılınca gelen kart: yerleşimi gerçek Basys 3 gibidir ve her parça
    gerçekte yaptığı işe benzer bir iş yapar. VGA geçmişi monitöre basar, PROG yeni
    "bitstream" (tema) yükler, JP1 açılışta neyin yükleneceğini seçer, USB-JTAG kayıt
    dosyalarını açar, 16 anahtar ikilik giriştir, Pmod'lara modüller takılıdır.

    Bütün işlevler ana widget'tadır (self.ana); kart yalnızca gösterir ve çağırır."""
    KW, KH = 1110, 514
    KART = QRectF(118, 64, 732, 440)                 # baskı devrenin kendisi
    KAMERA = (555, 757, 2600)                        # görsellerin çekildiği nokta (x, y, yükseklik)
    CIP = QRectF(437, 192, 88, 88)
    HEDEFLER = (1, 2, 3, 4, 5, 6, 8, 10)
    HAFTA = 9                                        # monitörde görünen hafta sayısı

    # ad: (alan, başlık, OLED'de çıkan açıklama)
    BLOKLAR = {
        "cip": (CIP, "ARTIX-7", "FPGA. Küçük kronometreyi açar,\nkart kapanır, ders başlar."),
        "ekran": (QRectF(209, 304, 207, 65), "7-SEGMENT", "Neyi göstereceğini SW6-SW5 seçer.\nTıkla: küçük kronometreyi aç."),
        "btnc": (QRectF(641, 294, 34, 34), "BTNC  U18", "Başlat, duraklat.\nMolada: molayı atla."),
        "btnl": (QRectF(590, 294, 34, 34), "BTNL  W19", "Reset: oturumu sıfırlar,\ngünlük toplam kayıtta kalır."),
        "btnr": (QRectF(692, 294, 34, 34), "BTNR  T17", "Şimdi mola ver."),
        "btnu": (QRectF(641, 251, 34, 34), "BTNU  T18", "Günlük hedefi artırır."),
        "btnd": (QRectF(641, 337, 34, 34), "BTND  U17", "Günlük hedefi azaltır."),
        "guc": (QRectF(214, 72, 42, 72), "SW16  GÜÇ", "Kartın güç anahtarı:\nuygulamayı kapatır."),
        "jtag": (QRectF(281, 52, 52, 40), "J4  USB-JTAG/UART", "Bilgisayara veri aktarır:\nkayıt klasörünü (CSV) açar."),
        "vga": (QRectF(388, 14, 190, 137), "J1  VGA", "Görüntü çıkışı: yıllık matrisi ve\ngrafikleri büyük pencerede açar."),
        "monitor": (QRectF(884, 6, 218, 180), "MONİTÖR", "VGA'dan gelen canlı görüntü.\nTıkla: geçmişi büyük aç."),
        "klavye": (QRectF(620, 54, 82, 98), "J2  USB HOST", "Space başlat  R sıfırla  M mola\nG geçmiş  T tema  K kart/küçük"),
        "mod": (QRectF(715, 72, 24, 58), "JP1  MODE", "Açılışta ne yüklensin?\nSPI: bu kart  JTAG: küçük kronometre"),
        "prog": (QRectF(748, 80, 34, 34), "PROG", "FPGA'ya yeni bitstream yükler:\nsıradaki temaya geçer."),
        "buzzer": (QRectF(6, 138, 86, 84), "JA  PMOD BUZZER", "Mola sesini çalar.\nDüzeyi SW13-SW12, açma SW3."),
        "pot": (QRectF(6, 274, 86, 88), "JXADC  POTANSİYOMETRE", "Analog giriş: günlük hedef.\nTekerlekle çevir."),
        "kapat": (QRectF(824, 42, 26, 18), "GİZLE", "Kartı gizler, süre işler.\nTepsi simgesinden geri gelir."),
    }
    # Anahtarlar: (pin, OLED başlığı, açıklama). Çok bitli alanlar ikilik seçimdir.
    ANAHTARLAR = (
        ("V17", "MOLA HATIRLATICI", "Süre dolunca mola verdirir."),
        ("V16", "OTOMATİK DEVAM", "Mola bitince kendisi başlar."),
        ("W16", "ODAK MODU", "Çalışırken Windows bildirimlerini\nsusturur."),
        ("W17", "BUZZER", "Sesleri açar, kapatır."),
        ("W15", "HER ZAMAN ÜSTTE", "Küçük kronometre pencerelerin\nüstünde kalır."),
        ("V15", "DISPLAY SEÇ [6:5]", "00 oturum  01 bugün\n10 bu hafta  11 saat"),
        ("W14", "DISPLAY SEÇ [6:5]", "00 oturum  01 bugün\n10 bu hafta  11 saat"),
        ("W13", "LED KİPİ", "0: oturum dakikası (ikilik)\n1: hedef çubuğu"),
        ("V2", "ÇALIŞMA SÜRESİ [9:8]", "00: 25 dk  01: 45 dk\n10: 60 dk  11: 90 dk"),
        ("T3", "ÇALIŞMA SÜRESİ [9:8]", "00: 25 dk  01: 45 dk\n10: 60 dk  11: 90 dk"),
        ("T2", "MOLA SÜRESİ [11:10]", "00: 5 dk  01: 10 dk\n10: 15 dk  11: 20 dk"),
        ("R3", "MOLA SÜRESİ [11:10]", "00: 5 dk  01: 10 dk\n10: 15 dk  11: 20 dk"),
        ("W2", "SES DÜZEYİ [13:12]", "00 kısık  01 orta\n10 yüksek  11 çok yüksek"),
        ("U1", "SES DÜZEYİ [13:12]", "00 kısık  01 orta\n10 yüksek  11 çok yüksek"),
        ("T1", "OPAKLIK [15:14]", "Küçük kronometre: 00 %100\n01 %90  10 %80  11 %70"),
        ("R2", "OPAKLIK [15:14]", "Küçük kronometre: 00 %100\n01 %90  10 %80  11 %70"),
    )
    GRUPLAR = ((0, 0, "MOLA"), (1, 1, "OTO"), (2, 2, "ODAK"), (3, 3, "SES"), (4, 4, "ÜSTTE"),
               (6, 5, "DISPLAY"), (7, 7, "LED"), (9, 8, "ÇALIŞMA"), (11, 10, "MOLA DK"),
               (13, 12, "SES DÜZEYİ"), (15, 14, "OPAKLIK"))
    # Artix-7'den parçaya giden bakır yollar: (köşeler, paralel hatların kayma yönü)
    YOLLAR = {
        "ekran": (((455, 280), (455, 292), (312, 292), (312, 304)), (3, 3)),
        "sw": (((495, 280), (495, 382)), (3, 0)),
        "btn": (((525, 264), (566, 264), (566, 311), (590, 311)), (-3, 3)),
        "vga": (((472, 192), (472, 151)), (3, 0)),
        "klavye": (((508, 192), (508, 163), (661, 163), (661, 152)), (3, 3)),
        "jtag": (((452, 192), (452, 173), (307, 173), (307, 92)), (3, -3)),
        "prog": (((525, 222), (744, 222), (744, 116)), (3, 3)),
        "oled": (((525, 238), (760, 238), (760, 318), (780, 318)), (-3, 3)),
        "buzzer": (((437, 205), (185, 205)), (0, 3)),
        "pot": (((437, 248), (197, 248), (197, 318), (185, 318)), (3, 3)),
    }
    # Kartın üstünde duran, hattı örten küçük yongalar
    SUSLER = (QRectF(280, 106, 56, 56), QRectF(632, 166, 54, 54), QRectF(558, 192, 44, 28), QRectF(430, 336, 146, 34))
    HAT = {"mod": "prog", "btnc": "btn", "btnl": "btn", "btnr": "btn", "btnu": "btn", "btnd": "btn",
           "monitor": "vga"}

    def __init__(self, ana):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint)
        self.ana = ana
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(self.KW, self.KH)
        self.setWindowTitle("Basys 3 Kronometre")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.bloklar = dict(self.BLOKLAR)
        for i, (pin, ad, aciklama) in enumerate(self.ANAHTARLAR):
            self.bloklar[f"sw{i}"] = (QRectF(self._led_x(i) - 18, 407, 36, 70), f"SW{i}  {ad}", aciklama)
        self._resim = {}                             # "a"/"b": iki durumun hesaplanmış görseli
        self._isik = {}                              # hesaplanmış ışık haleleri
        self._surukle = None
        self._uzerinde = None                        # farenin altındaki parça
        self._basili = None
        self._acilis = None                          # açılış / PROG animasyonunun başlangıcı
        self._acilis_suresi = 1.5
        self._darbe = None                           # yolda koşan sinyalin başlangıcı
        self.canlandirma = QTimer(self)              # yalnızca animasyon sürerken çalışır
        self.canlandirma.setInterval(33)
        self.canlandirma.timeout.connect(self._kare)
        self.yavas = QTimer(self)                    # süre dururken saat ve özet güncel kalsın
        self.yavas.setInterval(5000)
        self.yavas.timeout.connect(self.update)

    @staticmethod
    def _led_x(i):
        """LD/SW i'nin x'i; gerçek karttaki gibi 0 en sağda, 15 en solda."""
        return 784 - i * 40.3

    # -- animasyon --
    DARBE_SURESI = 0.45

    def acilis_baslat(self, sure=1.5):
        self._acilis, self._acilis_suresi = time.monotonic(), sure
        self.canlandirma.start()

    def _acilis_orani(self):
        """0..1 arası bitstream yükleme ilerlemesi; animasyon yoksa 1."""
        if self._acilis is None:
            return 1.0
        return min(1.0, (time.monotonic() - self._acilis) / self._acilis_suresi)

    def _kare(self):
        if self._acilis is not None and self._acilis_orani() >= 1:
            self._acilis = None
        if self._darbe is not None and time.monotonic() - self._darbe > self.DARBE_SURESI:
            self._darbe = None
        if self._acilis is None and self._darbe is None:
            self.canlandirma.stop()
        self.update()

    def tema_degisti(self):
        self._resim = {}
        self.update()

    def showEvent(self, e):
        self.yavas.start()

    def hideEvent(self, e):
        self._acilis = self._darbe = self._uzerinde = self._basili = None
        self.canlandirma.stop()
        self.yavas.stop()

    # -- anahtarlar: bit <-> ayar --
    def _alanlar(self):
        """İki bitlik alanlar: ilk anahtar -> (değerler, şimdiki sıra, uygulayan)."""
        a = self.ana

        def sira(liste, deger):
            return min(range(4), key=lambda i: abs(liste[i] - deger))
        calisma, mola, opak = (25, 45, 60, 90), (5, 10, 15, 20), (100, 90, 80, 70)
        ses = list(SES_DUZEYLERI)
        return {5: (a.kart_gosterge, a.kart_gosterge_ayarla),
                8: (sira(calisma, a.krono.mola_calisma / 60), lambda i: a.calisma_eylemleri[calisma[i]].trigger()),
                10: (sira(mola, a.krono.mola_sure / 60), lambda i: a.mola_eylemleri[mola[i]].trigger()),
                12: (ses.index(a.ses_duzeyi), lambda i: a.duzey_eylemleri[ses[i]].trigger()),
                14: (sira(opak, a.seffaflik), lambda i: a.seffaflik_eylemleri[opak[i]].trigger())}

    def _tekler(self):
        """Tek bitlik anahtarlar: numara -> (açık mı, değiştiren)."""
        a = self.ana
        return {0: (a.krono.mola_acik, a.e_mola_acik.trigger), 1: (a.mola_oto, a.e_mola_oto.trigger),
                2: (a.odak_acik, a.e_odak.trigger), 3: (a.ses_acik, a.e_ses.trigger),
                4: (a.ustte, a.e_ustte.trigger),
                7: (a.kart_led, lambda: a.kart_led_ayarla(not a.kart_led))}

    def anahtarlar(self):
        """16 anahtarın konumu (True = yukarı/1)."""
        bitler = [False] * 16
        for i, (acik, _) in self._tekler().items():
            bitler[i] = bool(acik)
        for i, (deger, _) in self._alanlar().items():
            bitler[i], bitler[i + 1] = bool(deger & 1), bool(deger & 2)
        return bitler

    def _anahtar_cevir(self, i):
        tekler = self._tekler()
        if i in tekler:
            tekler[i][1]()
            return
        for ilk, (deger, uygula) in self._alanlar().items():
            if i in (ilk, ilk + 1):
                uygula(deger ^ (1 << (i - ilk)))

    # -- çizim yardımcıları --
    @classmethod
    def _hat(cls, ad):
        ad = "sw" if (ad or "").startswith("sw") else cls.HAT.get(ad, ad)
        return ad if ad in cls.YOLLAR else None

    @classmethod
    def _yol(cls, hat):
        """Çipten giden veri yolunun ortası; köşeleri görseldeki gibi 45 derece kırık."""
        nk = [QPointF(*n) for n in cls.YOLLAR[hat][0]]
        yol = QPainterPath(nk[0])
        for a, b, c in zip(nk, nk[1:], nk[2:]):
            for u in (a, c):
                boy = math.hypot(u.x() - b.x(), u.y() - b.y())
                yol.lineTo(b + (u - b) * (min(7.0, boy / 2) / boy))
        yol.lineTo(nk[-1])
        return yol

    def _resim_al(self, durum):
        """a: anahtarlar yukarıda, düğmeler boşta; b: anahtarlar aşağıda, düğmeler basılı."""
        pm = self._resim.get(durum)
        if pm is None or pm.devicePixelRatio() != self.devicePixelRatioF():
            pm = self._resim[durum] = sahne_resmi(self, f"kart_{self.ana.tema_adi}_{durum}.jpg",
                                                  self.KW, self.KH, "kart_saydamlik.png")
        return pm

    def _b_durumu(self, p, ad):
        """Parçanın yerine ikinci görseldeki halini (aşağıda / basılı) koyar."""
        ikinci_durum(p, self._resim_al("b"), self.bloklar[ad][0], self.KAMERA)

    def _duzlem(self, p, z):
        p.save()
        duzlem(p, self.KAMERA, z)

    @classmethod
    def _hat_bolgesi(cls):
        """Işıklı hattın görünebileceği yer: kartın, üstünde parça olmayan kısmı."""
        bolge = QRegion(cls.KART.toRect().adjusted(40, 80, -44, -120))
        for r in [b[0] for b in cls.BLOKLAR.values()] + list(cls.SUSLER):
            bolge = bolge.subtracted(QRegion(r.toAlignedRect()))
        return bolge

    def _hat_yak(self, p, yol, guc=1.0):
        """Bakır hattı içinden ışık geçiyormuş gibi parlatır."""
        p.setBrush(Qt.NoBrush)
        if not TEMA.acik:
            p.setCompositionMode(QPainter.CompositionMode_Plus)
        for en, alfa in ((15, 26), (8, 60), (1.6, 190)):
            p.setPen(QPen(saydam(TEMA.isik, int(alfa * guc)), en, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(yol)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)

    @staticmethod
    def _haneler():
        """Dört hanenin x'i."""
        return (221, 268, 315, 362)

    def _hedef_sirasi(self):
        return min(range(len(self.HEDEFLER)), key=lambda i: abs(self.HEDEFLER[i] - self.ana.hedef_saat))

    def _basma(self, ad):
        return self._basili == ad and self._uzerinde == ad

    def _gosterge(self):
        """Dört hane ve renk; seçim SW6-SW5'te. Bir saatin altı DD.SN, üstü SS.DD."""
        a = self.ana
        secim = a.kart_gosterge
        if a.krono.molada or a.krono.mola_bitti or secim == 0:
            _, metin, renk = a.gosterge()            # molada her zaman geri sayım
            if not metin:
                return "", renk
            return (metin[3:5] + metin[6:8] if metin[:2] == "00" else metin[:2] + metin[3:5]), renk
        bugun = date.today()
        if secim == 3:
            return datetime.now().strftime("%H%M"), TEMA.display
        if secim == 1:
            toplam = a.kayit.toplam(bugun)
        else:
            toplam = a.kayit.aralik_toplami(bugun - timedelta(days=bugun.weekday()), bugun)
        dk = int(toplam) // 60
        return f"{min(99, dk // 60):02d}{dk % 60:02d}", TEMA.display

    # -- çizim --
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self._resim_al("a"))
        a, k, acilis = self.ana, self.ana.krono, self._acilis_orani()
        ad, simdi, dpr = self._uzerinde, time.monotonic(), self.devicePixelRatioF()

        # Hatlar: yüklemede çipten dışa dolar; üzerine gelinen parçanınki yanar
        hat = self._hat(ad)
        self._duzlem(p, 6)
        p.setClipRegion(self._hat_bolgesi())
        if acilis < 1:
            for h in self.YOLLAR:
                yol, uc = self._yol(h), min(1.0, acilis * 1.6)
                parca = QPainterPath(yol.pointAtPercent(0))
                for i in range(1, 25):
                    parca.lineTo(yol.pointAtPercent(uc * i / 24))
                self._hat_yak(p, parca, 0.8)
        elif hat:
            self._hat_yak(p, self._yol(hat))
            if self._darbe is not None:
                led_yak(p, self._yol(hat).pointAtPercent(min(1.0, (simdi - self._darbe) / self.DARBE_SURESI)),
                        TEMA.isik, 0.8)
        p.restore()

        # Durumu değişen parçalar ikinci görselden gelir
        for i, acik in enumerate(self.anahtarlar()):
            if not acik:
                self._b_durumu(p, f"sw{i}")
        for x in ("btnc", "btnl", "btnr", "btnu", "btnd", "prog", "guc"):
            if self._basma(x):
                self._b_durumu(p, x)
        if not a.kart_acilista:                      # JP1 altta: JTAG
            self._b_durumu(p, "mod")

        # 7 segment
        hane, renk = self._gosterge()
        nokta = bool(hane) and (not k.calisiyor or acilis < 1 or int(k.oturum * 2) % 2 == 0)
        if acilis < 1:
            hane = "8888"
        self._duzlem(p, 21.3)

        def rakamlar(q):
            q.setPen(Qt.NoPen)
            q.setBrush(karistir(renk, QColor(255, 255, 255), 0.06))
            for ch, x in zip(hane, self._haneler()):
                parcalar = segment_poligonlari(x, 312, 32, 49, 5.4, 0.7)
                for harf in SEGMENTLER[ch]:
                    q.drawPolygon(parcalar[harf])
            if nokta:                                # çalışırken yanıp söner
                q.drawEllipse(QPointF(self._haneler()[1] + 36.5, 358.5), 2.7, 2.7)
        isikli_ciz(p, self._isik, ("hane", hane, nokta, renk.name(), dpr), self.bloklar["ekran"][0], dpr, rakamlar, 7)
        p.restore()

        # LD15-LD0: SW7'ye göre ikilik dakika ya da hedef çubuğu; yüklemede gezen ışık
        oran = min(1.0, a.kayit.toplam(date.today()) / (a.hedef_saat * 3600))
        dakika = int(k.oturum) // 60
        self._duzlem(p, 9)
        for i in range(16):
            if acilis < 1:
                yanik = i == int(abs((acilis * 4) % 2 - 1) * 15.99)
            else:
                yanik = i < round(oran * 16) if a.kart_led else bool(dakika >> i & 1)
            if yanik:
                led_yak(p, QPointF(self._led_x(i), 385), TEMA.isik)
        if not self._basma("guc"):
            led_yak(p, QPointF(148, 106), QColor(255, 64, 48))
        if acilis >= 1:
            led_yak(p, QPointF(806, 98), QColor(60, 255, 100))
        p.restore()

        # BTNC'nin üstünde başlat / duraklat işareti
        self._duzlem(p, 16.6 if self._basma("btnc") else 20.5)
        c = self.bloklar["btnc"][0].center()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(236, 239, 243, 225))
        if k.calisiyor:
            p.drawRect(QRectF(c.x() - 3.9, c.y() - 4.2, 2.7, 8.4))
            p.drawRect(QRectF(c.x() + 1.2, c.y() - 4.2, 2.7, 8.4))
        else:
            p.drawPolygon(QPolygonF([QPointF(c.x() - 2.8, c.y() - 4.8), QPointF(c.x() + 4.6, c.y()), QPointF(c.x() - 2.8, c.y() + 4.8)]))
        p.restore()

        # Potansiyometrenin işareti seçili hedefe bakar
        self._duzlem(p, 43.5)
        r, n = self.bloklar["pot"][0], len(self.HEDEFLER)
        c = QPointF(r.x() + 43, r.y() + 38)
        aci = math.radians(-135 + 270 * self._hedef_sirasi() / (n - 1))
        yon = QPointF(math.sin(aci), -math.cos(aci))
        p.setPen(QPen(QColor(0, 0, 0, 150), 3.4, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c + yon * 11.5 + QPointF(0.7, 0.9), c + yon * 17.5 + QPointF(0.7, 0.9))
        p.setPen(QPen(QColor(244, 246, 248), 2.6, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(c + yon * 11.5, c + yon * 17.5)
        yazi(p, c.x() - 20, c.y() - 8, 40, 16, f"{a.hedef_saat:g}", 14, QColor(232, 235, 240), aile="Arial")
        p.restore()

        self._monitor_ciz(p, acilis)
        self._oled_ciz(p, acilis)

        # Gizle düğmesi ve üzerine gelinen parçanın ışıklı çerçevesi
        r = self.bloklar["kapat"][0]
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, QColor(70, 73, 80, 235))
        g.setColorAt(1, QColor(34, 36, 41, 235))
        p.setPen(QPen(QColor(0, 0, 0, 160), 1))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(r, 5, 5)
        p.setPen(QPen(QColor(232, 235, 240), 1.5, Qt.SolidLine, Qt.RoundCap))
        c = r.center()
        p.drawLine(c + QPointF(-3.2, -3.2), c + QPointF(3.2, 3.2))
        p.drawLine(c + QPointF(-3.2, 3.2), c + QPointF(3.2, -3.2))
        if ad:
            self._duzlem(p, 0 if ad == "kapat" else 14)
            p.setBrush(Qt.NoBrush)
            r = self.bloklar[ad][0].adjusted(-2.5, -2.5, 2.5, 2.5)
            for en, alfa in ((9, 34), (5, 60), (1.8, 235)):
                p.setPen(QPen(saydam(TEMA.isik, alfa), en))
                p.drawRoundedRect(r, 5, 5)
            p.restore()
        p.end()

    @staticmethod
    def _gun_karesi(p, r, durum):
        """Monitördeki bir gün: çalışılan günler parlar, çalışılmayanlar mat kırmızıdır."""
        if durum in ("gelecek", "kayitsiz", "bekliyor"):
            p.setPen(QPen(QColor(255, 255, 255, 20 if durum == "gelecek" else 38), 0.8))
            p.setBrush(QColor(255, 255, 255, 6 if durum == "gelecek" else 14))
            p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 2.6, 2.6)
            return
        renk = TEMA.seviyeler[durum]
        if durum == 0:
            renk = karistir(renk, TEMA.modul, 0.28)
        p.setPen(Qt.NoPen)
        if durum >= 3:                               # iyi günlerin çevresine ışık taşar
            p.setBrush(saydam(renk, 26 + 12 * (durum - 3)))
            p.drawRoundedRect(r.adjusted(-1.6, -1.6, 1.6, 1.6), 4, 4)
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        g.setColorAt(0, karistir(renk, QColor(255, 255, 255), 0.16))
        g.setColorAt(1, renk.darker(114))
        p.setBrush(QBrush(g))
        p.drawRoundedRect(r, 2.6, 2.6)

    def _monitor_ciz(self, p, acilis):
        """VGA monitör: solda son haftalar (sütun = hafta), sağda aynı satırlarda bu
        haftanın günleri, altta toplamlar."""
        r, bugun, k = self.bloklar["monitor"][0], date.today(), self.ana.kayit
        cam = QRectF(r.x() + 8, r.y() + 8, r.width() - 16, r.height() - 36)
        self._duzlem(p, 18)
        p.setPen(Qt.NoPen)
        zemin = QLinearGradient(cam.topLeft(), cam.bottomLeft())
        zemin.setColorAt(0, karistir(QColor(5, 6, 9), TEMA.vurgu, 0.07))
        zemin.setColorAt(1, QColor(4, 5, 8))
        p.setBrush(QBrush(zemin))
        p.drawRect(cam)
        sol, sag = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter
        if acilis < 1:
            yazi(p, cam.x(), cam.y() + 58, cam.width(), 20, "SİNYAL YOK", 14, QColor(120, 126, 136), aile="Segoe UI")
            cam_yansimasi(p, cam)
            p.restore()
            return

        soluk, hedef = TEMA.modul_solgun, self.ana.hedef_saat * 3600
        x0, x1, y0 = cam.x() + 7, cam.right() - 7, cam.y() + 31
        gx, ara, en = x0 + 21, 13.0, 11.2             # ızgaranın solu, kare aralığı, kare boyu
        bx = gx + self.HAFTA * ara + 9               # bu haftanın çubuklarının solu
        pazartesi = bugun - timedelta(days=bugun.weekday())
        bas = pazartesi - timedelta(weeks=self.HAFTA - 1)

        # Başlıklar ve ay adları
        yazi(p, x0, cam.y() + 4, 110, 13, "GEÇMİŞ", 11, TEMA.vurgu, sol, aile="Segoe UI")
        yazi(p, bx - 6, cam.y() + 4, x1 - bx + 6, 13, "BU HAFTA", 9, TEMA.vurgu, sag, aile="Segoe UI")
        onceki, son_x = None, -99.0
        for h in range(self.HAFTA):
            pzt = bas + timedelta(weeks=h)
            x = gx + h * ara
            if pzt.month != onceki and x - son_x > 20:
                yazi(p, x, cam.y() + 19, 30, 10, AYLAR[pzt.month - 1][:3], 8, soluk, sol, False, "Segoe UI")
                son_x = x
            onceki = pzt.month

        # Günler ve bu haftanın çubukları; satırlar ortak
        en_cok = max([hedef] + [k.toplam(pazartesi + timedelta(days=i)) for i in range(7)])
        for satir in range(7):
            y = y0 + satir * ara
            yazi(p, x0, y, 20, en, ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")[satir], 8,
                 TEMA.modul_yazi if satir == bugun.weekday() else soluk, sol, satir == bugun.weekday(), "Segoe UI")
            for h in range(self.HAFTA):
                gun = bas + timedelta(weeks=h, days=satir)
                kare = QRectF(gx + h * ara, y, en, en)
                self._gun_karesi(p, kare, gun_durumu(k, gun, hedef))
                if gun == bugun:
                    p.setPen(QPen(TEMA.modul_yazi, 1.2))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(kare.adjusted(-0.9, -0.9, 0.9, 0.9), 3, 3)
            gun = pazartesi + timedelta(days=satir)
            yuva = QRectF(bx, y + 2.6, x1 - bx, en - 5.2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 8 if gun > bugun else 20))
            p.drawRoundedRect(yuva, 2.5, 2.5)
            saniye = k.toplam(gun)
            if saniye >= EN_AZ_SANIYE:
                p.setBrush(TEMA.vurgu if gun == bugun else TEMA.seviyeler[3])
                p.drawRoundedRect(QRectF(yuva.x(), yuva.y(), max(5.0, yuva.width() * saniye / en_cok), yuva.height()), 2.5, 2.5)
        hx = bx + (x1 - bx) * hedef / en_cok         # hedef çizgisi
        p.setPen(QPen(saydam(TEMA.bekle, 190), 1, Qt.DotLine))
        p.drawLine(QPointF(hx, y0), QPointF(hx, y0 + 6 * ara + en))

        # Alt satır: gösterilen haftaların ve bu haftanın toplamı
        yc = y0 + 7 * ara + 1.5
        p.setPen(QPen(QColor(255, 255, 255, 26), 0.8))
        p.drawLine(QPointF(x0, yc), QPointF(x1, yc))
        yazi(p, x0, yc + 2.5, 120, 12, f"{self.HAFTA} hafta: {int(k.aralik_toplami(bas, bugun)) // 3600} saat", 9, soluk, sol, False, "Segoe UI")
        yazi(p, x1 - 90, yc + 2.5, 90, 12, sure_yaz(k.aralik_toplami(pazartesi, bugun)), 9, TEMA.modul_yazi, sag, aile="Segoe UI")
        cam_yansimasi(p, cam)
        p.restore()

    def _oled_ciz(self, p, acilis):
        self._duzlem(p, 28)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(3, 4, 7))
        p.drawRoundedRect(QRectF(874.5, 254.5, 221, 116), 1.5, 1.5)
        self._oled_icerik(p, acilis)
        cam_yansimasi(p, QRectF(874, 254, 222, 117))
        p.restore()

    def _oled_icerik(self, p, acilis):
        """Pmod OLED: üzerine gelinen parçanın açıklaması, yoksa günün özeti."""
        a, k = self.ana, self.ana.krono
        sol, sag = Qt.AlignLeft | Qt.AlignVCenter, Qt.AlignRight | Qt.AlignVCenter
        x, y, en = 882, 259, 206
        if acilis < 1:
            yazi(p, x, y + 6, en, 18, "BITSTREAM YÜKLENİYOR", 14, TEMA.vurgu, sol)
            yazi(p, x, y + 28, en, 16, f"{self.ana.tema_adi}.bit", 12, TEMA.modul_yazi, sol, False)
            self._cubuk(p, QRectF(x, y + 58, en, 11), acilis)
            return
        if self._uzerinde:
            _, baslik, aciklama = self.bloklar[self._uzerinde]
            yazi(p, x, y, en, 18, baslik, 13, TEMA.vurgu, sol)
            for i, satir in enumerate(aciklama.split("\n")):
                yazi(p, x, y + 24 + i * 16, en, 16, satir, 11, TEMA.modul_yazi, sol, False)
            pin, deger = self._deger(self._uzerinde)
            yazi(p, x, y + 86, en, 18, deger, 14, TEMA.display, sol)
            yazi(p, x, y + 86, en, 18, pin, 11, TEMA.modul_solgun, sag, False)
            return
        bugun = date.today()
        toplam, hedef = a.kayit.toplam(bugun), a.hedef_saat * 3600
        yazi(p, x, y, en, 17, f"BUGÜN {sure_yaz(toplam)}", 14, TEMA.vurgu, sol)
        yazi(p, x, y, en, 17, f"%{int(100 * toplam / hedef)}", 14, TEMA.display, sag)
        self._cubuk(p, QRectF(x, y + 22, en, 8), min(1.0, toplam / hedef))
        _, metin, _ = a.gosterge()
        hafta = a.kayit.aralik_toplami(bugun - timedelta(days=bugun.weekday()), bugun)
        if k.molada:
            durum = "Mola veriyorsun"
        elif k.mola_bitti:
            durum = "Mola bitti: BTNC ile devam"
        elif k.calisiyor:
            durum = "Çalışıyor"
            if k.mola_acik:
                durum += f", molaya {max(1, math.ceil((k.mola_calisma - k.mola_sayaci) / 60))} dk"
        else:
            durum = "Duraklatıldı" if k.oturum > 0 else "Hazır: BTNC ile başla"
        for i, satir in enumerate((f"Oturum   {metin}", f"Hafta    {sure_yaz(hafta)}",
                                   f"Seri     {a.kayit.seriler(bugun)[0]} gün", durum)):
            yazi(p, x, y + 36 + i * 17, en, 16, satir, 12, TEMA.modul_yazi, sol, False)

    def _deger(self, ad):
        """OLED'in alt satırı: (pin adı, anlık değer)."""
        a = self.ana
        if ad.startswith("sw"):
            i = int(ad[2:])
            bit = self.anahtarlar()
            if i in self._tekler():
                return self.ANAHTARLAR[i][0], "1  AÇIK" if bit[i] else "0  KAPALI"
            ilk = i - (i - 5) % 2 if i < 7 else i - i % 2
            deger = {5: ("OTURUM", "BUGÜN", "BU HAFTA", "SAAT")[a.kart_gosterge],
                     8: f"{a.krono.mola_calisma / 60:g} DK", 10: f"{a.krono.mola_sure / 60:g} DK",
                     12: {"kisik": "KISIK", "orta": "ORTA", "yuksek": "YÜKSEK", "cok_yuksek": "ÇOK YÜKSEK"}[a.ses_duzeyi],
                     14: f"%{a.seffaflik}"}[ilk]
            return self.ANAHTARLAR[i][0], f"{int(bit[ilk + 1])}{int(bit[ilk])}  {deger}"
        return "", {"btnu": f"{a.hedef_saat:g} SAAT", "btnd": f"{a.hedef_saat:g} SAAT", "pot": f"{a.hedef_saat:g} SAAT",
                    "prog": TEMA.etiket, "mod": "SPI" if a.kart_acilista else "JTAG",
                    "guc": "ON"}.get(ad, "")

    @staticmethod
    def _cubuk(p, r, oran):
        p.setPen(Qt.NoPen)
        p.setBrush(TEMA.hucre_kayitsiz)
        p.drawRoundedRect(r, 3, 3)
        if oran > 0:
            p.setBrush(TEMA.vurgu)
            p.drawRoundedRect(QRectF(r.x(), r.y(), max(6.0, r.width() * oran), r.height()), 3, 3)

    # -- işlevler --
    def calistir(self, ad):
        """Parçaya basılınca yapılacak iş."""
        a = self.ana
        if ad.startswith("sw"):
            self._anahtar_cevir(int(ad[2:]))
        elif ad == "prog":
            a.sonraki_tema()
            self.acilis_baslat(0.9)
        else:
            {"cip": a.mini_ac, "ekran": a.mini_ac, "btnc": a.baslat_duraklat, "btnl": a.sifirla,
             "btnr": a.mola_ver, "btnu": lambda: self._hedef_cevir(1), "btnd": lambda: self._hedef_cevir(-1),
             "pot": lambda: self._hedef_cevir(1, basa_don=True), "guc": a.cikis, "jtag": a.klasor_ac,
             "vga": a.gecmis_ac, "monitor": a.gecmis_ac, "klavye": a.kisayollari_goster,
             "mod": a.e_kart_acilista.trigger, "kapat": self.hide,
             "buzzer": lambda: buzzer_cal("mola", a.ses_duzeyi)}[ad]()
        self.update()

    def _hedef_cevir(self, yon, basa_don=False):
        i, n = self._hedef_sirasi() + yon, len(self.HEDEFLER)
        i = i % n if basa_don else min(n - 1, max(0, i))
        if self.HEDEFLER[i] != self.ana.hedef_saat:
            self.ana.hedef_eylemleri[self.HEDEFLER[i]].trigger()

    # -- fare / klavye --
    def _bul(self, konum):
        for ad, (r, _, _) in self.bloklar.items():
            if r.contains(konum):
                return ad
        return None

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        self._acilis = None                          # tıklayınca açılış animasyonunu geç
        self._uzerinde = self._basili = self._bul(e.position())
        if self._basili is None:
            self._surukle = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        self.update()

    def mouseMoveEvent(self, e):
        if self._surukle is not None:
            self.move(e.globalPosition().toPoint() - self._surukle)
            return
        ad = self._bul(e.position())
        if ad != self._uzerinde:
            self._uzerinde = ad
            self.setCursor(Qt.PointingHandCursor if ad else Qt.ArrowCursor)
            if self._hat(ad):
                self._darbe = time.monotonic()
                self.canlandirma.start()
            self.update()

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        basili, self._basili = self._basili, None
        if self._surukle is not None:
            self._surukle = None
            self.ana._durum_yaz()                    # kartın yerini hatırla
        self.update()
        if basili and self._bul(e.position()) == basili:
            self.calistir(basili)

    def wheelEvent(self, e):
        if self._bul(e.position()) == "pot" and e.angleDelta().y():
            self._hedef_cevir(1 if e.angleDelta().y() > 0 else -1)

    def leaveEvent(self, e):
        self._uzerinde = None
        self.update()

    def contextMenuEvent(self, e):
        menu = self.ana.tema_menusu if self._bul(QPointF(e.pos())) == "prog" else self.ana.menu
        menu.popup(e.globalPos())

    def keyPressEvent(self, e):
        if not e.isAutoRepeat():
            if e.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.ana.mini_ac()
            elif e.key() == Qt.Key_Escape:
                self.hide()
            else:
                self.ana.kisayol(e.key())

    def closeEvent(self, e):
        e.ignore()                                   # Alt+F4 kapatmasın, yalnızca gizlesin
        self.hide()


# ----------------------------------------------------------------------------
# Ana widget
# ----------------------------------------------------------------------------

class KronometreWidget(QWidget):
    BTN0 = QRectF(14, 62, 30, 30)        # Başlat / Duraklat
    BTN1 = QRectF(56, 62, 30, 30)        # Sıfırla
    DISPLAY = QRectF(10, 9, 178, 48)
    CIP = QRectF(205, 8, 48, 48)         # FPGA çipi: büyük kartı açar
    KAMERA = (W / 2, H / 2 + 260, 1300)  # görsellerin çekildiği nokta

    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint)   # Tool: görev çubuğunda yok
        self.setAttribute(Qt.WA_TranslucentBackground)             # yuvarlak köşeler için
        self.setFixedSize(W, H)
        self.setWindowTitle("FPGA Kronometre")
        self.setFocusPolicy(Qt.StrongFocus)

        durum = self._durum_oku()
        self.kayit = GunlukKayit(CSV_YOLU)
        # Yarım kalan oturum süresi geri yüklenir; kronometre duraklatılmış açılır.
        self.krono = Kronometre(self.kayit, oturum=sayi_oku(durum, "oturum_saniye", 0.0, 0, 1e9))
        self.krono.mola_acik = bool(durum.get("mola_acik", True))
        self.krono.mola_calisma = 60 * sayi_oku(durum, "mola_calisma_dk", 60, 1, 600)
        self.krono.mola_sure = 60 * sayi_oku(durum, "mola_dk", 5, 1, 120)
        self.krono.mola_sayaci = sayi_oku(durum, "mola_sayaci", 0.0, 0, 1e6)
        self.krono.son_calisma = sayi_oku(durum, "son_calisma", 0.0, 0, 1e11)
        self.mola_oto = bool(durum.get("mola_oto_devam", False))
        self.hedef_saat = sayi_oku(durum, "hedef_saat", 3, 0.5, 24)
        self._hedef_gunu = None          # hedef bildirimi verilen son gün
        self.odak_acik = bool(durum.get("odak_acik", True))
        self.ses_acik = bool(durum.get("ses_acik", True))
        self.ses_duzeyi = durum.get("ses_duzeyi")
        if self.ses_duzeyi not in SES_DUZEYLERI:
            self.ses_duzeyi = "orta"
        self._son_bildirim = -1e9        # bildirim sürerken odak modu kapalı tutulur
        # Önceki çalışma modu açık bırakıp çöktüyse ilk _durum_degisti() geri kapatır.
        self.odak = OdakModu(bizde=bool(durum.get("odak_bizde", False)))
        self.seffaflik = int(sayi_oku(durum, "seffaflik", 100, 60, 100))
        self.ustte = bool(durum.get("ustte", True))
        self.tema_adi = durum.get("tema") or ESKI_RENKLER.get(durum.get("renk"))
        if self.tema_adi not in TEMALAR:
            self.tema_adi = "yesil"
        tema_sec(self.tema_adi)

        self._resim = {}                 # hesaplanmış kart görselleri (a: boşta, b: basılı)
        self._isik = {}                  # hesaplanmış ışık haleleri
        self._basili = None              # fareyle basılı tutulan buton (0 / 1)
        self._surukle = None
        self._son_kayit = time.monotonic()
        self._uyarildi = False
        self.gecmis = None
        self.kart_acilista = bool(durum.get("kart_acilista", True))
        self.kart_gosterge = int(sayi_oku(durum, "kart_gosterge", 0, 0, 3))    # SW6-SW5
        self.kart_led = bool(durum.get("kart_led", False))                     # SW7
        self._son_pencere = "kart" if self.kart_acilista else "mini"
        self.kart = KartPenceresi(self)
        alan = QGuiApplication.primaryScreen().availableGeometry()
        kx = sayi_oku(durum, "kart_x", alan.center().x() - KartPenceresi.KW // 2, -1e5, 1e5)
        ky = sayi_oku(durum, "kart_y", alan.center().y() - KartPenceresi.KH // 2, -1e5, 1e5)
        if not any(e.availableGeometry().contains(int(kx) + 60, int(ky) + 20) for e in QGuiApplication.screens()):
            kx, ky = alan.center().x() - KartPenceresi.KW // 2, alan.center().y() - KartPenceresi.KH // 2
        self.kart.move(int(kx), int(ky))

        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.ustte)
        self.setWindowOpacity(self.seffaflik / 100)
        self._konum_yukle(durum)

        # Tek atımlık zamanlayıcı: bir sonraki yarım saniye sınırına kurulur.
        # Çalışırken saniyede 2 çizim (rakam + CLK LED), dururken hiç çizim yok.
        self.zamanlayici = QTimer(self)
        self.zamanlayici.setSingleShot(True)
        self.zamanlayici.timeout.connect(self._tik)

        self._menu_kur()
        self._simge_anahtari = None      # tepsi simgesinin en son çizilen hali
        self.tepsi = QSystemTrayIcon(logo_ikonu(TEMA), self)
        self.tepsi.setContextMenu(self.menu)
        self.tepsi.activated.connect(self._tepsi_tiklandi)
        self.tepsi.show()
        self._hedef_kontrol(bildir=False)            # hedef zaten dolmuşsa yeniden bildirme
        self._durum_degisti()

        # Normal çıkışta ve Windows oturumu kapanırken son durumu diske yaz.
        QApplication.instance().aboutToQuit.connect(self._kapanis)
        QApplication.instance().commitDataRequest.connect(lambda _yonetici: self._kapanis())

    # ------------------------------------------------------------------ durum
    @staticmethod
    def _durum_oku():
        try:
            with open(DURUM_YOLU, "r", encoding="utf-8") as f:
                veri = json.load(f)
            return veri if isinstance(veri, dict) else {}
        except (OSError, ValueError):
            return {}

    def _durum_yaz(self):
        veri = {"x": self.x(), "y": self.y(), "seffaflik": self.seffaflik, "ustte": self.ustte,
                "tema": self.tema_adi, "kart_x": self.kart.x(), "kart_y": self.kart.y(),
                "kart_acilista": self.kart_acilista,
                "kart_gosterge": self.kart_gosterge, "kart_led": self.kart_led, "oturum_saniye": round(self.krono.oturum, 1),
                "hedef_saat": self.hedef_saat,
                "odak_acik": self.odak_acik,
                "odak_bizde": self.odak.bizde,
                "ses_acik": self.ses_acik,
                "ses_duzeyi": self.ses_duzeyi,
                "mola_acik": self.krono.mola_acik,
                "mola_calisma_dk": self.krono.mola_calisma / 60,
                "mola_dk": self.krono.mola_sure / 60,
                "mola_oto_devam": self.mola_oto,
                "mola_sayaci": round(self.krono.mola_sayaci, 1),
                "son_calisma": round(self.krono.son_calisma, 1)}
        return atomik_yaz(DURUM_YOLU, json.dumps(veri, indent=2))

    def _konum_yukle(self, durum):
        try:
            x, y = int(durum["x"]), int(durum["y"])
            gorunur = any(s.availableGeometry().intersects(QRect(x, y, W, H))
                          for s in QGuiApplication.screens())
        except (KeyError, ValueError, TypeError):
            gorunur = False
        if not gorunur:                  # ilk açılış ya da ekran değişmiş: sağ alt köşe
            alan = QGuiApplication.primaryScreen().availableGeometry()
            x, y = alan.right() - W - 24, alan.bottom() - H - 24
        self.move(x, y)

    def kaydet(self):
        """Günlük kaydı (CSV) ve oturum durumunu diske yazar."""
        self.krono.guncelle()
        tamam = self.kayit.kaydet()
        tamam = self._durum_yaz() and tamam
        self._son_kayit = time.monotonic()
        if tamam:
            self._uyarildi = False
        elif not self._uyarildi:
            self._uyarildi = True        # sonraki dakikada yeniden denenir
            self._balon("FPGA Kronometre",
                        "Kayıt dosyası yazılamadı (başka programda açık olabilir). "
                        "Süre bellekte tutuluyor, yeniden denenecek.", QSystemTrayIcon.Warning)
        self.tepsi.setToolTip(f"FPGA Kronometre\nBugün: {sure_yaz(self.kayit.toplam(date.today()))}"
                              f" (hedef {self.hedef_saat:g} sa)")
        self._tepsi_simgesi()

    def _kapanis(self):
        self.odak.kapat()                # bilgisayar odak modunda kalmasın
        self.kaydet()

    # --------------------------------------------------------------- işlevler
    def baslat_duraklat(self):
        if self.krono.calisiyor:
            self.krono.duraklat()
        else:
            self.krono.baslat()
        self.kaydet()                    # her duraklatmada (ve başlatmada) diske yaz
        self._durum_degisti()

    def sifirla(self):
        if self.krono.oturum == 0 and not self.krono.calisiyor:
            return
        kutu = QMessageBox(self.kart if self.kart.isVisible() else self)
        kutu.setStyleSheet(kutu_stili())
        kutu.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        kutu.setIcon(QMessageBox.Question)
        kutu.setWindowTitle("Sıfırla")
        kutu.setText("Kronometre sıfırlansın mı?")
        kutu.setInformativeText("Yalnızca ekrandaki oturum sıfırlanır; bugünkü toplam "
                                "çalışma süresi kayıtta kalır.")
        evet = kutu.addButton("Sıfırla", QMessageBox.AcceptRole)
        kutu.setDefaultButton(kutu.addButton("Vazgeç", QMessageBox.RejectRole))
        kutu.exec()
        if kutu.clickedButton() == evet:
            self.krono.sifirla()
            self.kaydet()
            self._durum_degisti()

    def cikis(self):
        """Karttaki USB: süre işliyorsa kapatmadan önce sorar."""
        if self.krono.calisiyor:
            kutu = QMessageBox(self.kart if self.kart.isVisible() else self)
            kutu.setStyleSheet(kutu_stili())
            kutu.setWindowFlag(Qt.WindowStaysOnTopHint, True)
            kutu.setIcon(QMessageBox.Question)
            kutu.setWindowTitle("Çıkış")
            kutu.setText("Kronometre çalışıyor. Uygulama kapatılsın mı?")
            kutu.setInformativeText("Süre kaydedilir, açınca kaldığı yerden devam edersin.")
            evet = kutu.addButton("Kapat", QMessageBox.AcceptRole)
            kutu.setDefaultButton(kutu.addButton("Vazgeç", QMessageBox.RejectRole))
            kutu.exec()
            if kutu.clickedButton() != evet:
                return
        QApplication.instance().quit()

    def _odak_guncelle(self):
        """Çalışırken odak modunu açar; durunca, molada ve bildirim sürerken kapatır."""
        onceki = self.odak.bizde
        istenen = self.odak_acik and self.krono.calisiyor
        bekle = 7.0 - (time.monotonic() - self._son_bildirim)
        if istenen and bekle <= 0:
            self.odak.ac()
        else:
            self.odak.kapat()
            if istenen:                  # bildirim görüldükten sonra yeniden aç
                QTimer.singleShot(int(bekle * 1000) + 50, self._odak_guncelle)
        if self.odak.bizde != onceki:
            self._durum_yaz()            # çökme olursa açılışta geri alınabilsin

    def _balon(self, baslik, metin, simge=QSystemTrayIcon.Information):
        """Tepsi bildirimi. Odak modu bunu da susturacağı için kısa süre kapatılır."""
        self._son_bildirim = time.monotonic()
        self._odak_guncelle()
        QTimer.singleShot(400, lambda: self.tepsi.showMessage(baslik, metin, simge, 8000))

    def _ses(self, melodi):
        if self.ses_acik:
            buzzer_cal(melodi, self.ses_duzeyi)

    def _bildir(self, melodi, baslik, metin):
        """Buzzer sesli tepsi bildirimi; pencere gizliyse odağı çalmadan geri getirir."""
        if not self.isVisible() and not self.kart.isVisible():
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.show()
            self.setAttribute(Qt.WA_ShowWithoutActivating, False)
        self._ses(melodi)
        self._balon(baslik, metin)

    def mola_ver(self):
        """Molayı başlatır (otomatik ya da elle). Molada Space = atla, devam et."""
        if self.krono.molada:
            return
        self.krono.mola_baslat()
        self.kaydet()
        self._durum_degisti()

    def _hedef_kontrol(self, bildir=True):
        bugun = date.today()
        if self._hedef_gunu != bugun and self.kayit.toplam(bugun) >= self.hedef_saat * 3600:
            self._hedef_gunu = bugun
            if bildir:
                self._bildir("hedef", "Günlük hedef tamam",
                             f"Bugün {sure_yaz(self.kayit.toplam(bugun))} çalıştın.")

    def _durum_degisti(self):
        self._tepsi_simgesi()
        self._odak_guncelle()
        self.kart.update()
        self._planla()
        self.update()

    def _planla(self):
        if not self.krono.calisiyor:
            if self.krono.molada:            # geri sayım: saniyede bir çizim
                self.zamanlayici.start(int(self.krono.mola_kalan() % 1 * 1000) + 5)
            elif self.krono.mola_bitti:      # yanıp sönen "mola bitti" uyarısı
                self.zamanlayici.start(500)
            else:
                self.zamanlayici.stop()
            return
        kalan = 0.5 - (self.krono.oturum % 0.5)
        self.zamanlayici.start(max(15, int(kalan * 1000) + 3))

    def _tik(self):
        self.krono.guncelle()
        if time.monotonic() - self._son_kayit >= KAYIT_ARALIGI:
            self.kaydet()                # en geç dakikada bir diske yaz
        if self.krono.mola_gerekli():
            self.mola_ver()
            self._bildir("mola", "Mola zamanı", f"{self.krono.mola_calisma / 60:g} dakika çalıştın. "
                         f"{self.krono.mola_sure / 60:g} dakika mola ver.")
        elif self.krono.mola_doldu():
            if self.mola_oto:
                self._bildir("mola_bitti", "Mola bitti", "Kronometre yeniden başladı.")
                self.baslat_duraklat()
            else:
                self.kaydet()
                self._bildir("mola_bitti", "Mola bitti", "Devam etmek için Space'e ya da BTN0'a bas.")
        if self.krono.calisiyor:
            self._hedef_kontrol()
        self.update()
        self.kart.update()               # kart gizliyse Qt hiçbir şey çizmez
        self._planla()

    # ------------------------------------------------------------------- menü
    def _tepsi_simgesi(self):
        """Yaşayan logo: halka günlük hedefin dolan kısmını, rengi durumu gösterir
        (çalışıyor / mola / duraklatıldı / boş). Yalnızca değişince yeniden çizilir."""
        k = self.krono
        if k.calisiyor:
            renk = TEMA.vurgu
        elif k.molada:
            renk = TEMA.mola
        else:
            renk = TEMA.bekle if k.oturum > 0 else QColor(130, 138, 146)
        adim = min(24, int(24 * self.kayit.toplam(date.today()) / (self.hedef_saat * 3600)))
        anahtar = (self.tema_adi, renk.name(), adim)
        if anahtar != self._simge_anahtari:
            self._simge_anahtari = anahtar
            self.tepsi.setIcon(logo_ikonu(TEMA, adim / 24, renk))

    def _menu_kur(self):
        m = self.menu = QMenu(self)
        m.setStyleSheet(menu_stili())
        self.e_kart = m.addAction("Basys 3 kartını aç\tK", self.pencere_degistir)
        m.addSeparator()
        self.e_baslat = m.addAction("Başlat", self.baslat_duraklat)
        self.e_mola = m.addAction("Şimdi mola ver\tM", self.mola_ver)
        m.addAction("Sıfırla\tR", self.sifirla)
        m.addSeparator()
        self.e_bugun = m.addAction("Bugün: -")
        self.e_bugun.setEnabled(False)
        m.addAction("Geçmiş ve yıllık matris\tG", self.gecmis_ac)
        m.addAction("Kayıt klasörünü aç", self.klasor_ac)
        m.addSeparator()

        alt = self.mola_menusu = m.addMenu("Mola")
        self.e_mola_acik = self._onay_ekle(alt, "Mola hatırlatıcı açık", self.krono.mola_acik, self._mola_ac)
        self.e_mola_oto = self._onay_ekle(alt, "Mola bitince otomatik devam et", self.mola_oto, self._mola_oto_ayarla)
        alt.addSeparator()
        self.calisma_eylemleri = self._secenekler(alt, [(dk, f"{dk} dk çalış") for dk in (25, 45, 60, 90)],
                         self.krono.mola_calisma / 60, self._mola_calisma_ayarla)
        alt.addSeparator()
        self.mola_eylemleri = self._secenekler(alt, [(dk, f"{dk} dk mola") for dk in (5, 10, 15, 20)],
                         self.krono.mola_sure / 60, self._mola_sure_ayarla)
        alt = self.ses_menusu = m.addMenu("Odak ve ses")
        self.e_odak = self._onay_ekle(alt, "Çalışırken bildirimleri sustur", self.odak_acik, self._odak_ayarla)
        alt.addSeparator()
        self.e_ses = self._onay_ekle(alt, "Buzzer sesi açık", self.ses_acik, self._ses_ayarla)
        self.duzey_eylemleri = self._secenekler(alt, [("kisik", "Kısık"), ("orta", "Orta"), ("yuksek", "Yüksek"),
                                                      ("cok_yuksek", "Çok yüksek")],
                         self.ses_duzeyi, self._ses_duzeyi_ayarla)
        alt.addAction("Mola sesini dinle", lambda: buzzer_cal("mola", self.ses_duzeyi))
        self.hedef_menusu = m.addMenu("Günlük hedef")
        self.hedef_eylemleri = self._secenekler(self.hedef_menusu,
                         [(s, f"{s} saat") for s in (1, 2, 3, 4, 5, 6, 8, 10)],
                         self.hedef_saat, self._hedef_ayarla)
        self.seffaflik_eylemleri = self._secenekler(m.addMenu("Şeffaflık"), [(y, f"%{y}") for y in (60, 70, 80, 90, 100)],
                         self.seffaflik, self._seffaflik_ayarla)
        alt = self.tema_menusu = m.addMenu("Tema\tT")
        self.tema_eylemleri = self._secenekler(alt, [(ad, t.etiket) for ad, t in TEMALAR.items()],
                                               self.tema_adi, self._tema_ayarla)
        for ad, e in self.tema_eylemleri.items():
            e.setIcon(tema_ornegi(TEMALAR[ad]))
        self._tema_isaretle()

        self.e_ustte = QAction("Her zaman üstte", self, checkable=True, checked=self.ustte)
        self.e_ustte.triggered.connect(self._ustte_ayarla)
        m.addAction(self.e_ustte)
        self.e_kart_acilista = self._onay_ekle(m, "Açılışta Basys 3 kartını göster", self.kart_acilista, self._kart_acilista_ayarla)
        self.e_gizle = m.addAction("Gizle", self.goster_gizle)
        m.addSeparator()
        m.addAction("Çıkış", QApplication.instance().quit)
        m.aboutToShow.connect(self._menu_guncelle)

    def _onay_ekle(self, menu, etiket, secili, islev):
        e = QAction(etiket, self, checkable=True, checked=secili)
        e.triggered.connect(islev)
        menu.addAction(e)
        return e

    def _secenekler(self, menu, secenekler, secili, islev):
        """Yalnızca biri seçilebilen seçenek grubu; seçilince islev(değer) çağrılır."""
        grup = QActionGroup(self)
        eylemler = {}
        for deger, etiket in secenekler:
            e = QAction(etiket, self, checkable=True, checked=(deger == secili))
            e.triggered.connect(lambda _=False, d=deger: islev(d))
            grup.addAction(e)
            menu.addAction(e)
            eylemler[deger] = e
        return eylemler

    def _mola_ac(self, acik):
        self.krono.mola_acik = bool(acik)
        self.krono.mola_sayaci = 0.0         # yeni açılınca bir tam süre çalışılsın
        self._durum_yaz()
        self.update()

    def _mola_oto_ayarla(self, acik):
        self.mola_oto = bool(acik)
        self._durum_yaz()

    def _mola_calisma_ayarla(self, dk):
        self.krono.mola_calisma = dk * 60.0
        self._durum_yaz()
        self.update()

    def _mola_sure_ayarla(self, dk):
        self.krono.mola_sure = dk * 60.0     # süren mola değişmez, sonraki etkilenir
        self._durum_yaz()

    def _odak_ayarla(self, acik):
        self.odak_acik = bool(acik)
        self._odak_guncelle()
        self._durum_yaz()

    def _ses_ayarla(self, acik):
        self.ses_acik = bool(acik)
        self._durum_yaz()

    def _ses_duzeyi_ayarla(self, duzey):
        self.ses_duzeyi = duzey
        self._ses("mola")                # seçilen düzeyi hemen duyur
        self._durum_yaz()

    def _hedef_ayarla(self, saat):
        self.hedef_saat = saat
        self._hedef_gunu = None
        self._hedef_kontrol(bildir=False)
        self._tepsi_simgesi()
        self._durum_yaz()
        self.update()
        if self.gecmis:
            self.gecmis.yenile()

    def _menu_guncelle(self):
        self.krono.guncelle()
        if self.krono.calisiyor:
            self.e_baslat.setText("Duraklat\tSpace")
        elif self.krono.molada:
            self.e_baslat.setText("Molayı atla, devam et\tSpace")
        else:
            self.e_baslat.setText(("Devam et" if self.krono.oturum > 0 else "Başlat") + "\tSpace")
        self.e_mola.setEnabled(not self.krono.molada)
        bugun = self.kayit.toplam(date.today())
        self.e_bugun.setText(f"Bugün: {sure_yaz(bugun)} / {self.hedef_saat:g} sa")
        kart = self.kart.isVisible()
        self.e_kart.setText("Küçük kronometreyi aç\tK" if kart else "Basys 3 kartını aç\tK")
        self.e_gizle.setText("Gizle\tEsc" if kart or self.isVisible() else "Göster")

    def _seffaflik_ayarla(self, yuzde):
        self.seffaflik = yuzde
        self.setWindowOpacity(yuzde / 100)
        self._durum_yaz()

    def _tema_ayarla(self, ad):
        """Temayı değiştirir: kart, menü, tepsi simgesi ve açıksa geçmiş penceresi."""
        self.tema_adi = ad
        tema_sec(ad)
        self.tema_eylemleri[ad].setChecked(True)
        self._tema_isaretle()
        self._resim = {}                 # yeni temanın görselleri yüklensin
        self.menu.setStyleSheet(menu_stili())
        QApplication.setWindowIcon(logo_ikonu(TEMA))
        self._durum_degisti()
        self._durum_yaz()
        self.kart.tema_degisti()
        if self.gecmis:
            self.gecmis.tema_degisti()

    def _tema_isaretle(self):
        """Simgeli menü satırında onay işareti çizilmediği için ad yanına ✓ konur."""
        for ad, e in self.tema_eylemleri.items():
            e.setText(TEMALAR[ad].etiket + ("\t✓" if ad == self.tema_adi else ""))

    def sonraki_tema(self):
        adlar = list(TEMALAR)
        self._tema_ayarla(adlar[(adlar.index(self.tema_adi) + 1) % len(adlar)])

    def _ustte_ayarla(self, acik):
        self.ustte = bool(acik)
        gorunur = self.isVisible()
        self.setWindowFlag(Qt.WindowStaysOnTopHint, self.ustte)   # pencereyi yeniden kurar
        if gorunur:
            self.show()
        self._durum_yaz()

    def _kart_acilista_ayarla(self, acik):
        self.kart_acilista = bool(acik)
        self._durum_yaz()

    def kart_gosterge_ayarla(self, secim):
        """Karttaki display: 0 oturum, 1 bugün, 2 bu hafta, 3 saat."""
        self.kart_gosterge = secim
        self._durum_yaz()

    def kart_led_ayarla(self, cubuk):
        self.kart_led = bool(cubuk)
        self._durum_yaz()

    def kisayollari_goster(self):
        kutu = QMessageBox(self.kart if self.kart.isVisible() else self)
        kutu.setStyleSheet(kutu_stili())
        kutu.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        kutu.setWindowTitle("Klavye kısayolları")
        kutu.setText("Space: başlat, duraklat (molada: molayı atla)\nR: oturumu sıfırla\n"
                     "M: şimdi mola ver\nG: geçmiş ve yıllık matris\nT: sıradaki tema\n"
                     "K: kart / küçük kronometre\nEsc: gizle")
        kutu.addButton("Tamam", QMessageBox.AcceptRole)
        kutu.exec()

    def klasor_ac(self):
        QDesktopServices.openUrl(QUrl.fromLocalFile(APP_DIR))

    def kart_ac(self, acilis=False):
        """Büyük FPGA kartını açar, küçük kronometreyi gizler."""
        self._son_pencere = "kart"
        self.hide()
        if acilis:
            self.kart.acilis_baslat()
        self.kart.show()
        self.kart.raise_()
        self.kart.activateWindow()

    def mini_ac(self):
        """Küçük kronometreyi açar, kartı gizler."""
        self._son_pencere = "mini"
        self.show()
        self.kart.hide()
        self.raise_()
        self.activateWindow()

    def pencere_degistir(self):
        self.mini_ac() if self.kart.isVisible() else self.kart_ac()

    def goster_gizle(self):
        if self.isVisible() or self.kart.isVisible():
            self.hide()
            self.kart.hide()
        elif self._son_pencere == "kart":
            self.kart_ac()
        else:
            self.mini_ac()

    def _tepsi_tiklandi(self, neden):
        if neden in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.goster_gizle()

    def gecmis_ac(self):
        if self.gecmis is None:
            self.gecmis = GecmisPenceresi(self.kayit, lambda: self.hedef_saat * 3600)
            alan = (self.screen() or QGuiApplication.primaryScreen()).availableGeometry()
            self.gecmis.move(max(alan.x(), alan.center().x() - GecmisPenceresi.GW // 2),
                             max(alan.y(), alan.center().y() - GecmisPenceresi.GH // 2))
        self.krono.guncelle()
        self.gecmis.show()
        self.gecmis.yenile()
        self.gecmis.raise_()
        self.gecmis.activateWindow()

    # ------------------------------------------------------------------ çizim
    @classmethod
    def _rakam_konumlari(cls):
        """'SS:DD:SN' karakterlerinin x konumları (rakam 20 px, iki nokta 8 px)."""
        x, y = cls.DISPLAY.x() + 9, cls.DISPLAY.y() + 7
        konumlar = []
        for ch in "88:88:88":
            konumlar.append((ch == ":", x, y))
            x += (8 if ch == ":" else 20) + 3
        return konumlar

    def _resim_al(self, durum):
        """a: düğmeler boşta, b: basılı."""
        pm = self._resim.get(durum)
        if pm is None or pm.devicePixelRatio() != self.devicePixelRatioF():
            pm = self._resim[durum] = sahne_resmi(self, f"mini_{self.tema_adi}_{durum}.jpg", W, H, "mini_saydamlik.png")
        return pm

    def gosterge(self):
        """Display'in içeriği: (oturum saniyesi, 'SS:DD:SN' metni, renk)."""
        saniye = min(int(self.krono.oturum), 99 * 3600 + 59 * 60 + 59)
        # Molada display mola renginde geri sayım gösterir; mola bitince oturum süresi yanıp söner.
        gosterilen = math.ceil(self.krono.mola_kalan()) if self.krono.molada else saniye
        metin = f"{gosterilen // 3600:02d}:{gosterilen // 60 % 60:02d}:{gosterilen % 60:02d}"
        if self.krono.mola_bitti and int(time.monotonic() * 2) % 2:
            metin = ""
        renk = TEMA.mola if self.krono.molada else TEMA.display
        return saniye, metin, renk

    def _durum_yazisi(self):
        """Kartın sağ altındaki serigrafi satırı: (metin, renk)."""
        k = self.krono
        if k.molada:
            return "MOLA - SPACE: ATLA", TEMA.kart_ustu(TEMA.mola)
        if k.mola_bitti:
            return "MOLA BİTTİ - SPACE: DEVAM", TEMA.kart_ustu(TEMA.bekle)
        if k.calisiyor and k.mola_acik:
            kalan = max(1, math.ceil((k.mola_calisma - k.mola_sayaci) / 60))
            return f"MOLAYA {kalan} DK", TEMA.serigrafi
        return "FPGA KRONOMETRE  REV F", saydam(TEMA.serigrafi, 170)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawPixmap(0, 0, self._resim_al("a"))
        k, dpr = self.krono, self.devicePixelRatioF()
        for i, r in enumerate((self.BTN0, self.BTN1)):
            if self._basili == i:
                pm, r = self._resim_al("b"), r.adjusted(-2, -5, 3, 3)
                p.drawPixmap(r, pm, QRectF(r.x() * dpr, r.y() * dpr, r.width() * dpr, r.height() * dpr))

        # Günlük hedef çubuğu: display'in hemen altındaki ışık kanalı
        oran = min(1.0, self.kayit.toplam(date.today()) / (self.hedef_saat * 3600))
        p.save()
        duzlem(p, self.KAMERA, 7.5)
        if oran > 0:
            r = QRectF(11, 58.7, max(2.0, 176 * oran), 2.0)
            isikli_ciz(p, self._isik, ("hedef", round(oran, 3), TEMA.vurgu.name(), dpr), r, dpr,
                       lambda q: (q.setPen(Qt.NoPen), q.setBrush(TEMA.vurgu), q.drawRoundedRect(r, 1, 1)), 3)
        metin, durum_rengi = self._durum_yazisi()
        yazi(p, 100, 102, 168, 11, metin, 8, durum_rengi, Qt.AlignRight | Qt.AlignVCenter, aile="Arial")
        p.restore()

        # Yanan segmentler
        saniye, metin, renk = self.gosterge()
        p.save()
        duzlem(p, self.KAMERA, 17.3)

        def rakamlar(q):
            q.setPen(Qt.NoPen)
            q.setBrush(karistir(renk, QColor(255, 255, 255), 0.06))
            for ch, (iki_nokta, x, y) in zip(metin, self._rakam_konumlari()):
                if iki_nokta:
                    q.drawEllipse(QPointF(x + 4, y + 11), 2.1, 2.1)
                    q.drawEllipse(QPointF(x + 4, y + 23), 2.1, 2.1)
                else:
                    parcalar = segment_poligonlari(x, y, 20, 34, 3.7, 0.7)
                    for harf in SEGMENTLER[ch]:
                        q.drawPolygon(parcalar[harf])
        isikli_ciz(p, self._isik, ("hane", metin, renk.name(), dpr), self.DISPLAY, dpr, rakamlar, 4.5)
        p.restore()

        # 8'li LED sırası: oturumun geçen dakikası ikilik sayı olarak (LD7 = MSB).
        # CLK çalışırken saniyede bir yanıp söner, HOLD duraklatılınca ve molada yanar.
        p.save()
        duzlem(p, self.KAMERA, 9)
        dakika = (saniye // 60) & 0xFF
        for i in range(8):
            if dakika >> (7 - i) & 1:
                led_yak(p, QPointF(104 + i * 13, 74), TEMA.isik, 0.75)
        if k.calisiyor and int(k.oturum * 2) % 2 == 0:
            led_yak(p, QPointF(231, 74), TEMA.isik, 0.95)
        if not k.calisiyor and k.oturum > 0:
            led_yak(p, QPointF(256, 74), TEMA.mola if k.molada else TEMA.bekle, 0.95)
        p.restore()
        p.end()

    # --------------------------------------------------------- fare / klavye
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        konum = e.position()
        if self.BTN0.contains(konum):
            self._basili = 0
        elif self.BTN1.contains(konum):
            self._basili = 1
        else:                            # boş yerden tutulduysa pencereyi sürükle
            if self.CIP.contains(konum):
                self._basili = 2         # çip: sürüklenmeden bırakılırsa kartı açar
                self._basis = e.globalPosition()
            self._surukle = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
        self.update()

    def mouseMoveEvent(self, e):
        if self._surukle is not None:
            self.move(e.globalPosition().toPoint() - self._surukle)

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        basili, self._basili = self._basili, None
        if self._surukle is not None:
            self._surukle = None
            self._durum_yaz()            # yeni konumu hatırla
        self.update()
        if basili == 0 and self.BTN0.contains(e.position()):
            self.baslat_duraklat()
        elif basili == 1 and self.BTN1.contains(e.position()):
            self.sifirla()
        elif basili == 2 and (e.globalPosition() - self._basis).manhattanLength() < 6:
            self.kart_ac()

    def contextMenuEvent(self, e):
        self.menu.popup(e.globalPos())

    def kisayol(self, tus):
        """Küçük kronometre ve kartta ortak kısayollar."""
        islev = {Qt.Key_Space: self.baslat_duraklat, Qt.Key_R: self.sifirla, Qt.Key_M: self.mola_ver,
                 Qt.Key_T: self.sonraki_tema, Qt.Key_G: self.gecmis_ac,
                 Qt.Key_K: self.pencere_degistir}.get(tus)
        if islev:
            islev()

    def keyPressEvent(self, e):
        if e.isAutoRepeat():
            return
        if e.key() == Qt.Key_Escape:
            self.hide()                  # tepsi simgesinden geri getirilir
        else:
            self.kisayol(e.key())

    def closeEvent(self, e):
        e.ignore()                       # Alt+F4 kapatmasın, yalnızca gizlesin
        self.hide()


# ----------------------------------------------------------------------------

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("FPGA Kronometre")
    app.setQuitOnLastWindowClosed(False)         # pencere gizliyken tepside yaşar

    # İki kopya aynı CSV'yi ezmesin diye tek kopya kilidi.
    kilit = QLockFile(KILIT_YOLU)
    kilit.setStaleLockTime(0)
    if not kilit.tryLock(100):
        QMessageBox.information(None, "FPGA Kronometre",
                                "Kronometre zaten çalışıyor (sistem tepsisine bakın).")
        return 0

    if not os.path.exists(os.path.join(GORSEL_KLASORU, "kart_saydamlik.png")):
        QMessageBox.critical(None, "FPGA Kronometre", "Görseller bulunamadı. Önce şunu çalıştır:\n"
                                                      "python gorsel/uret.py")
        return 1
    pencere = KronometreWidget()
    app.setWindowIcon(logo_ikonu(TEMA))
    if pencere.kart_acilista:
        pencere.kart_ac(acilis=True)
    else:
        pencere.show()
    kod = app.exec()
    kilit.unlock()
    return kod


if __name__ == "__main__":
    sys.exit(main())
