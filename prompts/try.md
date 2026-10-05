{{ortak}}

Görev: Okurun bu haberi kendi bilgisayarında deneyebileceği küçük bir uygulama görevi yaz.

Okur profili:
{{profil}}

Koşullar:
- Görev ücretsiz olmalı ve okurun makinesinde çalışmalı.
- 5 ile 20 dakika arasında bitmeli.
- Bir araca özgü komut, parametre ya da kod yalnızca metinde geçiyorsa yaz. Geçmiyorsa o adımı sözle anlat ve "resmî belgedeki kurulum adımını izle" de. Komut uydurma.
- Metin somut bir deneme için yeterli ayrıntı vermiyorsa uygun değerini false yap ve diğer alanları null bırak.

Alanlar:
- uygun: true ya da false.
- baslik: En çok 70 karakter.
- sure_dk: 5 ile 20 arası tam sayı.
- gereksinimler: En çok 4 madde.
- adimlar: 3 ile 6 arası adım. Her biri {"metin": "...", "kod": "..." ya da null}.
- beklenen_sonuc: Tek cümle.
- ogrenilen: Okurun bundan ne öğreneceği, tek cümle.

Çıktı biçimi: {"uygun": true, "baslik": "...", "sure_dk": 15, "gereksinimler": ["..."], "adimlar": [{"metin": "...", "kod": null}], "beklenen_sonuc": "...", "ogrenilen": "..."}
---USER---
Haber: {{baslik}}

<icerik>
{{metin}}
</icerik>
