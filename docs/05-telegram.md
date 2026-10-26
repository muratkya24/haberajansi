# 05 · Telegram

## 1. Genel kurallar

- Biçim: HTML (`parse_mode=HTML`). İzin verilen etiketler: `b`, `i`, `a`, `code`, `pre`, `blockquote`. Dinamik her metin gönderilmeden önce HTML olarak kaçırılır (`&`, `<`, `>`).
- Bağlantı önizlemeleri kapalıdır.
- Bir mesaj en çok 4.096 karakterdir. Şablonlar 3.800 karakteri geçerse sondaki isteğe bağlı satırlar (terimler, bölümler) atılır, yine sığmazsa metin cümle sonundan kesilir.
- Düğme verisi (`callback_data`) en çok 64 bayttır. Biçimler bölüm 5'te.
- Aynı sohbete saniyede en çok 1 mesaj gönderilir. Telegram 429 dönerse bildirdiği süre kadar beklenir.
- 👍 ve 👎 düğmeleri dışında emoji kullanılmaz.
- Bütün metin şablonları `bot/render.py` içindedir. Başka modül kullanıcıya görünen metin üretmez.
- Bütün Telegram işlemleri `Messenger` arayüzünden geçer:

```python
class Messenger(Protocol):
    async def send(self, text: str, keyboard: Keyboard | None = None,
                   reply_to: int | None = None) -> int: ...                             # mesaj kimliği döner
    async def edit_text(self, message_id: int, text: str, keyboard: Keyboard | None = None) -> None: ...
    async def edit_keyboard(self, message_id: int, keyboard: Keyboard | None) -> None: ...
    async def answer_callback(self, callback_id: str, text: str | None = None) -> None: ...
```

`Keyboard` satırlardan oluşan düğme listesidir. Her düğme ya `callback_data` ya da `url` taşır. Üç uygulaması vardır: PTB ile gerçek, testler için sahte (gönderilenleri listede tutar), kuru çalıştırma için dosyaya yazan.

"Mesaj değişmedi" hatası yok sayılır. Çok eski düğme basışına yanıt verilemezse (`query is too old`) basış yine işlenir, yalnızca yanıt atlanır.

## 2. Eşleştirme ve sahiplik

Bot yalnızca sahibine yanıt verir. Sahibin sohbet kimliği `settings.owner_chat_id` içinde tutulur.

1. Kullanıcı `.env` dosyasına bot belirtecini koyar.
2. `uv run haberajansi eslestir` çalıştırılır. Komut `pairing_until` değerini 10 dakika sonrasına ayarlar ve "Telegram'da botuna /start yaz" der.
3. Bu süre içinde `/start` yazan ilk sohbet sahip olur. Komut satırı "Eşleşti: <ad>" yazar ve çıkar.
4. Sahip belirlendikten sonra başka sohbetlerden gelen her şey yanıtsız bırakılır ve günlüğe tek satır yazılır.
5. Süreç çalışırken sahip yoksa `/start` yazan kişiye "Önce bilgisayarında eslestir komutunu çalıştır" yanıtı verilir.

Sahibi değiştirmek için: `uv run haberajansi eslestir --sifirla`.

## 3. Günlük bülten mesajları

Mesajlar şu sırayla gönderilir. Köşeli parantez içindekiler düğmedir. Bir bölümün içeriği yoksa o mesaj gönderilmez.

### 3.1 Başlık

27 Ekim 2026'da kullanıcının isteğiyle bültenin görünümü yenilendi: büyük harfli bölüm başlıkları, 1️⃣-🔟 sıra numaraları, her haberde kategori simgesi, "Ne oldu?" ve "Neden önemli?" başlıklı paragraflar, ayrıntılar açılır alıntıda, maddeler arasında boş satır, `#etiket` satırları yok.

```
☀️ <b>Günaydın!</b>
<i>5 Ekim Pazartesi · okuma süresi yaklaşık 4 dk</i>
<i>118 madde tarandı, 96 haber</i>

📌 <b>BUGÜNÜN ÖNE ÇIKANLARI</b>

1️⃣ 🔐 PHP'de kritik güvenlik açığı
2️⃣ 🖥️ Nvidia yeni ekran kartını tanıttı
3️⃣ 🤖 Yeni açık model X yayınlandı

📬 <b>Bültende ayrıca</b>
⚡ 7 kısa haber
🎯 Odağına uyan 3 haber
🎬 Günün videosu
🧪 Bunu dene: küçük bir uygulama görevi
🛠️ 2 araç sürümü

🎯 Odak: Docker, RAG

ℹ️ <i>Not: 2 kaynak 3 gündür yanıt vermiyor (TechCrunch, Lobsters).</i>
```

- Saate göre selam ve simge: 12:00'ye kadar "☀️ Günaydın!", 18:00'e kadar "🌤️ İyi günler!", sonra "🌙 İyi akşamlar!".
- "Bugünün öne çıkanları" "mutlaka oku" haberlerinin başlıklarıdır; "mutlaka oku" boşsa yerine: "😌 Bugün sakin. Mutlaka okunması gereken bir şey yok."
- "Bültende ayrıca" yalnızca bültende gerçekten olan bölümleri sayar.
- "Odak" satırı yalnızca odak etiketi varsa çıkar; etiketlerin adları yazılır.
- Pencere 36 saati geçtiyse tarih satırlarının altına italik: "Son bülten 3 gün önceydi, bu bülten 2-5 Ekim arasını kapsıyor."
- Notlar `bulletins.notices` listesinden gelir, her biri "ℹ️" ile başlayan italik bir satırdır. Model notları da buraya girer.

### 3.2 Mutlaka oku (haber başına bir mesaj, en çok 3)

```
[haberin görseli: bağlantı önizlemesi, mesajın üstünde]
1️⃣ <b>PHP'de kritik güvenlik açığı</b>
🔐 <i>Güvenlik · 5 kaynak · 4 dk okuma</i>

📝 <b>Ne oldu?</b>
brief.ne_cikti

💡 <b>Neden önemli?</b>
brief.neden_onemli

<blockquote expandable>⚠️ <b>Dikkat</b>
...

💬 <b>Topluluk</b> · <i>Hacker News, 1.212 yorum</i>
...

📖 <b>Terimler</b>
• <b>RCE</b>: ...</blockquote>
🔗 <i>Kaynak: Ars Technica</i>
[Aç ↗] [Tartışma ↗]
[Okudum] [👍] [👎]
```

- Mesaj haberin adresiyle büyük görselli bağlantı önizlemesi taşır (`bulletin_messages.preview_url`, Telegram `link_preview_options`: `is_disabled=False`, `prefer_large_media`, `show_above_text`). Diğer mesajlarda önizleme kapalıdır.
- İkinci satır: kategori simgesi, kategori adı, kaynak sayısı (1 ise yazılmaz), okuma süresi.
- "Dikkat", "Topluluk" ve "Terimler" açılır alıntıdadır (`<blockquote expandable>`), aralarında boş satır vardır. Hiçbiri yoksa alıntı çıkmaz.
- Tam metin okunamadıysa "Dikkat" bölümüne ya da yerine: "Tam metni okuyamadım, özet başlık ve akış özetine dayanıyor."
- "Yeniden yükseldi" durumunda başlığın altına: "📈 Dün geri kalanlar arasındaydı, bugün öne çıktı."
- Özet yazılamadıysa gövde tek satırlık özettir ve italik not: "Ayrıntılı özet yazılamadı."
- [Aç ↗] ana kaynağın adresine, [Tartışma ↗] varsa tartışma adresine giden bağlantı düğmeleridir.

Kategoriler (anahtar, ad, simge): `yapay_zeka` Yapay zekâ 🤖, `yazilim` Yazılım 💻, `guvenlik` Güvenlik 🔐, `donanim` Donanım 🖥️, `is_dunyasi` Şirketler ve piyasa 💰, `urun` Ürünler 📱, `duzenleme` Hukuk ve düzenleme ⚖️, `bilim` Bilim 🔭, `gorus` Görüş 💬, `diger` Diğer 📰. 27 Ekim 2026'dan önceki kategoriler gösterilirken yeni karşılıklarına çevrilir (`model`, `arac`, `uygulama`, `arastirma` → Yapay zekâ; `sektor` → Şirketler ve piyasa; `topluluk` → Diğer).

### 3.3 Göz at (tek mesaj, en çok 7 haber)

```
⚡ <b>GÖZ AT</b>
<i>Kısa kısa 7 haber. Okuduklarını alttaki numaralarla işaretleyebilirsin.</i>

4️⃣ 💰 <b><a href="...">Meta yapay zekâ için hisse satıyor</a></b>
Tek cümlelik özet.

5️⃣ 💻 <b><a href="...">...</a></b>
...

[4] [5] [6] [7]
[8] [9] [10]
```

Numaralar "mutlaka oku"dan devam eder (1-10 arası emoji tuşuyla). Numaralı düğmeler o haberi okundu olarak işaretler. İşaretlenen düğmenin metni `4 ✓` olur. Mesaj sığmazsa sondan başlayarak tek cümlelik özetler atılır.

### 3.4 Odağın (yalnızca odak etiketi varken)

```
🎯 <b>ODAĞIN</b> · <i>Docker</i>

🔹 <a href="...">Başlık</a> · <i>Kaynak</i>

🔹 ...
```

Üst kademelere girememiş, odak etiketini taşıyan en çok 5 haber. Düğme yok.

### 3.5 Günün videosu

```
🎬 <b>GÜNÜN VİDEOSU</b>

<b>Üretimde RAG: neler yanlış gidiyor</b>
📺 <i>AI Engineer · 38 dk · Seviye: orta</i>

Bir destek ekibinin RAG sistemini nasıl ölçtüğünü anlatıyor.

🎓 <b>Şunları öğrenirsin</b>
• ...
• ...

▶️ <b>Şuradan izle:</b> <a href="https://youtu.be/ID?t=1100">18:20</a> · ...
<blockquote expandable>🗂️ <b>Bölümler</b>
00:00 Giriş
04:10 Veri hazırlığı
18:20 Ölçüm</blockquote>
[Aç ↗] [İzledim] [👍] [👎]
```

- Altyazı yoksa "Şuradan izle" ve "Bölümler" çıkmaz, onların yerine italik: "Altyazı alınamadı, özet video açıklamasına dayanıyor."
- İlk 60 dakikası okunan uzun videoda italik: "Uzun video, yalnızca ilk 60 dakikasına baktım."
- Zaman biçimi `dd:ss`, bir saati geçerse `s:dd:ss`.

### 3.6 Bunu dene

```
🧪 <b>BUNU DENE</b> · <i>15 dk</i>

<b>Yeni modeli kendi Mac'inde çalıştır</b>
🔗 <i>İlgili haber: Yeni açık model X yayınlandı</i>

🧰 <b>Gerekenler:</b> Ollama, 8 GB boş bellek

👣 <b>Adımlar</b>
1️⃣ ...
<code>ollama pull x</code>
2️⃣ ...

✅ <b>Beklenen sonuç:</b> ...
🎓 <b>Ne öğrenirsin:</b> ...

⚠️ <i>Komutları çalıştırmadan önce oku. Bot hiçbir şeyi senin yerine çalıştırmaz.</i>
[Yaptım] [Geç]
```

### 3.7 Araçlar

```
🛠️ <b>ARAÇLAR</b>

🔹 <b><a href="...">Claude Code 2.1.290</a></b>
Tek cümlelik açıklama.

🔹 <b><a href="...">Ollama 0.14.2</a></b>
```

En çok 3 sürüm. Düğme yok.

### 3.8 Kapanış

```
📚 <b>Dahası var</b>
Geri kalan 58 haber, 6 video ve 4 bülten sayısı aşağıda.
[Tümünü göster] [Konu dışı (12)]
```

- [Tümünü göster] ayrı bir mesaj açar: kategoriye göre gruplu, sayfa başına 25 satır. Grup sırası bölüm 3.2'deki kategori sırasıdır (simgeleriyle), ardından 🎬 Videolar ve 📨 Bültenler. Satır biçimi: `• <a href>başlık</a> <i>kaynak</i>`. Altında [◀ Önceki] [2/3] [Sonraki ▶]. Sayfa değişince aynı mesaj düzenlenir.
- [Konu dışı (N)] modelin teknolojiyle ilgisiz saydığı haberleri (`is_tech`; 27 Ekim 2026'ya kadar yapay zekâ ile ilgisiz sayılanlar) aynı sayfalı biçimde gösterir. N sıfırsa düğme çıkmaz.
- Hiçbir haber iki listede birden görünmez. Üst kademeler, odak, video ve araçlar bölümünde gösterilenler "Tümünü göster" toplamına dahildir ama o listede tekrar edilmez. Kapanıştaki sayı yalnızca listede kalanları sayar.

### 3.9 Ham bülten (model yokken)

```
☀️ <b>Günaydın!</b>
<i>5 Ekim Pazartesi</i>
⚠️ <i>Dil modeli şu an kullanılamıyor (neden). Bugünkü bülten özetsiz, başlıklar popülerliğe göre sıralı.</i>

1. <a href="...">Özgün başlık</a> <i>Kaynak · 4 kaynak</i>
...
```

İlk 20 haber, ardından [Tümünü göster].

## 4. Haftalık rapor mesajları

### 4.1 Başlık ve haftanın özeti

```
<b>Haftalık rapor · 29 Eylül - 5 Ekim</b>
Bu hafta 6 bülten, 612 haber.
Model sağlığı: 182 çağrı, 6'sı yedek modelle, kota 1 gün doldu.

...haftanın özeti (3 cümle)...
```

### 4.2 Haftanın 10'u

```
<b>Haftanın 10'u</b>

1. ✓ 🔐 <a href="...">Başlık</a> <i>Güvenlik</i>
2. · 🤖 <a href="...">Başlık</a> <i>Yapay zekâ</i>
...
[2] [5] [6] [9]
```

`✓` okundu, `·` okunmadı. Düğmeler yalnızca okunmamışlar içindir ve okundu işaretler.

### 4.3 Karne

```
<b>Karnen</b>
Bülten: 6 / 7 gün
Mutlaka oku: 14 / 18 okundu
Göz at: 9 / 40 okundu
Video: 2 izlendi · Görev: 1 yapıldı · Oy: 11
En çok okuduğun: #ajanlar, #rag, #yerel-model
Seri: 4 gün
```

### 4.4 Öğrenme yolu

```
<b>Gelecek haftanın öğrenme yolu</b>
<b>Tema: Ajanlarda araç kullanımı</b>
...neden...

1. Oku: <a href="...">Başlık</a> · 8 dk
   ...neden...
2. İzle: <a href="...">Başlık</a> · 24 dk
   ...neden...
3. Yap: <b>Proje başlığı</b> · 45 dk
   ...amaç...
   a. ...
   b. ...
   Ortaya çıkacak: ...
[1 tamam] [2 tamam] [3 tamam]
```

### 4.5 Kaynak raporu

Önce tek bir özet mesajı:

```
<b>Kaynak raporu</b>
Takip edilen: 49 ana, 2 deneme
Bu hafta en çok katkı verenler: Simon Willison (6), Hacker News (5), OpenAI (3)
```

Ardından her öneri ya da karar için ayrı mesaj.

Yeni kaynak önerisi:

```
<b>Yeni kaynak önerisi</b>
<b>example.com</b>
...ne hakkında yazdığı...
Kanıt: son 3 haftada Hacker News'te 4 kez öne çıktı (toplam 1.240 puan), r/LocalLLaMA'da 2 kez.
Örnek: <a href="...">Başlık</a>
[Ekle (deneme)] [Geç] [Bir daha sorma]
```

Deneme süresi biten kaynak:

```
<b>Deneme süresi doldu: example.com</b>
21 günde 14 yazı. 2'si mutlaka oku, 3'ü göz at oldu. Oyların: 2 olumlu, 0 olumsuz.
[Kalıcı yap] [Çıkar]
```

Susmuş ya da bozuk kaynak:

```
<b>Kaynak sessiz: Example Blog</b>
47 gündür yeni yazı yok.
[Duraklat] [Kalsın]
```

Veri yetersizse özet mesajının altına: "Yeni kaynak önerisi için veri birikiyor (9 gün oldu, en az 21 gün gerekiyor)."

### 4.6 Model durumu

```
<b>Model durumu</b>
Yeni modeller:
• <a href="https://openrouter.ai/...">sağlayıcı/model-adı</a> · girdi $0.30, çıktı $2.50 / 1M · bağlam 1M
Fiyatı değişenler:
• sağlayıcı/model · girdi $0.50 → $0.30
Kaldırılanlar: ...
<i>Veri: OpenRouter</i>
```

Artificial Analysis anahtarı varsa ek bölüm: "Zekâ endeksinde ilk 10" ve sırası değişenler, altında "Veri: Artificial Analysis". Hiç değişiklik yoksa: "Bu hafta büyük sağlayıcılarda yeni model ya da fiyat değişikliği yok."

### 4.7 Yükselen depolar

```
<b>Yükselen depolar</b>
• <a href="...">sahip/depo</a> · bu hafta +2.140 yıldız
  ...ne işe yaradığı...
```

## 5. Düğmeler

| Düğme | `callback_data` | Etki |
|---|---|---|
| Okudum / numaralı okundu | `r:<story_id>` | Okundu durumunu aç-kapa. Klavye yeniden çizilir |
| 👍 | `v:<story_id>:1` | Oy +1. Aynı oya ikinci basış sıfırlar |
| 👎 | `v:<story_id>:-1` | Oy −1. Aynı oya ikinci basış sıfırlar |
| İzledim | `w:<item_id>` | Video izlendi durumunu aç-kapa |
| Tümünü göster / sayfa | `all:<bulletin_id>:<sayfa>` | Liste mesajını gönderir ya da düzenler |
| Konu dışı / sayfa | `off:<bulletin_id>:<sayfa>` | Konu dışı listesini gönderir ya da düzenler |
| Yaptım / Geç | `t:<task_id>:d` / `t:<task_id>:s` | Görev durumu |
| Adım tamam | `lp:<path_id>:<adım>` | Öğrenme yolu adımını aç-kapa |
| Ekle / Geç / Bir daha sorma | `c:<cand_id>:a` / `:s` / `:n` | Aday kararı |
| Kalıcı yap / Çıkar | `s:<source_id>:k` / `:x` | Deneme kararı |
| Duraklat / Kalsın | `s:<source_id>:p` / `:o` | Sessiz kaynak kararı |
| Etiket aç-kapa | `tag:<key>` | Odak etiketi |
| Önerilen etiketi ekle | `tagadd:<ad>` | Sözlüğe ekler |
| Bülteni yeniden gönder | `resend:<bulletin_id>` | Bugünün mesajlarını yeniden gönderir |

Kurallar:

- Her basışa kısa bir bildirim yanıtı verilir ("Okundu", "Oy kaydedildi", "Geri alındı").
- Basıştan sonra o mesajın klavyesi güncel durumla yeniden çizilir. Hangi mesajın hangi habere ait olduğu `bulletin_messages` tablosundan bulunur.
- Seçili durumlar düğme metninde gösterilir: `Okundu ✓`, `👍 ✓`, `👎 ✓`, `İzlendi ✓`, `1 tamam ✓`.
- Karar düğmelerine (aday, kaynak, görev) basılınca klavye kaldırılır ve mesajın altına sonuç yazılır: "Eklendi, 21 gün deneme süresinde."
- Her basış `events` tablosuna yazılır.
- Sahip olmayan birinden gelen basış yok sayılır.

## 6. Komutlar

Komut adları yalnızca küçük harf, rakam ve alt çizgi içerir (Telegram kuralı).

| Komut | Etki |
|---|---|
| `/start` | Eşleştirme ya da kısa karşılama ve `/yardim` özeti |
| `/yardim` | Komut listesi |
| `/bugun` | Bugünün durumu: bülten saati, okunanlar, video, görev, seri |
| `/bulten` | Bülteni şimdi hazırla. Bugün gönderildiyse [Yeniden gönder] düğmesi sorar |
| `/hafta` | Haftalık raporu şimdi hazırla |
| `/etiket` | Etiket sözlüğü, açık ve kapalı düğmeleriyle. `/etiket docker` tek etiketi aç-kapa |
| `/kaynaklar` | İki katmanlı kaynak listesi: ana kaynaklar ve yeni çıkanlar |
| `/kaynak_ekle <adres>` | Site, akış, YouTube kanalı, Reddit topluluğu ya da GitHub deposu ekler (deneme) |
| `/ogren` | Güncel öğrenme yolu ve adım durumu |
| `/modeller` | Son model durumu |
| `/ara <kelime>` | Arşivde arama, model kullanmaz |
| `/sor <soru>` | Arşivden yanıt, kaynak numaralarıyla |
| `/profil` | Profili göster. `/profil <metin>` değiştir |
| `/saat <SS:DD>` | Bülten saatini değiştir. `/saat hafta <gün> <SS:DD>` haftalık raporun gününü ve saatini değiştirir (örnek: `/saat hafta pazar 10:00`). Değişkensiz `/saat` ikisini de gösterir |
| `/hatirlatma <SS:DD>` ya da `/hatirlatma kapat` | Akşam hatırlatması |
| `/dur`, `/devam` | Otomatik bültenleri duraklat, sürdür |
| `/durum` | Son çalıştırma, modeller ve son 7 günün model sağlığı (yedeğe düşme, kota dolan gün, yanıtsız görev), bozuk kaynaklar, sürüm |
| `/maliyet` | Bu ayın kullanımı, günün sınır durumu, rol başına son 7 günün çağrı ve kota özeti, ücretli plana geçilirse tahmini aylık TL |

Komutlar botun menüsüne kaydedilir (`setMyCommands`), böylece kullanıcı `/` yazınca listeyi görür.

Uzun süren komutlar (`/bulten`, `/hafta`, `/sor`) hemen "Hazırlıyorum..." yanıtı verir, iş bitince sonucu gönderir. Bir hat çalışırken ikinci `/bulten` "Zaten hazırlanıyor" der.

## 7. Serbest metin

| Gelen | Davranış |
|---|---|
| Bir bülten mesajına yanıt olarak yazılan metin | O haber hakkında soru (`qa_item`). Mesaj bir habere bağlı değilse arşiv sorusu sayılır |
| Yanıt olmayan düz metin | Arşiv sorusu (`/sor` gibi) |
| Fotoğraf, ses, dosya, çıkartma | "Şimdilik yalnızca yazı okuyabiliyorum." |

Günlük soru sınırı dolduysa: "Bugünlük soru sınırına ulaştım (20). /ara ile arşivde arama yapabilirsin."

## 8. Sistem mesajları

Bülten dışında bot yalnızca şu durumlarda kendiliğinden yazar:

| Durum | Mesaj | Sıklık |
|---|---|---|
| Bülten üç kez hazırlanamadı | "Bugünkü bülteni hazırlayamadım: <neden>. /bulten ile yeniden deneyebilirsin." | Bülten başına 1 |
| Aylık bütçenin yüzde 80'i aşıldı | "Bu ay model kullanımı <tutar> TL'ye ulaştı (bütçe 300 TL)." | Ayda 1 |
| Bir modelin günlük kotası doldu | "<model> günlük kotası <saat>'te doldu (bugün <n> çağrı). Kalan işler <yedek model> ile sürüyor." ya da yedek yoksa "... Bugün kalan özetler yazılamayacak." | Model başına günde 1 |
| Zincirin tamamı yanıt veremedi | "<bölüm> hazırlanamadı: <rol> ve yedekleri yanıt vermedi (<kısa neden>). Ayrıntı için /durum." | Günde 1 |
| Hiçbir model yanıt vermedi, ham bülten gitti | "Bugün dil modeline ulaşamadım (<neden>), bülten özetsiz gitti. /bulten ile yeniden deneyebilirsin." | Günde 1 |
| Model anahtarı geçersiz ya da yetkisiz | "<sağlayıcı> anahtarı kabul edilmedi. .env dosyasındaki <AD> değerini denetle." | Günde 1 |
| Son 7 günün 3'ünde kota doldu | "Son 7 günün <n>'inde ücretsiz kota doldu (<modeller>). Ücretli plana geçersen bu kullanım liste fiyatıyla ayda yaklaşık <tutar> TL eder (bütçe 300 TL). Ayrıntı için /maliyet." | Haftada 1 |
| Akşam hatırlatması (açıksa) | "Bugünün 3 haberinden 2'si seni bekliyor." | Günde en çok 1 |
| Deneme süresi kendiliğinden sonuçlandı | "<kaynak> kalıcı kaynaklara eklendi." ya da "duraklatıldı" | Olay başına 1 |
| Süreç ilk kez eşleşti | Karşılama ve ilk bültenin ne zaman geleceği | 1 |

Bunların dışında bildirim gönderilmez.
