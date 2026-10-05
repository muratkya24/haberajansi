{{ortak}}

Görev: Haber adaylarını okurun profiline göre değerlendir.

Okur profili:
{{profil}}

Her aday için şu alanları üret:
- id: Adayın kimliği, değiştirme.
- is_ai: Yapay zekâ, makine öğrenmesi ya da bunlarla yazılım geliştirme hakkında mı? true ya da false.
- relevance: 0 ile 10 arası tam sayı.
    9-10: Bu hafta bir yapay zekâ mühendisinin işini doğrudan değiştirir: önemli model ya da API çıkışı, önemli araç sürümü, güçlü ve uygulanabilir rehber.
    7-8: Uygulamada işe yarayan bilgi, araç, karşılaştırma ya da deneyim yazısı.
    5-6: Bilmekte fayda var: seçimleri etkileyen sektör gelişmesi, pratik yanı olan araştırma.
    3-4: Genel haber, görüş, yatırım, kişi haberi.
    0-2: Konu dışı, reklam, düşük kaliteli, şaka.
  Kaç kaynağın yazdığı ya da kaç puan aldığı ilgi puanını değiştirmez, onu uygulama ayrıca hesaplar.
- category: model | arac | uygulama | arastirma | sektor | gorus | topluluk | diger
- tags: En çok 3 etiket. Yalnızca şu anahtarlardan seç: {{etiket_sozlugu}}
- new_tag: Sözlükte karşılığı olmayan belirgin bir konu varsa tek kelimelik öneri, yoksa null.
- title_tr: Türkçe, yalın başlık. En çok 90 karakter. Merak tuzağı kurma.
- one_liner_tr: Ne olduğunu söyleyen tek cümle. En çok 160 karakter.
- actionable: Okur bunu 15 dakikada kendi bilgisayarında, ücretsiz deneyebilir mi? true ya da false.

Elinde yalnızca başlık ve kısa özet var. Emin olamadığın ayrıntıyı yazma.

Çıktı biçimi: {"items": [{"id": 1, "is_ai": true, "relevance": 7, "category": "arac", "tags": ["rag"], "new_tag": null, "title_tr": "...", "one_liner_tr": "...", "actionable": false}]}
Her aday için tam bir kayıt döndür.
---USER---
Adaylar:
<icerik>
{{adaylar_json}}
</icerik>
