"""Kullanıcı ayarları: %LOCALAPPDATA%\\AkiciOynatici\\ayarlar.json"""
import json
import os
from pathlib import Path

AYAR_KLASORU = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "AkiciOynatici"
AYAR_DOSYASI = AYAR_KLASORU / "ayarlar.json"

VARSAYILAN = {
    "akicilik": True,      # ara kare üretimi açık mı
    "hedef_fps": 60,       # 48 / 60 (120 kaldırıldı: oyun kadar güç, fark az)
    "model": "v4_25",      # vsmlrt.RIFEModel adı (1440p ve altı, mpv içinde)
    "model_4k": "v4.6",    # 4K motoru ONNX modeli (runtime/.../models/rife/rife_<ad>.onnx)
    "olcek_4k": 0.5,       # 4K'da hareket hesabı çözünürlüğü (0.5: ~70 W daha az, görüntü yine 4K)
    "sahne_esik": 0.12,    # sahne geçişi hassasiyeti (küçük = daha hassas)
    "ses": 70,
    "ses_kanal": "auto-safe",   # hoparlör düzeni: auto-safe / stereo / 2.1 / 5.1 / 7.1
    "gece_modu": False,         # ani yüksek sesleri yumuşat, diyalogları öne çıkar
    "alt_olcek": 1.0,           # altyazı boyutu
    "alt_font": "Segoe UI Semibold",
    "alt_renk": "#FFFFFF",
    "alt_kalin": False,
    "alt_kutu": False,          # yazının arkasına yarı saydam kutu (kontur yerine)
    "son_klasor": "",
    "oto_sonraki": True,   # video bitince klasördeki sıradaki video başlasın
    "dil": "oto",          # arayüz dili: oto (kurulumda seçilen, yoksa Windows dili) / tr / en
    "goruntu": {},         # renk/keskinlik kaydırıcıları (ui/efektler.GORUNTU), yoksa 0
    "ses_ayar": {},        # "bas", "tiz" (dB), "eq": 10 bant (dB)
    "goruntu_profil": "",  # son seçilen hazır ayar (Türkçe adı); elle değişince ""
    "ses_profil": "",
}


class Ayarlar(dict):
    def __init__(self):
        super().__init__(json.loads(json.dumps(VARSAYILAN)))  # derin kopya: iç sözlükler paylaşılmasın
        try:
            self.update(json.loads(AYAR_DOSYASI.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        if self["hedef_fps"] not in (48, 60):  # 120 artık yok
            self["hedef_fps"] = 60

    def kaydet(self):
        AYAR_KLASORU.mkdir(parents=True, exist_ok=True)
        AYAR_DOSYASI.write_text(json.dumps(self, ensure_ascii=False, indent=2), encoding="utf-8")
