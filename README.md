<p align="center"><img src="ekran/logo.png" width="128" alt="Chrono logosu"></p>

<h1 align="center">Chrono</h1>

<p align="center">Basys 3 FPGA kartı görünümünde masaüstü çalışma kronometresi. Windows, Python, PySide6.</p>

![Basys 3 kartı](ekran/kart.png)

Açılışta masaüstüne tıklanabilir bir Basys 3 gelir. Kartın parçaları gerçekte yaptıkları işe benzer işler yapar: VGA geçmişi büyük pencerede açar, PROG yeni tema yükler, 16 anahtar ikilik giriş gibi okunur.

> Bu bir FPGA tasarımı değil, Python ile yazılmış bir masaüstü uygulamasıdır. Digilent ya da AMD ile bağlantısı yoktur.

## Özellikler

- **Kronometre:** başlat, duraklat, sıfırla. Yarım kalan oturum süresi kapanışta saklanır.
- **Mola:** varsayılan olarak her 1 saatte 5 dakika. Süreler karttaki anahtarlardan değişir.
- **Odak modu:** kronometre çalışırken Windows bildirimlerini susturur.
- **Buzzer:** mola başı, mola sonu ve günlük hedef için kodla üretilen kare dalga sesler.
- **Yıllık geçmiş:** GitHub tarzı günlük matris, grafikler, seri ve hedef takibi. Çalışılmayan günler kırmızı yanar.
- **8 tema:** yeşil, mavi, kırmızı, mor, turkuaz, siyah, neon, beyaz.
- **Küçük kronometre:** her zaman üstte duran 280x120'lik mini kart.

![Geçmiş penceresi](ekran/gecmis.png)

![Temalar](ekran/temalar.png)

Görüntülerdeki kayıtlar örnek veridir.

## İndir

[**Kronometre.exe**](https://github.com/Viiserys/Chrono/releases/latest/download/Kronometre.exe) (Windows 10 ve 11, Python gerekmez)

Dosyayı kendine ait bir klasöre koyup çift tıkla; kayıtların exe'nin yanında tutulur. Exe imzalı olmadığı için Windows bir uyarı gösterebilir. Dosyayı GitHub bu koddan otomatik üretir ([surum.yml](.github/workflows/surum.yml)).

## Kaynaktan kurulum

Windows 10 ya da 11 ve Python 3 gerekir (Python 3.13 ile geliştirildi).

```powershell
git clone https://github.com/Viiserys/Chrono.git
cd Chrono
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\pythonw.exe kronometre.py
```

### Tek dosyalık .exe

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-gelistirme.txt
.venv\Scripts\python.exe -m PyInstaller --noconfirm Kronometre.spec
```

Sonuç `dist\Kronometre.exe` olur.

## Kartı kullanmak

| Parça | Görevi |
|---|---|
| BTNC | Başlat, duraklat; molada molayı atla |
| BTNL | Oturumu sıfırla (günlük toplam kalır) |
| BTNR | Şimdi mola ver |
| BTNU, BTND | Günlük hedefi artır, azalt |
| Artix-7, 7-segment | Küçük kronometreyi aç |
| VGA, monitör | Geçmiş penceresini aç |
| PROG | Sıradaki temaya geç |
| JP1 | Açılışta kart mı, küçük kronometre mi gelsin |
| USB-JTAG | Kayıt klasörünü aç |
| Pmod buzzer | Mola sesini çal |
| Potansiyometre | Günlük hedef (fare tekerleğiyle) |
| SW16 | Uygulamayı kapat |

### Anahtarlar

| Anahtar | Ayar | Değerler |
|---|---|---|
| SW0 | Mola hatırlatıcı | kapalı, açık |
| SW1 | Mola bitince otomatik devam | kapalı, açık |
| SW2 | Odak modu | kapalı, açık |
| SW3 | Buzzer | kapalı, açık |
| SW4 | Her zaman üstte | kapalı, açık |
| SW6-SW5 | Ekranda ne görünsün | 00 oturum, 01 bugün, 10 bu hafta, 11 saat |
| SW7 | LED kipi | 0 oturum dakikası (ikilik), 1 hedef çubuğu |
| SW9-SW8 | Çalışma süresi | 00 25 dk, 01 45 dk, 10 60 dk, 11 90 dk |
| SW11-SW10 | Mola süresi | 00 5 dk, 01 10 dk, 10 15 dk, 11 20 dk |
| SW13-SW12 | Ses düzeyi | 00 kısık, 01 orta, 10 yüksek, 11 çok yüksek |
| SW15-SW14 | Mini kart opaklığı | 00 %100, 01 %90, 10 %80, 11 %70 |

### Klavye

`Space` başlat, duraklat ya da molayı atla · `R` sıfırla · `M` mola · `G` geçmiş · `T` tema · `K` kart ya da küçük kronometre · `Esc` gizle

## Veriler

Hepsi uygulamanın yanında, bilgisayarında durur; hiçbir yere gönderilmez.

- `calisma_kaydi.csv`: tarih, toplam saniye, oturum sayısı
- `durum.json`: ayarlar, pencere konumu, yarım kalan oturum
- `yedek\`: kaydın günlük kopyaları (son 30 gün)

## Dosyalar

```
kronometre.py               uygulamanın tamamı
ikon_uret.py                logodan kronometre.ico üretir
Kronometre.spec             PyInstaller ayarı
gorsel/studyo.py            görsel hesaplayıcı: perspektif, gölge, yansıma
gorsel/parcalar.py          kart üstündeki parçalar
gorsel/uret.py              görselleri gorsel/cikti klasörüne yazar
gorsel/ekran_goruntusu.py   bu sayfadaki görüntüleri çeker
```

Karttaki görsellerin hepsi kodla hesaplanır, dışarıdan resim kullanılmaz. Görünüşü değiştirirsen `python gorsel/uret.py` ile yeniden üret (numpy ister).

## Bilinen sınırlar

- Yalnızca Windows'ta çalışır.
- Odak modu, Microsoft'un belgelemediği bir Windows arayüzünü kullanır. Bir güncelleme bunu bozarsa yalnızca bu özellik durur.
