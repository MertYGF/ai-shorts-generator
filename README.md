# AI Shorts Generator 🎬🤖

Uzun YouTube videolarını analiz edip en ilgi çekici anları otomatik olarak dikey (9:16) YouTube Shorts formatına dönüştüren ve YouTube Studio'ya yükleyen Python tabanlı otomasyon aracı.

## Özellikler
- **Otomatik İndirme & Transkripsiyon:** `yt-dlp` ile videoyu indirir, `Faster-Whisper` kullanarak konuşma metnini ve zaman damgalarını çıkarır.
- **Yapay Zeka ile Kesit Seçimi:** Google **Gemini API** üzerinden videodaki en dikkat çekici sahneleri belirler; her kesit için başlık, açıklama ve etiket üretir.
- **Otomatik Video İşleme:** `FFmpeg` ile dikey (9:16) kadrajlama, yakınlaştırma, kanal logosu ve senkronize altyazı ekler.
- **YouTube Otomatik Yükleyici (`uploader.py`):** **YouTube Data API v3** ile üretilen videoları başlık, açıklama ve etiketleriyle birlikte YouTube Studio'ya yükler ve yüklenenleri takip ederek tekrar yüklemeyi önler.

## Kullanılan Teknolojiler
- Python 3
- Google Gemini API (`google-genai`)
- Faster-Whisper
- FFmpeg & `yt-dlp`
- YouTube Data API v3 (OAuth 2.0)

## Kurulum

1. Depoyu bilgisayarınıza indirin ve gerekli kütüphaneleri kurun:
   ```bash
   pip install -r requirements.txt
   ```
   *(Sisteminizde **FFmpeg** kurulu olmalıdır.)*

2. `.env.example` dosyasının adını `.env` olarak değiştirip kendi Gemini API anahtarınızı ekleyin:
   ```env
   GEMINI_API_KEY=BURAYA_API_ANAHTARINI_YAZ
   ```

3. Kanal ve video ayarlarınızı `config.json` üzerinden düzenleyin.

## Kullanım

**1. Shorts videolarını üretmek için:**
```bash
python main.py
```

**2. Üretilen videoları YouTube'a yüklemek için:**
Google Cloud Console üzerinden YouTube Data API v3'ü etkinleştirip indirdiğiniz `client_secret.json` dosyasını proje klasörüne koyun ve çalıştırın:
```bash
python uploader.py
```
