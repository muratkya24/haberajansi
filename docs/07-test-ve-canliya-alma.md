# 07 · Test ve canlıya alma

## 1. Test yaklaşımı

Kullanıcı Telegram botunu ve API anahtarını uygulama bittikten sonra açacak. Bu yüzden 0 ile 14 arasındaki bütün aşamalar anahtarsız geliştirilir ve denenir.

| Katman | Nasıl denenir | Anahtar gerekir mi |
|---|---|---|
| Kaynak çekme | Kayıtlı yanıtlarla birim testleri ve gerçek kaynaklara canlı deneme | Hayır |
| Model katmanı | Sahte sağlayıcı, SDK istemcisi taklit edilerek adaptör testleri | Hayır |
| Günlük ve haftalık hat | Sahte model ve sahte Messenger ile | Hayır |
| Telegram bağlantısı | Sahte Messenger ile işleyiciler, sahte Bot API sunucusuyla PTB | Hayır |
| Uçtan uca | Gerçek kaynaklar, sahte model, önizleme dosyası | Hayır |
| Gerçek model kalitesi | `doktor`, `model-karsilastir`, gerçek bülten | Evet, Aşama 15 |
| Gerçek Telegram | Gerçek bot | Evet, Aşama 15 |

Kurallar:

- `uv run pytest` ağa çıkmaz ve bir dakikanın altında biter.
- Ağ gerektiren testler `@pytest.mark.live`, sahte sunuculu uçtan uca testler `@pytest.mark.e2e` taşır. `live` varsayılan çalıştırmada atlanır.
- Her test kendi geçici proje kökünde ve geçici veritabanında çalışır. Gerçek `data/` klasörüne dokunmaz.
- Zaman ve bekleme her zaman sahte saatle denetlenir. Hiçbir test gerçekten beklemez.
- Bir hata düzeltildiğinde önce onu yakalayan test yazılır.

## 2. Sahte servisler

### 2.1 Sahte model

`llm/providers/fake.py`. Ayrıntı `docs/04` bölüm 4.1'de. Komut satırında `--sahte-model` bayrağı ya da `HABERAJANSI_FAKE_LLM=1` ile bütün roller buna yönlenir. Ürettiği Türkçe metinler "[sahte]" önekiyle başlar, böylece gerçek çıktıyla karışmaz.

### 2.2 Sahte Messenger

`bot/messenger.py` içinde `FakeMessenger`. Gönderilen ve düzenlenen her mesajı listede tutar, sırayla mesaj kimliği verir, istenirse belirli bir gönderimde hata fırlatır. Testler düğme basışını ve komutu doğrudan işleyici işlevlerini çağırarak benzetir.

### 2.3 Sahte Bot API sunucusu

`tests/fake_botapi.py`. Standart kütüphaneyle yazılmış küçük bir HTTP sunucusu. PTB'nin gerçekten doğru çağrıları yaptığını anahtarsız görmek için vardır. Desteklediği yöntemler: `getMe`, `getUpdates`, `sendMessage`, `editMessageText`, `editMessageReplyMarkup`, `answerCallbackQuery`, `setMyCommands`, `deleteWebhook`. Test, sıraya güncellemeler koyar ve sunucunun aldığı çağrıları denetler.

### 2.4 Sahte saat ve bekleme

`timeutil.now()` ve bekleme sarmalayıcısı testlerde değiştirilir. "Saati 9 saat ileri al" uykuyu benzetir. Beklemeler gerçekleşmez, süreleri listeye yazılır.

### 2.5 Sahte HTTP

`httpx.MockTransport` ile. Çekiciler ve akış bulma bu taşıyıcıyla denenir.

## 3. Kayıtlar

`tests/fixtures/` altında gerçek yanıtlardan alınmış örnekler durur. `tests/fixtures/record.py` bunları yeniden çeker.

| Kayıt | Adım |
|---|---|
| Sekiz RSS ve Atom akışı | 2.3 |
| Bir Reddit günlük akışı ve bir yorum akışı | 2.4, 8.1 |
| Hacker News arama yanıtı ve bir yorum ağacı | 2.5, 8.1 |
| Bir YouTube kanal akışı ve bir altyazı | 2.6, 9.1 |
| Anthropic site haritası ve iki sayfa | 2.7 |
| Hugging Face makaleler yanıtı | 2.8 |
| The Rundown AI ve TLDR AI birer sayı sayfası | 4.2 |
| Altı yazı sayfası (tam, kısa, bozuk) | 4.6 |
| OpenRouter model listesi | 10.4 |
| GitHub Trending sayfası | 10.5 |
| Akışı olan ve olmayan birer ana sayfa | 11.2 |
| Şablon çıktıları | 5.2 |

Kayıtlar herkese açık içeriktir. Büyük dosyalar ilk 200 KB ile sınırlanır. İçlerinde anahtar ya da kişisel veri bulunmaz.

## 4. Kuru çalıştırma

```bash
uv run haberajansi bulten --kuru --sahte-model
```

Gerçek kaynakları çeker, sahte modelle işler, Telegram'a göndermez, `out/bulten-YYYY-AA-GG.html` yazar. Gerçek anahtar geldikten sonra `--sahte-model` olmadan çalıştırılırsa gerçek modelle ama yine Telegram'a göndermeden önizleme üretir. Bu, ilk gerçek bültenden önce çıktıyı görmenin yoludur.

```bash
uv run haberajansi haftalik --kuru --sahte-model
```

Aynısı haftalık rapor için. Kuru çalıştırmalar gerçek bülteni engellemez ve haberleri "gönderildi" diye işaretlemez.

## 5. Canlıya alma: kullanıcının yapacakları

Bu adımları kullanıcı yapar. Uygulayan oturum yalnızca anlatır ve sonucu `doktor` ile denetler. Arayüzler zamanla değişir, adımlar birebir tutmayabilir.

### 5.1 Telegram botu

1. Telegram'da `@BotFather` hesabını aç (adının yanında doğrulama işareti olan).
2. `/newbot` yaz.
3. Bot için bir ad gir (örnek: "Haber Ajansım").
4. Bot için bir kullanıcı adı gir. Sonu `bot` ile bitmeli ve başkası almamış olmalı.
5. BotFather uzun bir belirteç verir. Bunu kimseyle paylaşma ve sohbete yapıştırma.
6. Proje klasöründeki `.env` dosyasını aç, `TELEGRAM_BOT_TOKEN=` satırının sonuna belirteci yapıştır, kaydet.

### 5.2 Gemini API anahtarı

1. Tarayıcıda Google AI Studio'yu aç (`aistudio.google.com`) ve Google hesabınla gir.
2. "Get API key" bölümünden yeni bir anahtar oluştur.
3. Anahtarı `.env` dosyasında `GEMINI_API_KEY=` satırının sonuna yapıştır, kaydet.
4. Ücretsiz katman için ödeme bilgisi girmen gerekmez. Ücretsiz katmanda gönderilen metinler Google'ın ürünlerini geliştirmek için kullanılabilir. Uygulama oraya herkese açık haber metinlerini, profil metnini ve sorduğun soruları gönderir.
5. AI Studio'daki sınırlar sayfasında modellerin dakikalık ve günlük istek sınırlarını bul ve uygulayan oturuma söyle.

Başka bir sağlayıcı kullanılacaksa ilgili anahtar `.env` dosyasındaki kendi satırına konur ve `config/models.yaml` içinde rolün `provider` ve `model` değerleri değiştirilir.

### 5.3 Eşleştirme

```bash
uv run haberajansi eslestir
```

Komut beklerken Telegram'da kendi botunu aç ve `/start` yaz. Komut "Eşleşti" deyip çıkar.

### 5.4 İlk çalıştırma

```bash
uv run haberajansi doktor
```

Bütün satırlar "tamam" olmalı.

```bash
uv run haberajansi calistir
```

Süreç ön planda çalışır. Telegram'da `/bulten` yaz. İlk bülten birkaç dakika sürer.

## 6. Arka planda çalıştırma (launchd)

Kullanıcı isterse süreç Mac'te oturum açılınca kendiliğinden başlar. Kurulum yalnızca kullanıcı açıkça isteyince yapılır (adım 15.5).

```bash
scripts/install_launchd.sh
```

Betik `scripts/com.haberajansi.bot.plist.template` dosyasındaki yolları doldurur, sonucu `~/Library/LaunchAgents/com.haberajansi.bot.plist` olarak yazar ve görevi yükler. Görev: oturum açılınca başlar, süreç kapanırsa yeniden başlatır, proje klasöründe çalışır, çıktısını `logs/launchd.log` dosyasına yazar.

```bash
scripts/uninstall_launchd.sh
```

Görevi durdurur ve dosyayı siler. Veriye dokunmaz.

Bilinmesi gerekenler:

- Mac uyurken süreç de durur. Uyanınca kaçan bülten hazırlanır. Uyku ayarlarını değiştirmek kullanıcının tercihidir, uygulama dokunmaz.
- Bülten hazırlanırken Mac'in boşta uykuya geçmesi engellenir. Kapak kapatılırsa yine uyur ve açılınca kaldığı yerden sürer.
- Süreç arka planda çalışırken `uv run haberajansi calistir` ikinci kez başlatılamaz, "zaten çalışıyor" der.
- Ayar dosyası değişince sürecin yeniden başlatılması gerekir: `launchctl kickstart -k gui/$(id -u)/com.haberajansi.bot`.

## 7. Kabul listesi

Her madde `ILERLEME.md` içindeki "Kabul listesi" bölümünde işaretlenir. (A) anahtarsız denenir, (C) canlıda kullanıcıyla denenir.

**Kaynaklar ve birleştirme**
- (A) `kaynaklar kontrol` günlük kaynakların en az 42'sinde "tamam" gösteriyor.
- (A) Arka arkaya iki kuru çalıştırmada ikinci çalıştırma aynı maddeleri yeniden eklemiyor.
- (A) Önizlemede aynı haberi yazan kaynaklar tek satırda ve kaynak sayısıyla görünüyor.
- (A) Bülten sayıları "Bültenler" grubunda, içlerindeki haberler ayrı satırlarda.

**Sıralama ve ilke**
- (A) Üst kademelerde, odakta, videoda ve araçlarda gösterilenler ile "Tümünü göster" ve "Konu dışı" listelerinin toplamı taranan haber sayısına eşit.
- (A) Odak etiketi açılınca o etiketli haberler yükseliyor, liste uzunluğu değişmiyor.
- (A) Olumsuz oy verilen haber ve kaynak listede kalıyor.

**Bülten içeriği**
- (A) "Mutlaka oku" en çok 3, "Göz at" en çok 7 haber içeriyor.
- (A) Tam metni okunamayan haberde bunu söyleyen not var.
- (C) Gerçek modelle özetler Türkçe, ölçülü ve yazıyla tutarlı. Kullanıcı üç özeti kaynak yazıyla karşılaştırdı.
- (C) "Topluluk" satırı tartışması olan haberde çıkıyor ve yorumlarla tutarlı.
- (C) "Günün videosu"ndaki dakika bağlantısı videoyu ilgili yerden açıyor.
- (C) "Bunu dene" görevindeki komutlar haber metninde geçiyor.

**Telegram**
- (A) Sahte Bot API sunucusuyla PTB testi geçiyor.
- (C) Bülten mesajları doğru sırada ve biçimde geliyor, bağlantı önizlemesi yok.
- (C) Okundu ve oy düğmeleri durumu değiştiriyor, ikinci basış geri alıyor.
- (C) "Tümünü göster" sayfaları geziliyor.
- (C) Bir habere yanıt yazınca o haberle ilgili yanıt geliyor.
- (C) `/ara` ve `/sor` çalışıyor, kaynak bağlantıları doğru.
- (C) Başka bir Telegram hesabından yazılan mesaj yanıtsız kalıyor.

**Zamanlama**
- (A) Sahte saat testleri: saatinde çalışma, uykudan sonra yakalama, aynı gün tekrar etmeme.
- (C) Mac kapağı kapatılıp bülten saatinden sonra açıldığında bülten birkaç dakika içinde geliyor.
- (C) Bülten hazırlanırken süreç durdurulup yeniden başlatıldığında kaldığı yerden sürüyor ve mesajlar iki kez gelmiyor.

**Haftalık rapor**
- (A) Kuru haftalık rapor bütün bölümleri üretiyor ya da neden boş olduğunu söylüyor.
- (A) Karne sayıları olay kayıtlarıyla tutarlı.
- (A) Model durumu iki kopya arasındaki farkı doğru gösteriyor.
- (C) İlk gerçek haftalık rapor geldi. Kaynak önerisi için veri yetersizse bunu söylüyor.
- (C) Önerilen bir kaynak "Ekle" ile deneme durumuna geçiyor ve sonraki bültende haberleri görünüyor.

**Maliyet ve dayanıklılık**
- (A) Günlük sınır dolunca model çağrısı yapılmıyor ve bülten kısa kipte çıkıyor.
- (A) Model anahtarı yokken ham bülten üretiliyor.
- (A) Günlük kota dolunca ve zincirin tamamı düşünce kullanıcıya tek uyarı mesajı gidiyor; yedeğe düşme yalnızca bülten başlığında yazıyor.
- (C) `/durum` son 7 günün model sağlığını gösteriyor; ilk haftada kota dolan gün olduysa uyarı mesajı geldi.
- (C) `/maliyet` gerçek kullanımı gösteriyor. İlk haftanın günlük ortalaması `PLAN.md` bölüm 8'deki tahminle karşılaştırıldı ve sonuç günlüğe yazıldı.
- (C) `doktor` bütün satırlarda "tamam" gösteriyor.
- (A) Günlük dosyalarında ve `git log -p` çıktısında anahtar ya da belirteç yok.
