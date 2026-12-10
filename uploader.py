import os
import re
import glob
import json
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from googleapiclient.errors import HttpError

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE_DIR)

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
TOKEN_DOSYA = "token.json"

with open("config.json", "r", encoding="utf-8") as f:
    CONFIG = json.load(f)

CIKTI_ANA = CONFIG.get("cikti_klasoru", "cikti")
REHBER_YOLU = os.path.join(CIKTI_ANA, "YUKLEME_REHBERI.txt")
KAYIT_YOLU = os.path.join(CIKTI_ANA, "yuklenenler.json")


def secret_dosyasi_bul():
    dosyalar = glob.glob("client_secret*.json")
    if not dosyalar:
        raise FileNotFoundError(
            "HATA: Klasörde client_secret.json dosyası bulunamadı!"
        )
    return dosyalar[0]


def youtube_baglan():
    creds = None
    if os.path.exists(TOKEN_DOSYA):
        creds = Credentials.from_authorized_user_file(TOKEN_DOSYA, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            secret_dosya = secret_dosyasi_bul()
            flow = InstalledAppFlow.from_client_secrets_file(secret_dosya, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(TOKEN_DOSYA, "w", encoding="utf-8") as f:
            f.write(creds.to_json())

    return build("youtube", "v3", credentials=creds)


def rehberi_oku():
    if not os.path.exists(REHBER_YOLU):
        raise FileNotFoundError(
            f"HATA: {REHBER_YOLU} bulunamadı. Önce python main.py ile video üret."
        )

    icerik = open(REHBER_YOLU, "r", encoding="utf-8").read()
    videolar = []

    for blok in icerik.split("--------------------------------------------------"):
        m_dosya = re.search(r"DOSYA:\s*(.+)", blok)
        m_baslik = re.search(r"BAŞLIK\s*:\s*(.+)", blok)
        m_aciklama = re.search(r"AÇIKLAMA\s*:\s*(.*?)(?=\nETİKETLER\s*:)", blok, re.S)
        m_etiket = re.search(r"ETİKETLER\s*:\s*(.+)", blok)

        if not m_dosya:
            continue

        goreli_yol = m_dosya.group(1).strip()
        tam_yol = os.path.join(CIKTI_ANA, goreli_yol)
        if not os.path.exists(tam_yol):
            continue

        ham_etiketler = [e.strip() for e in (m_etiket.group(1) if m_etiket else "").split(",") if e.strip()]
        etiketler, toplam_uzunluk = [], 0
        for e in ham_etiketler:
            if toplam_uzunluk + len(e) + 2 <= 450:
                etiketler.append(e)
                toplam_uzunluk += len(e) + 2

        videolar.append({
            "anahtar": goreli_yol,
            "yol": tam_yol,
            "baslik": (m_baslik.group(1).strip() if m_baslik else "Yeni Shorts")[:100],
            "aciklama": (m_aciklama.group(1).strip() if m_aciklama else "")[:5000],
            "etiketler": etiketler,
        })

    return videolar


def yuklenenleri_oku():
    if os.path.exists(KAYIT_YOLU):
        return json.load(open(KAYIT_YOLU, "r", encoding="utf-8"))
    return []


def yuklenenleri_kaydet(liste):
    with open(KAYIT_YOLU, "w", encoding="utf-8") as f:
        json.dump(liste, f, ensure_ascii=False, indent=2)


def video_yukle(youtube, v):
    govde = {
        "snippet": {
            "title": v["baslik"],
            "description": v["aciklama"],
            "tags": v["etiketler"],
            "categoryId": "20",  # 20 = Oyun (Gaming)
        },
        "status": {
            "privacyStatus": "private",
            "selfDeclaredMadeForKids": False,
        },
    }
    medya = MediaFileUpload(v["yol"], chunksize=-1, resumable=True)
    istek = youtube.videos().insert(part="snippet,status", body=govde, media_body=medya)
    yanit = istek.execute()
    return yanit["id"]


def main():
    tum_videolar = rehberi_oku()
    yuklenenler = yuklenenleri_oku()
    bekleyenler = [v for v in tum_videolar if v["anahtar"] not in yuklenenler]

    if not bekleyenler:
        print("Yüklenecek yeni video kalmadı!")
        return

    print(f"\nToplam {len(bekleyenler)} adet yüklenmemiş video bulundu.")
    print("Not: YouTube ücretsiz API limiti günde en fazla 6 videodur.")
    secim = input(f"Kaç video yüklensin? (Varsayılan 5, test için 1 yazabilirsin): ").strip()
    adet = int(secim) if secim.isdigit() and int(secim) > 0 else 5

    youtube = youtube_baglan()
    hedefler = bekleyenler[:adet]

    for i, v in enumerate(hedefler, 1):
        print(f"\n[{i}/{len(hedefler)}] Yükleniyor: {v['baslik']}")
        try:
            vid_id = video_yukle(youtube, v)
            yuklenenler.append(v["anahtar"])
            yuklenenleri_kaydet(yuklenenler)
            print(f"   ✓ Yüklendi (Gizli): https://studio.youtube.com/video/{vid_id}/edit")
        except HttpError as e:
            if "quotaExceeded" in str(e):
                print("   ! Günlük YouTube API kotası doldu. Yarın tekrar çalıştırınca kaldığı yerden devam eder.")
                break
            raise

    print("\nİşlem tamamlandı! YouTube Studio'dan videoları planlayabilirsin.")
    input("Kapatmak için Enter'a bas...")


if __name__ == "__main__":
    main()