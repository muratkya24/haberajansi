# İlerleme

Bu dosya her adımdan sonra güncellenir. Yeni bir oturum önce `PLAN.md` bölüm 1'i, sonra bu dosyayı okur ve ilk işaretsiz adımdan devam eder.

## Şu anki durum

- **Son tamamlanan adım:** 9.2 Video özeti ve günün videosu (2026-10-06)
- **Sıradaki adım:** 10.1 Haftalık hat ve zamanlama
- **Yarım kalan iş:** yok. Kullanıcı bu oturumda Aşama 6'nın sonunda durulmasını istedi; Aşama 7 sıradaki oturumda başlar. `data/haberajansi.db` içinde sahte modelle yapılmış kuru çalıştırma kayıtları duruyor (5 Ekim tamamlanmış, 6 Ekim `calistir` denemesinde iptal edilmiş); gerçek modelle ilk çalıştırmada sahte sonuçlar kendiliğinden temizlenir. launchd görevi kurulmadı
- **Kullanıcıyı bekleyen:** yok. İstersen şimdiden `uv run haberajansi eslestir` ile botu eşleştirip `uv run haberajansi calistir` ile gerçek bülteni deneyebilirsin; plan bunu Aşama 15'e bırakıyor (adım 15.3)

## Adımlar

Adımların ayrıntısı `docs/06-adimlar.md` içinde.

### Aşama 0 · Hazırlık ve doğrulama
- [x] 0.1 Depo ve ortam
- [x] 0.2 Kütüphane belgelerini doğrula
- [x] 0.3 Risk denemeleri
- [x] 0.4 Planı denemelere göre düzelt

### Aşama 1 · İskelet
- [x] 1.1 Paket iskeleti ve komut satırı
- [x] 1.2 Ayar dosyaları ve yükleme
- [x] 1.3 Veritabanı
- [x] 1.4 Test altyapısı

### Aşama 2 · Kaynak çekme
- [x] 2.1 Ortak HTTP istemcisi
- [x] 2.2 Kaynak eşitleme ve kayıt defteri
- [x] 2.3 RSS çekici ve normalizasyon
- [x] 2.4 Reddit çekici
- [x] 2.5 Hacker News çekici
- [x] 2.6 YouTube kanal çekici
- [x] 2.7 Site haritası çekici ve metin ayıklama
- [x] 2.8 Hugging Face makaleler çekici
- [x] 2.9 Çekme orkestrasyonu ve sağlık
- [x] 2.10 Bağlantı anmalarının kaydı

### Aşama 3 · Model katmanı
- [x] 3.1 Tipler, istemler ve şemalar
- [x] 3.2 Sahte sağlayıcı
- [x] 3.3 Çalıştırıcı, sınırlar ve kullanım kaydı
- [x] 3.4 Gemini adaptörü
- [x] 3.5 OpenAI uyumlu adaptör
- [x] 3.6 Anthropic adaptörü
- [x] 3.7 Rol çözümleme, yedek zinciri ve doktorun model bölümü
- [x] 3.8 Model listesi, geçici hata ve kota ayrımı

### Aşama 4 · Günlük işleme hattı
- [x] 4.1 Hat orkestrasyonu ve devam ettirme
- [x] 4.2 Bülten ayıklama
- [x] 4.3 Kümeleme
- [x] 4.4 Ön değerlendirme
- [x] 4.5 Puan ve kademeler
- [x] 4.6 Tam metin okuma
- [x] 4.7 Ana özetler ve abartı freni
- [x] 4.8 Göz at satırlarını iyileştirme
- [x] 4.9 Bülten bileşimi ve kuru çalıştırma

### Aşama 5 · Telegram
- [x] 5.1 PTB uygulaması, sahiplik ve eşleştirme
- [x] 5.2 Kalan şablonlar ve klavyeler
- [x] 5.3 Gönderim kuyruğu
- [x] 5.4 Düğmeler
- [x] 5.5 Temel komutlar
- [x] 5.6 Sahte Bot API sunucusuyla uçtan uca deneme
- [x] 5.7 Model uyarıları

### Aşama 6 · Zamanlama ve arka plan
- [x] 6.1 Zamanlayıcı ve tek örnek kilidi
- [x] 6.2 Uyku engelleme, ağ denetimi ve düzgün kapanış
- [x] 6.3 `calistir` komutu ve launchd betikleri

### Aşama 7 · Kişiselleştirme
- [x] 7.1 Etiket sözlüğü ve odak
- [x] 7.2 Oylardan öğrenme
- [x] 7.3 Akşam hatırlatması

### Aşama 8 · Zenginleştirme
- [x] 8.1 Topluluk özeti
- [x] 8.2 Bunu dene
- [x] 8.3 Araçlar köşesi

### Aşama 9 · Video
- [x] 9.1 Altyazı çekme
- [x] 9.2 Video özeti ve günün videosu

### Aşama 10 · Haftalık rapor
- [ ] 10.1 Haftalık hat ve zamanlama
- [ ] 10.2 Haftanın 10'u ve haftanın özeti
- [ ] 10.3 Karne
- [ ] 10.4 Model durumu
- [ ] 10.5 Yükselen depolar

### Aşama 11 · Kaynak keşfi
- [ ] 11.1 Aday hesaplama
- [ ] 11.2 Akış bulma ve adres çözümleme
- [ ] 11.3 Öneri akışı ve kaynak yaşam döngüsü
- [ ] 11.4 `/kaynaklar` ve `/kaynak_ekle`

### Aşama 12 · Öğrenme yolu
- [ ] 12.1 Üretim
- [ ] 12.2 Gönderim, düğmeler ve `/ogren`

### Aşama 13 · Arşiv ve soru sorma
- [ ] 13.1 Arama dizini ve `/ara`
- [ ] 13.2 Habere yanıtla soru
- [ ] 13.3 `/sor` ve serbest metin

### Aşama 14 · Sağlamlaştırma
- [ ] 14.1 Bozulma modları
- [ ] 14.2 Yedekleme ve bakım
- [ ] 14.3 Doktor ve model karşılaştırma
- [ ] 14.4 Belgeler
- [ ] 14.5 Uçtan uca prova

### Aşama 15 · Canlıya alma (kullanıcıyla)
- [ ] 15.1 Telegram botu
- [ ] 15.2 Model anahtarı ve model seçimi
- [ ] 15.3 Eşleştirme ve ilk gerçek bülten
- [ ] 15.4 Düzeltmeler
- [ ] 15.5 Arka planda çalıştırma

## Doğrulama sonuçları (adım 0.3)

| No | Deneme | Sonuç | Karar |
|---|---|---|---|
| S1 | YouTube altyazısı ev bağlantısından | Başarılı. AI Engineer: İngilizce, otomatik, 1.502 satır (55 dk). Murat Karakaya Akademi: Türkçe, otomatik, 1.653 satır (77 dk). İkisi de ilk denemede | Plan değişmedi. Altyazı kipi açık kalıyor |
| S2 | Reddit 65 saniye aralıkla, bağlantı ve yorum ayrıştırma | Başarılı. 65 sn arayla dört istek de 200. `x-ratelimit-remaining: 0`, `x-ratelimit-reset` 11-23 sn. Madde: 25, 7, 25. Yorum akışı 147 girdi (ilki gönderinin kendisi, `t3_`; yorumlar `t1_`). `[link]` ayrıştı | Plan değişmedi. Not: `i.redd.it` ve `v.redd.it` bağlantıları Reddit içi sayılacak (dış adres değil) |
| S3 | 30 RSS akışı ve DeepMind, feedparser ile | Başarılı. 31 akışın hepsi 200, `bozo=0`, bütün girdiler tarihli. DeepMind 100 girdiyle ayrıştı. OpenAI akışı 1.247, Hugging Face 874 girdi tutuyor | DeepMind 50. kaynak olarak eklendi (bkz. sapmalar) |
| S4 | The Rundown AI ve TLDR AI sayı sayfası ayıklama | Başarılı. The Rundown AI: 12.599 karakter, 20 bağlantı, bölüm başlıkları seçiliyor. TLDR AI: 5.022 karakter, 11 bağlantı, bölümler seçiliyor | Plan değişmedi. İki bültende de `digest` açık |
| S5 | Anthropic site haritası | Başarılı. 544 adres, 287'si desene uyuyor, son 7 günde 3. `lastmod` biçimi `2026-10-02T17:12:50.000Z`. Başlık trafilatura ile doğru geldi; `<title>` sonunda ` \ Anthropic` eki var | Plan değişmedi. Başlık önce trafilatura'dan, yoksa `<title>` etiketinden (site eki atılarak) alınacak |
| S6 | Hacker News arama ve yorum ağacı | Başarılı. 48 saatte 30 puan üstü 81 hikâye. Alanlar: `objectID`, `title`, `url`, `points`, `num_comments`, `created_at`, `created_at_i`. Yorum ağacı: `children` içinde `id`, `author`, `text` (HTML), `children`. Örnek ağaç 348 KB, 44 üst düzey, 625 yorum | Plan değişmedi |
| S7 | Sekiz yazı sayfasında trafilatura | 7/8 başarılı, sayfa başına 8-52 ms, metin 1.700-19.000 karakter. Ars Technica yazı sayfası 405 ve "JavaScript is disabled" döndürdü (bot koruması) | Ars Technica akışı tam metin veriyor, sayfa çekimine gerek yok. Sayfası çekilemeyen diğer durumlarda Ö5'teki "tam metni okuyamadım" yolu çalışır |
| S8 | SDK'ların ve PTB'nin anahtarsız kurulumu | Başarılı. Üç SDK ve PTB anahtarsız içe aktarılıyor, istemci nesneleri kuruluyor | Plan değişmedi |

Ek kayıtlar (`tests/fixtures/`): Hugging Face makaleler yanıtı 50 kayıt döndürüyor; alanlar `paper.id`, `paper.title`, `paper.summary`, `paper.upvotes`, `publishedAt`. Liste oya göre değil tarihe göre sıralı. OpenRouter listesi 464 model; alanlar `id`, `name`, `created` (saniye), `context_length`, `pricing.prompt`, `pricing.completion` (metin olarak, token başına dolar).

## Kabul listesi (docs/07 bölüm 7)

Adım 14.5'te anahtarsız maddeler, Aşama 15'te canlı maddeler buraya işlenir.

- [x] (A) Sahte saat testleri: saatinde çalışma, uykudan sonra yakalama, aynı gün tekrar etmeme. (2026-10-06, adım 6.1: `tests/unit/test_scheduler.py`)
- [x] (A) Sahte Bot API sunucusuyla PTB testi geçiyor. (2026-10-06, adım 5.6: `uv run pytest -m e2e tests/e2e/test_ptb_glue.py`)

## Günlük

En yeni kayıt üstte. Biçim: tarih, adım, ne yapıldı, varsa sorun.

- 2026-10-06 · 9.2 · `pipeline/video.py` içine özet ve seçim: adaylar "geri kalan"daki videolardan (ilgi puanı 6 ve üstü, daha önce önerilmemiş, "izlemeye değmez" denmemiş) puana göre; en iyinin altyazısı çekilir, `video` görevine verilir, dönen saniyeler en yakın zaman damgasına çekilir; "hayır" gelirse sıradaki video bir kez denenir. Önerilen haber `video` bölümüne taşınır, `video_notes.summary` ve `recommended_bulletin_id` yazılır. Bileşimde "Günün videosu" odaktan sonra, "Bunu dene"den önce. `w:<item_id>` düğmesi izlendi durumunu aç-kapa yapar (`watched` olayı). Testler YouTube'a çıkmasın diye `conftest` çekiciyi varsayılan olarak "altyazı yok" yapar. 8 yeni test: ilgi puanı 5 olan önerilmez ve listede kalır; saniyeler damgalara çekilir, bağlantı o saniyeden açar, önerilen video listede yinelenmez; ertesi gün yeniden önerilmez; "hayır"da sıradaki denenir, iki "hayır"da üçüncü denenmez; altyazısız videoda dakika ve bölüm satırı yok; uzun video notu ve model hatasında video listede kalır; "İzledim" aç-kapa. Canlı: `uv run haberajansi bulten --kuru --sahte-model` 47/47 kaynak, 200 madde, 196 haber; önizlemede "Günün videosu" (AI Engineer, 55 dk, altyazı İngilizce 39.723 karakter, "Şuradan izle" 13:00), "Bunu dene", üç topluluk satırı (Hacker News 176 ve 155 yorum, Reddit 23 yorum; Reddit'ten yalnızca 1 tartışma çekildi) ve araçlar (3 satır) çıktı; bölümlerin toplamı 196. Aşama 9 tamam: `uv run pytest` 474 test yeşil.
- 2026-10-06 · 9.1 · `pipeline/video.py`: altyazı çekici (`youtube-transcript-api`, önce Türkçe sonra İngilizce; `set_fetcher` ile değiştirilebilir), yaklaşık 30 saniyelik `[sn=...]` satırlarına bölme, 90 dakikadan uzun videoda yalnızca ilk 60 dakika, 40.000 karakter sınırı (satır ortasından kesilmez), `video_notes` kaydı (`ok`, `none`, `blocked`, `error`). Günlük sınır (2 istek) `transcript_request` olaylarından sayılır; denenmiş video yeniden istenmez. Süre son zaman damgasından `items.extra.duration_s` içine yazılır. Kayıtlı altyazı 0.3'te alınmıştı (400 parça, 15 dakika). 6 yeni test: satırlar artan damgalı ve 30-45 sn aralıklı; kayıt bir kez çekilir; 95 dakikalık videoda son damga 60. dakikanın altında, 89 dakikalıkta tamamı kalır; engellenme `blocked`, altyazısızlık `none`, beklenmeyen hata `error` yazar ve hata yükselmez; günde üçüncü istek yapılmaz, ertesi gün yapılır. Toplam 466 yeşil.
- 2026-10-06 · 8.3 · `pipeline/tools.py`: araç kategorisindeki kaynaklardan gelen sürüm notlarının seçimi (`tiers` artık bunu kullanır) ve bölümde sürümün kendi adının gösterilmesi ("Claude Code 2.1.290": tek cümle). Dağıtım 4.5'te yazılmıştı. 3 yeni test: aynı gün 5 sürümden 3'ü "Araçlar" bölümünde, 2'si "Tümünü göster" listesinde "Araç" grubunda ve kapanış sayısı 2; ilgi puanı 8 olan sürüm "mutlaka oku"ya girer, 7 olan bölümde kalır; araç kaynağından gelmeyen sürüm bölüme girmez. Aşama 8 tamam: `uv run pytest` 460 test yeşil.
- 2026-10-06 · 8.2 · `pipeline/tryit.py`: aday, üst kademedeki (mutlaka oku ve göz at) "denenebilir" işaretli, kategorisi `model`, `arac` ya da `uygulama` olan en yüksek puanlı haber; metni okunur, `try` görevine verilir, `uygun=true` ise `try_tasks` kaydı açılır. Bülten başına tek deneme (`stats.try_checked`). Bileşimde "Bunu dene" mesajı araçlardan önce gelir. `t:<id>:d|s` düğmeleri durumu ve olayı (`try_done`, `try_skipped`) yazar, klavyeyi kaldırır, sonucu mesajın altına ekler; kuyruktaki kayıt da güncellenir, yeniden gönderimde düğmesiz gelir. Sahte modelle üretilen bekleyen görevler gerçek modelle çalışırken silinir. 5 yeni test: aday kuralı; aday yokken çağrı yok; model hatasında ve `uygun=false` yanıtında mesaj yok, "uygun değil" o gün yeniden sorulmaz; mesaj içeriği, "Yaptım" ve "Geç". Toplam 457 yeşil.
- 2026-10-06 · 8.1 · `pipeline/community.py`: haberin tartışması bulunur (ikisi de varsa Hacker News), yorumlar çekilir (Hacker News: Algolia `items`, ilk 30 üst düzey yorum; Reddit: gönderinin `.rss` akışı, aynı 65 sn sırasından), `discussions` tablosuna yazılır ve `community` görevine verilir. 5'ten az yorumda model çağrılmaz; `ton` "yetersiz" ise satır yazılmaz; sonuç `stories.community` içinde saklanır ve yeniden istenmez. Zenginleştirme aşamasına bağlandı; [Tartışma ↗] düğmesi özetlenen tartışmaya gider. `settings.yaml` içine `enrich.community_hn_top: 30`. Kayıtlar 0.3'te alınmıştı (`hn_item.json` 78 yorum, `reddit_comments.xml` 146 yorum). 7 yeni test: kayıtlı yanıtların ayrıştırılması; tartışması olan haberde satır ve yorum sayısı, olmayanda yok, ikinci çalıştırmada istek ve çağrı yok; 4 yorumda model çağrılmaz; iki Reddit tartışmasından yalnızca biri çekilir; ikisi de varsa Hacker News; "yetersiz" tonda satır yok; model ya da çekme hatası yalnızca o satırı düşürür. Toplam 452 yeşil.
- 2026-10-06 · 7.3 · `/hatirlatma 20:30` ve `/hatirlatma kapat` (`prefs.reminder_time`; Telegram'dan kapatılınca dosyadaki varsayılanın önüne geçer). `jobs.reminder_due` ve `send_reminder_if_due`: hatırlatma açık, saati geçmiş, bugünün bülteni gönderilmiş ve okunmamış "mutlaka oku" varsa tek mesaj; `last_reminder_date` ve `reminder_sent` olayı. Zamanlayıcı her turda bakar (sahte Telegram kipinde bakmaz). Sayı eki okunuşa göre ("2'si", "3'ü", "6'sı"). 6 yeni test: kapalıyken gönderilmez; saatinden önce gönderilmez, sonra bir kez, aynı gün ikinci kez gönderilmez, ertesi gün yeniden; hepsi okunduysa ya da bülten yoksa gönderilmez; gönderim hatasında sonraki turda yeniden denenir; komut açar ve kapatır. Aşama 7 tamam: `uv run pytest` 445 test yeşil.
- 2026-10-06 · 7.2 · `personalization/feedback.py`: `apply_vote` oyun farkını haberin etiketlerine (±0,3, sınır ±1,5) ve ana kaynağına (±0,1, sınır ±0,5) işler; oy düğmesi bunu çağırır. `decay_if_due` haftada bir kez bütün ağırlıkları 0,95 ile çarpar (`last_decay_week`); zamanlayıcı her turda `jobs.run_maintenance` ile bakar. 4 yeni test: iki etiketli habere olumlu oy her etikete 0,3 ekler, olumsuza dönünce −0,3 olur, ikinci basış sıfırlar; 8 oyla sınırlar aşılmaz; sönüm aynı hafta ikinci kez uygulanmaz, üç hafta kapalı kalınca tek sönüm; olumsuz oy alan haber ve kaynağı listede kalır, aynı etiketli yeni haber 0,4 puan geriler. Toplam 439 yeşil.
- 2026-10-06 · 7.1 · `personalization/tags.py`: anahtar üretimi (`slug`), odak aç-kapa (`tag_toggle` olayı), sözcükle etiket bulma, öneri sayımı ve önerilen etiketi sözlüğe ekleme (`extra_tags`). `/etiket` sözlüğü aç-kapa düğmeleriyle gösterir, `/etiket docker` tek etiketi aç-kapa yapar; `tag:` ve `tagadd:` düğmeleri aynı mesajı yeniden çizer. `settings.yaml` içine `personalization.tag_suggestion_min: 5`. Puan ve "Odağın" bölümü 4.5'te yazılmıştı, testleri duruyor (odakla puan tam +2,0; liste uzunluğu aynı; bölüm en çok 5 haber, üst kademedekiler yinelenmez). 4 yeni test: sözcükle aç-kapa ve belirsiz sözcük, düğmeyle aç-kapa, öneri 4 kezde çıkmaz 5 kezde çıkar ve eklenince odağa alınabilir. Toplam 435 yeşil. Sorun: adım sürerken proje klasörünün üst klasörü `Desktop/projeler` → `Desktop/yapılan projeler` olarak yeniden adlandırıldı (oturum dışında); sanal ortamdaki betikler eski yolu gösterdiği için `uv run pytest` çalışmadı, `uv sync --reinstall` ile aynı kilit dosyasından yeniden kuruldu. Kod ve veritabanı etkilenmedi.
- 2026-10-06 · 6.3 · `service.py` (bot ve zamanlayıcı aynı döngüde; açılışta Telegram'a ulaşılamazsa süreç düşmez, 30 sn arayla yeniden dener) ve `calistir` komutu (`--sahte-telegram`, `--sahte-model`; tek örnek kilidi). `bulten` (kuru olmayan) ve `eslestir` bot çalışırken ikinci bir yoklama ya da hat başlatmaz. launchd şablonu ve kur/kaldır betikleri yazıldı, çalıştırılmadı: kurulum yapılmadı, `~/Library/LaunchAgents` altında dosya yok. `scripts/install_launchd.sh --uret out/com.haberajansi.bot.plist` yalnızca dosyayı üretti, `plutil -lint` OK. Canlı: `.venv/bin/python -m haberajansi calistir --sahte-telegram --sahte-model` başladı, bir zamanlayıcı turu attı ve kuru hattı başlattı; aynı anda başlatılan ikinci örnek "zaten çalışıyor" deyip 1 ile çıktı; SIGINT sonrası hat iptal edildi, süreç 0 ile kapandı, geride `caffeinate` süreci kalmadı. 7 yeni test (belirteçsiz `calistir` hatası, ikinci örnek, sahte Telegram kipinde kuru bülten, çevrimdışı açılış, plist) ve bir uçtan uca test (zamanlayıcı vadesi gelen bülteni sahte Bot API sunucusuna gönderiyor, ardından `/bulten` yeniden gönderme sorusunu alıyor). Aşama 6 tamam: `uv run pytest` 431 test yeşil. Kullanıcının isteğiyle Aşama 6'nın sonunda duruldu.
- 2026-10-06 · 6.2 · `scheduler/caffeinate.py`: hat süresince `caffeinate -i -w <pid>` çalıştıran bağlam yöneticisi (ikili yoksa ya da başlatılamazsa hiçbir şey yapmaz; çıkışta `terminate`, 2 sn içinde kapanmazsa `kill`). `scheduler/net.py`: `net_check_hosts` listesindeki sunuculardan birine bağlanılabiliyorsa internet var sayılır (istek gönderilmez). Zamanlayıcı çevrimdışıyken hattı başlatmaz, 5 dakika sonra yeniden bakar. `install_signal_handlers`: SIGTERM ve SIGINT yoklamayı durdurur; `shutdown` çalışan hattı iptal eder, aşama olduğu yerde kalır. 5 test: süreç hat başında başlatılır ve hata durumunda da sonlandırılır; çevrimdışıyken hat başlamaz ve 5 dakika dolmadan yeniden denenmez; gerçek SIGTERM'den sonra bülten `fetched` aşamasında kalır ve yeni zamanlayıcı kaldığı aşamadan sürdürür. Toplam 424 yeşil.
- 2026-10-06 · 6.1 · `scheduler/lock.py` (`data/haberajansi.lock` üzerinde `fcntl.flock`; `is_held` ile dışarıdan denetim), `scheduler/jobs.py` (günlük bültenin vade koşulu) ve `scheduler/loop.py` (`Scheduler`: her turda vadesi gelen işe bakar, hattı ayrı görev olarak başlatır; `/bulten` için `start_bulletin`). `settings.yaml` içine `scheduler` bölümü. Sahte saatle 8 test: saatten önce çalışmaz; saatten sonra bir kez; sonraki dakikada yeniden çalışmaz; saat 9 saat ileri atlayınca ilk denetimde çalışır; 3 gün kapalı kaldıktan sonra tek bülten ve 74 saatlik pencere; duraklatılmışken ve sahip yokken çalışmaz; yarıda kalan bülten her dakika yeniden denenir, üçüncü düşüşten sonra durur; ikinci örnek kilidi alamaz. Toplam 419 yeşil. Haftalık rapor, hatırlatma, yedek ve sönüm işleri kendi aşamalarında zamanlayıcıya eklenecek.
- 2026-10-06 · 5.7 · `llm/health.py` (bülten başına yedeğe düşme, kotası dolan modeller, yanıtsız görevler; bugünün kota durumu; son 7 günün rol başına özeti; ücretli plan tahmini) ve `bot/alerts.py` (kota, zincir, ham bülten, anahtar ve öneri uyarıları; `events` tablosunda `model_alert` kaydıyla tür ve anahtar başına günde bir, öneri için haftada bir). Bülten başlığına model notları `compose.notices` ile giriyor. Hat bittikten sonra uyarılar gönderiliyor; kuru çalıştırmada gönderilmiyor, önizlemenin sonunda listeleniyor. `/durum` ve `/maliyet` gerçek model sağlığı bölümünü, `/maliyet` ayrıca ücretli plan tahminini gösteriyor. 13 yeni test (yedeğe düşmede yalnızca başlık notu; kota mesajı günde bir ve ertesi gün yeniden; zincir; ham bülten; anahtar mesajında anahtar değeri yok; 7 günün 3'ünde öneri ve tutarın `llm_calls` ile tutarlılığı; kuru çalıştırma; sahte sağlayıcı satırları). Aşama 5 tamam: `uv run pytest` 411 test yeşil.
- 2026-10-06 · 5.6 · `tests/fake_botapi.py`: standart kütüphaneyle sahte Bot API sunucusu (`getMe`, `getUpdates`, `sendMessage`, `editMessageText`, `editMessageReplyMarkup`, `answerCallbackQuery`, `setMyCommands`, `deleteWebhook`). `tests/e2e/test_ptb_glue.py`: PTB uygulaması bu adrese bağlanıyor; sıradaki `/start` eşleştiriyor, `/yardim` yanıtlanıyor, okundu düğmesi basışı `answerCallbackQuery` ve yeniden çizilmiş klavyeyle `editMessageReplyMarkup` üretiyor, sahip olmayan sohbete yanıt gitmiyor; mesajlar `parse_mode=HTML` ve kapalı bağlantı önizlemesiyle gidiyor. PTB yerel adrese sorunsuz bağlandı, httpx ile yedek istemciye gerek kalmadı. `uv run pytest -m e2e tests/e2e/test_ptb_glue.py`: 2 test 1,9 sn. Sorun: `http.server` açılışta makine adını DNS'ten çözdüğü için ilk test 35 sn bekliyordu; `server_bind` ezilerek giderildi. Toplam 398 yeşil.
- 2026-10-06 · 5.5 · `/yardim`, `/bugun`, `/bulten`, `/durum`, `/maliyet`, `/saat`, `/dur`, `/devam`, `/profil`. Telegram'dan değişen ayarlar (`bulletin_time`, `paused`, `profile_text`) `settings` tablosuna yazılır ve dosyadaki varsayılanın önüne geçer. `/bulten` hattı `BotContext.start_bulletin` üzerinden arka planda başlatır (süreç 6.3'te bağlanacak); hat çalışırken "Zaten hazırlanıyor", bugün gönderildiyse [Yeniden gönder] düğmesi. Seri: en az bir "mutlaka oku" okunan ardışık gün (bugün okunmadıysa dünden sayılır). `/maliyet` sayıları `llm_calls` ile birebir; sayılar Türkçe biçimde (1.234,50). `/durum` ve `/maliyet` içindeki model sağlığı satırı yer tutucu, 5.7'de dolacak. 10 yeni test, toplam 396 yeşil.
- 2026-10-06 · 5.4 · `db/repo_state.py` (okundu aç-kapa, oy, izlendi sorguları; her değişiklik `events` tablosuna yazılır) ve `bot/callbacks.py`: okundu (`r`), oy (`v`), "Tümünü göster" (`all`) ve "Konu dışı" (`off`) sayfaları, yeniden gönderme (`resend`). Basıştan sonra mesajın klavyesi güncel durumla yeniden çizilir. Bilinmeyen ya da bozuk veri "Bu düğme artık geçerli değil" yanıtı alır; yanıt verilemeyen çok eski basış yine işlenir. 7 yeni test: okundu iki basışta eski haline döner; oy 1, −1, 0; 60 haberlik liste 25+25+10 ve hiçbir haber iki sayfada değil; 12 bozuk veri çökertmiyor. Toplam 386 yeşil. Oyların ağırlıklara yansıması 7.2'de.
- 2026-10-06 · 5.3 · `bot/outbox.py`: bekleyen mesajlar sırayla ve en az 1 sn arayla gönderilir, her mesajın Telegram kimliği gönderilir gönderilmez yazılır; hepsi bitince tek işlemde teslim bilgisi haberlere işlenir, `sent_at` ve `bulletin_sent` olayı yazılır. Hattın `sending` ve `sent` adımları bağlandı. `bulten` komutu `--kuru` olmadan gerçek gönderim yapıyor (belirteç ve eşleşmiş sahip ister, yoksa Türkçe ileti). 4 yeni test: sıra ve aralık, üçüncü mesajda hata sonrası yalnızca kalanların gitmesi, hiçbir mesajın iki kez gitmemesi, kuru çalıştırmada teslim işlenmemesi. Toplam 379 yeşil.
- 2026-10-06 · 5.2 · Şablonlar: günün videosu (altyazısız ve uzun video notlarıyla), bunu dene, "Tümünü göster" ve "Konu dışı" liste sayfaları (`list_pages`: sayfa başına 25 haber, bölünen grubun başlığı sonraki sayfada yinelenir). Klavyeler: video, görev, sayfalama, yeniden gönder ve kayıtlı klavyeyi güncel durumla yeniden çizen `restate`. Odak ve araçlar dahil yedi şablon `tests/fixtures/render/` altındaki beklenen metin dosyalarıyla karşılaştırılıyor; bütün `callback_data` değerleri 64 baytın altında. 11 yeni test, toplam 375 yeşil. Not: video ve görev şablonlarının verisi Aşama 8 ve 9'da dolacak; haftalık rapor klavyeleri kendi aşamalarında.
- 2026-10-06 · 5.1 · `PTBMessenger` (429'da bildirilen süre kadar bekleme, "değişmedi" ve "çok eski basış" hatalarının yok sayılması), `bot/app.py` (PTB kurulumu, komut, düğme ve mesaj işleyicileri, hata işleyici), `bot/guard.py`, `bot/pairing.py`, `bot/context.py`, komut kayıt defteri ve `/start`, `eslestir` komutu (`--sifirla` dahil). İşleyiciler PTB'yi tanımıyor, testler `BotContext` ve sahte Messenger ile çağırıyor. `settings.yaml` içine `telegram` bölümü. 10 yeni test, toplam 364 yeşil.
- 2026-10-06 · 3.8 · `models.yaml`: `yedek` (gemini-3.5-flash) ve `yedek-ucuz` (gemini-3.1-flash-lite), zincir `kaliteli → yedek → hizli` ve `hizli → yedek-ucuz → yedek`, `limits` altına üç yeni alan. `Transient` sınıfı ve `RateLimited.daily`; üç adaptörde 500/502/503/504 (Anthropic'te 529 da) ve zaman aşımı `Transient`, günlük kota 429'u `daily`. Çalıştırıcı: geçici hatada 5 sn bekleyip bir kez yeniden dener, günlük kotada beklemeden yedeğe geçer ve o model o yerel gün boyunca denenmez. 004 numaralı göç: `llm_calls.primary_role`. 9 yeni test, toplam 354 yeşil. Canlı: `uv run haberajansi doktor` dört rolü de denedi, dördü de ilk seferde yanıt verdi (hizli, kaliteli, yedek, yedek-ucuz).
- 2026-10-05 · plan · Kullanıcının onayıyla plana model uyarıları eklendi: yeni adımlar 3.8 ve 5.7, 5.5 ile 10.1'e ek; `PLAN.md` (kararlar, bütçe, riskler), `docs/01` D2a ve D3, `docs/04` bölüm 3, 4, 5 ve yeni 5.1, `docs/05` bölüm 3.1, 4.1, 6 ve 8, `docs/06`, `docs/07` kabul listesi güncellendi. Adım sayısı 77 oldu. Aday modeller kullanıcının anahtarıyla birer küçük çağrıyla denendi: `gemini-3.5-flash` ve `gemini-flash-lite-latest` yanıt verdi; `gemini-3.1-flash-lite` ve `gemini-3.7-flash` 503 (yoğunluk); `gemini-2.5-flash` 404 (kapalı). Fiyatlar resmî sayfadan alındı. Kod ve `config/models.yaml` henüz değişmedi, 3.8'de değişecek.
- 2026-10-05 · 15.1-15.2 hazırlığı · Kullanıcı `.env` dosyasına Telegram belirtecini ve Gemini anahtarını yazdı; ikisinin de dolu olduğu değerleri basılmadan denetlendi. `uv run haberajansi doktor` gerçek anahtarla çalıştırıldı: `hizli` (gemini-3.5-flash-lite) tamam; `kaliteli` (gemini-3.8-flash) ilk denemede 503 (yoğunluk), ikinci denemede tamam; `yedek-ucuz` (gemini-2.5-flash-lite) 404, model yeni kullanıcılara kapalı. Sorun: yedek rolün modeli değişmeli; sağlayıcının listesinde `gemini-3.1-flash-lite` var, fiyatı doğrulanmadı. `models.yaml` değiştirilmedi. Not: `doktor` listede adı geçen ama kapalı olan modeli yalnızca deneme çağrısıyla yakalıyor. 15.1 ve 15.2 kutuları işaretlenmedi.
- 2026-10-05 · 15.1 hazırlığı · Kullanıcı Telegram botunu açtı ve belirteci aldı. `.env` dosyası `.env.example` kopyasından oluşturuldu (git dışında, izinler 600); değerleri kullanıcı kendisi yazacak. 15.1 kutusu `doktor` Telegram satırı yazılıp doğrulanınca işaretlenecek.
- 2026-10-05 · 4.9 · Şablonlar (başlık, mutlaka oku, göz at, odak, araçlar, kapanış, ham bülten), klavyeler, bileşim (mesajlar bulletin_messages kuyruğuna), önizleme dosyası ve bulten --kuru komutu. 24 yeni test; kayıtlı akışlarla uçtan uca kuru çalıştırma testi dahil. Canlı: uv run haberajansi bulten --kuru --sahte-model 2 dk 22 sn sürdü; 47/47 kaynak, 140 madde tarandı, 137 haber; mutlaka oku 3, göz at 7, araçlar 3, geri kalan 97, bülten sayısı 2, konu dışı 25; 14 model çağrısı (triage 7, brief 3, digest_extract 2, cluster 1, skim_refine 1). Önizleme denetlendi: mesaj sırası başlık, 3 mutlaka oku, göz at, araçlar, kapanış; kapanıştaki 80 haber + 17 video + 2 bülten sayısı = Tümünü göster listesindeki 99. Aşama 4 tamam: uv run pytest 345 test yeşil.
- 2026-10-05 · 4.8 · refine_skim: göz at haberlerinin ilk 1.500 karakteri tek skim_refine çağrısıyla verilir, dönen satırlar yazılır (girdide olmayan kimlik atılır); refine_skim kapalıyken çağrı yapılmaz ve sayfalar çekilmez; hata durumunda eski satırlar kalır; bülten başına bir kez. 4 test geçiyor.
- 2026-10-05 · 4.7 · write_briefs: her mutlaka oku haberi için brief görevi; isteme metnin durumu girer (tam metin, metnin ilk bölümü, yalnızca başlık ve kısa özet); guven alanı kodun bildiği durumla düşük olana çekilir; abartılı yanıt çalıştırıcıda bir kez yeniden yazdırılır; hata durumunda brief_status failed, kota dolunca kalanlar çağrılmaz; yazılmış özet yeniden istenmez. Zenginleştirme aşaması hatta bağlandı. 7 test geçiyor.
- 2026-10-05 · 4.6 · deep_read: üst kademe haberlerinin ana maddesinin sayfası çekilir, trafilatura ile ayıklanır; tam sayfa ok, 1.200 karakterden kısa metin partial, çekme ya da ayıklama hatası failed; metni olan ya da denenmiş madde yeniden çekilmez; 24.000 karakterde kesilir; Reddit, Hacker News ve YouTube sayfaları çekilmez. story_text ana maddenin metni yoksa aynı haberin başka maddesine düşer. Üç yazı sayfası kaydedildi (Simon Willison, Hugging Face, Webrazzi). 6 test geçiyor.
- 2026-10-05 · 4.5 · Popülerlik (kaynak sayısı, Hacker News, Reddit, Hugging Face sinyalleri), tazelik ve puan formülü; parçalar score_parts içinde. Aday kümesi, yeniden yükselme kuralı (bir kez), bölümlere dağıtım: must, skim, focus, tools, rest, digest, offtopic. Plandaki elle hesaplanmış örnek 13,8 veriyor. 26 test geçiyor.
- 2026-10-05 · 4.4 · Bekleyen haberler 20'lik gruplarla triage görevine verilir; eksik kalan kimlikler bir kez daha istenir; sözlükte olmayan etiket atılır, new_tag önerisi olay olarak yazılır; hata durumunda ilgi 3, kategori diger, özgün başlık; kota ya da anahtar hatasında kalan gruplar için model çağrılmaz. Profil ve etiket sözlüğü erişimi için personalization/profile.py ve tags.py açıldı (odak komutları 7.1'de). 7 test geçiyor.
- 2026-10-05 · 4.3 · Üç kademe: aynı kanonik adres, başlık benzerliği (difflib, 0,88, 72 saat), tek model çağrısıyla gruplama ve çıktının doğrulanması. Son günlerin haberlerine bağlama ya da yeni haber açma, ana maddenin öncelik sırasıyla seçimi, haber birleştirme (bağlı kayıtlar taşınır). repo_stories ve text/similarity yazıldı. 12 test geçiyor.
- 2026-10-05 · 4.2 · Çekme aşaması hatta bağlandı. Bülten ayıklama: sayının metni akıştan ya da sayfasından alınır, digest_extract çağrılır, dönen adres sayının gerçek bağlantı listesiyle (kanonik adres) karşılaştırılır, listede olmayan atılır, kalanlar via_item_id ile yazılır; sayfa bağlantıları anma olarak kaydedilir; model ya da sayfa hatasında sayı tek madde kalır; her sayı bir kez işlenir. Kayıt olarak adım 0.3'teki iki sayı sayfası kullanıldı. 7 test geçiyor.
- 2026-10-05 · 4.1 · run_daily: bülten kaydını açar ya da bulur, aşama makinesini yürütür, hata olursa aşama yerinde kalır ve yeniden çalıştırma oradan sürer, üç düşüşte failed ve tek hata mesajı, tek hat kilidi, kuru kayıt her seferinde yenilenir. repo_bulletins yazıldı. Aşama gövdeleri sonraki adımlarda dolacak. 6 test geçiyor.
- 2026-10-05 · 3.7 · Görevden role ve istemciye çözümleme testleri, sahte kip (bayrak ve HABERAJANSI_FAKE_LLM=1), anahtar yokken Türkçe AuthError. doktor komutu her rol için anahtarın varlığını (değeri basmadan), deneme çağrısını ve model listesini denetliyor; anahtarsız çalışınca GEMINI_API_KEY eksik diyor ve 0 ile çıkıyor. Aşama 3 tamam: uv run pytest 254 test yeşil.
- 2026-10-05 · 3.6 · AnthropicClient: claude-api becerisi yüklenip kurallarına uyuldu. output_config.format ile yapılandırılmış çıktı (şema yalnızca yapıya indirgenir), Haiku 4.5'te thinking ve effort gönderilmez, diğer modellerde effort ile derinlik ve düşünme için token payı, temperature yok, refusal Refused, hata eşlemesi. Taklit istemciyle 13 test geçiyor.
- 2026-10-05 · 3.5 · OpenAICompatClient: base_url ile istemci, yanıt biçiminde üç basamak (JSON şeması, düz JSON, yalnızca istem) ve max_completion_tokens yerine max_tokens geri düşmesi sağlayıcı başına hatırlanıyor; content_filter ve refusal Refused; hata eşlemesi. Taklit istemciyle 13 test geçiyor.
- 2026-10-05 · 3.4 · GeminiClient: sistem iletisi, JSON şeması, düşünme ayarı (MINIMAL reddedilirse bütçe 0'a düşer ve hatırlanır), token sayıları (düşünme token'ları çıktıya eklenir), güvenlik engeli Refused, 429/401/403 eşlemesi, model listesi. SDK istemcisi taklit edilerek 10 test geçiyor, ağ çağrısı yok.
- 2026-10-05 · 3.3 · run_task(conn, görev, değişkenler): günlük ve rol sınırı, rpm beklemesi, geçersiz çıktıda bir kez yeniden isteme (ikincide uzun alan cümle sonundan kesilir), hız sınırında bekleme, yedek zinciri, her denemenin llm_calls kaydı, abartı freni, aylık maliyet özeti. Rol çözümleme (llm/registry.py) çalıştırıcı için şimdiden yazıldı. 21 test geçiyor.
- 2026-10-05 · 3.2 · FakeLLM: 14 görevin her biri için şemaya uyan belirlenimli yanıt, script() ile sıralı yanıt ve hata, çağrı kaydı, token tahmini. LLMRequest'e yalnızca sahte sağlayıcının baktığı task ve variables alanları eklendi. 4 test geçiyor.
- 2026-10-05 · 3.1 · LLMRequest, LLMResult, hata sınıfları; istem yükleyici (tek geçişte yerleştirme, <icerik> etiketlerinin silinmesi); 15 istem dosyası ve abartı listesi docs/04'ten birebir çıkarıldı; 14 görevin pydantic çıktı modeli; metinden JSON çıkarma. 27 test geçiyor.
- 2026-10-05 · 2.10 · Hacker News ve Reddit dış bağlantıları ile bülten içerik bağlantıları link_mentions tablosuna yazılıyor. 9 test geçiyor. Canlı uçtan uca deneme (geçici veritabanı, Reddit hariç 44 kaynak): 3.770 madde yazıldı, 3.661'i geçmiş, 109'u bültene aday; ikinci çalıştırma hiç madde eklemedi (24 kaynak 304 döndü). Aşama 2 tamam: uv run pytest 158 test yeşil.
- 2026-10-05 · 2.9 · Pencere hesabı, eşzamanlı çekim, geçmiş işaretleme, sağlık sayaçları, bülten notları, kaynaklar kontrol ve liste komutları. 13 test geçiyor. Canlı: kaynaklar kontrol 47 günlük kaynağın 47'sinde tamam gösterdi (yaklaşık 2,5 dakika; Reddit 3 istek 65 sn arayla). Hacker News 23, Hugging Face makaleler 18 madde; OpenAI akışı 1.247, Hugging Face blogu 874 girdi tutuyor (ilk çalıştırmada geçmiş olarak yazılacak).
- 2026-10-05 · 2.8 · Hugging Face makaleler çekici: 20 oy eşiği, adres ve oy alanı. Liste oya göre sıralı değil, tarih olarak listeye giriş anı kullanılıyor. 3 test geçiyor.
- 2026-10-05 · 2.7 · extract_article ve extract_with_links (trafilatura), site haritası çekici: desen ve lastmod süzgeci, ilk çalıştırmada eski adreslerin sayfası çekilmiyor, sayfa çekilemezse başlık adresin son parçası. 16 test geçiyor.
- 2026-10-05 · 2.6 · YouTube kanal çekici: video kimliği, adres, açıklama özeti, Shorts atlanıyor. 3 test geçiyor.
- 2026-10-05 · 2.5 · Hacker News çekici: 48 saat geri bakışlı sorgu, ön elek (12 olumlu, 12 olumsuz başlık), kayıtlı hikâyenin puanı güncelleniyor. 4 Ekim kaydında 81 hikâyeden 18'i ön eleği geçti. 29 test geçiyor.
- 2026-10-05 · 2.4 · Reddit çekici: günlük ve haftalık liste, sıra numarası, [link] ayrıştırma (Reddit medya adresleri dış sayılmıyor), tek sıra. 5 test geçiyor.
- 2026-10-05 · 2.3 · Kanonik adres ve site anahtarı, HTML arındırma, RSS çekici, madde ekleme. Sekiz akış kaydedildi (tests/fixtures/record.py). 54 yeni test geçiyor. Lobsters akışındaki comments alanı tartışma adresi olarak alınıyor.
- 2026-10-05 · 2.2 · RawItem, FetchResult, FetchContext, Fetcher protokolü, tür kayıt defteri, repo_sources ve sources.yaml eşitlemesi. 5 test geçiyor: ilk eşitleme 50 kayıt, ikincisi değişiklik yok, durum ve sağlık alanları korunuyor.
- 2026-10-05 · 2.1 · HttpClient: yeniden deneme, ana makine başına 2 ve toplam 8 eşzamanlılık, koşullu istek, Reddit için tek sıra ve 65 sn aralık, 429 beklemesi. 9 test geçiyor.
- 2026-10-05 · 1.4 · conftest: geçici proje kökü, göçü yapılmış veritabanı, sahte saat ve kaydedilen bekleme, FakeMessenger. Messenger arayüzü reply_to ile tanımlandı. uv run pytest: 28 test yeşil.
- 2026-10-05 · 1.3 · connect, migrate, transaction, ayar okuma ve yazma. 001_init.sql belgedeki şemayla aynı. db goc komutu bağlandı. 6 test geçiyor (FTS 'zekâ' kaydını 'zeka' ile buluyor).
- 2026-10-05 · 1.2 · Ayar dosyaları belgelerden aynen üretildi (50 kaynak, 47'si günlük). config.py pydantic ile doğruluyor, hataları Türkçe ve dosya/alan adıyla bildiriyor. 8 test geçiyor.
- 2026-10-05 · 1.1 · paths, log, timeutil ve argparse alt komutları yazıldı. --help alt komutları listeliyor, 8 zaman testi geçiyor.
- 2026-10-05 · 0.4 · Denemelerin sonuçları plana işlendi: DeepMind 50. kaynak olarak eklendi (docs/03 ve sources.yaml). Başarısız deneme yok; S7'deki Ars Technica notu sapmalara yazıldı.
- 2026-10-05 · 0.3 · Sekiz risk denemesi çalıştırıldı, hepsi geçti (S7'de yalnızca Ars Technica yazı sayfası 405 verdi). Sonuçlar tabloda. Kayıtlar tests/fixtures altına alındı.
- 2026-10-05 · 0.2 · Sekiz kütüphanenin kurulu sürümü incelendi, docs/NOTLAR-kutuphaneler.md yazıldı. Ağsız örnekler çalıştırıldı. Not: openai 3.x ve anthropic 1.x httpx2 kullanıyor; anthropic create imzasında temperature yok.
- 2026-10-05 · 0.1 · git deposu açıldı, pyproject ve .gitignore yazıldı, paketler kuruldu (uv sync). İçe aktarma denetimi geçti.
- 2026-10-05 · plan · Plan belgeleri yazıldı. Kod yok.

## Sapmalar ve kararlar

Plandan her sapma buraya gerekçesiyle yazılır.

- **2026-10-06 · adım 9.2 · Önerilen video `video` bölümüne taşınır; başlığı özgün kalır.** Video haberi sıralamada "geri kalan"a düşer, günün videosu seçilince `bulletin_entries` içinde `video` bölümüne alınır ve "Tümünü göster" listesinde yinelenmez (toplam değişmez). Mesajda videonun kendi başlığı gösterilir (kullanıcı YouTube'da aynı başlığı görecek). Altyazı sınırı dolduğu için dökümü alınamayan video açıklamasından özetlenir ve kaydı `none` durumuyla açılır. "İzlemeye değmez" yanıtı kaydedilir, o video bir daha sorulmaz. Model hata verirse o gün video önerilmez; hat aynı bülten için yeniden çalışırsa bir kez daha denenir.
- **2026-10-06 · adım 9.1 · Döküm `[sn=1100] metin` biçiminde saklanır; günlük sınır olaylardan sayılır.** `docs/02` şemasındaki yorum `video_notes.transcript` için "[mm:ss] metin" diyor, `docs/04` bölüm 8.8 ise modele `[sn=...]` satırları veriyor; tek biçim tutmak için saniyeli biçim saklanır, mesajdaki `dd:ss` gösterimi şablonda üretilir. Altyazı isteği `events` tablosuna `transcript_request` olarak yazılır (başarısız istek de sayılır); sınır dolunca kayıt açılmaz, video ertesi gün yeniden denenebilir. Uzun videoda okunan dakika `items.extra.transcript_minutes` içinde durur.
- **2026-10-06 · adım 8.3 · "Araçlar" satırında başlık sürümün özgün adıdır.** `docs/05` bölüm 3.7 "Claude Code 2.1.290: ..." gösteriyor; ön değerlendirmenin Türkçeleştirdiği başlık yerine kaynağın verdiği "depo adı + sürüm" kullanılır, tek cümle yine değerlendirmeden gelir. "Tümünü göster" listesinde ve üst kademede Türkçe başlık kalır.
- **2026-10-06 · adım 8.2 · Karar verilmiş görevin düğmesi "artık geçerli değil" yanıtı alır.** Yaptım ya da Geç'e basıldıktan sonra klavye kalkar; eski bir mesajdan yeniden basılırsa durum değişmez (aç-kapa değildir, `docs/05` bölüm 5 karar düğmeleri). Model hata verirse görev o bülten için bir sonraki çalıştırmada yeniden denenir; "uygun değil" yanıtı yeniden sorulmaz. Aday "göz at" haberiyse metni görev için ayrıca okunur.
- **2026-10-06 · adım 8.1 · Yorum sayısı ağacın tamamından, metin üst düzey yorumlardan.** "5'ten az yorum" eşiği ve mesajdaki "(Hacker News, 212 yorum)" sayısı yanıt ağacındaki bütün yorumları sayar; modele yalnızca ilk 30 üst düzey yorum gider, 12.000 karakter sınırında yorum ortasından kesilmez. Reddit sınırı (bülten başına 1) `bulletins.stats.community_reddit` ile tutulur, hat yeniden başlasa da aşılmaz. Yorumlar çekilemezse ya da model yanıt vermezse sonuç yazılmaz, hat aynı bülten için yeniden çalışırsa bir kez daha denenir.
- **2026-10-06 · adım 7.3 · Hatırlatma yalnızca bugünün bülteni gönderildiyse çıkar; hepsi okunmamışsa metin kısalır.** `docs/01` D5 "o gün okunmamış mutlaka oku haberi varsa" diyor; bülten o gün hiç gönderilmediyse hatırlatılacak haber yoktur. Hiçbiri okunmadıysa "Bugünün 3 haberi seni bekliyor.", bir kısmı okunduysa "Bugünün 3 haberinden 2'si seni bekliyor." Mac hatırlatma saatinden sonra uyanırsa mesaj o gün içinde geç de olsa gider.
- **2026-10-06 · adım 7.2 · Sönüm kaçan haftalar için birikmez; ilk çalıştırmada uygulanmaz.** Mac haftalarca kapalı kaldıysa açılışta tek bir 0,95 çarpımı yapılır (kaçan bülten günleri gibi). `last_decay_week` hiç yokken yalnızca hafta kaydedilir. Oy değişiminde "eski etkiyi geri al" oyların farkı uygulanarak yapılır (+1 → −1 etikete −0,6); ağırlık sınıra dayanmışsa ya da arada sönüm olduysa geri alma tam aynı değere dönmez, sınırlar yine korunur.
- **2026-10-06 · adım 7.1 · Önerilen etiketin anahtarı sadeleştirilir; `/etiket <sözcük>` ada ve ipucuna da bakar.** Modelin önerdiği ad ("Bilgi Çıkarımı") `bilgi-cikarimi` anahtarına çevrilir (küçük harf, Türkçe harfler sadeleşir, en çok 40 karakter); yazımı farklı öneriler aynı anahtarda sayılır ve düğme verisi 64 baytı aşmaz. `/etiket docker` örneğindeki "docker" bir anahtar değil (`dagitim` etiketinin adında geçiyor); sözcük önce anahtarla, sonra anahtar, ad ve ipucunda aranır, birden çok etikete uyarsa bot hangilerine uyduğunu yazar ve hiçbirini değiştirmez. `tagadd:` düğmesi yalnızca o an öneri listesinde olan etiketi ekler.
- **2026-10-06 · adım 6.3 · `--sahte-telegram` kipinde hat kuru çalışır.** Bu kipte Telegram'a bağlanılmaz ve komut dinlenmez; zamanlayıcı bülteni günde bir kez kuru çalıştırır, mesajlar `out/bulten-YYYY-AA-GG.html` önizlemesine yazılır, hiçbir haber "gönderildi" diye işaretlenmez ve sahip eşleşmesi aranmaz. Gerekçe: geliştirme kipi gerçek veritabanında o günün bültenini "gönderildi" yaparsa kullanıcı gerçek bülteni alamazdı. `docs/05` bölüm 1'deki "dosyaya yazan" üçüncü Messenger bu önizlemedir, ayrı bir sınıf yazılmadı.
- **2026-10-06 · adım 6.3 · launchd görevi `uv` yerine sanal ortamdaki Python'u çalıştırır.** `ProgramArguments`: `.venv/bin/python -m haberajansi calistir` (planın "ortamdaki Python'un tam yolu" maddesi). `KeepAlive` açık, `ThrottleInterval` 30 sn; görevi durdurmanın yolu `scripts/uninstall_launchd.sh`. Kur betiğine yalnızca dosya üreten `--uret <dosya>` seçeneği eklendi.
- **2026-10-06 · adım 6.1 · Üç kez düşüp `failed` olan bülten kendiliğinden yeniden denenmez.** `docs/02` bölüm 8 "bir sonraki dakikada yeniden denenir, üç kez düşerse `failed` yapılır" diyor; `failed` olduktan sonra zamanlayıcı o gün yeniden başlatmaz, kullanıcı `/bulten` ile dener (sayaç sıfırlanır). Hat iptal edilirse (kapanış) model uyarıları gönderilmez; yalnızca hat kendi bitince gider.
- **2026-10-06 · adım 5.7 · Yanıtsız kalan görev `llm_calls` tablosuna `failed` durumuyla yazılır.** `docs/04` bölüm 5'teki durum listesinde yoktu; "bütün roller denendi ve `run_task` hata fırlattı" bilgisini ayrı sayaç tutmadan aynı tablodan okuyabilmek için eklendi (rol: görevin asıl rolü, model: `-`, `error`: hata sınıfı ve iletisi). `budget` gibi çağrı sayılmaz, kota ve maliyet sayaçlarına girmez. Anahtar sorunu bu satırın `AuthError:` önekinden anlaşılır; anahtar hiç yoksa mesaj "anahtarı yok", reddedildiyse "kabul edilmedi" der.
- **2026-10-06 · adım 5.7 · Ham bülten uyarısının sonu değişti.** `docs/05` bölüm 8'deki metin "/bulten ile yeniden deneyebilirsin" diye bitiyordu; bülten o gün zaten gönderilmiş olduğu için `/bulten` yalnızca aynı mesajları yeniden gönderir. Mesaj "Ayrıntı için /durum." diye bitiyor. Ham bülten gittiğinde ayrıca zincir uyarısı gönderilmez (aynı olay için iki mesaj olmasın); anahtar uyarısı yine gider. Kullanıcıya oturum sonunda bildirildi.
- **2026-10-06 · adım 5.7 · Kota mesajındaki saat eki okunuşa göre seçilir.** "09:14'te", "08:00'de", "09:30'da" (`render.at_time`). Rolün kendi `rpd` sınırına ulaşması da kota dolması sayılır ve aynı mesajı tetikler; haftalık özet ve öneri yalnızca sağlayıcının verdiği kota hatalarını (`quota_day`) sayar.
- **2026-10-06 · adım 5.5 · `/yardim` ve bot menüsü yalnızca yazılmış komutları listeler.** `docs/05` bölüm 6'daki listenin kalanı (`/hafta`, `/etiket`, `/kaynaklar`, `/kaynak_ekle`, `/ogren`, `/modeller`, `/ara`, `/sor`, `/hatirlatma`) kendi aşamalarında kayıt defterine eklenince kendiliğinden görünür. Yanıt olmayan düz metin şimdilik `/yardim` yönlendirmesi alır, arşiv sorusu 13.3'te. `/profil` metni en çok 1.500 karakterdir (`telegram.profile_max_chars`).
- **2026-10-06 · adım 5.4 · Klavye önce Telegram'ın bildirdiği güncel halinden çizilir.** `docs/05` bölüm 5 "hangi mesajın hangi habere ait olduğu `bulletin_messages` tablosundan bulunur" diyor. Basış güncellemesi mesajın o anki klavyesini taşıdığı için önce o kullanılır, yoksa tabloya bakılır; böylece yeniden gönderimden önceki eski mesajlardaki düğmeler de doğru çizilir. Kapanıştaki "Tümünü göster" yeni bir liste mesajı açar, listenin kendi sayfa düğmeleri o mesajı düzenler. Yeniden gönderim `bulletin_resent` olayı yazar, teslim bilgisini değiştirmez.
- **2026-10-06 · adım 5.3 · Gönderim hatası da bültenin düşme sayacına yazılır.** Gönderim yarıda kesilirse bülten `sending` aşamasında kalır ve sonraki denemede yalnızca kalan mesajlar gider; üç kez üst üste düşerse diğer aşamalardaki gibi `failed` olur ve `/bulten` kaldığı yerden sürdürür. Mesaj Telegram'a ulaşıp kimliği yazılamadan süreç ölürse o tek mesaj yeniden gidebilir; bu aralık tek bir veritabanı yazımı kadardır.
- **2026-10-06 · adım 5.2 · Liste mesajlarının başlığı.** `docs/05` bölüm 3.8 liste mesajına başlık vermiyor; "Geri kalanlar (N)" ve "Konu dışı sayılanlar (N)" yazılıyor, birden çok sayfa varsa "sayfa 2/3" ekleniyor. Sayfa 25 haber sayar (grup başlıkları sayılmaz); 3.800 karaktere sığmazsa başlıklar kısaltılır, haber atılmaz.
- **2026-10-06 · adım 5.1 · Karşılama metni bülten saatini ek almadan yazar.** `docs/05` bölüm 8 "ilk bültenin ne zaman geleceği" diyor; mesaj "Bülten her gün saat 08:00 için planlı; bot bilgisayarında çalışırken gelir" der, çünkü eşleştirme anında `calistir` süreci çalışmıyor olabilir. Telegram'dan değişen ayarlar `prefs.py` içinden okunur (`bulletin_time`, `paused`).
- **2026-10-06 · adım 3.8 · Günlük kota model başına hatırlanır; ayırt etme kuralı.** "O rolü günün geri kalanında dolu sayma" `llm_calls` içindeki `quota_day` satırına bakılarak yapılır ve sağlayıcı ile model adına göre eşleşir (rol adına göre değil), çünkü kota modele aittir. Gün yerel gündür (İstanbul); sağlayıcının kotası başka bir saatte sıfırlanıyorsa ertesi günün ilk çağrısı yeniden `quota_day` alır ve yedeğe geçilir. Bir 429'un günlük sayılması için iletide ya da hata ayrıntısında "per day", "daily" ya da "insufficient_quota" geçmesi ya da bildirilen beklemenin 10 dakikadan uzun olması gerekir; aksi halde dakikalık sayılır. Çalıştırıcıdaki 120 saniyelik zaman aşımı da geçici hata sayılır.
- **2026-10-05 · plan · Model uyarıları ve yeni yedek modeller (kullanıcı kararı).** Kullanıcı modelleri uygulayan oturumun seçmesini ve modelden yanıt alınamadığında haberdar edilmeyi istedi, çünkü ücretli plana geçme kararını buna göre verecek. Onaylanan kurallar: kota dolması, zincirin düşmesi, ham bülten ve anahtar sorunu için anında mesaj (tür başına günde en çok 1); tek seferlik yedeğe düşme yalnızca bülten başlığında not; 7 günün 3'ünde kota dolarsa haftada bir ücretli plan önerisi. Yedekler: `gemini-3.5-flash` (yeni `yedek` rolü) ve `gemini-3.1-flash-lite` (`yedek-ucuz`); zincir `kaliteli → yedek → hizli` ve `hizli → yedek-ucuz → yedek`. Bu, `docs/05` bölüm 8'deki "bot yalnızca şu durumlarda kendiliğinden yazar" listesini genişletir. Doğrulanacak varsayım: ücretsiz katmanda günlük kota model başına sayılıyor (AI Studio'daki sınır sayfasından, 15.2).
- **2026-10-05 · adım 4.9 · Odak ve Araçlar şablonları 5.2 yerine şimdi yazıldı.** Dağıtım bu bölümleri 4.5'te dolduruyor; şablonları olmasaydı o haberler önizlemede görünmezdi (hiçbir şey gizlenmez ilkesi). 5.2'de bu iki şablon için yalnızca beklenen metin dosyalı testler eklenecek. Kalan şablonlar (video, görev, Tümünü göster, Konu dışı) 5.2'de.
- **2026-10-05 · adım 4.9 · Ham bültenin temel yolu şimdiden çalışıyor.** Ön değerlendirmede model hiç yanıt vermezse (anahtar yok, kota dolu) `stats.model_unavailable` dolar, zenginleştirme atlanır ve ham bülten bileşilir: popülerliğe göre ilk 20 haber `raw` bölümüne yazılır, kalanı `rest` içinde kalır. D3 tablosunun diğer satırları ve testleri 14.1'de.
- **2026-10-05 · adım 4.9 · 3.800 karakter sınırı görünen metne göre ölçülür.** Telegram mesaj uzunluğunu etiketler ve bağlantı adresleri hariç sayar; uzun adresli bir "göz at" mesajı yoksa gereksiz yere kısalırdı. `bulten` komutu şimdilik yalnızca `--kuru` ile çalışır, gerçek gönderim 5.3'te bağlanacak.
- **2026-10-05 · Aşama 3-4 · Yeni sabitler ayar dosyalarına eklendi.** `settings.yaml`: `bulletin.max_failures`, `triage_batch`, `release_top_relevance`, `skim_refine_chars`, `raw_count` ve `scoring.feedback.total_clip`. `models.yaml`: `limits.call_timeout_s`, `rate_limit_wait_s`, `rate_limit_retries`. `docs/02` bölüm 6 ve `docs/04` bölüm 3'teki örnekler bu alanları içermiyor.
- **2026-10-05 · adım 4.5 · Geri bildirim terimi ve yeniden yükselme için teslim anı sinyalleri.** Puandaki geri bildirim, haberin etiket ağırlıklarının toplamı ile ana kaynağın `feedback_adj` değeridir, ±2,0 ile sınırlanır (`scoring.feedback.total_clip`). Yeniden yükselme kuralı için haberin teslim anındaki kaynak sayısı ve Hacker News puanı `score_parts.delivered` içinde saklanır (`repo_stories.mark_delivered`, adım 5.3'te gönderimden sonra çağrılacak). "Geri kalan"da gönderilmiş haber, kural tutmadıkça üst kademeye çıkmaz; pencerede yeni maddesi varsa yine "geri kalan"da görünür. Yeni maddesi olmayan haberlerden yalnızca son 3 günde gönderilmiş ve Hacker News maddesi olanlar yükselme için yeniden puanlanır.
- **2026-10-05 · adım 4.5 · Araçlar ve odak bölümleri dağıtımda şimdiden dolduruluyor.** Üst kademeye girmeyen sürümlerin ilk 3'ü `tools`, odak etiketi taşıyanların ilk 5'i `focus` bölümüne yazılır; ilgi puanı 8 ve üstü sürüm üst kademeye de adaydır (`bulletin.release_top_relevance`). Videolar şimdilik `rest` içinde, "Günün videosu" Aşama 9'da.
- **2026-10-05 · adım 4.3 · Sahte modelle üretilen sonuçlar gerçek modelle çalışırken sıfırlanır.** Kuru çalıştırma sahte modelle yapılınca değerlendirme, özet ve bülten ayıklama sonuçları veritabanında kalıyor; kural gereği değerlendirilmiş haber yeniden değerlendirilmediği için gerçek bültene "[sahte]" metinler sızardı. `stories.fake` sütunu (003 numaralı göç) ve maddelerdeki `extra.fake` işareti eklendi; gerçek modelle başlayan hat, gönderilmemiş haberlerdeki bu izleri temizler (`pipeline/fakes.py`).
- **2026-10-05 · adım 4.3 · Video, sürüm ve bülten sayısı başlıkla ya da modelle birleştirilmez.** Bunlar kendi bölümlerinde gösterildiği için yalnızca aynı adres üzerinden birleşirler (Hacker News gönderisi bağladığı videoyla); bülten sayısı her zaman kendi haberidir. Model kümelemesine pencerede yeni maddesi olan gönderilmemiş haberler ve son 3 günde gönderilenler ("eski", en çok 300) girer; grupta eski haber varsa yeniler ona katılır.
- **2026-10-05 · adım 4.2 · Bültenin penceresi madde ekleyen son aşamada kapanır.** `window_end` bülten ayıklama bittiğinde "şimdi" olarak güncellenir; bir bültenin maddeleri `fetched_at > window_start` ile seçilir. Böylece bu çalıştırmada çekilen maddeler ertesi günün penceresine yeniden girmez. Ayıklanan haberin `external_id` değeri sayının kimliği ve adresin özetidir, yeniden çalıştırmada çoğalmaz.
- **2026-10-05 · adım 3.3 · `run_task` ilk değişken olarak veritabanı bağlantısını alır.** İmza `run_task(conn, task, variables, *, bulletin_id=None, cfg=None)`. Sınır sayaçları ve kullanım kaydı `llm_calls` tablosunda olduğu için bağlantı açıkça verilir (`docs/04` bölüm 2'deki imza taslaktı).
- **2026-10-05 · adım 3.3 · Sahte sağlayıcının çağrıları kota ve maliyete sayılmaz.** Sahte kipte (`--sahte-model`) günlük sınırlar ve rpm beklemesi uygulanmaz; satırlar `provider='fake'` ile yazılır ve sayaç sorgularının dışında kalır. Böylece kuru çalıştırmalar gerçek kotayı tüketmez ve `/maliyet` yalnızca gerçek çağrıları gösterir.
- **2026-10-05 · adım 3.3 · Geçersiz çıktı yedek role geçmez; ücretli rol aylık bütçe dolunca atlanır.** İki kez geçersiz yanıt `InvalidOutput` olarak çağırana döner (model yanıt vermiştir, sorun kota değil). `free_tier: false` bir rolün fiilen ödenen aylık tutarı `monthly_budget_tl` değerine ulaşırsa o rol çağrılmaz, zincirdeki ücretsiz role geçilir. Bütçe uyarısı da fiilen ödenen tutara göre hesaplanır (`docs/04` bölüm 6; `docs/01` D2'deki "liste fiyatı karşılığı" ifadesi ücretsiz katmanda yanlış alarm verirdi).
- **2026-10-05 · adım 3.3 · `llm_calls.estimated` sütunu eklendi (002 numaralı göç).** Sağlayıcı token sayısı bildirmediğinde kayıt "tahmini" işaretlenebilsin diye (`docs/04` bölüm 6). Zaman aşımı, hız sınırı beklemesi ve yeniden deneme sayısı `models.yaml` içindeki `limits` altında varsayılanlı alanlar oldu (`call_timeout_s`, `rate_limit_wait_s`, `rate_limit_retries`).
- **2026-10-05 · adım 3.1 · "Bunu dene" şemasında adım sayısının alt sınırı 1.** İstem 3-6 adım istiyor, ama istemdeki örnek çıktı tek adımlı; örnek şemadan geçsin ve iki adımlı makul bir görev reddedilmesin diye şema 1-6 kabul ediyor. Liste alanlarında (etiket, terim, bölüm) fazla öğe yanıtı geçersiz kılmaz, baştan kesilir.
- **2026-10-05 · adım 3.6 · Anthropic adaptöründe sunucu tarafı `fallbacks` kullanılmıyor.** Red durumunda (`Refused`) kendi yedek zincirimiz sıradaki role geçer; beta uç noktasına bağımlılık eklenmedi.
- **2026-10-05 · adım 2.10 · Geçmiş maddeler ve görsel bağlantıları anma sayılmıyor.** İlk canlı çekimde eski bülten sayılarındaki bağlantılar bugünün tarihiyle 1.257 anma üretti, 553'ü `substackcdn.com` görseliydi. Karar: `is_backfill=1` maddelerden anma çıkarılmaz (kanıt, tarandığı günü yansıtmalı); görsel dosyalarına ve içerik dağıtım sunucularına (`cdn.`, `static01.`, `...cdn.com`) giden bağlantılar atlanır. Düzeltmeden sonra aynı çekim 19 anma üretti.
- **2026-10-05 · adım 2.10 · Genel site eşleşmesi alt alan adlarını da kapsar, barındırıcılar hariç.** `en.wikipedia.org` genel sayılır; `ad.substack.com`, `ad.github.io` gibi alt alan adı ayrı site olan barındırıcılarda yalnızca ana alan adı geneldir (`docs/03` bölüm 3.2 ile uyumlu). Bir anmanın gücü sonradan artarsa (hikâye 100 puanı geçerse) kayıt güncellenir, yeni satır eklenmez.
- **2026-10-05 · adım 2.9 · Sağlık sayacı günün ilk başarısız denemesinde artar.** "Gün içindeki bütün denemeler başarısızsa" kuralı şöyle uygulanıyor: o gün daha önce deneme yapıldıysa sayaç artmaz (ya başarılıydı ya da zaten arttı), aynı gün gelen başarılı çekim sayacı sıfırlar. Gün sonunu beklemeye gerek kalmıyor, sonuç aynı.
- **2026-10-05 · adım 2.9 · "Geçmiş" kuralı kaynak bazında.** Bir kaynak ilk kez çekiliyorsa (`last_ok_at` boş) pencere başlangıcından eski maddeleri geçmiştir; bu, sonradan eklenen deneme kaynaklarını da kapsar. Sonraki çekimlerde yalnızca pencere başlangıcından 7 günden eski maddeler geçmiş sayılır (`docs/02` bölüm 7).
- **2026-10-05 · adım 2.9 · `kaynaklar kontrol` kaynak listesini eşitler.** Komut madde ve sağlık bilgisi yazmaz, ama her komut gibi başlarken `sources.yaml` dosyasını veritabanına eşitler.
- **2026-10-05 · adım 2.3 · Akıştaki `comments` alanı tartışma adresi olarak alınır.** Lobsters akışında bağlantı dış yazıya, `comments` alanı Lobsters tartışmasına gidiyor. Bülten kategorisindeki maddelerin içerik bağlantıları `items.extra.links` içinde saklanır (en çok 150).
- **2026-10-05 · adım 0.4 · Google DeepMind 50. kaynak oldu.** S3 denemesinde akış `feedparser` ile ayrıştı. Plan bunu öngörüyordu (`docs/03` bölüm 1). Kaynak sayısı 50, günlük kaynak 47 oldu. `docs/03` ve `config/sources.yaml` güncellendi; `PLAN.md`, `docs/01` ve `docs/06` içindeki 49 ve 46 sayıları 50 ve 47 olarak okunur. Kabul eşiği (günlük kaynakların en az 42'si "tamam") aynı kaldı.
- **2026-10-05 · adım 0.4 · Ars Technica yazı sayfaları çekilemiyor (405, bot koruması).** Akışı tam metin verdiği için sayfa çekimine gerek yok, davranış değişmiyor. Başka bir kaynakta aynı durum olursa Ö5'teki "tam metni okuyamadım" yolu çalışır.
- **2026-10-05 · adım 0.4 · Reddit'in kendi medya adresleri dış bağlantı sayılmaz.** `i.redd.it`, `v.redd.it` ve `reddit.com` adreslerine giden `[link]` bağlantısında maddenin adresi gönderinin kendisi olur (`docs/03` bölüm 2.2'deki "Reddit dışına gidiyorsa" kuralının netleştirilmesi).
- **2026-10-05 · adım 0.2 · `openai` 3.x ve `anthropic` 1.x `httpx2` üzerine kurulu.** Kaynak çekme kodu `httpx` kullanır, model SDK'larına `httpx` nesnesi verilmez. Anthropic `messages.create` imzasında `temperature` yok; Anthropic adaptörü bu değeri göndermeyecek (`docs/NOTLAR-kutuphaneler.md`).

## Kullanıcıdan beklenenler

| Ne | Hangi adımda | Durum |
|---|---|---|
| Paket kurulum onayı | 0.1 | verildi (2026-10-05) |
| git kimliği (ayarlı değilse) | 0.1 | gerekmedi, genel ayarda vardı |
| Telegram botu ve belirteç | 15.1 | belirteç `.env` dosyasında dolu (2026-10-05, yalnızca varlığı denetlendi). Bağlantı doğrulaması (`doktor` Telegram satırı) 15.1'de |
| Gemini API anahtarı ve AI Studio sınırları | 15.2 | anahtar `.env` dosyasında dolu ve çalışıyor (2026-10-05, `doktor`). AI Studio'daki rpm ve rpd sınırları henüz alınmadı; kotanın model başına mı proje başına mı sayıldığı da oradan doğrulanacak |
| Ücretli plana geçme kararı | uyarı gelince | kullanıcı karar verir; uygulama yalnızca haber verir ve tahmini gösterir |
| Model seçimi (karşılaştırma raporuna göre) | 15.2 | uygulama bitince |
| launchd kurulumu için onay | 15.5 | uygulama bitince |

## Sonraya fikirler

Kapsam dışı ama akla gelen iyileştirmeler buraya yazılır, uygulanmaz.

- Ayda bir web aramasıyla "en çok takip edilen kaynaklar" taraması (model sağlayıcısının arama aracı gerekir, ücretli).
- Sesli bülten (Telegram sesli mesajı olarak).
- Mac kapalıyken de çalışması için ücretsiz bulut zamanlayıcısı (Reddit ve YouTube oradan engelleniyor).
