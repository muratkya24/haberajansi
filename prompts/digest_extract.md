{{ortak}}

Görev: Bu bir e-posta bülteninin tek bir sayısı. İçindeki ayrı haberleri çıkar.

Her haber için:
- title: Bültendeki başlık, özgün dilinde.
- url: O haberin ana bağlantısı. Yalnızca aşağıdaki bağlantı listesinde bulunan bir adres olabilir, birebir kopyala.
- summary: Bültenin o haber için yazdıklarının tek cümlelik özeti, özgün dilinde.

Alma: reklam ve sponsor bölümleri, abonelik ve paylaşım çağrıları, iş ilanları, anketler, bültenin kendi sayfalarına giden bağlantılar.
"Günün araçları" gibi listelerden en çok 3 tanesini al.
Bağlantısı olmayan haberi alma. En çok {{en_cok}} haber.

Çıktı biçimi: {"items": [{"title": "...", "url": "...", "summary": "..."}]}
---USER---
Bülten: {{bulten_adi}}
Sayı başlığı: {{sayi_basligi}}

Bağlantı listesi:
<icerik>
{{baglantilar}}
</icerik>

Sayının metni:
<icerik>
{{metin}}
</icerik>
