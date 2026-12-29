"""4K modunun kare üreticisi: NVDEC ile çözer, RIFE ile ara kare üretir, zaman damgalı RGBA
karelerini ekranın birkaç kare önünde bir halkaya koyar (GpuEkran oradan alır).

Ekran kartında iki akış var: "çevirme" (çözücü karesi -> float16 kare + sahne için küçük kopya) ve
"iş" (RIFE + RGBA paketleme). Çevrilen her kare hemen senkronlanır (küçük kopya ana belleğe iner),
bu yüzden iş akışı her zaman hazır kare okur. Kare tamponları havuzdan gelir ve iş akışındaki
okumalar bitmeden yeniden yazılmaz (bkz. cuda_isler.Havuz).
"""
import threading
import time
import traceback
from collections import deque
from fractions import Fraction

import numpy as np
import PyNvVideoCodec as nvc
from cuda.bindings import driver as cu

from gpu4k import cuda_isler as ci
from gpu4k.renk import HdrSdr
from gpu4k.rife import dolgulu_boyut, rife_olustur

HALKA = 12            # önceden hazırlanan çıkış karesi sayısı (4K RGBA: ~25 MB/kare)
GEC_KALMA = 0.04      # saatin bu kadar gerisinde kalan ara kareler hiç üretilmez (s)
HISTOGRAM_ESIK = 0.5  # renk dağılımı bu kadar değişirse kesme sayılır (0-2)
KUCUK = (160, 90)     # sahne algılama için küçültülmüş boyut


class AkisCozucu:
    """NVDEC ile akış halinde çözme. Açılışta dosyayı taramaz (SimpleDecoder 23 GB'lık dosyada
    ~18 s dizin çıkarıyordu); atlama, hedeften önceki anahtar kareye gidip ileri çözerek yapılır."""

    def __init__(self, yol, hdr_tepe):
        self.hdr = HdrSdr(hdr_tepe) if hdr_tepe else None
        self.yol = yol
        self.dm = nvc.CreateDemuxer(yol)
        self.w, self.h = self.dm.Width(), self.dm.Height()
        self.fps = self.dm.FrameRate()
        self.zaman_birimi = self.dm.GetTimebaseNum() / self.dm.GetTimebaseDen()
        # .ts/.m2ts: dizin yok (Seek her konumda hata veriyor) ve zamanlar sıfırdan başlamıyor;
        # mpv saati dosyanın başlangıcını 0 sayar, kare zamanları da ona göre kaydırılır
        self.dizinsiz = self.dm.GetContainerName() == "mpegts"
        self.baslangic = self._baslangic_bul() if self.dizinsiz else 0.0
        # HDR'da ham 10 bit kare alınır ve ton eşleme burada yapılır; SDR'de çözücü RGB verir
        self.renk = nvc.OutputColorType.NATIVE if self.hdr else nvc.OutputColorType.RGBP
        self.bekleyen = deque()               # (zaman, Kare)
        self.alt_sinir = 0.0
        self.paketler = None

    def hazirla(self, pw, ph, is_akisi: ci.Akis):
        """Kare boyutu (RIFE için dolgulu) ve kareleri okuyacak akış belli olunca çağrılır."""
        self.pw, self.ph, self.is_akisi = pw, ph, is_akisi
        self.akis = ci.Akis()
        self.havuz = ci.Havuz(3 * pw * ph * 2)
        self.kucuk = ci.Bellek(3 * KUCUK[0] * KUCUK[1] * 4)
        self._yeni_cozucu()
        self.paketler = iter(self.dm)

    def _baslangic_bul(self):
        """Dosyanın başlangıç zamanı (s): ilk paketlerde ses ve görüntünün en erken zamanı (mpv'nin
        sıfır kabul ettiği an). Ayrı bir ayrıştırıcıyla okunur, asıl ayrıştırıcının konumu bozulmasın."""
        dm = nvc.CreateDemuxer(self.yol)
        enaz = None
        for _ in range(300):
            p = dm.DemuxNoSkipAudio()
            if p is None:  # dosya sonu (boş paketlerin zamanı 0: aşağıda elenir)
                break
            if p.pts > 0 and (enaz is None or p.pts < enaz):
                enaz = p.pts
        return enaz * self.zaman_birimi if enaz else 0.0

    def _elle_atla(self, saniye):
        """Dizinsiz dosyada atlama: paketler çözülmeden taranır (26 dk'lık 1080p dosya ~0.6 s),
        hedeften önceki son anahtar karenin sırası bulunur, yeni ayrıştırıcı oraya kadar ilerletilir."""
        sira, anahtar = 0, 0
        for p in nvc.CreateDemuxer(self.yol):
            if p.key:
                if p.pts * self.zaman_birimi - self.baslangic > saniye:
                    break
                anahtar = sira
            sira += 1
        self.dm = nvc.CreateDemuxer(self.yol)
        self.paketler = iter(self.dm)
        for _ in range(anahtar):
            next(self.paketler, None)

    def _yeni_cozucu(self):
        # Atlamada eski konumdan kalan kareler gelmesin diye çözücü yeniden kurulur (~0.1 s)
        self.dc = nvc.CreateDecoder(gpuid=0, codec=self.dm.GetNvCodecId(), usedevicememory=True,
                                    outputColorType=self.renk)
        self.bekleyen.clear()

    def _cevir(self, f):
        kare = ci.Kare(self.havuz.al(self.akis), self.w, self.h, self.pw, self.ph, self.havuz, self.is_akisi)
        if f.decoder_stream_event:  # çözücü kendi akışında yazıyor: bitmesini bekle
            ci.kontrol(cu.cuStreamWaitEvent(self.akis.ptr, cu.CUevent(f.decoder_stream_event), 0))
        if self.hdr:
            self.hdr(f.GetPtrToPlane(0), self.w, self.h, kare, self.akis)
        else:
            ci.rgbp_u8(f.GetPtrToPlane(0), self.w, self.h, kare, self.akis)
        ci.kucult(kare, self.kucuk, *KUCUK, self.akis)
        kare.kucuk = np.empty((3, KUCUK[1], KUCUK[0]), np.float32)
        self.kucuk.indir(kare.kucuk, self.akis)
        # Çözücünün yüzeyleri yeniden kullanılır: çevirme bitmeden bir sonraki kare çözülmesin
        self.akis.senkronla()
        return kare

    def _coz(self, paket):
        for f in self.dc.Decode(paket):
            zaman = f.getPTS() * self.zaman_birimi - self.baslangic
            if zaman >= self.alt_sinir:  # atlamada hedeften önceki kareler dönüştürülmeden atılır
                self.bekleyen.append((zaman, self._cevir(f)))

    def atla(self, saniye):
        self._yeni_cozucu()
        self.alt_sinir = saniye - 0.5 / self.fps   # anahtar kareden hedefe kadar olanlar atılır
        if self.dizinsiz:
            self._elle_atla(saniye)
            return
        self._coz(self.dm.Seek(max(0, int(saniye * self.fps))))  # Seek kare numarası alır
        self.paketler = iter(self.dm)

    def kare(self):
        """Sıradaki (zaman, Kare) ya da dosya sonunda None."""
        while not self.bekleyen:
            paket = next(self.paketler, None)
            if paket is None:
                return None
            self._coz(paket)
        return self.bekleyen.popleft()


class Uretici(threading.Thread):
    def __init__(self, yol, model, hedef_fps, sahne_esik, saat, olcek=0.5, hdr_tepe=None):
        """hdr_tepe: HDR10 videoda kaynağın tepe parlaklığı (nit); SDR için None."""
        super().__init__(daemon=True)
        ci.hazirla()
        self.saat = saat
        self.sahne_esik = sahne_esik
        self.coz = AkisCozucu(yol, hdr_tepe)
        self.w, self.h = self.coz.w, self.coz.h
        kaynak_fps = Fraction(self.coz.fps).limit_denominator(1001)
        self.kat = max(Fraction(1), Fraction(round(hedef_fps / float(kaynak_fps) * 2), 2))
        self.cikis_fps = float(kaynak_fps * self.kat)

        self.akis = ci.Akis()
        self.rife = None
        pw, ph = self.w, self.h
        if self.kat > 1:
            self.rife = rife_olustur(model, self.w, self.h, self.akis, olcek)
            pw, ph = dolgulu_boyut(model, self.w, self.h, olcek)
        self.coz.hazirla(pw, ph, self.akis)
        self.slotlar = [ci.Bellek(self.w * self.h * 4) for _ in range(HALKA)]  # RGBA8 (alfa paketlemede)
        self.bos = deque(range(HALKA))
        self.hazir = deque()          # (zaman, slot)
        self.kilit = threading.Condition()
        self.calis = True
        self.atla_istegi = None       # saniye
        self.hata = None              # iş parçacığı çökerse hata metni
        self.sayac = {"ara": 0, "gec": 0, "sahne": 0}   # üretilen / geç kalıp atlanan / kesmede kopyalanan

    # --- dış arayüz ---
    def atla(self, saniye):
        with self.kilit:
            self.atla_istegi = saniye
            self.kilit.notify_all()

    def durdur(self):
        with self.kilit:
            self.calis = False
            self.kilit.notify_all()

    def birak(self, slot):
        with self.kilit:
            self.bos.append(slot)
            self.kilit.notify_all()

    # --- iş parçacığı ---
    def _sahne_degisti(self, a, b):
        """Kesme mi? Piksel farkı tek başına yetmez: hızlı kaydırmada da büyük çıkar.
        Gerçek kesmede renk dağılımı (histogram) da değişir, kaydırmada neredeyse aynı kalır."""
        ka, kb = a.kucuk, b.kucuk
        if np.abs(ka - kb).mean() <= self.sahne_esik:
            return False
        fark = 0.0
        for k in range(3):  # her renk kanalının 32 kutulu histogramı, L1 uzaklığı (0-2)
            ha = np.histogram(ka[k], bins=32, range=(0, 1))[0].astype(np.float64)
            hb = np.histogram(kb[k], bins=32, range=(0, 1))[0].astype(np.float64)
            fark += np.abs(ha / max(ha.sum(), 1) - hb / max(hb.sum(), 1)).sum() / 3
        return fark > HISTOGRAM_ESIK

    def _sahne_kontrol(self):
        return bool(self.sol and self.sag) and self._sahne_degisti(self.sol[1], self.sag[1])

    def _slot_al(self):
        with self.kilit:
            while self.calis and self.atla_istegi is None and not self.bos:
                self.kilit.wait(0.1)
            if not self.calis or self.atla_istegi is not None:
                return None
            return self.bos.popleft()

    def _yayinla(self, zaman, slot, kare):
        ci.paketle(kare, self.slotlar[slot].ptr, self.akis)
        self.akis.senkronla()
        with self.kilit:
            self.hazir.append((zaman, slot))

    def _konumlan(self, saniye):
        """Halkayı boşalt, çözücüyü saniyeye konumla, ilk iki kaynak kareyi al."""
        with self.kilit:
            self.atla_istegi = None
            self.bos.extend(s for _, s in self.hazir)
            self.hazir.clear()
        self.sol = self.sag = None    # eski kareler havuza dönsün
        self.coz.atla(saniye)
        self.sol, self.sag = self.coz.kare(), self.coz.kare()
        self.sahne = self._sahne_kontrol()
        self.t0 = self.sol[0] if self.sol else saniye   # çıkış zaman çizelgesinin başlangıcı
        self.n = 0                                      # t0'dan beri üretilen çıkış karesi

    def run(self):
        try:
            self._calis()
        except Exception:  # noqa: BLE001 (iş parçacığı hatası sessizce kaybolmasın)
            self.hata = traceback.format_exc()
            print(self.hata, flush=True)

    def _calis(self):
        ci.hazirla()
        self._konumlan(self.saat())
        while self.calis:
            if self.atla_istegi is not None:
                self._konumlan(self.atla_istegi)
                continue
            if self.sol is None:              # dosya sonu
                time.sleep(0.05)
                continue
            zaman = self.t0 + self.n / self.cikis_fps
            # Çıkış zamanını kapsayan kaynak kare çiftine ilerle (zaman damgalarıyla: değişken fps'e dayanıklı)
            while self.sag is not None and self.sag[0] <= zaman + 1e-4:
                self.sol, self.sag = self.sag, self.coz.kare()
                self.sahne = self._sahne_kontrol()
            self.n += 1
            tp = 0.0
            if self.sag is not None:
                tp = (zaman - self.sol[0]) / (self.sag[0] - self.sol[0])
                # Zaman damgaları milisaniyeye yuvarlı (41/42 ms): asıl kareye ~1 ms yakın anlar
                # ara kare sanılıp RIFE boşuna çalışmasın (48 fps'te iş yükünü ikiye katlıyordu)
                if tp < 0.03:
                    tp = 0.0
                elif tp > 0.97:
                    self.sol, self.sag = self.sag, self.coz.kare()
                    self.sahne = self._sahne_kontrol()
                    tp = 0.0
            if tp > 0 and zaman < self.saat() - GEC_KALMA:
                self.sayac["gec"] += 1
                continue                      # geç kaldık: bu ara kareyi atla
            slot = self._slot_al()
            if slot is None:
                continue
            if tp == 0 or self.sahne or self.rife is None:
                kare = self.sol[1]
                if tp > 0 and self.sahne:
                    self.sayac["sahne"] += 1
            else:
                kare = self.rife.ara_kare(self.sol[1], self.sag[1], tp)
                self.sayac["ara"] += 1
            self._yayinla(zaman, slot, kare)
