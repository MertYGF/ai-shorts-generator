import os
import re
import json
import time
import subprocess
from dotenv import load_dotenv
from google import genai
from faster_whisper import WhisperModel

# 1. Çalışma klasörünü ve gizli API anahtarını yükle
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)
load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY or "BURAYA_" in GEMINI_API_KEY:
    raise ValueError("HATA: .env dosyasında geçerli bir GEMINI_API_KEY bulunamadı!")

# 2. Kanal ayarlarını config.json dosyasından oku
with open("config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

KANAL_ADI = CONFIG.get("kanal_adi", "Kanalim")
LOGO_YOLU = CONFIG.get("logo_yolu", "")
KESIT_SAYISI = int(CONFIG.get("kesit_sayisi", 15))
TARAMA_SURESI_DK = int(CONFIG.get("tarama_suresi_dk", 90))
MIN_SURE = int(CONFIG.get("min_sure_sn", 25))
MAX_SURE = int(CONFIG.get("max_sure_sn", 55))
WHISPER_MODEL = CONFIG.get("whisper_model", "small")
CIKTI_ANA = CONFIG.get("cikti_klasoru", "cikti")

# Klasörleri hazırla
TEMP_DIR = "temp"
KANAL_KLASOR_ADI = re.sub(r"[^\w\-]", "_", KANAL_ADI)
KANAL_CIKTI_DIR = os.path.join(CIKTI_ANA, KANAL_KLASOR_ADI)
os.makedirs(TEMP_DIR, exist_ok=True)
os.makedirs(KANAL_CIKTI_DIR, exist_ok=True)

LOGO_VAR = bool(LOGO_YOLU) and os.path.exists(LOGO_YOLU)
if not LOGO_VAR:
    print(f"UYARI: Logo bulunamadı ({LOGO_YOLU}). Videolar logosuz hazırlanacak.")

client = genai.Client(api_key=GEMINI_API_KEY)

YOUTUBE_LINK = input("\nYouTube video linkini yapıştır ve Enter'a bas: ").strip()

# Yeni link girildiyse eski geçici dosyaları temizle
son_link_dosya = os.path.join(TEMP_DIR, "son_link.txt")
kaynak_video = os.path.join(TEMP_DIR, "kaynak.mp4")
transkript_dosya = os.path.join(TEMP_DIR, "transkript.txt")
tarama_ses = os.path.join(TEMP_DIR, "tarama_ses.mp3")

eski_link = open(son_link_dosya, encoding="utf-8").read().strip() if os.path.exists(son_link_dosya) else ""
if eski_link != YOUTUBE_LINK:
    for d in [kaynak_video, transkript_dosya, tarama_ses]:
        if os.path.exists(d):
            os.remove(d)
    with open(son_link_dosya, "w", encoding="utf-8") as f:
        f.write(YOUTUBE_LINK)

print("\n[1/5] Video indiriliyor...")
if not os.path.exists(kaynak_video):
    subprocess.run([
        "yt-dlp",
        "-f", "bestvideo[height<=1080][ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format", "mp4",
        "-o", kaynak_video,
        YOUTUBE_LINK
    ], check=True)
else:
    print("   -> Önceki indirilen video kullanılıyor.")

print("[2/5] Konuşma metni çıkarılıyor...")
if os.path.exists(transkript_dosya):
    transkript = open(transkript_dosya, "r", encoding="utf-8").read()
    print("   -> Önceki tarama kullanılıyor.")
else:
    for f in os.listdir(TEMP_DIR):
        if f.startswith("sub_tr"):
            os.remove(os.path.join(TEMP_DIR, f))

    subprocess.run([
        "yt-dlp", "--write-auto-sub", "--write-sub", "--sub-lang", "tr",
        "--skip-download", "--convert-subs", "srt",
        "-o", os.path.join(TEMP_DIR, "sub_tr"), YOUTUBE_LINK
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    srt_dosya = next(
        (os.path.join(TEMP_DIR, f) for f in os.listdir(TEMP_DIR) if f.startswith("sub_tr") and f.endswith(".srt")),
        None
    )

    if srt_dosya:
        icerik = open(srt_dosya, "r", encoding="utf-8", errors="ignore").read()
        satirlar = []
        for b in re.split(r"\n\s*\n", icerik.strip()):
            m = re.search(r"(\d+):(\d+):(\d+),\d+ -->", b)
            if not m:
                continue
            sn = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
            metin = re.sub(r"<[^>]+>", "", " ".join(b.splitlines()[2:]).strip())
            if metin:
                satirlar.append(f"[{sn}s] {metin}")
        transkript = "\n".join(satirlar)[:150000]
        print("   -> YouTube altyazısı bulundu.")
    else:
        print(f"   -> Altyazı yok, Whisper ile ilk {TARAMA_SURESI_DK} dakika taranıyor...")
        subprocess.run([
            "ffmpeg", "-y", "-i", kaynak_video, "-t", str(TARAMA_SURESI_DK * 60),
            "-vn", "-acodec", "libmp3lame", "-q:a", "4", tarama_ses
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

        hizli_model = WhisperModel("tiny", device="cpu", compute_type="int8")
        segments, _ = hizli_model.transcribe(tarama_ses, language="tr", vad_filter=True)
        satirlar = [f"[{int(s.start)}s] {s.text.strip()}" for s in segments if s.text.strip()]
        transkript = "\n".join(satirlar)[:150000]
        print(f"   -> Tarama bitti ({len(satirlar)} satır).")

    with open(transkript_dosya, "w", encoding="utf-8") as f:
        f.write(transkript)

print(f"[3/5] Gemini en viral {KESIT_SAYISI} anı seçiyor...")
prompt = f"""
Aşağıda bir Türkçe YouTube videosunun saniyeli konuşma metni var.
Bu metinden YouTube Shorts'ta en çok izlenecek, en komik, en şaşırtıcı veya en dikkat çekici TAM OLARAK {KESIT_SAYISI} farklı anı seç.

Kurallar:
- Her kesit {MIN_SURE} ile {MAX_SURE} saniye arasında olsun (bitis - baslangic).
- Kesitler birbiriyle çakışmasın, başı ve sonu anlamlı cümlelerle bitsin.
- ekran_basligi: Videonun üstünde duracak en fazla 4-5 kelimelik, BÜYÜK HARFLİ, merak uyandırıcı başlık.
- konu: Bu kesitte tam olarak ne olduğunu anlatan 1 kısa cümlelik özet.
- youtube_baslik: Dikkat çekici, emojili Shorts başlığı.
- aciklama: Videoya uygun 1-2 cümlelik samimi açıklama ve sonunda 5-6 popüler Türkçe hashtag.
- etiketler: YouTube Studio etiket kutusuna yapıştırılacak, virgülle ayrılmış 8-10 anahtar kelime.
- Sadece geçerli bir JSON listesi döndür:
[
  {{
    "baslangic": 120,
    "bitis": 160,
    "konu": "Yayıncı gizli görevi yaparken son anda yakalanıyor.",
    "ekran_basligi": "YAYINDA ORTALIK KARIŞTI!",
    "youtube_baslik": "Son Anda Yakalandı! 😂🔥",
    "aciklama": "Yayın tarihine geçecek o an! Devamı için abone olmayı unutma. #shorts #oyun #keşfet",
    "etiketler": "oyun kesitleri, yayıncı kesitleri, komik anlar, youtube shorts, shorts"
  }}
]

Transkript:
{transkript}
"""

resp = None
for m_adi in ["gemini-3.0-flash", "gemini-3.5-flash-lite", "gemini-2.5-flash-lite"]:
    try:
        print(f"   -> {m_adi} deneniyor...")
        resp = client.models.generate_content(
            model=m_adi,
            contents=prompt,
            config={"response_mime_type": "application/json"}
        )
        print(f"   -> {m_adi} yanıt verdi.")
        break
    except Exception as e:
        print(f"   -> {m_adi} başarısız: {e}")
        time.sleep(3)

if resp is None:
    raise RuntimeError("Gemini API yanıt vermedi. API anahtarını veya internet bağlantını kontrol et.")

kesitler = json.loads(resp.text)
print(f"   -> {len(kesitler)} kesit seçildi.")

print(f"[4/5] Whisper ({WHISPER_MODEL}) altyazı modeli yükleniyor...")
model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")

def saniye_to_ass(s):
    h, m, sec = int(s // 3600), int((s % 3600) // 60), s % 60
    return f"{h}:{m:02d}:{sec:05.2f}"

def temizle_ass(metin):
    return metin.replace("{", "").replace("}", "").replace("\n", " ").strip()

def ass_olustur(video_yolu, ass_yolu, ekran_basligi, sure):
    segments, _ = model.transcribe(video_yolu, language="tr", word_timestamps=True)
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,78,&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,2,2,60,60,420,1
Style: Hook,Arial,64,&H00FFFFFF,&H00FFFFFF,&H00000000,&HAA000000,-1,0,0,0,100,100,0,0,3,12,0,8,60,60,380,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    satirlar = [
        f"Dialogue: 0,0:00:00.00,{saniye_to_ass(sure)},Hook,,0,0,0,,{temizle_ass(ekran_basligi).upper()}"
    ]
    for seg in segments:
        if not seg.words:
            continue
        kelimeler = list(seg.words)
        for i in range(0, len(kelimeler), 3):
            grup = kelimeler[i:i + 3]
            metin = temizle_ass(" ".join(k.word.strip().upper() for k in grup))
            if metin:
                satirlar.append(
                    f"Dialogue: 0,{saniye_to_ass(grup[0].start)},{saniye_to_ass(grup[-1].end)},Default,,0,0,0,,{metin}"
                )
    with open(ass_yolu, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(satirlar))

rehber_yolu = os.path.join(CIKTI_ANA, "YUKLEME_REHBERI.txt")
rehber_satirlari = [
    "==================================================",
    f"KANAL        : {KANAL_ADI}",
    f"KAYNAK VİDEO : {YOUTUBE_LINK}",
    f"TOPLAM KESİT : {len(kesitler)}",
    "==================================================\n"
]

print("[5/5] Videolar ve Yükleme Rehberi hazırlanıyor...")
for idx, k in enumerate(kesitler, 1):
    bas = int(k["baslangic"])
    sure = max(MIN_SURE, min(MAX_SURE, int(k["bitis"]) - bas))

    ham_kesit = f"temp/ham_{idx}.mp4"
    ass_dosya = f"temp/altyazi_{idx}.ass"
    dosya_adi = f"Shorts_{idx:02d}_{bas}sn"
    cikti_video = os.path.join(KANAL_CIKTI_DIR, f"{dosya_adi}.mp4")

    print(f"   [{idx}/{len(kesitler)}] {k.get('ekran_basligi', '')} ({bas}. sn)")

    subprocess.run([
        "ffmpeg", "-y", "-ss", str(bas), "-i", kaynak_video, "-t", str(sure),
        "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", ham_kesit
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    ass_olustur(ham_kesit, ass_dosya, k.get("ekran_basligi", ""), sure)

    if LOGO_VAR:
        filtre = (
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:10[bg];"
            "[0:v]scale=1620:-2,crop=1080:ih[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2[v1];"
            "[1:v]scale=220:-1[lg];"
            "[v1][lg]overlay=(W-w)/2:120[v2];"
            f"[v2]ass={ass_dosya}[vout]"
        )
        cmd = [
            "ffmpeg", "-y", "-i", ham_kesit, "-i", LOGO_YOLU,
            "-filter_complex", filtre, "-map", "[vout]", "-map", "0:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", cikti_video
        ]
    else:
        filtre = (
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=20:10[bg];"
            "[0:v]scale=1620:-2,crop=1080:ih[fg];"
            "[bg][fg]overlay=(W-w)/2:(H-h)/2[v1];"
            f"[v1]ass={ass_dosya}[vout]"
        )
        cmd = [
            "ffmpeg", "-y", "-i", ham_kesit,
            "-filter_complex", filtre, "-map", "[vout]", "-map", "0:a",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-c:a", "aac", cikti_video
        ]

    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    rehber_satirlari.append(
        f"VİDEO #{idx:02d} | DOSYA: {KANAL_KLASOR_ADI}\\{dosya_adi}.mp4\n"
        f"KONU ÖZETİ : {k.get('konu', '-')}\n"
        f"BAŞLIK     : {k.get('youtube_baslik', '-')}\n"
        f"AÇIKLAMA   : {k.get('aciklama', '-')}\n"
        f"ETİKETLER  : {k.get('etiketler', '-')}\n"
        "--------------------------------------------------\n"
    )

    if os.path.exists(ham_kesit):
        os.remove(ham_kesit)
    if os.path.exists(ass_dosya):
        os.remove(ass_dosya)

    print(f"   ✓ Hazır: {dosya_adi}.mp4")

with open(rehber_yolu, "w", encoding="utf-8") as rf:
    rf.write("\n".join(rehber_satirlari))

print(f"\nBİTTİ! Videolar ve YUKLEME_REHBERI.txt '{CIKTI_ANA}' klasörüne kaydedildi.")
input("Kapatmak için Enter'a bas...")