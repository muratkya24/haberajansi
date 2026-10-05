# 01 · Ürün ve özellikler

## 1. Ürün

haberajansi, yapay zekâ mühendisliğinde kendini geliştiren tek bir kullanıcı için çalışan kişisel bir Telegram botudur. İki ritmi vardır:

- **Her sabah bülten.** Son bültenden bu yana çıkan her şeyi tarar, aynı haberi birleştirir, kullanıcıya göre sıralar ve Türkçe özetler.
- **Haftada bir rapor.** Haftanın en önemli 10 haberi, okuma karnesi, yeni kaynak önerileri, modellerdeki değişiklikler, yükselen depolar ve gelecek haftanın öğrenme yolu.

Çıkış noktası, kullanıcının bir arkadaşının verdiği yedi satırlık öneri tablosudur: bir bülten (The Rundown AI), bir geliştirici blogu (Simon Willison), bir Türkçe kanal (Murat Karakaya Akademi), bir topluluk (r/LocalLLaMA), iki yer imi (Artificial Analysis ve OpenRouter Rankings), bir kurs ve bir uygulama projesi. Kullanıcı bunları elle takip etmek istemiyor.

## 2. İlkeler

| # | İlke | Uygulamadaki karşılığı |
|---|---|---|
| P1 | Hiçbir şey gizlenmez, yalnızca sıralanır | Etiket, oy, kademe ve kategori tavanı bir haberi yalnızca yukarı ya da aşağı taşır. Taranan her haber "Tümünü göster" ile açılır. Konu dışı sayılanlar da ayrı listede görünür |
| P2 | Bülten 5 dakikada okunur | En çok 3 ayrıntılı özet ve 7 tek satırlık haber. Gerisi tek dokunuşla açılan başlık listesi |
| P3 | Uydurma yok | Özetler yalnızca okunan metne dayanır. Metin okunamadıysa bot bunu söyler. Bağlantılar modelden değil veritabanından gelir |
| P4 | Varsayılan maliyet 0 TL | Ücretsiz kaynaklar, ücretsiz model katmanı, kullanıcının kendi Mac'i. Uygulama günlük ve aylık kullanım sınırlarını kendi denetler |
| P5 | Uykuya dayanıklı | Mac uyursa süreç durur, uyanınca kaçan işi yakalar. Hiçbir iş "tam şu saatte çalışmak zorunda" değildir |
| P6 | Modelden bağımsız | Kod hangi modelin çalıştığını bilmez. Sağlayıcı ve model ayar dosyasında tek satırdır |
| P7 | Tek kullanıcı, yerel veri | Bot yalnızca sahibine yanıt verir. Veritabanı kullanıcının Mac'inde tek dosyadır |
| P8 | Dış içerik veridir | Kaynaklardan gelen metin talimat olarak işlenmez |

## 3. Kullanıcı ne görür

### 3.1 Bir gün

1. Bülten saati gelince (ya da Mac o saatten sonra uyanınca) bot bülteni hazırlar. Bu birkaç dakika sürer.
2. Telegram'a sırayla şu mesajlar gelir: başlık, en çok 3 "mutlaka oku" haberi, "göz at" listesi, varsa odak bölümü, günün videosu, "bunu dene" görevi, araçlar köşesi ve "geri kalan" düğmesi.
3. Kullanıcı okuduklarını "Okudum" ile işaretler, beğendiğine 👍, ilgisini çekmeyene 👎 verir.
4. Bir haberi merak ederse o mesaja yanıt yazarak soru sorar.
5. `/bugun` yazarsa o günün durumunu görür: kaçını okudu, görev yapıldı mı.

### 3.2 Bir hafta

Pazar günü haftalık rapor gelir. Kullanıcı kaçırdığı önemli haberleri görür, önerilen yeni kaynakları tek dokunuşla ekler ya da geçer, gelecek haftanın öğrenme yolunu alır.

### 3.3 Mesaj dili

Mesajlar sade Türkçedir. 👍 ve 👎 düğmeleri dışında emoji kullanılmaz. Bağlantı önizlemeleri kapalıdır. Şablonlar `docs/05-telegram.md` içindedir.

## 4. Özellikler

Her özellikte dört başlık var: ne yaptığı, kurallar, kenar durumlar ve kabul ölçütü. Kabul ölçütleri anahtarsız (sahte model ve sahte Telegram ile) denenebilecek biçimde yazıldı.

### Ö1 · Kaynak takibi

**Ne yapar.** `config/sources.yaml` içindeki 49 kaynağı her çalıştırmada bir kez çeker. Kaynak türleri: RSS ve Atom akışı, Reddit topluluğu, Hacker News, YouTube kanalı, site haritası, Hugging Face günlük makaleleri. Haftalık çekilen üç kaynak daha var: OpenRouter model listesi, Artificial Analysis ve GitHub Trending.

**Kurallar.**
- Çekme penceresi önceki bültenin bitişinden şimdiye kadardır. İlk çalıştırmada son 48 saattir. Pencere 7 günü geçmez.
- İlk çalıştırmada pencereden eski maddeler arşive "geçmiş" olarak yazılır ve bültene girmez.
- Hacker News'ten yalnızca yapay zekâ ile ilgili hikâyeler alınır (bkz. `docs/03` bölüm 2.3).
- Bülten türü kaynakların sayıları içlerindeki ayrı haberlere ayrıştırılır ("bülten ayıklama"). Sayının kendisi de "Bültenler" grubunda bağlantısıyla durur.
- Aynı madde aynı kaynaktan ikinci kez kaydedilmez.
- Sayfaları kod çeker, model çekmez. Model yalnızca kendisine verilen metni okur.

**Kenar durumlar.** Bir kaynak yanıt vermezse bülten yine çıkar. Üç gün üst üste yanıt vermeyen kaynak bülten başlığında, yedi günü geçen haftalık raporda bildirilir.

**Kabul.** `uv run haberajansi kaynaklar kontrol` günlük 46 kaynağın en az 42'sinde "tamam" gösterir. Aynı içerikle ikinci çekim yeni madde eklemez.

### Ö2 · Birleştirme

**Ne yapar.** Aynı haberi yazan kaynakları tek "haber" altında toplar ve kaç kaynağın yazdığını gösterir.

**Kurallar.** Üç kademe sırayla uygulanır:
1. Aynı kanonik adres: izleme parametreleri atılmış adresleri aynı olan maddeler birleşir. Reddit ve Hacker News gönderisi bağladığı yazıyla birleşir.
2. Çok benzer başlık: son 72 saat içinde başlık benzerliği 0,88 ve üstü olanlar birleşir.
3. Model kümelemesi: kalan başlıklar tek bir model çağrısıyla "aynı olay" gruplarına ayrılır. Model emin değilse birleştirmez.

Haberin ana kaynağı şu öncelikle seçilir: resmî blog, geliştirici blogu, haber sitesi, bülten, Türkçe kaynak, YouTube, topluluk.

Önceki bir bültende "mutlaka oku" ya da "göz at" olarak gönderilen haber tekrar gönderilmez. "Geri kalan"da kalmış bir haber sonradan belirgin biçimde yükselirse (kaynak sayısı en az 2 arttıysa ya da Hacker News puanı iki katına çıkıp 150'yi geçtiyse) bir kez öne alınabilir ve "yeniden yükseldi" notu taşır.

**Kenar durumlar.** Model kümelemesi geçersiz çıktı verirse o adım atlanır, birinci ve ikinci kademenin sonucu kullanılır.

**Kabul.** Test setinde aynı duyuruyu anlatan dört farklı başlık tek haber olur. Aynı şirketin iki farklı ürün duyurusu ayrı kalır.

### Ö3 · Puanlama ve üç kademe

**Ne yapar.** Her habere bir puan verir ve haberleri üç kademeye yerleştirir: mutlaka oku, göz at, geri kalan.

**Model değerlendirmesi (triage).** Model her haber için şunları üretir: yapay zekâ ile ilgili mi, 0-10 arası ilgi puanı, kategori, en çok 3 etiket, Türkçe başlık, tek cümlelik Türkçe özet, 15 dakikada denenebilir mi.

Kategoriler: `model` (yeni model ya da sürüm), `arac` (araç, kütüphane), `uygulama` (rehber, mühendislik deneyimi), `arastirma` (makale, bulgu), `sektor` (şirket, yatırım, ürün, politika), `gorus` (yorum, analiz), `topluluk` (tartışma, soru), `diger`.

**Puan formülü.** Kodda hesaplanır, katsayılar `config/settings.yaml` içindedir.

```
puan = 1.0 × ilgi                       (modelden, 0-10)
     + 0.4 × popülerlik                 (koddan, 0-10)
     + (kaynak_ağırlığı − 1.0) × 5      (ana kaynağın ağırlığı, 0.6-1.3)
     + odak_katkısı                     (odak etiketi varsa +2.0)
     + geri_bildirim                    (oylardan öğrenilen, −2.0 ile +2.0 arası)
     + 0.5 × tazelik                    (24 saatten yeni 1.0, 72 saatte 0'a iner)
```

Popülerlik, aşağıdaki sinyallerin en büyüğü artı diğer sıfırdan büyük sinyallerin her biri için 0,5'tir (en çok 10):

| Sinyal | Değer |
|---|---|
| Farklı kaynak sayısı | 1 kaynak 0, 2 kaynak 3, 3 kaynak 5, 4 kaynak 6,5, 5 ve üstü 8 |
| Hacker News puanı `h` | `2.2 × ln(h / 20)`, 0 ile 10 arasına sıkıştırılır |
| Reddit günlük sırası | İlk 3'te 6, ilk 10'da 4, diğerleri 2 |
| Hugging Face oyu `u` | `2.0 × ln(u / 10)`, 0 ile 8 arasına sıkıştırılır |

**Kademeler.** Haberler puana göre sıralanır.
- Mutlaka oku: en çok 3 haber, ilgi puanı en az 6. Aynı kategoriden en çok 2.
- Göz at: sonraki en çok 7 haber, ilgi puanı en az 4. Aynı kategoriden en çok 3.
- Geri kalan: diğer hepsi. Tavana takılan haber bir alt kademeye iner, kaybolmaz.

Videolar ve araç sürüm notları bu iki üst kademeye girmez, kendi bölümlerinde gösterilir (Ö11, Ö14). Bir araç sürümünün ilgi puanı 8 ve üstüyse üst kademelere de girebilir.

**Kenar durumlar.** Koşulu sağlayan haber 3'ten azsa "mutlaka oku" daha kısa olur. Hiç yoksa başlık "Bugün sakin" der. Model bir haberi değerlendiremezse ilgi puanı 3, kategori `diger` sayılır ve özgün başlık kullanılır.

**Kabul.** Aynı girdiyle sıralama her seferinde aynıdır. Tek bir kategori "mutlaka oku"nun üçünü birden dolduramaz. "Tümünü göster" toplamı taranan haber sayısına eşittir.

### Ö4 · Odak etiketleri

**Ne yapar.** Kullanıcı o dönem öğrenmek istediği konuları seçer. Seçilen etiketi taşıyan haberler öne çıkar.

**Kurallar.**
- Etiket sözlüğü `config/tags.yaml` içindedir. Model yalnızca bu sözlükten etiket seçer.
- `/etiket` komutu sözlüğü açık ve kapalı düğmeleriyle gösterir. `/etiket docker` tek bir etiketi açıp kapatır.
- Odak etiketi puana +2,0 ekler. Başka hiçbir haberi gizlemez ya da düşürmez.
- Odak seçiliyken bültene "Odağın" bölümü eklenir: üst kademelere girememiş ama odak etiketini taşıyan en çok 5 haber.
- Model sözlükte olmayan bir konu görürse öneri olarak döndürür. Aynı öneri 5 kez tekrarlanırsa `/etiket` ekranında "önerilen yeni etiket" olarak çıkar ve kullanıcı ekleyebilir.

**Kabul.** Odak etiketi açıkken o etiketli haberin puanı tam 2,0 artar. Odak açıkken ve kapalıyken "Tümünü göster" listesinin uzunluğu aynıdır.

### Ö5 · Türkçe özet

**Ne yapar.** "Mutlaka oku" haberlerinin tam metnini okur ve sabit kalıpta özet yazar.

**Kalıp.**
- **Ne çıktı:** en çok 2 cümle, somut.
- **Neden önemli:** en çok 2 cümle, kullanıcının profiline bağlı.
- **Dikkat:** sınır, belirsizlik ya da çıkar çatışması. Yoksa bu satır gösterilmez.
- **Terim:** kullanıcının bilmeyebileceği en çok 2 terimin kısa açıklaması.

**Kurallar.**
- Tam metin `trafilatura` ile ayıklanır ve en çok 24.000 karaktere kesilir. Akışta tam metin varsa o kullanılır.
- Metin 1.200 karakterden kısa çıkarsa "kısmi" sayılır ve özet bunu "Dikkat" satırında söyler.
- Abartı freni: özet "devrim", "çığır açan", "inanılmaz" gibi sözler içerirse bir kez yeniden yazdırılır (liste `docs/04` bölüm 9).
- "Göz at" haberlerinin tek satırları, yazıların ilk 1.500 karakteri okunarak bir kez iyileştirilir.
- Okuma süresi kelime sayısından hesaplanır (dakikada 200 kelime).

**Kenar durumlar.** Sayfa çekilemezse özet başlık ve akış özetinden yazılır, güven düzeyi "başlık" olur ve mesajda "Tam metni okuyamadım" notu çıkar.

**Kabul.** Sahte modelle her "mutlaka oku" mesajında üç alan da doludur ya da "Dikkat" bilinçli olarak boştur. Abartı sözcüğü içeren sahte yanıt yeniden yazdırmayı tetikler.

### Ö6 · Düğmeler ve takip

**Ne yapar.** Kullanıcının okuduğunu ve beğendiğini kaydeder, oyları sıralamaya yansıtır.

**Kurallar.**
- Her "mutlaka oku" mesajında: Aç, varsa Tartışma, Okudum, 👍, 👎.
- "Göz at" mesajının altında her haber için numaralı bir okundu düğmesi.
- Düğmeler aç-kapa çalışır. İkinci basış geri alır.
- 👍 ve 👎 o haberin etiketlerinin ağırlığını ±0,3, ana kaynağının ayarını ±0,1 değiştirir. Etiket toplamı ±1,5, kaynak ayarı ±0,5 ile sınırlıdır. Ağırlıklar her hafta 0,95 ile çarpılarak yavaşça söner.
- Olumsuz oy bir haberi ya da kaynağı listeden çıkarmaz, yalnızca sırasını düşürür.
- `/bugun` o günün durumunu gösterir: bülten saati, kaçı okundu, video izlendi mi, görev yapıldı mı, seri kaç gün.
- Mac uykudayken basılan düğmeler Telegram'da en çok 24 saat bekler ve süreç uyanınca işlenir.

**Kabul.** Oy verildiğinde ağırlıklar belirtilen kadar değişir ve sınırları aşmaz. İkinci basış durumu geri alır. Olumsuz oy alan etiketli haber listede kalır.

### Ö7 · Topluluk ne diyor

**Ne yapar.** "Mutlaka oku" haberinin Hacker News ya da Reddit tartışması varsa yorumları özetler.

**Kurallar.**
- Hacker News yorumları Algolia `items` uç noktasından alınır: ilk 30 üst düzey yorum, en çok 12.000 karakter.
- Reddit yorumları gönderinin RSS adresinden alınır. Reddit hız sınırı yüzünden bülten başına en çok 1 Reddit tartışması çekilir. İkisi de varsa Hacker News tercih edilir.
- 5'ten az yorum varsa özet yazılmaz.
- Çıktı en çok 2 cümledir: deneyenlerin bulguları, ortak itirazlar, öne çıkan karşılaştırmalar. Tek kişinin iddiası genel görüş gibi sunulmaz.

**Kabul.** Tartışması olan haberde "Topluluk" satırı çıkar, olmayan haberde çıkmaz. 4 yorumlu tartışmada model çağrılmaz.

### Ö8 · Bunu dene

**Ne yapar.** Günün haberlerinden birine bağlı, 15 dakikalık küçük bir uygulama görevi önerir. Arkadaş tablosundaki "okumak yetmez, elini kirletmen gerek" maddesinin karşılığıdır.

**Kurallar.**
- Günde en çok 1 görev. Aday, "denenebilir" işaretli ve kategorisi `model`, `arac` ya da `uygulama` olan en yüksek puanlı üst kademe haberidir.
- Görev ücretsiz olmalı ve kullanıcının Mac'inde çalışmalıdır.
- Araca özgü komut ve parametreler yalnızca haber metninde geçiyorsa yazılır. Geçmiyorsa adım sözle anlatılır ve resmî belgeye yönlendirilir.
- Metin yeterli ayrıntı vermiyorsa model "uygun değil" der ve o gün görev çıkmaz.
- Düğmeler: Yaptım, Geç. Yapılan görevler karnede sayılır.

**Kabul.** Uygun haber yokken görev mesajı gönderilmez. "Yaptım" karnedeki sayıyı bir artırır.

### Ö9 · Haftanın 10'u ve karne

**Ne yapar.** Haftalık raporda o haftanın en yüksek puanlı 10 haberini ve kullanıcının okuma durumunu gösterir. Okunmayan haberi ertesi güne taşımanın yerini tutar.

**Kurallar.**
- Haftanın 10'u: haftanın bütün haberleri arasından puana göre, aynı kategoriden en çok 4. Her satırda okundu ya da okunmadı işareti ve bağlantı.
- Haftanın özeti: en yüksek puanlı 20 haberin tek satırlarından model 3 cümlelik bir özet yazar.
- Karne: gelen bülten sayısı, "mutlaka oku" ve "göz at" okuma oranları, izlenen video, yapılan görev, verilen oy sayısı, en çok okunan 3 etiket, seri (en az bir "mutlaka oku" okunan ardışık gün sayısı).

**Kabul.** Karne sayıları olay kayıtlarıyla tutarlıdır. Haftada hiç bülten yoksa rapor bunu söyler ve boş liste göndermez.

### Ö10 · Kaynak raporu (sistemin kendini güncellemesi)

**Ne yapar.** Yeni ve yükselen kaynakları kanıtıyla önerir, deneme süresindeki kaynakları değerlendirir, susmuş ya da bozulmuş kaynakları bildirir. Kullanıcının "kaynaklarını da kendisi toplasın" isteğinin karşılığıdır.

**Kanıt toplama.** Her çalıştırmada topluluk ve bülten kaynaklarının bağladığı dış siteler kaydedilir: Hacker News hikâyesinin sitesi, Reddit gönderisinin dış bağlantısı, bülten sayılarındaki bağlantılar. YouTube bağlantıları kanal düzeyinde tutulur.

**Aday olma koşulu.** Bir site son 28 gün içinde en az 3 farklı günde anıldıysa ve zaten takip edilmiyor, reddedilmemiş ve genel sitelerden biri değilse aday olur. Sinyal ağırlıkları: 100 ve üstü puanlı Hacker News hikâyesi 1,0, daha düşük puanlısı 0,5, Reddit ilk 10 sırası 1,0, diğer Reddit 0,5, bülten bağlantısı 0,5.

**Öneri.** Haftada en çok 3 aday önerilir. Her öneride kanıt yazar ("son 3 haftada Hacker News'te 4 kez öne çıktı, toplam 1.240 puan"), model sitenin ne hakkında yazdığını tek satırla anlatır. Düğmeler: Ekle (deneme), Geç, Bir daha sorma. Akışı bulunamayan site "takip edilemiyor, göz at" notuyla ve Ekle düğmesi olmadan gösterilir.

**Deneme süresi.** Eklenen kaynak 21 gün "deneme" durumunda kalır. Süre dolunca rapor sonucu gösterir (kaç haberi üst kademelere girdi, oylar) ve sorar: Kalıcı yap, Çıkar. İki hafta yanıt gelmezse en az bir haberi üst kademeye girdiyse kalıcı olur, girmediyse duraklatılır. Kullanıcı bilgilendirilir.

**Susmuş ve bozuk kaynaklar.** 45 gündür yeni içerik vermeyen (seyrek işaretli kaynaklarda 365 gün) ya da 7 gündür yanıt vermeyen kaynak raporda Duraklat ve Kalsın düğmeleriyle çıkar.

**İki katmanlı liste.** `/kaynaklar` iki bölüm gösterir: "Ana kaynaklar" (son 30 günde üst kademelere en çok haber sokanlar üstte) ve "Yeni çıkan, göz atılabilir" (deneme süresindekiler ve bekleyen adaylar). `/kaynak_ekle <adres>` elle kaynak ekler.

**Kenar durumlar.** İlk haftalarda yeterli veri olmadığı için öneri çıkmaz. Rapor o zaman "öneri için veri birikiyor, N gün oldu" der.

**Kabul.** Test verisinde koşulu sağlayan site önerilir, sağlamayan önerilmez. "Bir daha sorma" denen site bir daha çıkmaz. Hiçbir kaynak kullanıcı onayı olmadan eklenmez.

### Ö11 · Video özeti

**Ne yapar.** Takip edilen YouTube kanallarının yeni videoları arasından en iyisini "Günün videosu" olarak önerir: ne öğrenileceğini ve hangi dakikadan izlenmesi gerektiğini söyler.

**Kurallar.**
- Videolar başlık ve açıklamayla değerlendirilir. İlgi puanı 6 ve üstü olan en yüksek puanlı, daha önce önerilmemiş video seçilir. Günde en çok 1 öneri.
- Seçilen videonun altyazısı zaman damgalarıyla çekilir (önce Türkçe, sonra İngilizce). Günde en çok 2 altyazı isteği yapılır.
- Model şunları üretir: izlemeye değer mi, 3 maddelik "şunları öğrenirsin", seviye, en değerli bölümün başladığı saniye ve nedeni, en çok 5 bölüm başlığı.
- "Şuradan izle" bağlantısı videoyu o saniyeden açar.
- 90 dakikadan uzun videolarda yalnızca ilk 60 dakika okunur ve bu belirtilir.
- Diğer yeni videolar "Tümünü göster" içinde "Videolar" grubunda başlıklarıyla durur.

**Kenar durumlar.** Altyazı alınamazsa özet başlık ve açıklamadan yazılır, dakika önerisi verilmez ve mesajda "Altyazı alınamadı" notu çıkar. Model "izlemeye değmez" derse o gün video önerilmez.

**Kabul.** Sahte altyazıyla üretilen mesajdaki saniye, altyazıdaki zaman damgalarından biridir. Altyazısız videoda dakika satırı yoktur.

### Ö12 · Öğrenme yolu

**Ne yapar.** Haftalık raporda gelecek hafta için tek bir tema ve üç adım önerir: bir yazı, bir video, bir küçük proje.

**Kurallar.**
- Girdi: profil, odak etiketleri, haftanın en iyi haberleri ve videoları, kullanıcının okuduğu ve beğendiği etiketlerin dağılımı, önceki yoldan bitmemiş adımlar.
- Yazı ve video arşivden seçilir. Model kimlik numarası döndürür, bağlantıyı kod ekler. Uygun video yoksa ikinci bir yazı önerilir.
- Proje 30-60 dakikalıktır: başlık, amaç, 3-6 adım, ortaya çıkacak şey. Ücretsiz olmalı ve kullanıcının Mac'inde yapılabilmelidir.
- Her adımda "Tamamladım" düğmesi vardır. `/ogren` güncel yolu gösterir. Bitmeyen adımlar bir sonraki haftanın girdisine eklenir.

**Kabul.** Yoldaki yazı ve video kimlikleri arşivde vardır. Tamamlanan adım `/ogren` ekranında işaretli görünür.

### Ö13 · Model durumu

**Ne yapar.** Haftalık raporda modellerde ne değiştiğini gösterir. Arkadaş tablosundaki iki yer iminin (Artificial Analysis ve OpenRouter) karşılığıdır.

**Kurallar.**
- Haftada bir OpenRouter model listesinin kopyası alınır ve öncekiyle karşılaştırılır.
- Gösterilenler: büyük sağlayıcılardan son 14 günde eklenen modeller (en çok 8; fiyat ve bağlam uzunluğuyla), fiyatı yüzde 10 ve üstü değişenler (en çok 5), kaldırılanlar.
- `:free` ve `:batch` gibi ekli çeşitler ana modelle birlikte tek satırda gösterilir.
- Kullanıcı `.env` dosyasına Artificial Analysis anahtarı koyduysa zekâ endeksine göre ilk 10 ve sırası değişenler de eklenir. Anahtar yoksa bu bölüm sessizce atlanır.
- Bu bölüm model çağrısı yapmaz, yalnızca veriyi biçimlendirir.
- `/modeller` son durumu istenince gösterir.

**Kabul.** İki sahte kopya arasındaki yeni model, fiyat değişimi ve kaldırılan model doğru listelenir.

### Ö14 · Araçlar köşesi

**Ne yapar.** Kullanıcının kullandığı araçların yeni sürümlerini ve haftanın yükselen depolarını gösterir.

**Kurallar.**
- Günlük: `arac` kategorisindeki kaynakların (başlangıçta Claude Code ve Ollama sürüm notları) yeni sürümleri bültende en çok 3 satırlık "Araçlar" bölümünde çıkar: sürüm adı ve ne değiştiğinin tek cümlesi.
- Haftalık: GitHub Trending'in haftalık listesinden yapay zekâ ile ilgili en çok 5 depo, tek cümlelik açıklamasıyla.
- Yeni araç eklemek için `/kaynak_ekle https://github.com/sahip/depo` yeterlidir. Uygulama bunu sürüm akışına çevirir.

**Kabul.** Aynı gün 5 sürüm çıkarsa bölümde 3 satır görünür, kalan 2 "Tümünü göster" içindedir.

### Ö15 · Soru sorma ve arşiv

**Ne yapar.** Kullanıcı bir habere yanıt yazarak ya da arşive soru sorarak daha fazlasını öğrenir.

**Kurallar.**
- **Habere yanıt.** Bir bülten mesajına yanıt olarak yazılan metin o haber hakkında soru sayılır. Model haberin özetini, tam metnini ve topluluk özetini bağlam olarak alır. Metinde yanıt yoksa "yazıda bu bilgi yok" der.
- **`/sor <soru>`.** Arşivde tam metin araması yapılır (SQLite FTS5), en ilgili 8 haber modele verilir. Yanıt numaralı kaynak gösterir, bağlantıları kod ekler.
- **`/ara <kelime>`.** Model kullanmadan arama sonuçlarını listeler.
- Yanıt olmayan ve komut olmayan düz metin `/sor` gibi işlenir.
- Günde en çok 20 model destekli soru yanıtlanır. Sınır dolunca bot bunu söyler, `/ara` çalışmaya devam eder.
- Yanıtlar en çok 1.200 karakterdir.

**Kenar durumlar.** Süreç kapalıyken sorulan soru, süreç 24 saat içinde açılırsa yanıtlanır.

**Kabul.** Arşivde olmayan bir konu sorulduğunda bot "arşivde bulamadım" der ve model çağırmaz. Kaynak numaraları gerçek haberlere bağlanır.

## 5. Destek özellikleri

### D1 · Zamanlama ve yakalama

Süreç her dakika şuna bakar: bugünün bülteni gönderildi mi, saat bülten saatini geçti mi, başka bir iş çalışıyor mu. Koşullar tamamsa bülteni başlatır. Mac uykudaysa döngü de durur, uyanınca aynı denetim kaçan işi yakalar. Haftalık rapor da aynı mantıkla çalışır: raporun günü kaçtıysa süreç açık olduğu ilk gün gönderilir. Bülten hazırlanırken Mac'in boşta uykuya geçmesi `caffeinate` ile engellenir. İnternet yoksa 5 dakikada bir yeniden denenir. Aynı anda yalnızca bir süreç çalışabilir.

### D2 · Kota ve maliyet koruması

Her model çağrısı kaydedilir: görev, model, girdi ve çıktı token sayısı, süre. Günlük istek ve token sınırları `config/models.yaml` içindedir. Sınıra yaklaşılınca önce isteğe bağlı işler atlanır (göz at iyileştirmesi, topluluk özeti, görev, video), sonra özetler. `/maliyet` o ayın kullanımını, liste fiyatıyla karşılığını TL olarak ve günün sınır durumunu gösterir. Fiilen ödenen tutar aylık bütçenin yüzde 80'ini geçerse kullanıcı uyarılır.

### D2a · Model uyarıları

Kullanıcı modelden yanıt alınamadığını bilmek ister, çünkü ücretsiz katmanın günlük kotası dolabilir ve ücretli plana geçme kararını ona göre verecektir. Kurallar:

- Her rol ayrı bir model kullanır; bir rol yanıt veremezse yedek roller sırayla denenir. Geçici sunucu hatasında (503) önce kısa bir bekleme ve bir yeniden deneme yapılır.
- Bir çağrı yedek modelle yapıldıysa bu yalnızca bülten başlığında tek satırla söylenir. Ayrı mesaj gitmez.
- Şu durumlarda anında Telegram mesajı gider, her tür için günde en çok bir kez: bir modelin günlük kotası doldu; zincirin tamamı yanıt veremedi ve bir bölüm eksik çıktı; hiçbir model yanıt vermedi ve ham bülten gönderildi; anahtar geçersiz ya da yetkisiz.
- Son 7 günün en az 3'ünde kota dolduysa haftada en çok bir kez "ücretli plana geçmeyi düşün" mesajı gider. Mesajda kotası dolan modeller ve tahmini aylık TL maliyeti yazar.
- `/durum` ve `/maliyet` son 7 gün için rol başına çağrı, yedeğe düşme, kota dolma ve başarısızlık sayılarını gösterir. Haftalık raporda tek satırlık model sağlığı özeti bulunur.
- Uygulama plan değiştirmez ve ödeme başlatmaz. Kullanıcı faturalandırmayı açarsa ilgili rol `models.yaml` içinde `free_tier: false` yapılır; aylık 300 TL sınırı kodda uygulanır.

Ayrıntı `docs/04` bölüm 5.1, mesaj metinleri `docs/05` bölüm 8.

### D3 · Bozulma modları

| Durum | Davranış |
|---|---|
| Model anahtarı yok ya da model hiç yanıt vermiyor | "Ham bülten" gönderilir: başlıklar popülerliğe göre sıralı, özet yok, en üstte açıklama. Kullanıcıya ayrıca mesaj gider (D2a) |
| Günlük kota doldu | İsteğe bağlı bölümler atlanır, başlıkta "kota doldu, bugün kısa" notu. Kullanıcıya ayrıca anında mesaj gider (D2a) |
| Bir rol yanıt veremedi, yedek model kullanıldı | Bülten eksiksiz çıkar, başlıkta kaç işin yedek modelle yapıldığı yazar |
| Zincirin tamamı yanıt veremedi | O bölüm atlanır, başlıkta hangi bölümün eksik olduğu yazar, kullanıcıya anında mesaj gider (D2a) |
| Kaynakların bir kısmı çekilemedi | Bülten eldekiyle çıkar, başlıkta kaç kaynağın eksik olduğu yazar |
| Telegram'a gönderim yarıda kesildi | Gönderilen mesajlar kayıtlıdır, kalanlar bir sonraki dakikada gönderilir. Aynı mesaj iki kez gitmez |
| Süreç bülten hazırlarken kapandı | Yeniden başlayınca aynı bülten kaldığı aşamadan sürer. Tamamlanmış model çağrıları tekrarlanmaz |

### D4 · Yedekleme

Veritabanı her gün bir kez `data/backups/` altına kopyalanır, son 7 kopya tutulur. Günlük dosyaları döner.

### D5 · Akşam hatırlatması (isteğe bağlı)

Varsayılan kapalıdır. `/hatirlatma 20:30` ile açılır, `/hatirlatma kapat` ile kapanır. Açıkken, o gün okunmamış "mutlaka oku" haberi varsa ve Mac açıksa belirtilen saatte tek bir mesaj gönderir. Günde en çok bir kez çalışır.

### D6 · Model karşılaştırma aracı

`uv run haberajansi model-karsilastir --roller kaliteli,hizli,yedek --adet 10` son haberlerden 10 tanesini seçer, her rolün modeline aynı özet görevini verir ve yan yana karşılaştırmayı `out/` altına Markdown olarak yazar: çıktılar, token sayıları ve liste fiyatıyla maliyet. Kullanıcı okuyup `config/models.yaml` içindeki rolleri değiştirir.

### D7 · Durum ve yönetim komutları

`/durum` son çalıştırmayı, kullanılan modelleri, bozuk kaynakları ve sürümü gösterir. `/saat 08:30` bülten saatini değiştirir. `/dur` ve `/devam` otomatik bültenleri duraklatır ve sürdürür. `/profil` profil metnini gösterir, `/profil <metin>` değiştirir. Komutların tam listesi `docs/05` bölüm 6'dadır.

## 6. Bilerek dışarıda bırakılanlar

Bunları ekleme. Gerekçeler kullanıcıyla konuşuldu.

| Dışarıda | Neden |
|---|---|
| Kurs ilerleme takibi | Sistem kurstaki ilerlemeyi göremez. Yerini Ö8 ve Ö12 alıyor |
| Gizli davranış takibi (bağlantıya tıklandı mı) | Telegram'da görülemez. Yerine açık oylar var |
| Okunmayan haberi ertesi güne taşıma | Yığın büyür ve bülten okunmaz olur. Yerini Ö9 alıyor |
| Anlık bildirim | Faydası az, yanlış alarm ve botu sessize alma riski yüksek |
| X/Twitter | Resmî API ücretli |
| Discord toplulukları | Herkese açık akışları yok |
| Hugging Face trend modelleri | Öne çıkanlar zaten r/LocalLLaMA'da konuşuluyor |
| Web paneli, mobil uygulama | Telegram yetiyor |
| Çok kullanıcı | Kişisel araç |
| Modelin kendi kendine internette arama yapması | Ayrı ücretlenir ve sağlayıcıya bağımlıdır |
| Kiralık sunucu | Bütçeyi aşıyor ve veri merkezi adresleri YouTube ile Reddit'te engelleniyor |
| Güç ayarlarını değiştirme | Kullanıcının tercihi |

## 7. Sözlük

| Terim | Anlamı | Kodda |
|---|---|---|
| Madde | Bir kaynaktan gelen tek kayıt (yazı, gönderi, video, sürüm, makale) | `item` |
| Haber | Aynı olayı anlatan maddelerin birleşimi | `story` |
| Bülten sayısı | Bir bültenin tek bir gönderimi | `item`, `kind=digest` |
| Kademe | Mutlaka oku, göz at, geri kalan | `tier`: `must`, `skim`, `rest` |
| Odak etiketi | Kullanıcının öne çıkmasını istediği konu | `focus_tags` |
| İlgi puanı | Modelin 0-10 arası değerlendirmesi | `relevance` |
| Puan | Formülün sonucu | `score` |
| Pencere | Bir bültenin kapsadığı zaman aralığı | `window_start`, `window_end` |
| Rol | Bir işin hangi modelle yapılacağını belirleyen ad (`hizli`, `kaliteli`) | `role` |
| Görev | Tek bir model işi (değerlendirme, özet, kümeleme) | `task` |
| Deneme | Yeni eklenen kaynağın 21 günlük sınama durumu | `status=trial` |
