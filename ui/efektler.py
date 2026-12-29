"""Görüntü (renk, keskinlik) ve ses (bas, tiz, 10 bant ekolayzer) ayarları.

Ayarlar `ayarlar["goruntu"]` ve `ayarlar["ses_ayar"]` sözlüklerinde, kaydırıcı değerleri olarak (0 = dokunma).
Renk hesabı tek GLSL kaynağı: mpv'de OUTPUT gölgelendiricisi (parametreler oynarken değişir, yeniden
derleme yok), 4K/akıcı modda GpuEkran'ın gölgelendiricisi. Böylece akıcılığa geçince renkler değişmez.
Hepsi varsayılandayken hiçbir gölgelendirici/filtre takılmaz (güç farkı yok).
Ses mpv'nin lavfi filtresiyle; değerler af-command ile anında değişir (ses kesilmez).
"""
import math

from dil import t

# (anahtar, Türkçe, İngilizce, en az, en çok)
GORUNTU = [
    ("parlaklik", "Parlaklık", "Brightness", -100, 100),
    ("kontrast", "Kontrast", "Contrast", -100, 100),
    ("doygunluk", "Doygunluk (canlılık)", "Saturation (vibrance)", -100, 100),
    ("ton", "Ton", "Hue", -180, 180),
    ("gama", "Gama", "Gamma", -100, 100),
    ("sicaklik", "Renk sıcaklığı", "Color temperature", -100, 100),
    ("kirmizi", "Kırmızı", "Red", -100, 100),
    ("yesil", "Yeşil", "Green", -100, 100),
    ("mavi", "Mavi", "Blue", -100, 100),
    ("keskinlik", "Keskinlik", "Sharpness", 0, 100),
]

GORUNTU_PROFIL = {
    ("Varsayılan", "Default"): {},
    ("Sinema", "Cinema"): {"kontrast": 10, "doygunluk": 5, "gama": -6, "sicaklik": 15},
    ("Canlı", "Vivid"): {"kontrast": 15, "doygunluk": 30, "keskinlik": 30},
    ("Doğal", "Natural"): {"doygunluk": -5, "sicaklik": 5, "keskinlik": 10},
    ("Aydınlık oda", "Bright room"): {"parlaklik": 8, "kontrast": 10, "gama": 15, "doygunluk": 10},
}

EQ_FREKANS = [31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
EQ_SINIR = 12          # ±dB
BAS_F, TIZ_F = 100, 6000

SES_PROFIL = {
    ("Düz", "Flat"): {},
    ("Film", "Movie"): {"bas": 3, "eq": [3, 2, 1, 0, 0, 1, 2, 2, 1, 1]},
    ("Müzik", "Music"): {"eq": [3, 2, 1, 0, -1, 0, 1, 2, 3, 3]},
    ("Konuşma", "Speech"): {"eq": [-4, -3, -2, 0, 2, 4, 4, 2, 0, -2]},
    ("Bas güçlendirme", "Bass boost"): {"bas": 4, "eq": [6, 5, 4, 2, 0, 0, 0, 0, 0, 0]},
    ("Tiz güçlendirme", "Treble boost"): {"tiz": 3, "eq": [0, 0, 0, 0, 0, 1, 2, 4, 5, 6]},
}


def frekans_yazi(f):
    return f"{f // 1000}k" if f >= 1000 else str(f)


# --- görüntü ---
PARAMETRELER = ("akr", "akg", "akb", "aparlak", "akontrast", "adoygun", "aton", "aus", "akeskin")
NOTR = {"akr": 1.0, "akg": 1.0, "akb": 1.0, "aparlak": 0.0, "akontrast": 1.0, "adoygun": 1.0,
        "aton": 0.0, "aus": 1.0, "akeskin": 0.0}


def goruntu_parametreleri(g: dict) -> dict:
    """Kaydırıcı değerleri -> gölgelendirici parametreleri."""
    d = lambda k: float(g.get(k, 0)) / 100  # noqa: E731
    s = d("sicaklik")
    return {
        # sıcak: kırmızı artar, mavi azalır (soğuk tersi)
        "akr": (1 + 0.5 * d("kirmizi")) * (1 + 0.12 * s),
        "akg": (1 + 0.5 * d("yesil")) * (1 + 0.02 * s),
        "akb": (1 + 0.5 * d("mavi")) * (1 - 0.14 * s),
        "aparlak": 0.25 * d("parlaklik"),
        "akontrast": 1 + 0.8 * d("kontrast"),
        "adoygun": 1 + d("doygunluk"),
        "aton": math.radians(float(g.get("ton", 0))),
        "aus": 2 ** -d("gama"),           # gama artınca ara tonlar aydınlanır
        "akeskin": d("keskinlik"),
    }


def goruntu_notr(g: dict) -> bool:
    return not any(g.get(k) for k, *_ in GORUNTU)


# ORNEK(x, y): (x, y) piksel komşusunun rengi; her yol kendi tanımını verir
GLSL_ISLEVLER = """
vec3 keskinlestir(vec3 c) {
    if (akeskin <= 0.0) return c;
    vec3 n = ORNEK(0.0, -1.0), s = ORNEK(0.0, 1.0), w = ORNEK(-1.0, 0.0), e = ORNEK(1.0, 0.0);
    vec3 mn = min(c, min(min(n, s), min(w, e)));
    vec3 mx = max(c, max(max(n, s), max(w, e)));
    // komşu ortalamasından fark kadar it, yerel en az/en çok ile sınırla: hale (beyaz çerçeve) olmaz
    return clamp(c + 2.0 * akeskin * (c - 0.25 * (n + s + w + e)), mn, mx);
}

vec3 renk_isle(vec3 c) {
    c *= vec3(akr, akg, akb);
    c += aparlak;
    c = (c - 0.5) * akontrast + 0.5;
    float y = dot(c, vec3(0.2126, 0.7152, 0.0722));
    c = mix(vec3(y), c, adoygun);
    if (aton != 0.0) {  // gri eksen etrafında döndür (parlaklık korunur)
        vec3 k = vec3(0.57735027);
        float cs = cos(aton), sn = sin(aton);
        c = c * cs + cross(k, c) * sn + k * dot(k, c) * (1.0 - cs);
    }
    c = clamp(c, 0.0, 1.0);
    return pow(c, vec3(aus));
}
"""


def mpv_golgelendirici() -> str:
    parcalar = []
    for ad in PARAMETRELER:
        parcalar.append(f"//!PARAM {ad}\n//!TYPE DYNAMIC float\n{NOTR[ad]}\n")
    parcalar.append("//!HOOK OUTPUT\n//!BIND HOOKED\n//!DESC Akici Oynatici goruntu ayari\n"
                    "#define ORNEK(x, y) HOOKED_texOff(vec2(x, y)).rgb\n" + GLSL_ISLEVLER +
                    "vec4 hook() {\n    vec4 c = HOOKED_texOff(0.0);\n"
                    "    c.rgb = renk_isle(keskinlestir(c.rgb));\n    return c;\n}\n")
    return "\n".join(parcalar)


GL_KOSE = """#version 120
void main() { gl_Position = gl_Vertex; gl_TexCoord[0] = gl_MultiTexCoord0; }
"""

GL_PARCA = ("#version 120\nuniform sampler2D doku;\nuniform vec2 texel;\n"
            + "".join(f"uniform float {ad};\n" for ad in PARAMETRELER)
            + "vec2 uv;\n#define ORNEK(x, y) texture2D(doku, uv + vec2(x, y) * texel).rgb\n"
            + GLSL_ISLEVLER
            + "void main() {\n    uv = gl_TexCoord[0].st;\n"
              "    gl_FragColor = vec4(renk_isle(keskinlestir(texture2D(doku, uv).rgb)), 1.0);\n}\n")


# --- ses ---
def ses_degerleri(s: dict):
    eq = list(s.get("eq") or [])
    eq = (eq + [0] * 10)[:10]
    return float(s.get("bas", 0)), float(s.get("tiz", 0)), [float(x) for x in eq]


def ses_notr(s: dict) -> bool:
    bas, tiz, eq = ses_degerleri(s)
    return not (bas or tiz or any(eq))


def on_kazanc(s: dict) -> float:
    """Yükseltilen bantlar sesi patlatmasın diye ön kısma (en büyük yükseltmenin yarısı)."""
    bas, tiz, eq = ses_degerleri(s)
    return -0.5 * max(0.0, bas, tiz, *eq)


def ses_filtresi(s: dict) -> str:
    """mpv af girdisi ('@eq:lavfi=[...]'); nötrse boş."""
    if ses_notr(s):
        return ""
    bas, tiz, eq = ses_degerleri(s)
    zincir = [f"equalizer@b{i}=f={f}:t=o:w=1:g={g:g}" for i, (f, g) in enumerate(zip(EQ_FREKANS, eq))]
    zincir += [f"bass@bas=g={bas:g}:f={BAS_F}", f"treble@tiz=g={tiz:g}:f={TIZ_F}",
               f"volume@on=volume={on_kazanc(s):g}dB"]
    return "@eq:lavfi=[" + ",".join(zincir) + "]"


def ses_komutlari(s: dict):
    """Filtre zaten takılıyken değerleri anında değiştiren af-command listesi: (hedef, komut, değer)."""
    bas, tiz, eq = ses_degerleri(s)
    kom = [(f"equalizer@b{i}", "g", f"{g:g}") for i, g in enumerate(eq)]
    kom += [("bass@bas", "g", f"{bas:g}"), ("treble@tiz", "g", f"{tiz:g}"),
            ("volume@on", "volume", f"{on_kazanc(s):g}dB")]
    return kom


def profil_adi(ad):
    return t(*ad)
