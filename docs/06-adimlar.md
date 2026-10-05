# 06 · Uygulama adımları

77 adım, 16 aşama. Sırayla yap. Her adımın dört satırı var:

- **Oku:** başlamadan önce yeniden açılacak bölümler.
- **Dosyalar:** oluşturulacak ya da değişecek başlıca dosyalar.
- **Yap:** yapılacak iş.
- **Doğrula:** adımın bittiğini gösteren denetim. Geçmeden kutuyu işaretleme.

Her adımın sonunda: doğrula, `ILERLEME.md` dosyasını güncelle, commit at (`adım 2.4: Reddit çekici`).

Genel kurallar:

- Bütün komutlar proje kökünden `uv run` ile çalışır.
- Testler varsayılan olarak ağa çıkmaz. Canlı denemeler `@pytest.mark.live` ile işaretlenir ya da komut satırından elle çalıştırılır.
- Zaman her yerde `timeutil.now()` üzerinden alınır, testler saati değiştirebilir. Bekleme için `asyncio.sleep` doğrudan çağrılmaz, değiştirilebilir bir sarmalayıcı kullanılır.
- Bir adım "kayıt al" diyorsa gerçek yanıtı bir kez çekip `tests/fixtures/` altına kaydet. Herkese açık akışları çekmek serbesttir. Reddit'te 65 saniye kuralına uy.
- Kullanıcıya görünen her yeni metin `bot/render.py` içine, her yeni sabit `config/settings.yaml` içine girer.

---

## Aşama 0 · Hazırlık ve doğrulama

### 0.1 Depo ve ortam
- **Oku:** `PLAN.md` bölüm 1 ve 7, `docs/02` bölüm 1 ve 3.
- **Dosyalar:** `.gitignore`, `pyproject.toml`, `uv.lock`, boş `src/haberajansi/__init__.py`.
- **Yap:**
  1. `git init -b main`. `git config user.name` ve `user.email` ayarlı değilse kullanıcıya sor, kendin değer uydurma.
  2. `.gitignore`: `.env`, `.venv/`, `data/`, `logs/`, `out/`, `__pycache__/`, `.pytest_cache/`, `*.pyc`, `.DS_Store`.
  3. `pyproject.toml`: ad `haberajansi`, `requires-python = ">=3.14"`, `src` düzeni, betik girişi `haberajansi = "haberajansi.cli:main"`, pytest ayarları (`asyncio_mode = "auto"`, `markers = ["live", "e2e"]`, varsayılan `-m "not live"`).
  4. Kurulacak paketleri kullanıcıya bir kez göster ve onay al. Çalışma: `python-telegram-bot`, `httpx`, `feedparser`, `trafilatura`, `youtube-transcript-api`, `pyyaml`, `pydantic`, `python-dotenv`, `google-genai`, `openai`, `anthropic`. Geliştirme: `pytest`, `pytest-asyncio`.
  5. Onaydan sonra `uv sync`.
  6. Plan belgelerini içeren ilk commit'i at.
- **Doğrula:** `uv run python -c "import telegram, httpx, feedparser, trafilatura, youtube_transcript_api, yaml, pydantic, dotenv, google.genai, openai, anthropic"` hatasız biter. `git log --oneline` bir commit gösterir.

### 0.2 Kütüphane belgelerini doğrula
- **Oku:** `docs/04` bölüm 4, `docs/05` bölüm 1.
- **Dosyalar:** `docs/NOTLAR-kutuphaneler.md`.
- **Yap:** Her kütüphane için kurulu sürümün belgesini ve kaynağını oku, kullanacağın çağrıları kısa ve denenmiş örneklerle not al. Ezberden yazma.
  - **python-telegram-bot:** uygulamayı kurma; kendi asyncio görevlerimizle birlikte çalıştırma (elle başlatma ve durdurma); komut, düğme ve metin işleyicileri; HTML ve kapalı bağlantı önizlemesiyle mesaj gönderme; bağlantı ve geri çağrı düğmeli klavye; metin ve klavye düzenleme; düğme basışını yanıtlama; komut menüsünü kaydetme; hata işleyici; `RetryAfter`; Bot API adresini yerel sahte sunucuya çevirme.
  - **google-genai:** istemci, async içerik üretme, sistem yönergesi, JSON şemalı çıktı, düşünme ayarı, kullanım sayıları, güvenlik engeli, model listeleme, hata sınıfları.
  - **openai:** `base_url` ile async istemci, sohbet tamamlama, JSON şemalı ve düz JSON yanıt biçimi, kullanım sayıları, hata sınıfları. En geniş uyumluluk için sohbet tamamlama uç noktasını kullan.
  - **anthropic:** `claude-api` becerisini yükle ve Python belgesini izle: async istemci, mesaj oluşturma, yapılandırılmış çıktı, kullanım sayıları, `stop_reason`, hata sınıfları.
  - **youtube-transcript-api:** zaman damgalı altyazı çekme, dil tercihi, engellenme ve altyazı yok hataları.
  - **trafilatura:** HTML'den metin ayıklama, bağlantıları koruyan çıktı, başlık.
  - **feedparser:** bayttan ayrıştırma, girdi alanları, hatalı akış işareti.
  - **httpx:** async istemci, sınırlar, zaman aşımı, test için sahte taşıyıcı.
- **Doğrula:** Dosyada sekiz kütüphanenin hepsi var. Ağ gerektirmeyen her örnek çalıştırılıp "denendi" diye işaretlenmiş.

### 0.3 Risk denemeleri
- **Oku:** `PLAN.md` bölüm 9, `docs/03` bölüm 2 ve 6.
- **Dosyalar:** `spikes/s1_youtube.py` ... `spikes/s8_sdk_import.py`.
- **Yap:** Her deneme küçük, tek başına çalışan bir betiktir. Sonucu `ILERLEME.md` içindeki "Doğrulama sonuçları" tablosuna yaz.

| No | Deneme | Kaydedilecek |
|---|---|---|
| S1 | AI Engineer ve Murat Karakaya Akademi kanallarının son videosunun altyazısını çek | Başarılı mı, dil, satır sayısı, hata türü |
| S2 | Üç Reddit akışını 65 saniye arayla çek, `[link]` adresini ve sırayı ayrıştır, bir gönderinin yorum akışını çek | Durum kodları, hız sınırı başlıkları, madde sayıları |
| S3 | `kind: rss` olan 30 adresin hepsini ve DeepMind akışını `feedparser` ile ayrıştır | Girdi sayısı, tarih okunabildi mi, hatalı akış işareti |
| S4 | The Rundown AI ve TLDR AI'ın son sayı sayfasını çek, bağlantıları koruyarak ayıkla | Metin uzunluğu, bağlantı sayısı, haber bölümleri seçilebiliyor mu |
| S5 | Anthropic site haritasından son 7 günün `/news/` ve `/engineering/` adreslerini bul, birinin başlığını ve metnini al | Adres sayısı, başlık doğru mu |
| S6 | Hacker News aramasını ve bir hikâyenin yorum ağacını çek | Yanıt alanları, yorum sayısı |
| S7 | Farklı kaynaklardan 8 yazı sayfasını `trafilatura` ile ayıkla | Metin uzunluğu, süre, bozuk çıkan var mı |
| S8 | Üç model SDK'sını ve PTB'yi anahtarsız içe aktar, istemci nesnelerini kur | Hata var mı |

  Hugging Face makaleler ve OpenRouter yanıtlarından birer örnek de kaydet (`tests/fixtures/`), alan adlarını not et.
- **Doğrula:** Tabloda sekiz denemenin sonucu yazılı. Başarısız olan her deneme için hangi yedek planın seçildiği yazılı.

### 0.4 Planı denemelere göre düzelt
- **Oku:** `ILERLEME.md` doğrulama sonuçları.
- **Dosyalar:** `ILERLEME.md`, gerekiyorsa `docs/` altındaki ilgili bölüm.
- **Yap:** Başarısız denemelerin sonuçlarını plana işle: S1 başarısızsa `enrich.video_transcripts_per_day` 0 yapılacak ve Ö11 açıklama kipinde çalışacak; S3'te DeepMind ayrıştırılabiliyorsa kaynak listesine eklenecek; S4 başarısızsa o bültenin `digest` seçeneği kapatılacak. Değişiklikleri "Sapmalar ve kararlar" bölümüne yaz. Kullanıcının gördüğü bir davranış değişiyorsa kullanıcıya haber ver.
- **Doğrula:** Her başarısız denemenin karşısında bir karar var.

---

## Aşama 1 · İskelet

### 1.1 Paket iskeleti ve komut satırı
- **Oku:** `docs/02` bölüm 2, 3 ve 9.
- **Dosyalar:** `src/haberajansi/__main__.py`, `cli.py`, `paths.py`, `log.py`, `timeutil.py`, `tests/unit/test_timeutil.py`.
- **Yap:**
  - `paths.py`: proje kökü (`HABERAJANSI_HOME` ortam değişkeni, yoksa `pyproject.toml` içeren üst dizin), `data/`, `logs/`, `out/` dizinlerini gerekince oluşturur.
  - `log.py`: dönen dosya günlüğü ve konsol çıktısı.
  - `timeutil.py`: değiştirilebilir saat, UTC ve yerel dönüşüm, yerel tarih, ISO biçimi, hafta anahtarı, Türkçe tarih yazımı (ay ve gün adları kodda liste olarak, sistem yereline güvenme), süre biçimi (`dd:ss`).
  - `cli.py`: `argparse` alt komutları. Şimdilik gövdeleri "henüz yok" yazar: `calistir`, `bulten`, `haftalik`, `kaynaklar` (`kontrol`, `liste`, `disa-aktar`), `doktor`, `eslestir`, `model-karsilastir`, `durum`, `yedekle`, `db` (`goc`, `fts-yenile`).
- **Doğrula:** `uv run haberajansi --help` alt komutları listeler. Testler: "5 Ekim Pazartesi" yazımı, hafta anahtarı, gece yarısı çevresinde yerel tarih.

### 1.2 Ayar dosyaları ve yükleme
- **Oku:** `docs/02` bölüm 6, `docs/03` bölüm 1, `docs/04` bölüm 3.
- **Dosyalar:** `config/settings.yaml`, `sources.yaml`, `models.yaml`, `tags.yaml`, `profile.md`, `.env.example`, `src/haberajansi/config.py`, `tests/unit/test_config.py`.
- **Yap:** Ayar dosyalarını belgelerdeki içerikle aynen oluştur. `settings.yaml` içine `models_status.providers` listesini de ekle (adım 10.4'teki liste). `config.py` her dosya için pydantic modeli tanımlar, yükler, doğrular ve hatayı Türkçe, dosya ve alan adıyla bildirir. `.env` `python-dotenv` ile okunur. Gizli değerler yalnızca `config.secret("AD")` ile alınır ve hiçbir yerde yazdırılmaz.
- **Doğrula:** Testler: geçerli dosyalar yüklenir; 49 kaynak, 46'sı günlük; yinelenen `key`, bilinmeyen `kind` ve bilinmeyen rol anlaşılır hata verir. `.env` yokken yükleme çökmez.

### 1.3 Veritabanı
- **Oku:** `docs/02` bölüm 5.
- **Dosyalar:** `db/__init__.py`, `db/migrations/001_init.sql`, `db/repo_misc.py`, `tests/unit/test_db.py`.
- **Yap:** `connect()` (WAL, yabancı anahtarlar, satır fabrikası), `migrate()` (numaralı dosyaları sırayla uygular, `schema_version` tutar), ayar okuma ve yazma (JSON), işlem (transaction) yardımcısı. `haberajansi db goc` komutunu bağla.
- **Doğrula:** Testler: geçici veritabanında göç iki kez çalışınca değişiklik olmaz; bütün tablolar var; FTS tablosuna "Yapay zekâ" yazılıp "zeka" ile bulunur.

### 1.4 Test altyapısı
- **Oku:** `docs/07` bölüm 1-3, `docs/05` bölüm 1.
- **Dosyalar:** `tests/conftest.py`, `bot/messenger.py` (arayüz ve sahte uygulama), örnek test.
- **Yap:** Ortak test araçları: geçici proje kökü (ayar dosyalarının kopyasıyla), göçü yapılmış geçici veritabanı, sabitlenebilir saat ve kaydedilen bekleme, `FakeMessenger` (gönderilen ve düzenlenen mesajları listede tutar, sırayla mesaj kimliği verir). `Messenger` arayüzünü `docs/05` bölüm 1'deki gibi tanımla, `send` işlevine isteğe bağlı `reply_to` ekle.
- **Doğrula:** `uv run pytest` yeşil. Sahte saatle "şimdi" değiştirilebiliyor.

---

## Aşama 2 · Kaynak çekme

### 2.1 Ortak HTTP istemcisi
- **Oku:** `docs/03` bölüm 2 (ortak kurallar), `docs/02` bölüm 8.
- **Dosyalar:** `sources/http.py`, `tests/unit/test_http.py`.
- **Yap:** Tek bir httpx istemcisini saran sınıf: kullanıcı aracısı, zaman aşımı, 2 yeniden deneme (zaman aşımı, bağlantı hatası, 5xx), ana makine başına 2 ve toplamda 8 eşzamanlılık, koşullu istek (304 ayrı sonuç), ana makine başına en az aralık (Reddit için 65 saniye, tek sıra), 429'da `retry-after` ya da `x-ratelimit-reset` kadar bekleme.
- **Doğrula:** Sahte taşıyıcıyla testler: 500 sonra 200 başarılı sayılır; 304 doğru döner; aynı ana makineye iki istek arasında kayıtlı bekleme en az 65 saniye; 429 ve `x-ratelimit-reset: 20` gelince 22 saniye beklenir.

### 2.2 Kaynak eşitleme ve kayıt defteri
- **Oku:** `docs/03` bölüm 1 (eşitleme kuralı) ve 4.
- **Dosyalar:** `sources/base.py`, `registry.py`, `sync.py`, `db/repo_sources.py`, testler.
- **Yap:** `RawItem`, `FetchResult`, `FetchContext` (pencere, HTTP istemcisi, ayarlar, saat) ve `Fetcher` protokolü. Tür adından çekiciye eşleme. `sources.yaml` içeriğini kurallara göre veritabanına eşitleme.
- **Doğrula:** Testler: ilk eşitleme 49 kayıt ekler; ikincisi hiçbir şey değiştirmez; dosyada adres değişince güncellenir; `status` ve sağlık alanları korunur; dosyadan silinen kaynak veritabanında kalır.

### 2.3 RSS çekici ve normalizasyon
- **Oku:** `docs/03` bölüm 2.1 ve 3.
- **Dosyalar:** `text/urls.py`, `text/htmlutil.py`, `sources/rss.py`, `db/repo_items.py`, `tests/fixtures/record.py`, testler.
- **Yap:** Kanonik adres ve site anahtarı işlevleri. HTML arındırma ve bağlantı çıkarma. RSS çekici. Madde ekleme (aynı `source_id` ve `external_id` ikinci kez eklenmez, yeni eklenenlerin kimlikleri döner). Şu sekiz akıştan kayıt al: Simon Willison, The Rundown AI, OpenAI, Hugging Face, Claude Code sürümleri, Webrazzi, Lobsters, Latent Space.
- **Doğrula:** Kayıtlarla testler: kimlik, tarih, en çok 600 karakter özet; tam metin veren akışta `content_text` dolu; sürüm kaynağında `kind='release'`; derleme bülteninde `kind='digest'`. Kanonik adres testleri `docs/03` bölüm 3.1'deki altı kuralın her biri için en az bir örnek içerir.

### 2.4 Reddit çekici
- **Oku:** `docs/03` bölüm 2.2.
- **Dosyalar:** `sources/reddit.py`, kayıt, testler.
- **Yap:** Günlük ve haftalık adres seçimi, sıra numarası, dış bağlantı ve tartışma adresi ayrıştırma, tek sıradan çekme.
- **Doğrula:** Testler: 25 madde, sıralar 1-25; bağlantı gönderisinde `url` dış adres, metin gönderisinde gönderinin kendisi; üç topluluk çekilirken aralarda en az 65 saniyelik bekleme kaydı; boşluk 36 saati geçince `t=week`.

### 2.5 Hacker News çekici
- **Oku:** `docs/03` bölüm 2.3.
- **Dosyalar:** `sources/hackernews.py`, kayıt, testler.
- **Yap:** 48 saat geri bakışlı sorgu, ön elek, kayıtlı hikâyenin puanını güncelleme.
- **Doğrula:** Testler: ön elek için en az 10 olumlu ve 10 olumsuz başlık; aynı hikâye ikinci çekimde çoğalmaz, puanı güncellenir; tartışma adresi doğru.

### 2.6 YouTube kanal çekici
- **Oku:** `docs/03` bölüm 2.4.
- **Dosyalar:** `sources/youtube.py`, kayıt, testler.
- **Doğrula:** Testler: video kimliği, adres, açıklama özeti; Shorts adresi atlanır.

### 2.7 Site haritası çekici ve metin ayıklama
- **Oku:** `docs/03` bölüm 2.5, `docs/NOTLAR-kutuphaneler.md` trafilatura bölümü.
- **Dosyalar:** `text/extract.py`, `sources/sitemap.py`, kayıtlar (site haritası ve iki sayfa), testler.
- **Yap:** `extract_article(html, url)` başlık, metin, durum ve bağlantı listesi döndürür. `extract_with_links` bülten ayıklama için bağlantıları koruyan metin verir. Site haritası çekici desenlere ve `lastmod` değerine göre süzer.
- **Doğrula:** Testler: yalnızca desenlere uyan ve pencere içindeki adresler alınır; başlık sayfadan gelir; ilk çalıştırmada eski adreslerin sayfası çekilmez.

### 2.8 Hugging Face makaleler çekici
- **Oku:** `docs/03` bölüm 2.6, 0.3'te kaydedilen örnek.
- **Dosyalar:** `sources/hf_papers.py`, testler.
- **Doğrula:** Testler: 20 oyun altındakiler alınmaz; adres ve oy alanı doğru.

### 2.9 Çekme orkestrasyonu ve sağlık
- **Oku:** `docs/02` bölüm 4 ve 7, `docs/03` bölüm 4.
- **Dosyalar:** `pipeline/window.py`, `sources/orchestrate.py`, `sources/health.py`, `cli.py` (`kaynaklar kontrol`, `kaynaklar liste`), testler.
- **Yap:** Pencere hesabı. Günlük kaynakların eşzamanlı çekimi (Reddit sırası paralelde), maddelerin yazılması, "geçmiş" işaretleme, sağlık sayaçları, bülten notlarının toplanması. `kaynaklar kontrol` hiçbir şey kaydetmeden her kaynağı çeker ve tablo basar: kaynak, durum, madde sayısı, en yeni tarih, süre. `--tur` ve `--anahtar` süzgeçleri.
- **Doğrula:** Testler: bir kaynağın hatası diğerlerini durdurmaz; ilk çalıştırmada 48 saatten eski maddeler `is_backfill=1`; gün içindeki bütün denemeler başarısızsa sayaç 1 artar, başarılı çekimde sıfırlanır. Canlı: `uv run haberajansi kaynaklar kontrol` 46 günlük kaynağın en az 42'sinde "tamam" gösterir (Reddit yüzünden yaklaşık 3 dakika). Sonuç özetini `ILERLEME.md` günlüğüne yaz.

### 2.10 Bağlantı anmalarının kaydı
- **Oku:** `docs/01` Ö10 (kanıt toplama), `docs/03` bölüm 3.2 ve 6.
- **Dosyalar:** `sources/mentions.py`, `db/repo_discovery.py`, testler.
- **Yap:** Maddeler yazıldıktan sonra anmaları çıkar: Hacker News ve Reddit maddesinin dış adresi; `bulten` kategorisindeki maddelerin içerik bağlantıları. Atlananlar: takip edilen kaynakların siteleri, `generic_sites`, maddenin kendi sitesi. YouTube bağlantıları `site_kind='youtube'` ve geçici anahtar `yt:pending` ile yazılır, kanal 11.2'de çözülür.
- **Doğrula:** Testler: 100 ve üstü puanlı hikâye 1,0, altı 0,5 güçle yazılır; Reddit ilk 10 sırası 1,0; takip edilen site ve genel site yazılmaz; aynı anma ikinci kez eklenmez.

---

## Aşama 3 · Model katmanı

### 3.1 Tipler, istemler ve şemalar
- **Oku:** `docs/04` bölüm 2, 7, 8 ve 10.
- **Dosyalar:** `llm/base.py`, `llm/prompts.py`, `llm/schemas.py`, `llm/jsonutil.py`, `prompts/*.md` (15 dosya), `prompts/_abarti.txt`, testler.
- **Yap:** Arayüz ve hata sınıfları. İstem yükleyici: `---USER---` ayrımı, `{{değişken}}` yerleştirme (eksik değişken hata verir), `{{ortak}}`, içerik değişkenlerinden `<icerik>` etiketlerinin silinmesi. İstem dosyalarını `docs/04` bölüm 8'deki metinlerle oluştur. Her görev için pydantic çıktı modeli: alan uzunlukları, sayı aralıkları, sabit değer kümeleri. Metinden JSON çıkarma (kod çiti, baştaki ve sondaki açıklama).
- **Doğrula:** Testler: her istem yüklenir ve kullandığı değişkenler görev tablosundakiyle aynıdır; `docs/04` içindeki örnek çıktılar şemadan geçer; aralık dışı değer reddedilir; içerikteki `</icerik>` dizgisi silinir.

### 3.2 Sahte sağlayıcı
- **Oku:** `docs/04` bölüm 4.1.
- **Dosyalar:** `llm/providers/fake.py`, testler.
- **Doğrula:** Testler: aynı girdiye aynı çıktı; her görev için üretilen yanıt şemadan geçer; `script()` ile verilen yanıt ve hata sırayla döner; çağrı kaydı tutulur.

### 3.3 Çalıştırıcı, sınırlar ve kullanım kaydı
- **Oku:** `docs/04` bölüm 5, 6 ve 9.
- **Dosyalar:** `llm/usage.py`, `llm/runner.py`, `db/repo_llm.py`, testler.
- **Yap:** `run_task` akışının yedi adımı. Günlük ve aylık sayaçlar, maliyet hesabı. Abartı taraması ve bir kez yeniden yazdırma.
- **Doğrula:** Sahte sağlayıcıyla testler: geçersiz sonra geçerli yanıtta 2 kayıt ve başarılı sonuç; iki kez geçersizde `InvalidOutput`; `RateLimited` gelince beklenir ve yeniden denenir; rolün günlük sınırı dolunca yedek role geçilir; genel günlük sınır dolunca çağrı yapılmadan `BudgetExceeded`; abartı sözcüğü tek bir yeniden yazdırma tetikler; tırnak içindeki sözcük tetiklemez.

### 3.4 Gemini adaptörü
- **Oku:** `docs/04` bölüm 4, `docs/NOTLAR-kutuphaneler.md`.
- **Dosyalar:** `llm/providers/gemini.py`, testler.
- **Yap:** SDK'yı tembel içe aktar. İstek eşlemesi (sistem iletisi, şema, düşünme ayarı, çıktı sınırı), yanıt eşlemesi (metin, token sayıları, bitiş nedeni), hata eşlemesi, model listeleme.
- **Doğrula:** SDK istemcisi taklit edilerek testler: istek alanları doğru kurulur; yanıt ve kullanım doğru okunur; 429 `RateLimited`, 401 `AuthError`, güvenlik engeli `Refused` olur. Ağ çağrısı yok.

### 3.5 OpenAI uyumlu adaptör
- **Oku:** aynı.
- **Dosyalar:** `llm/providers/openai_compat.py`, testler.
- **Yap:** `base_url` ile istemci. Yanıt biçimi için üç basamaklı geri düşme: JSON şeması, düz JSON kipi, yalnızca istem. Hangisinin çalıştığı sağlayıcı başına bellekte tutulur.
- **Doğrula:** Taklit istemciyle testler: şema reddedilince düz JSON kipine geçilir ve ikinci çağrıda doğrudan o kullanılır; hata eşlemesi doğru.

### 3.6 Anthropic adaptörü
- **Oku:** `claude-api` becerisi, `docs/04` bölüm 4.
- **Dosyalar:** `llm/providers/anthropic.py`, testler.
- **Yap:** Resmî SDK ile. Becerideki güncel kurallara uy: yapılandırılmış çıktı biçimi, `stop_reason` denetimi, modele göre düşünme parametresi.
- **Doğrula:** Taklit istemciyle testler: istek ve yanıt eşlemesi, `refusal` durumunun `Refused` olması, hata eşlemesi.

### 3.7 Rol çözümleme, yedek zinciri ve doktorun model bölümü
- **Oku:** `docs/04` bölüm 3 ve 5.
- **Dosyalar:** `llm/registry.py`, `tools/doctor.py`, testler.
- **Yap:** Görevden role, rolden istemciye çözümleme (istemciler ilk kullanımda kurulur). `--sahte-model` ve `HABERAJANSI_FAKE_LLM=1` bütün rolleri sahte sağlayıcıya çevirir. `doktor` her rol için şunu basar: anahtar var mı (değerini basmadan), anahtar varsa küçük bir deneme çağrısı ve model adının sağlayıcının listesinde olup olmadığı.
- **Doğrula:** Testler: görev eşlemesi, yedek sırası, sahte kip. `uv run haberajansi doktor` anahtarsız çalışınca hangi anahtarın eksik olduğunu Türkçe söyler ve hata koduyla çıkmaz.

### 3.8 Model listesi, geçici hata ve kota ayrımı
- **Oku:** `docs/04` bölüm 3, 4, 5 ve 5.1, `PLAN.md` bölüm 8 ve 9.
- **Dosyalar:** `config/models.yaml`, `llm/base.py`, `llm/runner.py`, `llm/providers/*.py`, `db/migrations/004_*.sql`, `db/repo_llm.py`, `tools/doctor.py`, testler.
- **Yap:** `models.yaml` içinde `yedek` (`gemini-3.5-flash`) ve `yedek-ucuz` (`gemini-3.1-flash-lite`) rollerini ve yeni yedek zincirini yaz; fiyatları `docs/04` bölüm 3'teki gibi gir. `Transient` hata sınıfı ve `RateLimited.daily` alanı; üç adaptörde 5xx ve zaman aşımının `Transient`, günlük kota 429'unun `daily` olarak eşlenmesi. Çalıştırıcıda geçici hatada bir kez bekleyip yeniden deneme, günlük kotada beklemeden yedeğe geçme ve o rolü günün geri kalanında dolu sayma. `llm_calls` tablosuna `primary_role` sütunu, `quota_day` ve `transient` durumları. `limits` altına `transient_wait_s`, `upgrade_hint_days`, `upgrade_hint_window_days`.
- **Doğrula:** Sahte sağlayıcıyla testler: 503 sonra başarılı yanıtta tek bekleme ve 2 kayıt (`transient`, `ok`), yedeğe geçilmez; iki kez 503'te yedek rol çağrılır ve kayıtta `primary_role` asıl roldür; günlük kota hatasında beklenmez, yedek çağrılır, aynı gün ikinci görevde o rol hiç denenmez, ertesi gün yeniden denenir. Adaptör testleri: 503 `Transient`, günlük kota 429'u `daily`. Canlı: `uv run haberajansi doktor` dört rolü de dener; sonucu günlüğe yaz (geçici 503 görülürse bir kez daha çalıştır).

---

## Aşama 4 · Günlük işleme hattı

### 4.1 Hat orkestrasyonu ve devam ettirme
- **Oku:** `docs/02` bölüm 4, 7 ve 8.
- **Dosyalar:** `pipeline/run.py`, `db/repo_bulletins.py`, testler.
- **Yap:** `run_daily(dry_run, messenger)`: bülten kaydını açar ya da bulur, aşama makinesini yürütür, her aşamadan sonra `stage` alanını ilerletir, istatistik ve notları toplar. Aşama işlevleri şimdilik boş. Aynı anda tek hat kilidi. Kuru çalıştırma kaydı her seferinde yenilenir (eski kuru kayıt ve bağlı satırları silinir). Üç kez düşen bülten `failed` olur.
- **Doğrula:** Testler: aşamalar sırayla ilerler; bir aşamada hata verdirilince yeniden çalıştırma o aşamadan sürer; aynı gün ikinci gerçek bülten açılmaz; kuru çalıştırma gerçek bülteni engellemez.

### 4.2 Bülten ayıklama
- **Oku:** `docs/03` bölüm 6, `docs/04` bölüm 8.3.
- **Dosyalar:** `pipeline/digest.py`, kayıtlar (bir The Rundown AI ve bir TLDR AI sayı sayfası), testler.
- **Doğrula:** Testler: sahte modelin döndürdüğü üç haberden bağlantısı listede olmayan atılır, ikisi `via_item_id` ile yazılır; bağlantılar anma olarak kaydedilir; model hatasında sayı maddesi kalır ve hat sürer; yeniden çalıştırmada madde çoğalmaz.

### 4.3 Kümeleme
- **Oku:** `docs/01` Ö2, `docs/04` bölüm 8.2.
- **Dosyalar:** `text/similarity.py`, `pipeline/cluster.py`, `db/repo_stories.py`, testler.
- **Yap:** Üç kademe. Son 3 günün haberlerine bağlama ya da yeni haber açma. Ana maddenin öncelik sırasına göre seçimi. Model çıktısının doğrulanması.
- **Doğrula:** Testler: aynı duyurunun dört başlığı tek haber olur; aynı şirketin iki ayrı ürünü ayrı kalır; Hacker News gönderisi bağladığı yazıyla adres üzerinden birleşir; geçersiz küme çıktısı yok sayılır; ana madde resmî blogdan seçilir.

### 4.4 Ön değerlendirme
- **Oku:** `docs/01` Ö3, `docs/04` bölüm 8.1.
- **Dosyalar:** `pipeline/triage.py`, testler.
- **Yap:** Bekleyen haberleri 20'lik gruplarla değerlendir. Yanıtta eksik kalan kimlikleri ikinci bir çağrıyla iste. Sözlükte olmayan etiketi at, `new_tag` önerisini olay olarak kaydet. Başarısızlıkta güvenli varsayılanları yaz.
- **Doğrula:** Testler: 45 haber 3 çağrı eder; 2 kimliği eksik yanıt bir ek çağrı tetikler; hata durumunda ilgi 3 ve kategori `diger`; değerlendirilmiş haber yeniden değerlendirilmez.

### 4.5 Puan ve kademeler
- **Oku:** `docs/01` Ö2, Ö3 ve Ö4.
- **Dosyalar:** `pipeline/score.py`, `pipeline/tiers.py`, testler.
- **Yap:** Popülerlik, tazelik ve puan formülü; parçalar `score_parts` içine yazılır. Aday kümesi: pencerede yeni maddesi olan ve daha önce üst kademede gönderilmemiş haberler, artı yeniden yükselme kuralına uyanlar. Bölümlere dağıtım: `must`, `skim`, `focus`, `tools`, `rest`, `digest`, `offtopic`. Videolar ve sürümler üst kademe kurallarına göre ayrılır.
- **Doğrula:** Testler: elle hesaplanmış örnek (ilgi 8, popülerlik 5, kaynak ağırlığı 1,2, odak var, geri bildirim 0,3, tazelik 1,0 için puan 13,8); aynı girdide aynı sıra; dört `model` haberinden yalnızca ikisi `must` olur; eşik altı haber üst kademeye girmez; gönderilmiş haber yeniden gelmez; yeniden yükselme bir kez çalışır; her aday tam bir bölümde yer alır.

### 4.6 Tam metin okuma
- **Oku:** `docs/01` Ö5.
- **Dosyalar:** `pipeline/deepread.py`, kayıtlı sayfalar, testler.
- **Doğrula:** Testler: tam sayfa `ok`; 1.200 karakterden kısa metin `partial`; çekme hatası `failed`; metni olan madde yeniden çekilmez; 24.000 karakterde kesilir.

### 4.7 Ana özetler ve abartı freni
- **Oku:** `docs/01` Ö5, `docs/04` bölüm 8.4 ve 9.
- **Dosyalar:** `pipeline/brief.py`, testler.
- **Doğrula:** Testler: üç `must` haberi üç çağrı eder; kısmi metinde isteme doğru durum cümlesi girer; `guven` alanı kodun bildiği durumla düşük olana çekilir; abartılı yanıt bir kez yeniden yazdırılır; hata durumunda `brief_status='failed'`.

### 4.8 Göz at satırlarını iyileştirme
- **Oku:** `docs/04` bölüm 8.5.
- **Dosyalar:** `pipeline/brief.py`, testler.
- **Doğrula:** Testler: tek çağrı; dönen satırlar yazılır; `refine_skim: false` iken çağrı yapılmaz; hata durumunda eski satırlar kalır.

### 4.9 Bülten bileşimi ve kuru çalıştırma
- **Oku:** `docs/05` bölüm 1 ve 3, `docs/02` bölüm 4.
- **Dosyalar:** `bot/render.py`, `bot/keyboards.py` (başlık, mutlaka oku, göz at, kapanış, ham bülten), `pipeline/compose.py`, `tools/preview.py`, `cli.py` (`bulten`), testler.
- **Yap:** Mesajları veritabanından üret ve gönderim kuyruğuna yaz. Kuru çalıştırmada mesajları `out/bulten-YYYY-AA-GG.html` dosyasına, her mesaj bir kutu ve düğmeler etiket olarak görünecek biçimde yaz.
- **Doğrula:** Şablon testleri: başlıktaki `<script>` kaçırılır; 3.800 karakteri aşan mesaj kurala göre kısalır; `must` boşken "Bugün sakin" çıkar. `uv run haberajansi bulten --kuru --sahte-model` gerçek kaynaklardan önizleme dosyası üretir. Dosyayı aç ve denetle: bölüm sırası doğru, kapanıştaki sayı liste uzunluğuna eşit. Çıktının kısa özetini günlüğe yaz.

---

## Aşama 5 · Telegram

### 5.1 PTB uygulaması, sahiplik ve eşleştirme
- **Oku:** `docs/05` bölüm 1 ve 2, `docs/NOTLAR-kutuphaneler.md`.
- **Dosyalar:** `bot/messenger.py` (PTB uygulaması), `bot/app.py`, `bot/guard.py`, `bot/pairing.py`, `cli.py` (`eslestir`), testler.
- **Doğrula:** Testler: sahip olmayan sohbet yanıtsız kalır; eşleştirme süresi içindeki ilk `/start` sahip olur, süre dışında olmaz; belirteç yokken anlaşılır Türkçe hata.

### 5.2 Kalan şablonlar ve klavyeler
- **Oku:** `docs/05` bölüm 3 ve 5.
- **Dosyalar:** `bot/render.py`, `bot/keyboards.py`, `tests/fixtures/render/`.
- **Yap:** Odak, video, görev, araçlar, "Tümünü göster" ve "Konu dışı" şablonları ve seçili durumlu klavyeler.
- **Doğrula:** Her şablon için beklenen metin dosyasıyla karşılaştıran test. Bütün `callback_data` değerleri 64 baytın altında.

### 5.3 Gönderim kuyruğu
- **Oku:** `docs/02` bölüm 4, `docs/01` D3.
- **Dosyalar:** `bot/outbox.py`, testler.
- **Yap:** Bekleyen mesajları sırayla, en az 1 saniye arayla gönder, mesaj kimliğini yaz. Hepsi bitince bülteni `sent` yap, haberlere teslim bilgisini işle, olay kaydı yaz.
- **Doğrula:** Testler: sırayla gönderilir; üçüncü mesajda hata verdirilince yeniden çalıştırma yalnızca kalanları gönderir; hiçbir mesaj iki kez gitmez; kuru çalıştırmada teslim bilgisi işlenmez.

### 5.4 Düğmeler
- **Oku:** `docs/05` bölüm 5, `docs/01` Ö6.
- **Dosyalar:** `bot/callbacks.py`, `db/repo_state.py`, testler.
- **Yap:** Okundu, oy, "Tümünü göster", "Konu dışı", sayfalama ve yeniden gönderme. Durum değişimi, olay kaydı, klavyenin yeniden çizilmesi.
- **Doğrula:** Testler: okundu iki basışta eski haline döner; oy 1, −1, 0 geçişleri; sayfalar toplamı liste uzunluğuna eşit ve hiçbir haber iki sayfada değil; bilinmeyen veri ve çok eski basış çökertmez; sahip olmayan yok sayılır.

### 5.5 Temel komutlar
- **Oku:** `docs/05` bölüm 6, `docs/01` D7.
- **Dosyalar:** `bot/commands.py`, testler.
- **Yap:** `/start`, `/yardim`, `/bugun`, `/bulten`, `/durum`, `/maliyet`, `/saat`, `/dur`, `/devam`, `/profil`. Telegram'dan değişen ayarlar `settings` tablosuna yazılır ve dosyadaki varsayılanın önüne geçer.
- **Doğrula:** Her komut için test. `/saat 25:00` reddedilir. Hat çalışırken `/bulten` "Zaten hazırlanıyor" der. `/maliyet` sayıları `llm_calls` ile tutarlı. `/durum` ve `/maliyet` son 7 günün model sağlığını gösterir (`llm/health.py`, adım 5.7'de yazılır; bu adımda yer tutucu satır, 5.7'de gerçek sayılar).

### 5.6 Sahte Bot API sunucusuyla uçtan uca deneme
- **Oku:** `docs/07` bölüm 2.3.
- **Dosyalar:** `tests/fake_botapi.py`, `tests/e2e/test_ptb_glue.py`.
- **Yap:** Standart kütüphaneyle küçük bir HTTP sunucusu: `getMe`, `getUpdates` (sıradan), `sendMessage`, `editMessageText`, `editMessageReplyMarkup`, `answerCallbackQuery`, `setMyCommands`, `deleteWebhook`. PTB uygulamasını bu adrese bağla, sıraya bir `/start`, bir `/yardim` ve bir düğme basışı koy.
- **Doğrula:** `uv run pytest -m e2e tests/e2e/test_ptb_glue.py` geçer: sunucu beklenen çağrıları aldı. PTB yerel adrese bağlanamıyorsa `Messenger` için httpx ile ince bir istemci yaz ve sapmayı kaydet.

### 5.7 Model uyarıları
- **Oku:** `docs/01` D2a ve D3, `docs/04` bölüm 5.1, `docs/05` bölüm 3.1 ve 8.
- **Dosyalar:** `llm/health.py`, `bot/alerts.py`, `bot/render.py`, `pipeline/run.py`, `pipeline/compose.py`, `bot/commands.py` (`/durum`, `/maliyet`), testler.
- **Yap:** `llm_calls` üzerinden model sağlığı: bülten başına yedeğe düşme sayısı, kotası dolan modeller, yanıtsız kalan görevler, son 7 günün özeti, ücretli plan tahmini. Bülten başlığına model notları. Hat bittikten sonra ve soru yanıtlamada uyarı mesajlarının gönderimi; `events` tablosunda `model_alert` kaydıyla tür ve anahtar başına günde bir (öneri için haftada bir) sınırı. Kuru çalıştırmada uyarılar gönderilmez, önizlemenin sonunda listelenir. `/durum` ve `/maliyet` çıktısına model sağlığı bölümü.
- **Doğrula:** Sahte model ve sahte Messenger ile testler: yedeğe düşmede yalnızca başlık notu çıkar, mesaj gitmez; günlük kota dolunca tek mesaj gider, aynı gün ikinci kez gitmez, ertesi gün yeniden gidebilir; zincir düşünce mesaj gider ve başlıkta eksik bölüm yazar; ham bültende ayrı mesaj gider; `AuthError` anahtar mesajını tetikler ve mesajda anahtarın değeri yoktur; 7 günün 3'ünde kota dolunca öneri mesajı bir kez gider ve tutar `llm_calls` ile tutarlıdır; kuru çalıştırmada hiçbir mesaj gitmez; sahte sağlayıcının satırları sayılmaz.

---

## Aşama 6 · Zamanlama ve arka plan

### 6.1 Zamanlayıcı ve tek örnek kilidi
- **Oku:** `docs/01` D1, `docs/02` bölüm 2 ve 7.
- **Dosyalar:** `scheduler/loop.py`, `jobs.py`, `lock.py`, testler.
- **Doğrula:** Sahte saatle testler: saatten önce çalışmaz; saatten sonra bir kez çalışır; sonraki dakikada yeniden çalışmaz; saat 9 saat ileri atlayınca (uyku) ilk denetimde çalışır; 3 gün kapalı kaldıktan sonra tek bülten ve geniş pencere; duraklatılmışken ve sahip yokken çalışmaz; ikinci örnek kilit yüzünden çıkar.

### 6.2 Uyku engelleme, ağ denetimi ve düzgün kapanış
- **Oku:** `docs/01` D1.
- **Dosyalar:** `scheduler/caffeinate.py`, `scheduler/net.py`, `scheduler/loop.py`, testler.
- **Yap:** Hat süresince `caffeinate -i -w <pid>` çalıştıran bağlam yöneticisi (ikili yoksa hiçbir şey yapmaz). İnternet yoksa hattı başlatma, 5 dakika sonra yeniden dene. SIGTERM ve SIGINT gelince yoklamayı durdur, görevleri iptal et, aşama bilgisini koru.
- **Doğrula:** Testler: hat başında süreç başlatılır, sonunda sonlandırılır (hata durumunda da); çevrimdışıyken hat başlamaz; kapanış sinyalinden sonra bülten yeniden başlatılınca kaldığı aşamadan sürer.

### 6.3 `calistir` komutu ve launchd betikleri
- **Oku:** `docs/07` bölüm 6.
- **Dosyalar:** `cli.py` (`calistir`), `scripts/com.haberajansi.bot.plist.template`, `scripts/install_launchd.sh`, `scripts/uninstall_launchd.sh`.
- **Yap:** `calistir` botu ve zamanlayıcıyı birlikte başlatır. Geliştirme için `--sahte-telegram` ve `--sahte-model` bayrakları. launchd şablonu: oturum açılınca başlat, kapanırsa yeniden başlat, çalışma dizini proje kökü, ortamdaki Python'un tam yolu, çıktı `logs/launchd.log`. Betikleri şimdi çalıştırma, yalnızca yaz.
- **Doğrula:** Şablondan `out/` altına üretilen dosya `plutil -lint` denetiminden geçer. Belirteçsiz `calistir` anlaşılır hata verir. `calistir --sahte-telegram --sahte-model` başlar, bir zamanlayıcı turu atar ve Ctrl-C ile temiz kapanır.

---

## Aşama 7 · Kişiselleştirme

### 7.1 Etiket sözlüğü ve odak
- **Oku:** `docs/01` Ö4, `docs/05` bölüm 3.4.
- **Dosyalar:** `personalization/tags.py`, `bot/commands.py` (`/etiket`), `bot/callbacks.py`, `pipeline/tiers.py`, testler.
- **Doğrula:** Testler: odak açıkken puan tam 2,0 artar; liste uzunluğu değişmez; "Odağın" bölümü en çok 5 haber içerir ve üst kademedekileri tekrarlamaz; aynı etiket önerisi 5 kez gelince `/etiket` ekranında çıkar ve eklenebilir.

### 7.2 Oylardan öğrenme
- **Oku:** `docs/01` Ö6.
- **Dosyalar:** `personalization/feedback.py`, `scheduler/jobs.py` (haftalık sönüm), testler.
- **Doğrula:** Testler: iki etiketli habere olumlu oy her etikete 0,3 ekler; oy olumsuza dönünce önce eski etki geri alınır; sınırlar aşılmaz; sönüm haftada bir kez uygulanır; olumsuz oy alan haber listede kalır.

### 7.3 Akşam hatırlatması
- **Oku:** `docs/01` D5.
- **Dosyalar:** `bot/commands.py` (`/hatirlatma`), `scheduler/jobs.py`, testler.
- **Doğrula:** Sahte saatle testler: kapalıyken gönderilmez; açıkken okunmamış haber varsa bir kez gönderilir; hepsi okunduysa gönderilmez; günde ikinci kez gönderilmez.

---

## Aşama 8 · Zenginleştirme

### 8.1 Topluluk özeti
- **Oku:** `docs/01` Ö7, `docs/03` bölüm 2.2 ve 2.3, `docs/04` bölüm 8.6.
- **Dosyalar:** `pipeline/community.py`, kayıtlar (Hacker News yorum ağacı, Reddit yorum akışı), testler.
- **Doğrula:** Testler: tartışması olan `must` haberinde satır çıkar; 4 yorumda model çağrılmaz; bülten başına en çok 1 Reddit tartışması çekilir; ikisi de varsa Hacker News seçilir; `ton` "yetersiz" ise satır çıkmaz.

### 8.2 Bunu dene
- **Oku:** `docs/01` Ö8, `docs/04` bölüm 8.7, `docs/05` bölüm 3.6.
- **Dosyalar:** `pipeline/tryit.py`, `bot/callbacks.py`, testler.
- **Doğrula:** Testler: aday seçimi kurala uyar; `uygun=false` gelince mesaj üretilmez; "Yaptım" ve "Geç" durumu yazar, klavyeyi kaldırır ve sonucu mesaja ekler.

### 8.3 Araçlar köşesi
- **Oku:** `docs/01` Ö14, `docs/05` bölüm 3.7.
- **Dosyalar:** `pipeline/tools.py`, testler.
- **Doğrula:** Testler: aynı gün 5 sürümden 3'ü bölümde, 2'si "Tümünü göster" içinde; ilgi puanı 8 olan sürüm üst kademeye de aday olur.

---

## Aşama 9 · Video

### 9.1 Altyazı çekme
- **Oku:** `docs/01` Ö11, S1 sonucu.
- **Dosyalar:** `pipeline/video.py`, kayıtlı bir altyazı, testler.
- **Yap:** Altyazıyı çek (önce Türkçe, sonra İngilizce), yaklaşık 30 saniyelik `[sn=...]` satırlarına böl, uzun video kuralını uygula, `video_notes` içine yaz, günlük sınırı uygula. Çekici test için değiştirilebilir olsun. S1 başarısız olduysa bu adım yalnızca "açıklama kipi"ni kurar.
- **Doğrula:** Testler: satırlar artan zaman damgalı; 95 dakikalık videoda yalnızca ilk 60 dakika kalır; engellenme hatası `blocked` yazar ve hat sürer; günde üçüncü istek yapılmaz.

### 9.2 Video özeti ve günün videosu
- **Oku:** `docs/04` bölüm 8.8, `docs/05` bölüm 3.5.
- **Dosyalar:** `pipeline/video.py`, `bot/callbacks.py` (`w:`), testler.
- **Doğrula:** Testler: ilgi puanı 6'nın altındaki video önerilmez; önerilen video ertesi gün yeniden önerilmez; dönen saniye dökümde yoksa en yakın damgaya çekilir; "hayır" gelince sıradaki en iyi video bir kez denenir; altyazısız videoda dakika satırı yok; "İzledim" durumu yazar.

---

## Aşama 10 · Haftalık rapor

### 10.1 Haftalık hat ve zamanlama
- **Oku:** `docs/02` bölüm 4 ve 7, `docs/05` bölüm 4.
- **Dosyalar:** `weekly/run.py`, `scheduler/jobs.py`, `cli.py` (`haftalik`), `bot/commands.py` (`/hafta`), testler.
- **Yap:** Haftalık aşama makinesi, dönem anahtarı, kaçan günü yakalama. Bölümler şimdilik boş, her biri kendi adımında dolacak. Bir bölümün hatası diğerlerini durdurmaz. Başlık mesajına haftanın model sağlığı satırı eklenir (`llm/health.py`).
- **Doğrula:** Sahte saatle testler: pazar 10:00'dan sonra bir kez çalışır; pazar günü süreç kapalıysa pazartesi çalışır; aynı hafta ikinci kez çalışmaz.

### 10.2 Haftanın 10'u ve haftanın özeti
- **Oku:** `docs/01` Ö9, `docs/04` bölüm 8.9, `docs/05` bölüm 4.1 ve 4.2.
- **Dosyalar:** `weekly/top10.py`, şablonlar, testler.
- **Doğrula:** Testler: aynı kategoriden en çok 4; okundu işaretleri doğru; okunmamışlar için düğme var; bültensiz haftada boş liste yerine açıklama.

### 10.3 Karne
- **Oku:** `docs/01` Ö9, `docs/05` bölüm 4.3.
- **Dosyalar:** `weekly/karne.py`, `bot/commands.py` (`/bugun` aynı yardımcıları kullanır), testler.
- **Doğrula:** Üretilmiş olaylarla testler: oranlar, sayılar ve seri hesabı elle hesaplanan değerlere eşit.

### 10.4 Model durumu
- **Oku:** `docs/01` Ö13, `docs/03` bölüm 2.7, `docs/05` bölüm 4.6.
- **Dosyalar:** `sources/openrouter.py`, `sources/artificial_analysis.py`, `weekly/models_status.py`, `bot/commands.py` (`/modeller`), kayıtlar, testler.
- **Yap:** OpenRouter kopyası ve karşılaştırma. Sağlayıcı listesi `settings.yaml` içinde `models_status.providers`: `openai`, `anthropic`, `google`, `meta-llama`, `mistralai`, `deepseek`, `qwen`, `x-ai`, `z-ai`, `moonshotai`, `minimax`, `nvidia`, `microsoft`, `amazon`, `cohere`. Çeşitler `:` öncesindeki ana kimlikle gruplanır. Artificial Analysis için resmî belgeyi oku, anahtar varsa çalışan, yoksa sessizce atlanan bölümü yaz.
- **Doğrula:** İki kayıtlı kopyayla testler: yeni model, yüzde 10 ve üstü fiyat değişimi ve kaldırılan model doğru listelenir; değişiklik yoksa tek satırlık açıklama; anahtar yokken Artificial Analysis bölümü yok.

### 10.5 Yükselen depolar
- **Oku:** `docs/01` Ö14, `docs/04` bölüm 8.14.
- **Dosyalar:** `sources/github_trending.py`, `weekly/trending.py`, kayıtlı sayfa, testler.
- **Doğrula:** Testler: kayıtlı sayfadan en az 10 depo ad, açıklama ve haftalık yıldızla ayrıştırılır; model hatasında en çok yıldız alan 5 depo gösterilir; sayfa ayrıştırılamazsa bölüm atlanır.

---

## Aşama 11 · Kaynak keşfi

### 11.1 Aday hesaplama
- **Oku:** `docs/01` Ö10.
- **Dosyalar:** `weekly/discovery.py`, testler.
- **Doğrula:** Üretilmiş anmalarla testler: 3 farklı günde anılan site aday olur, 2 günde anılan olmaz; takip edilen, genel, "bir daha sorma" denmiş ve ertelenmiş siteler çıkmaz; en çok 3 aday; kanıt metni sayılarla tutarlı; ilk anmadan bu yana 21 günden az geçtiyse "veri birikiyor" durumu döner.

### 11.2 Akış bulma ve adres çözümleme
- **Oku:** `docs/03` bölüm 3.2.
- **Dosyalar:** `sources/autodiscover.py`, kayıtlı sayfalar, testler.
- **Yap:** Bir site için akış bulma: ana sayfadaki `<link rel="alternate">` etiketleri, sonra yaygın yollar (`/feed`, `/rss.xml`, `/atom.xml`, `/index.xml`, `/feed.xml`). Bulunan adres ayrıştırılarak doğrulanır. YouTube video adresinden kanala gitme: oEmbed yanıtındaki kanal adresi, oradan kanal kimliği. Bekleyen YouTube anmalarının anahtarını `yt:<kanal kimliği>` olarak güncelle. Reddit topluluğu adresi `reddit` kaynağına, GitHub depo adresi sürüm akışına çevrilir.
- **Doğrula:** Taklit HTTP ile testler: etiketten akış bulunur; etiket yoksa yaygın yoldan bulunur; hiçbiri yoksa `no_feed`; YouTube kanalı çözülür; GitHub adresi `releases.atom` olur.

### 11.3 Öneri akışı ve kaynak yaşam döngüsü
- **Oku:** `docs/01` Ö10, `docs/04` bölüm 8.13, `docs/05` bölüm 4.5 ve 5.
- **Dosyalar:** `weekly/discovery.py`, `bot/callbacks.py` (`c:`, `s:`), şablonlar, testler.
- **Doğrula:** Testler: "Ekle" kaynağı `trial` olarak ve 21 günlük süreyle oluşturur; "Geç" 28 gün erteler; "Bir daha sorma" kalıcıdır; süre dolunca değerlendirme mesajı doğru sayılarla çıkar; iki hafta yanıtsız kalınca kural uygulanır ve kullanıcıya tek mesaj gider; 45 gün sessiz kaynak raporlanır, seyrek işaretli kaynak raporlanmaz; onaysız hiçbir kaynak eklenmez.

### 11.4 `/kaynaklar` ve `/kaynak_ekle`
- **Oku:** `docs/01` Ö10 (iki katmanlı liste), `docs/05` bölüm 6.
- **Dosyalar:** `bot/commands.py`, `cli.py` (`kaynaklar disa-aktar`), testler.
- **Doğrula:** Testler: ana kaynaklar son 30 günün katkısına göre sıralı; deneme ve adaylar ikinci bölümde; `/kaynak_ekle` site, akış, YouTube, Reddit ve GitHub adreslerinin her biri için doğru türde kaynak oluşturur; akışı bulunamayan adres anlaşılır yanıt verir.

---

## Aşama 12 · Öğrenme yolu

### 12.1 Üretim
- **Oku:** `docs/01` Ö12, `docs/04` bölüm 8.10.
- **Dosyalar:** `weekly/learning_path.py`, testler.
- **Yap:** Adayları hazırla: haftanın en yüksek puanlı 15 yazısı (kimlik, Türkçe başlık, etiketler, dakika) ve en çok 8 videosu. Son 28 günün okuma ve beğeni olaylarından etiket dağılımı. Önceki yoldan bitmemiş adımlar.
- **Doğrula:** Testler: dönen kimlikler aday listesinde olmalı, değilse bölüm atlanır ve not düşülür; uygun video yokken ikinci yazı kabul edilir; bitmemiş adımlar isteme girer.

### 12.2 Gönderim, düğmeler ve `/ogren`
- **Oku:** `docs/05` bölüm 4.4.
- **Dosyalar:** şablon, `bot/callbacks.py` (`lp:`), `bot/commands.py` (`/ogren`), testler.
- **Doğrula:** Testler: adım düğmesi aç-kapa çalışır; yeni yol gelince eskisi kapanır; `/ogren` yol yokken açıklama verir.

---

## Aşama 13 · Arşiv ve soru sorma

### 13.1 Arama dizini ve `/ara`
- **Oku:** `docs/01` Ö15.
- **Dosyalar:** `qa/index.py`, `qa/search.py`, `bot/commands.py` (`/ara`), `cli.py` (`db fts-yenile`), testler.
- **Yap:** Haber gönderildiğinde ve özeti ya da metni değiştiğinde dizini güncelle. Sorguyu FTS sözdizimine karşı güvenli hale getir (her sözcük tırnak içinde). Başlık eşleşmesini metin eşleşmesinin önüne al.
- **Doğrula:** Testler: "zeka" sorgusu "zekâ" içeren haberi bulur; tırnak, yıldız ve tire içeren sorgu çökertmez; başlıkta geçen haber üstte.

### 13.2 Habere yanıtla soru
- **Oku:** `docs/04` bölüm 8.11, `docs/05` bölüm 7.
- **Dosyalar:** `qa/answer.py`, `bot/app.py` (metin işleyici), testler.
- **Doğrula:** Testler: `must` mesajına yanıt o haberin bağlamıyla `qa_item` çağırır; habere bağlı olmayan mesaja yanıt arşiv yoluna gider; günlük sınır dolunca model çağrılmaz ve açıklama gönderilir; yanıt kullanıcının mesajına yanıt olarak gider.

### 13.3 `/sor` ve serbest metin
- **Oku:** `docs/04` bölüm 8.12.
- **Dosyalar:** `qa/answer.py`, `bot/commands.py`, testler.
- **Doğrula:** Testler: arama sonucu yokken model çağrılmaz ve "arşivde bulamadım" gönderilir; yanıttaki numaralar gerçek haberlere bağlanır, olmayan numara atılır; fotoğraf ve ses için açıklama gönderilir.

---

## Aşama 14 · Sağlamlaştırma

### 14.1 Bozulma modları
- **Oku:** `docs/01` D2 ve D3, `docs/05` bölüm 3.9 ve 8.
- **Dosyalar:** `pipeline/run.py`, `pipeline/compose.py`, testler.
- **Doğrula:** D3 tablosunun her satırı için bir test (model uyarıları 5.7'de sınandı, burada bülten içeriği sınanır): model yokken ham bülten; kota dolunca isteğe bağlı bölümler sırayla atlanır ve not düşülür; eksik kaynak notu; üç kez düşen bülten için tek hata mesajı.

### 14.2 Yedekleme ve bakım
- **Oku:** `docs/01` D4.
- **Dosyalar:** `tools/backup.py`, `scheduler/jobs.py`, `cli.py` (`yedekle`), testler.
- **Doğrula:** Testler: yedek SQLite'ın yedekleme işleviyle alınır ve açılabilir; 8. yedekte en eskisi silinir; günde bir kez çalışır.

### 14.3 Doktor ve model karşılaştırma
- **Oku:** `docs/01` D6.
- **Dosyalar:** `tools/doctor.py`, `tools/compare_models.py`, testler.
- **Yap:** `doktor` şunları sırayla denetler ve Türkçe tablo basar: ayar dosyaları, veritabanı ve şema sürümü, kaynak özeti ve bozuk kaynaklar, anahtarların varlığı (değerleri olmadan), model deneme çağrıları, Telegram bağlantısı, sahip eşleşmiş mi, launchd görevi yüklü mü, `data/` boyutu, sıradaki bülten ve rapor zamanı. `model-karsilastir` verilen rollerle aynı haberleri özetletir ve Markdown raporu yazar.
- **Doğrula:** Anahtarsız `doktor` bütün bölümleri basar ve hata koduyla çıkmaz. Sahte rollerle `model-karsilastir` raporu `out/` altında üretir: her haber için yan yana çıktılar, token ve maliyet tablosu.

### 14.4 Belgeler
- **Oku:** `docs/07` bölüm 5 ve 6.
- **Dosyalar:** `README.md`.
- **Yap:** Türkçe kullanım belgesi: ne olduğu, kurulum, Telegram botu ve Gemini anahtarı adımları, eşleştirme, elle ve arka planda çalıştırma, komut tablosu, ayar dosyaları, model değiştirme, maliyet, veri ve yedek konumu, sorun giderme, kaldırma.
- **Doğrula:** Belgedeki her komut `--help` çıktısında ya da `/yardim` listesinde var.

### 14.5 Uçtan uca prova
- **Oku:** `docs/07` bölüm 4 ve 7.
- **Dosyalar:** `tests/e2e/test_eight_days.py`.
- **Yap:** Kayıtlı akışlarla sekiz günlük bir benzetim testi yaz: her gün yeni maddeler, arada oylar ve okundu işaretleri, sekizinci gün haftalık rapor. Ardından gerçek kaynaklarla günlük ve haftalık kuru çalıştırma yap.
- **Doğrula:** Benzetimde: hiçbir haber iki bültende üst kademede yer almaz; oylar sonraki günün sırasını değiştirir; haftalık raporda bütün bölümler var; yeterli anma biriken site önerilir. `uv run pytest` tamamen yeşil, test sayısını günlüğe yaz. `docs/07` bölüm 7'deki anahtarsız maddeleri tek tek işaretle.

---

## Aşama 15 · Canlıya alma (kullanıcıyla)

Bu aşama kullanıcının katılımını ister. Önceki aşamalar bitince kullanıcıya haber ver ve adımları birlikte yap.

### 15.1 Telegram botu
- **Oku:** `docs/07` bölüm 5.1.
- **Yap:** Kullanıcıya BotFather adımlarını anlat. Belirteci sohbete yazmamasını, `.env` dosyasında `TELEGRAM_BOT_TOKEN=` satırına koymasını söyle. `.env` yoksa `.env.example` kopyasından oluştur.
- **Doğrula:** `uv run haberajansi doktor` Telegram satırında botun adını gösterir.

### 15.2 Model anahtarı ve model seçimi
- **Oku:** `docs/07` bölüm 5.2, `docs/04` bölüm 3.
- **Yap:** Kullanıcıya Google AI Studio adımlarını anlat. `doktor` ile deneme çağrısını doğrula. Kullanıcıdan AI Studio'daki istek sınırlarını okumasını iste ve `rpm` ile `rpd` değerlerini ona göre ayarla. `uv run haberajansi model-karsilastir --roller kaliteli,hizli,yedek-ucuz --adet 10` çalıştır, raporu kullanıcıya göster, seçimine göre rolleri güncelle. Gerekirse istemleri iyileştir.
- **Doğrula:** `doktor` bütün rollerde "tamam" gösterir. Kullanıcı karşılaştırma raporunu gördü ve bir seçim yaptı.

### 15.3 Eşleştirme ve ilk gerçek bülten
- **Yap:** `uv run haberajansi eslestir`, kullanıcı botuna `/start` yazar. `uv run haberajansi calistir` ön planda başlatılır, kullanıcı `/bulten` yazar. Günlükleri izle.
- **Doğrula:** Bülten Telegram'a ulaştı. Kullanıcı okundu, oy ve "Tümünü göster" düğmelerini denedi. `docs/07` bölüm 7'deki canlı maddeler işaretlendi.

### 15.4 Düzeltmeler
- **Yap:** Canlıda çıkan sorunları düzelt: biçim, PTB bağlantısı, özet kalitesi, hız sınırları. Mümkün olan her düzeltmeye test ekle.
- **Doğrula:** İkinci gerçek bülten sorunsuz geldi.

### 15.5 Arka planda çalıştırma
- **Oku:** `docs/07` bölüm 6.
- **Yap:** Kullanıcıya sor: süreç Mac açılınca kendiliğinden başlasın mı. Evet derse `scripts/install_launchd.sh` çalıştır. Nasıl durdurulacağını ve kaldırılacağını anlat.
- **Doğrula:** `doktor` launchd satırında "yüklü ve çalışıyor" gösterir. `ILERLEME.md` içinde bütün adımlar işaretli.
