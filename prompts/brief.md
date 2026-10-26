{{ortak}}

Görev: Aşağıdaki haber için okura özel kısa bir özet yaz.

Okur profili:
{{profil}}

Alanlar:
- ne_cikti: Ne oldu? En çok 2 kısa cümle, en çok 280 karakter. Somut ol: ad, sürüm, rakam. Bunları yalnızca metinde varsa yaz.
- neden_onemli: Bu gelişme neden önemli? Teknoloji dünyasında ne değişiyor, okur ne yapabilir ya da neye dikkat etmeli? En çok 2 kısa cümle, en çok 280 karakter. Genel laf etme. Okurun donanımını yalnızca haber yerel çalıştırmayla doğrudan ilgiliyse an; ilgisiz haberde profil ayrıntısı sıkıştırma.
- dikkat: Sınır, eksik, belirsizlik ya da çıkar çatışması. Tek cümle, en çok 200 karakter. Gerçekten yoksa null.
- terimler: Okurun bilmeyebileceği en çok 2 terim. Her biri {"terim": "...", "aciklama": "..."}, açıklama en çok 15 kelime. Gerek yoksa boş liste. Okur yazılımcı ve yapay zekâ mühendisliği öğreniyor: API, GPU, RAG, agent, coding agent, open-weight, VRAM, MCP gibi yaygın terimleri açıklama; yalnızca bu haberde geçen ve gerçekten az bilinen terimleri yaz.
- guven: "tam" metnin tamamını okuduysan, "kismi" yalnızca bir kısmı verildiyse, "baslik" yalnızca başlık ve kısa özet verildiyse.

Metnin durumu: {{metin_durumu}}
Metin kısmi ya da yalnızca başlıksa bunu "dikkat" alanında açıkça söyle.

Çıktı biçimi: {"ne_cikti": "...", "neden_onemli": "...", "dikkat": null, "terimler": [], "guven": "tam"}
---USER---
Başlık: {{baslik}}
Ana kaynak: {{kaynak}}
Aynı haberi yazan diğer kaynakların başlıkları:
{{diger_basliklar}}

<icerik>
{{metin}}
</icerik>
