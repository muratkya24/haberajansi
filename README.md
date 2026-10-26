# haberajansi

Teknoloji ve yazılım dünyasını takip eden, yapay zekâ mühendisliğinde de kendini geliştiren tek bir kişi için çalışan kişisel bir Telegram botu. Dünyada önemli olan teknoloji haberlerini getirir: yapay zekâ, yazılım, güvenlik açıkları, donanım ve teknoloji şirketlerinin iş ve piyasa haberleri. Kaynakları senin yerine gezer, aynı haberi yazanları birleştirir, sana göre sıralar, Türkçe özetler ve her sabah tek bir bültenle getirir. Haftada bir de rapor gönderir: haftanın 10 haberi, okuma karnen, yeni kaynak önerileri, modellerdeki değişiklikler, yükselen depolar ve gelecek haftanın öğrenme yolu.

Temel ilke: hiçbir şey gizlenmez, yalnızca sıralanır. Etiket, oy ve kademe bir haberi öne ya da arkaya taşır, listeden düşürmez. Taranan her haber "Tümünü göster" ile açılır.

Uygulama senin Mac'inde çalışır. Veri tek bir dosyada, `data/haberajansi.db` içinde durur. Varsayılan kurulumun maliyeti 0 TL'dir (ücretsiz kaynaklar, Gemini ücretsiz katmanı).

## İçindekiler

1. [Kurulum](#1-kurulum)
2. [Telegram botu ve model anahtarı](#2-telegram-botu-ve-model-anahtarı)
3. [Eşleştirme ve ilk çalıştırma](#3-eşleştirme-ve-ilk-çalıştırma)
4. [Arka planda çalıştırma](#4-arka-planda-çalıştırma)
5. [Günlük kullanım: Telegram komutları](#5-günlük-kullanım-telegram-komutları)
6. [Komut satırı](#6-komut-satırı)
7. [Ayar dosyaları](#7-ayar-dosyaları)
8. [Model değiştirme](#8-model-değiştirme)
9. [Maliyet](#9-maliyet)
10. [Veri ve yedek](#10-veri-ve-yedek)
11. [Sorun giderme](#11-sorun-giderme)
12. [Kaldırma](#12-kaldırma)

## 1. Kurulum

Gerekenler: macOS, Python 3.14 ve `uv`. Bütün komutlar proje klasöründe çalıştırılır.

```bash
uv sync
```

Gizli değerler `.env` dosyasında durur. Dosya yoksa örneğinden oluştur:

```bash
cp .env.example .env
```

Anahtar olmadan da deneyebilirsin. Bu komut gerçek kaynakları çeker, sahte modelle işler, Telegram'a göndermez ve önizlemeyi `out/` klasörüne yazar:

```bash
uv run haberajansi bulten --kuru --sahte-model
```

## 2. Telegram botu ve model anahtarı

Bu iki adımı yalnızca sen yapabilirsin. Belirteci ve anahtarı kimseyle paylaşma, sohbete yapıştırma; yalnızca `.env` dosyasına yaz.

**Telegram botu**

1. Telegram'da `@BotFather` hesabını aç (adının yanında doğrulama işareti olan).
2. `/newbot` yaz, bota bir ad ve sonu `bot` ile biten bir kullanıcı adı ver.
3. BotFather'ın verdiği belirteci `.env` dosyasındaki `TELEGRAM_BOT_TOKEN=` satırının sonuna yapıştır.

**Gemini API anahtarı**

1. Tarayıcıda Google AI Studio'yu aç (`aistudio.google.com`) ve Google hesabınla gir.
2. "Get API key" bölümünden yeni bir anahtar oluştur.
3. Anahtarı `.env` dosyasındaki `GEMINI_API_KEY=` satırının sonuna yapıştır.

Ücretsiz katman için ödeme bilgisi gerekmez. Ücretsiz katmanda gönderilen metinler Google'ın ürünlerini geliştirmek için kullanılabilir; uygulama oraya herkese açık haber metinlerini, profil metnini ve sorduğun soruları gönderir.

İsteğe bağlı: `ARTIFICIAL_ANALYSIS_API_KEY=` satırını doldurursan haftalık rapordaki model durumu bölümüne zekâ endeksi sıralaması eklenir. Boş bırakırsan bu bölüm sessizce atlanır.

## 3. Eşleştirme ve ilk çalıştırma

Bot yalnızca sahibine yanıt verir. Sahibi eşleştirmek için:

```bash
uv run haberajansi eslestir
```

Komut beklerken Telegram'da kendi botunu aç ve `/start` yaz. Komut eşleştiğini söyleyip çıkar. Yanlış hesapla eşleştiysen:

```bash
uv run haberajansi eslestir --sifirla
```

Kurulumu denetle. Bütün satırlar "tamam" olmalı; eksik olanın yanında ne yapman gerektiği yazar:

```bash
uv run haberajansi doktor
```

Gerçek modelle ama Telegram'a göndermeden bir önizleme almak istersen:

```bash
uv run haberajansi bulten --kuru
```

Botu başlat. Süreç ön planda çalışır, durdurmak için Ctrl+C:

```bash
uv run haberajansi calistir
```

Telegram'da `/bulten` yazınca ilk bülten hazırlanır. Birkaç dakika sürer (Reddit kaynakları 65 saniye arayla çekilir). Sonraki günlerde bülten her sabah 08:00'de, haftalık rapor pazar 10:00'da kendiliğinden gelir. Mac o saatte uykudaysa uyanınca ilk dakikada hazırlanır.

## 4. Arka planda çalıştırma

Süreç Mac'te oturum açılınca kendiliğinden başlasın istersen:

```bash
scripts/install_launchd.sh
```

Betik `~/Library/LaunchAgents/com.haberajansi.bot.plist` dosyasını yazar ve görevi yükler. Süreç kapanırsa yeniden başlar, çıktısını `logs/launchd.log` dosyasına yazar. Durdurmak ve kaldırmak için:

```bash
scripts/uninstall_launchd.sh
```

Bilmen gerekenler:

- Mac uyurken süreç de durur. Uyanınca kaçan bülten hazırlanır. Uyku ayarlarına uygulama dokunmaz.
- Bülten hazırlanırken Mac'in boşta uykuya geçmesi engellenir. Kapağı kapatırsan yine uyur, açınca kaldığı yerden sürer.
- Süreç arka planda çalışırken `uv run haberajansi calistir` ikinci kez başlatılamaz, "zaten çalışıyor" der.
- Ayar dosyasını değiştirdikten sonra süreci yeniden başlat: `launchctl kickstart -k gui/$(id -u)/com.haberajansi.bot`

## 5. Günlük kullanım: Telegram komutları

Bültendeki her "mutlaka oku" mesajının altında Aç, Tartışma, Okudum, 👍 ve 👎 düğmeleri vardır. Düğmeler aç-kapa çalışır, ikinci basış geri alır. Oylar haberleri gizlemez, benzer haberlerin sırasını değiştirir.

Bir bülten mesajına yanıt yazarsan o haber hakkında soru sormuş olursun. Yanıt olmayan düz metin arşive sorulmuş soru sayılır.

| Komut | Ne yapar |
|---|---|
| `/start` | Karşılama ve kısa özet |
| `/yardim` | Komut listesi |
| `/bugun` | Bugünün durumu: bülten, okunanlar, video, görev, seri |
| `/bulten` | Bülteni şimdi hazırlar. Bugün gönderildiyse yeniden göndermeyi sorar |
| `/hafta` | Haftalık raporu şimdi hazırlar |
| `/etiket` | Odak etiketleri. `/etiket rag` tek etiketi açar ya da kapatır |
| `/kaynaklar` | Kaynak listesi: ana kaynaklar ve yeni çıkanlar |
| `/kaynak_ekle <adres>` | Site, akış, YouTube kanalı, Reddit topluluğu ya da GitHub deposu ekler (21 gün deneme) |
| `/ogren` | Güncel öğrenme yolu ve adım durumu |
| `/modeller` | Son model durumu: yeni modeller, fiyat değişiklikleri |
| `/ara <kelime>` | Arşivde arama, model kullanmaz |
| `/sor <soru>` | Arşivden yanıt, kaynak numaralarıyla (günde en çok 20 soru) |
| `/profil` | Profili gösterir. `/profil <metin>` değiştirir |
| `/saat 08:30` | Bülten saatini değiştirir. `/saat hafta pazar 10:00` haftalık raporun gününü ve saatini değiştirir |
| `/hatirlatma 20:30` | Akşam hatırlatmasını açar. `/hatirlatma kapat` kapatır |
| `/dur`, `/devam` | Otomatik bültenleri duraklatır, sürdürür |
| `/durum` | Son çalıştırma, modeller, son 7 günün model sağlığı, bozuk kaynaklar |
| `/maliyet` | Bu ayın model kullanımı, günün sınırları, ücretli plana geçilirse tahmini aylık TL |

Bot bülten dışında yalnızca şu durumlarda kendiliğinden yazar: bülten üç kez hazırlanamadıysa, bir modelin günlük kotası dolduysa, hiçbir model yanıt vermediyse, anahtar kabul edilmediyse, aylık bütçenin yüzde 80'i aşıldıysa ve (açtıysan) akşam hatırlatması için.

## 6. Komut satırı

| Komut | Ne yapar |
|---|---|
| `uv run haberajansi calistir` | Botu ve zamanlayıcıyı başlatır. `--sahte-telegram` ve `--sahte-model` ile anahtarsız denenir |
| `uv run haberajansi bulten` | Günlük bülteni şimdi hazırlar ve gönderir. `--kuru` göndermez, önizleme yazar |
| `uv run haberajansi haftalik` | Haftalık raporu şimdi hazırlar. `--kuru` ve `--sahte-model` aynı anlamda |
| `uv run haberajansi eslestir` | Telegram sohbetini sahibi olarak eşleştirir |
| `uv run haberajansi doktor` | Kurulumu denetler: ayarlar, veritabanı, kaynaklar, anahtarlar, modeller, Telegram, süreç, veri, zamanlama |
| `uv run haberajansi durum` | Son bültenin ve son haftalık raporun özeti |
| `uv run haberajansi kaynaklar kontrol` | Günlük kaynakları kaydetmeden çeker ve durum tablosu basar |
| `uv run haberajansi kaynaklar liste` | Kayıtlı kaynakları listeler |
| `uv run haberajansi kaynaklar disa-aktar` | Telegram'dan eklenen kaynakları YAML olarak yazar |
| `uv run haberajansi model-karsilastir` | Aynı haberleri farklı rollerin modellerine özetletir, raporu `out/` altına yazar |
| `uv run haberajansi yedekle` | Veritabanını şimdi yedekler |
| `uv run haberajansi db goc` | Veritabanı şemasını günceller (her komut bunu zaten yapar) |
| `uv run haberajansi db fts-yenile` | Arama dizinini baştan kurar |

Süreç çalışırken `bulten` ve `haftalik` komutları (kuru olmayan) çalışmaz; aynı işi Telegram'dan `/bulten` ve `/hafta` ile yaparsın.

## 7. Ayar dosyaları

Hepsi `config/` klasöründe. Değişiklik sürecin yeniden başlatılmasıyla geçerli olur.

| Dosya | İçerik |
|---|---|
| `config/settings.yaml` | Bülten saati ve boyutu, puan katsayıları, çekme sınırları, keşif ve soru ayarları |
| `config/sources.yaml` | Kaynak listesi. Telegram'dan eklenen kaynaklar yalnızca veritabanında yaşar |
| `config/models.yaml` | Sağlayıcılar, roller, görevlerin rolleri, yedek zinciri, günlük ve aylık sınırlar |
| `config/tags.yaml` | Etiket sözlüğü. Model yalnızca bu sözlükten etiket seçer |
| `config/profile.md` | Profilin: özetlerdeki "neden önemli" satırı buna göre yazılır. `/profil` ile de değişir |
| `prompts/` | Modele verilen istemler. `prompts/_abarti.txt` abartı sözcükleri listesidir |

Bülten saati, haftalık raporun günü, hatırlatma, odak etiketleri ve profil Telegram'dan değiştirilebilir; Telegram'dan verilen değer dosyadakinin önüne geçer.

## 8. Model değiştirme

Kod hangi modelin çalıştığını bilmez. `config/models.yaml` içinde her rol bir sağlayıcı ve model adıdır; her görev bir role bağlıdır.

- `hizli`: değerlendirme, kümeleme gibi çok sayıda küçük iş.
- `kaliteli`: özetler, topluluk özeti, görev, video, öğrenme yolu, sorular.
- `yedek` ve `yedek-ucuz`: bir rol yanıt veremezse sırayla denenir.

Bir rolün modelini değiştirmek için o rolün `model` satırını (başka sağlayıcıysa `provider` satırını da) değiştir, anahtarını `.env` dosyasına koy ve denetle:

```bash
uv run haberajansi doktor
```

Hangi modelin Türkçe özeti daha iyi yazdığını görmek için aynı haberleri birkaç role özetlet. Rapor `out/` klasörüne Markdown olarak yazılır: yan yana çıktılar, token sayıları ve liste fiyatıyla maliyet.

```bash
uv run haberajansi model-karsilastir --roller kaliteli,hizli,yedek --adet 10
```

## 9. Maliyet

- Hedef ayda 0 TL: kaynaklar ücretsiz, varsayılan modeller Gemini ücretsiz katmanında.
- Uygulama kendi günlük sınırlarını tutar (`config/models.yaml` içinde `limits`). Sınıra yaklaşınca önce isteğe bağlı işleri (göz at iyileştirmesi, topluluk özeti, görev, video), sınır dolunca özetleri bırakır ve bunu bülten başlığında söyler.
- Ücretsiz kota dolarsa işler yedek modelle sürer ve Telegram'a tek bir bilgi mesajı gelir. Son 7 günün 3'ünde kota dolduysa bot ücretli plana geçmeyi düşünmeni önerir ve tahmini aylık tutarı yazar. Kararı sen verirsin; uygulama plan değiştirmez, ödeme başlatmaz.
- Ücretli plana geçersen ilgili rolde `free_tier: false` yap. Aylık 300 TL sınırı (`monthly_budget_tl`) kodda uygulanır: sınır dolunca ücretli rol çağrılmaz.
- `/maliyet` o ayın kullanımını, liste fiyatıyla karşılığını ve günün sınır durumunu gösterir.

## 10. Veri ve yedek

| Ne | Nerede |
|---|---|
| Veritabanı | `data/haberajansi.db` |
| Yedekler | `data/backups/` (günde bir, son 7 kopya) |
| Günlükler | `logs/haberajansi.log` (döner: 5 dosya, her biri 2 MB) |
| Önizlemeler ve raporlar | `out/` |

Süreç çalışırken her gün bir yedek alınır. Elle yedek almak için:

```bash
uv run haberajansi yedekle
```

Yedekten dönmek için süreci durdur, `data/backups/` içindeki dosyayı `data/haberajansi.db` adıyla kopyala ve süreci yeniden başlat. Telegram'dan eklediğin kaynakları ayrıca saklamak istersen:

```bash
uv run haberajansi kaynaklar disa-aktar > out/eklenen-kaynaklar.yaml
```

## 11. Sorun giderme

İlk bakılacak yer:

```bash
uv run haberajansi doktor
```

| Belirti | Ne yapmalı |
|---|---|
| Bülten gelmedi | Süreç çalışıyor mu? `uv run haberajansi durum` son çalıştırmayı gösterir. Telegram'da `/durum` ve `/bulten` |
| "Otomatik bülten duraklatılmış" | Telegram'da `/devam` |
| Bülten özetsiz geldi ("ham bülten") | Model yanıt vermedi. `doktor` çıktısındaki "Modeller" bölümüne bak: anahtar eksik, kota dolu ya da sunucu yoğun olabilir |
| "günlük kotası doldu" mesajı | Bugün kalan işler yedek modelle sürer. Sık oluyorsa `/maliyet` çıktısındaki tahmine bak |
| Doktor "geçici hata (503)" diyor | Sağlayıcı yoğun. Birkaç dakika sonra yeniden dene; bülten sırasında uygulama kendisi yedek modele geçer |
| Doktor "Telegram'a ulaşılamadı" diyor | İnternet bağlantısını ve `api.telegram.org` adresine erişimi denetle |
| Bot yanıt vermiyor | Yalnızca eşleşen hesaba yanıt verir. `uv run haberajansi eslestir --sifirla` ile yeniden eşleştir |
| "zaten çalışıyor" | Süreç arka planda açık. Durdurmak için `scripts/uninstall_launchd.sh` ya da çalışan terminalde Ctrl+C |
| Bir kaynak sürekli hata veriyor | `uv run haberajansi kaynaklar kontrol` durumunu gösterir. 7 gün bozuk kalan kaynak haftalık raporda Duraklat düğmesiyle sorulur |
| Arama sonuç vermiyor | Arşive yalnızca Telegram'a gönderilmiş bültenlerin haberleri girer. Dizini yeniden kurmak için `uv run haberajansi db fts-yenile` |
| Ayar dosyasında hata | Komut hangi dosyada hangi alanın yanlış olduğunu Türkçe yazar. Düzelt ve yeniden dene |

Ayrıntı için `logs/haberajansi.log` dosyasına bak. Günlükte anahtar, belirteç ve mesaj gövdesi bulunmaz.

## 12. Kaldırma

```bash
scripts/uninstall_launchd.sh
```

Ardından proje klasörünü silmen yeter; uygulama klasörün dışına başka dosya yazmaz. Verini saklamak istersen önce `data/` klasörünü yedekle. Telegram botunu BotFather'da `/deletebot` ile, Gemini anahtarını AI Studio'dan silebilirsin.

## Geliştirme

```bash
uv run pytest
```

Testler ağa çıkmaz ve bir dakikanın altında biter. Planın tamamı `PLAN.md`, ilerleme `ILERLEME.md`, ayrıntılı tasarım `docs/` klasöründedir.
