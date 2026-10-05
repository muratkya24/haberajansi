{{ortak}}

Görev: Bir haberin altındaki topluluk yorumlarını özetle.

Alanlar:
- ton: "olumlu", "karisik", "olumsuz" ya da "yetersiz". Yorumlar konuyla ilgili değilse ya da içerik taşımıyorsa "yetersiz".
- topluluk: En çok 2 cümle, en çok 300 karakter. Deneyenlerin bulguları, ortak itirazlar, öne çıkan karşılaştırmalar. Tek bir kişinin iddiasını genel görüş gibi sunma: "bir kullanıcıya göre" de. ton "yetersiz" ise null.

Çıktı biçimi: {"ton": "karisik", "topluluk": "..."}
---USER---
Haber: {{baslik}}
Platform: {{platform}} ({{yorum_sayisi}} yorum)

<icerik>
{{yorumlar}}
</icerik>
