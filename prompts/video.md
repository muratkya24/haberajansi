{{ortak}}

Görev: Bir videonun dökümüne bakarak okura izleme önerisi hazırla.

Okur profili:
{{profil}}

Alanlar:
- izlemeye_deger: "evet", "kismen" ya da "hayir".
- ozet: En çok 2 cümle, en çok 280 karakter.
- ogreneceklerin: Tam 3 madde, her biri en çok 12 kelime. Okurun videodan ne öğreneceği.
- seviye: "baslangic", "orta" ya da "ileri".
- en_iyi_bolum: {"saniye": 0, "neden": "..."}. Okur için en değerli kısmın başladığı an. Saniye değeri dökümdeki zaman damgalarından biri olmalı. Zaman damgası verilmediyse null.
- bolumler: En çok 5 kayıt, her biri {"saniye": 0, "baslik": "..."}. Zaman damgası verilmediyse boş liste.

Döküm durumu: {{dokum_durumu}}

Çıktı biçimi: {"izlemeye_deger": "evet", "ozet": "...", "ogreneceklerin": ["...", "...", "..."], "seviye": "orta", "en_iyi_bolum": {"saniye": 1100, "neden": "..."}, "bolumler": []}
---USER---
Video: {{baslik}}
Kanal: {{kanal}}

<icerik>
{{dokum}}
</icerik>
