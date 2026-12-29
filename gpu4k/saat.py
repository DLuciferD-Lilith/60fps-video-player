"""mpv ses konumundan pürüzsüz saat (4K motoru kareleri buna göre seçer)."""
import time
from collections import deque


class MpvSaati:
    """mpv'nin ses konumundan pürüzsüz bir saat üretir (mpv konumu seyrek günceller)."""

    def __init__(self):
        self.taban = 0.0
        self.taban_an = time.perf_counter()
        self.duruk = True
        self.duzeltmeler = deque(maxlen=50)   # tanı: oynarken saatin zıpladığı miktarlar (s)
        self._supheli = None    # doğrulanmayı bekleyen küçük sapma (s)

    def guncelle(self, konum, duruk):
        simdi = time.perf_counter()
        tahmin = self.taban + (0 if self.duruk else simdi - self.taban_an)
        fark = None if konum is None else konum - tahmin
        # Küçük sapmalarda saati zıplatma: yalnızca 30 ms'yi aşan farkta düzelt
        duzelt = konum is not None and (duruk != self.duruk or abs(fark) > 0.03)
        if duzelt and duruk == self.duruk and not duruk and abs(fark) < 0.5:
            # Oynarken küçük sapma: mpv konumu bazen tek seferlik yanlış bildiriyor (ölçüldü: -58 ms, 10 ms sonra
            # yine doğru). Hemen uyulursa saat iki kez zıplar, kareler atlanır/tekrarlanır. Ancak bir sonraki
            # güncelleme de aynı sapmayı gösterirse düzeltilir. (Sarma 0,5 sn'den büyüktür, hemen uygulanır.)
            onceki, self._supheli = self._supheli, fark
            duzelt = onceki is not None and abs(fark - onceki) < 0.015
        else:
            self._supheli = None
        if duzelt:
            if duruk == self.duruk and not duruk:
                self.duzeltmeler.append(fark)
            self.taban, self.taban_an = konum, simdi
            self._supheli = None
        elif not duruk:
            self.taban, self.taban_an = tahmin, simdi
        self.duruk = duruk

    def __call__(self):
        if self.duruk:
            return self.taban
        return self.taban + time.perf_counter() - self.taban_an
