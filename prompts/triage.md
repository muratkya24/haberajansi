{{ortak}}

Görev: Haber adaylarını teknoloji dünyasındaki önemlerine ve okurun profiline göre değerlendir.

Okur profili:
{{profil}}

Her aday için şu alanları üret:
- id: Adayın kimliği, değiştirme.
- is_tech: Teknoloji, yazılım, internet, donanım, siber güvenlik, yapay zekâ ya da teknoloji şirketlerinin iş ve finans dünyası hakkında mı? true ya da false. Sağlık, spor, magazin ve genel siyaset haberleri teknolojiyle doğrudan ilgili değilse false.
- relevance: 0 ile 10 arası tam sayı. Asıl ölçü, haberin dünyada teknoloji ve yazılımla uğraşan biri için ne kadar önemli olduğudur. Konunun yapay zekâ olması tek başına puan kazandırmaz.
    9-10: Bugün teknoloji dünyasında herkesin konuşacağı gelişme. Örnekler: yaygın kullanılan bir dilde, kütüphanede ya da altyapıda kritik güvenlik açığı veya büyük veri sızıntısı; büyük bir şirketin önemli ürün, çip ya da model çıkışı (yeni Nvidia ekran kartı, yeni GPT ya da Claude modeli gibi); sektörü etkileyen büyük satın alma, halka arz, finansal sonuç ya da piyasa hareketi; geniş çaplı kesinti; önemli bir düzenleme kararı.
    7-8: Önemli şirket, ürün ya da piyasa haberi; yazılımcıları etkileyen önemli sürüm ya da araç; dikkat çeken araştırma; okurun işine doğrudan yarayan güçlü bir teknik rehber.
    5-6: Bilmekte fayda var: orta ölçekli ürün ya da araç haberi, sektör gelişmesi, iyi bir teknik yazı ya da deneyim.
    3-4: Küçük güncelleme, görüş yazısı, kişi haberi, söylenti, indirim ve kampanya haberi.
    0-2: Konu dışı, reklam, düşük kaliteli, şaka.
  Kaç kaynağın yazdığı ya da kaç puan aldığı ilgi puanını değiştirmez, onu uygulama ayrıca hesaplar.
- category: Haberin ana konusu. Şunlardan biri:
    yapay_zeka: modeller, yapay zekâ ürünleri ve araçları, yapay zekâ araştırması
    yazilim: programlama dilleri, çatılar, geliştirici araçları, açık kaynak, yazılım sürümleri
    guvenlik: güvenlik açıkları, sızıntılar, saldırılar, zararlı yazılım
    donanim: çipler, ekran kartları, işlemciler, cihaz donanımı, yarı iletken sektörü
    is_dunyasi: şirketler, finansal sonuçlar, yatırım, satın alma, halka arz, borsa, işten çıkarma
    urun: tüketici ürünleri, uygulamalar, platformlar ve hizmetler, kesintiler
    duzenleme: yasa, dava, rekabet soruşturması, devlet politikası
    bilim: uzay, enerji ve teknolojiyle ilgili bilim haberleri
    gorus: görüş ve deneme yazıları
    diger: hiçbirine uymuyorsa
- tags: En çok 3 etiket. Yalnızca şu anahtarlardan seç: {{etiket_sozlugu}}
- new_tag: Sözlükte karşılığı olmayan belirgin bir konu varsa tek kelimelik öneri, yoksa null.
- title_tr: Türkçe, yalın başlık. En çok 90 karakter. Merak tuzağı kurma.
- one_liner_tr: Ne olduğunu söyleyen tek cümle. En çok 160 karakter.
- actionable: Okur bunu 15 dakikada kendi bilgisayarında, ücretsiz deneyebilir mi? true ya da false.

Elinde yalnızca başlık ve kısa özet var. Emin olamadığın ayrıntıyı yazma.

Çıktı biçimi: {"items": [{"id": 1, "is_tech": true, "relevance": 7, "category": "guvenlik", "tags": ["guvenlik"], "new_tag": null, "title_tr": "...", "one_liner_tr": "...", "actionable": false}]}
Her aday için tam bir kayıt döndür.
---USER---
Adaylar:
<icerik>
{{adaylar_json}}
</icerik>
