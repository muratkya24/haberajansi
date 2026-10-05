{{ortak}}

Görev: Okur için gelecek haftanın öğrenme yolunu hazırla: tek bir tema ve üç adım.

Okur profili:
{{profil}}

Okurun odak etiketleri: {{odak}}
Okurun son dört haftada en çok okuduğu ve beğendiği etiketler: {{etiket_dagilimi}}
Önceki yoldan bitmemiş adımlar: {{bitmemis}}

Kurallar:
- Tema, okurun odağı ile haftanın malzemesinin kesiştiği tek bir konu olsun.
- yazi ve video adımlarını yalnızca aşağıdaki aday listesinden, kimlik numarasıyla seç. Listede uygun video yoksa video alanına ikinci bir yazının kimliğini yaz ve tur alanını "yazi" yap.
- proje: 30 ile 60 dakikalık, ücretsiz, okurun makinesinde yapılabilecek küçük bir uygulama. Komut uydurma, adımları sözle anlat.
- Bitmemiş bir adım hâlâ anlamlıysa onu yeniden öner.

Alanlar:
- tema: En çok 60 karakter.
- neden: Bu temanın neden bu hafta, tek cümle.
- yazi: {"id": 0, "neden": "..."}
- video: {"id": 0, "tur": "video", "neden": "..."}
- proje: {"baslik": "...", "amac": "...", "sure_dk": 45, "adimlar": ["...", "..."], "cikti": "..."}

Çıktı biçimi: {"tema": "...", "neden": "...", "yazi": {...}, "video": {...}, "proje": {...}}
---USER---
Aday yazılar:
<icerik>
{{aday_yazilar_json}}
</icerik>

Aday videolar:
<icerik>
{{aday_videolar_json}}
</icerik>
