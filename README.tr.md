# LocalReel Toolkit — Türkçe

Fotoğraf ve videolarını bilgisayarından çıkarmadan **9:16 dikey MP4** hazırlayan açık kaynak yerel araç. Kullanıcı hesabı, API anahtarı, ücretli servis veya internet bağlantısı gerektirmez. Bu ilk sürümdür; ileri seviye bir video editörü ya da yapay zekâ video üreticisi değildir.

## Kurulum

Python 3.10+ ve [FFmpeg](https://ffmpeg.org/download.html) kur. ffmpeg ve ffprobe komutlarının PATH üzerinde çalıştığından emin ol.

    python localreel.py --help
    python gui.py

GUI için Python'un isteğe bağlı Tkinter bileşeni gerekir.

## Kullanım

    python localreel.py ./fotograflar -o reels.mp4 --resolution 1080 --layout pair-landscape

- **--layout single:** her dosyayı ayrı sahne yapar.
- **--layout pair-landscape:** art arda gelen yatay fotoğrafları ikili kolaj yapar.
- **--fit contain:** fotoğrafı kırpmadan, esnetmeden yerleştirir; varsayılan budur.
- **--fit fill:** gerektiğinde kenarlardan kırpar.
- **--bpm 128 --beats 4:** fotoğraf sahnesinin süresini elle girilen ritme göre belirler. Müziği otomatik analiz etmez.
- **--cover, --outro, --overlay:** kendi görsellerini/kurumsal çerçeveni kullan.
- **--audio:** kullanma iznine sahip olduğun yerel müziği ekle; müzik indirilmez.
- **--dry-run:** video oluşturmadan planı ekrana yazdır.
- **--overwrite:** mevcut çıktı dosyasını değiştirmeye açıkça izin verir.

Kaynak videoların sesi varsayılan olarak kapalıdır. Öğrenci fotoğrafları ve özel dosyalarını herkese açık GitHub hata kayıtlarında paylaşma; hatayı sentetik test örneğiyle yeniden oluşturmaya çalış.

## Test

    python -m unittest discover -s tests -v

Test verileri sentetik olarak oluşturulur. Yerel dosyalar yüklenmez. Ücretsiz MIT lisansı; FFmpeg ayrıca kurulan, kendi lisansına sahip ayrı bir programdır.
