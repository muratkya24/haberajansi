# 03 · Kaynaklar

Bu belge kaynak listesinin tamamını ve her kaynak türünün nasıl çekileceğini anlatır. Listedeki adreslerin hepsi 4 Ekim 2026'da kullanıcının Mac'inden, anahtarsız denendi (bölüm 5).

## 1. `config/sources.yaml`

Bu içerik adım 1.2'de dosyaya aynen yazılır. 27 Ekim 2026'dan beri 55 kaynak: 52'si günlük, 3'ü haftalık (kullanıcı kararıyla odak teknoloji ve yazılım dünyasına genişledi; bkz. `ILERLEME.md` sapmalar). Önceki durum: 50 kaynak, 47'si günlük. (Plan 49 kaynakla yazıldı; Google DeepMind adım 0.4'te, S3 denemesi geçince eklendi. Diğer belgelerdeki 49 ve 46 sayıları bu yüzden 50 ve 47 olarak okunur.)

Alanlar: `key` (benzersiz kısa ad), `name`, `kind`, `category`, `url`, `lang` (varsayılan `en`), `weight` (varsayılan 1.0), `schedule` (varsayılan `daily`), `options`.

```yaml
sources:
  # --- Bültenler (7) ---
  - {key: therundown, name: The Rundown AI, kind: rss, category: bulten,
     url: "https://www.therundown.ai/feed", options: {digest: true}}
  - {key: tldr-ai, name: TLDR AI, kind: rss, category: bulten,
     url: "https://tldr.tech/api/rss/ai", options: {digest: true}}
  - {key: bensbites, name: Ben's Bites, kind: rss, category: bulten,
     url: "https://www.bensbites.com/feed", options: {digest: true}}
  - {key: lastweekinai, name: Last Week in AI, kind: rss, category: bulten,
     url: "https://lastweekin.ai/feed", options: {digest: true}}
  - {key: latentspace, name: Latent Space, kind: rss, category: bulten,
     url: "https://www.latent.space/feed"}
  - {key: importai, name: Import AI, kind: rss, category: bulten,
     url: "https://importai.substack.com/feed"}
  - {key: aheadofai, name: Ahead of AI, kind: rss, category: bulten,
     url: "https://magazine.sebastianraschka.com/feed"}

  # --- Geliştirici blogları (9) ---
  - {key: simonwillison, name: Simon Willison, kind: rss, category: blog,
     url: "https://simonwillison.net/atom/everything/"}
  - {key: raschka, name: Sebastian Raschka, kind: rss, category: blog,
     url: "https://sebastianraschka.com/rss_feed.xml"}
  - {key: hamel, name: Hamel Husain, kind: rss, category: blog,
     url: "https://hamel.dev/index.xml"}
  - {key: seangoedecke, name: Sean Goedecke, kind: rss, category: blog,
     url: "https://www.seangoedecke.com/rss.xml"}
  - {key: arminronacher, name: Armin Ronacher, kind: rss, category: blog,
     url: "https://lucumr.pocoo.org/feed.atom"}
  - {key: thorstenball, name: Thorsten Ball, kind: rss, category: blog,
     url: "https://registerspill.thorstenball.com/feed"}
  - {key: eugeneyan, name: Eugene Yan, kind: rss, category: blog,
     url: "https://eugeneyan.com/rss/", options: {sparse: true}}
  - {key: lilianweng, name: Lilian Weng, kind: rss, category: blog,
     url: "https://lilianweng.github.io/index.xml", options: {sparse: true}}
  - {key: karpathy, name: Andrej Karpathy, kind: rss, category: blog,
     url: "https://karpathy.bearblog.dev/feed/", options: {sparse: true}}

  # --- Resmî bloglar (8) ---
  - {key: openai-news, name: OpenAI, kind: rss, category: resmi,
     url: "https://openai.com/news/rss.xml"}
  - {key: google-ai, name: Google AI, kind: rss, category: resmi,
     url: "https://blog.google/technology/ai/rss/"}
  - {key: huggingface-blog, name: Hugging Face, kind: rss, category: resmi,
     url: "https://huggingface.co/blog/feed.xml"}
  - {key: mistral, name: Mistral, kind: rss, category: resmi,
     url: "https://mistral.ai/rss.xml"}
  - {key: ollama-blog, name: Ollama, kind: rss, category: resmi,
     url: "https://ollama.com/blog/rss.xml"}
  - {key: langchain-blog, name: LangChain, kind: rss, category: resmi, weight: 1.0,
     url: "https://blog.langchain.com/rss.xml"}
  - {key: deepmind, name: Google DeepMind, kind: rss, category: resmi,
     url: "https://deepmind.google/blog/rss.xml"}
  - {key: anthropic, name: Anthropic, kind: sitemap, category: resmi,
     url: "https://www.anthropic.com/sitemap.xml",
     options: {include: ["/news/", "/engineering/"]}}

  # --- Haber siteleri (10) ---
  # 27 Ekim 2026: odak teknoloji ve yazılım dünyasına genişledi. TechCrunch, The Verge ve Ars Technica
  # yalnızca yapay zekâ kategorisinden tüm akışa geçti; anahtarlar geçmiş kayıtlar için aynı kaldı.
  # poll_hours: akış yalnızca son birkaç saati tutuyor, bültenler arasında bu kadar saatte bir ayrıca çekilir.
  - {key: techmeme, name: Techmeme, kind: rss, category: haber, weight: 1.2,
     url: "https://www.techmeme.com/feed.xml",
     options: {poll_hours: 3, original_link: true, strip_byline: true}}
  - {key: techcrunch-ai, name: TechCrunch, kind: rss, category: haber,
     url: "https://techcrunch.com/feed/"}
  - {key: theverge-ai, name: The Verge, kind: rss, category: haber,
     url: "https://www.theverge.com/rss/index.xml", options: {poll_hours: 3}}
  - {key: arstechnica-ai, name: Ars Technica, kind: rss, category: haber,
     url: "https://feeds.arstechnica.com/arstechnica/index"}
  - {key: theregister, name: The Register, kind: rss, category: haber,
     url: "https://www.theregister.com/headlines.atom"}
  - {key: bleepingcomputer, name: BleepingComputer, kind: rss, category: haber,
     url: "https://www.bleepingcomputer.com/feed/"}
  - {key: tomshardware, name: Tom's Hardware, kind: rss, category: haber, weight: 0.9,
     url: "https://www.tomshardware.com/feeds/all"}
  - {key: cnbc-tech, name: CNBC Teknoloji, kind: rss, category: haber,
     url: "https://www.cnbc.com/id/19854910/device/rss/rss.html"}
  - {key: mittr-ai, name: MIT Technology Review AI, kind: rss, category: haber, weight: 0.9,
     url: "https://www.technologyreview.com/topic/artificial-intelligence/feed"}

  # --- Türkçe (2) ---
  - {key: murat-karakaya, name: Murat Karakaya Akademi, kind: youtube, category: turkce, lang: tr,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCrCxCxTFL2ytaDrDYrN4_eA",
     options: {channel_id: UCrCxCxTFL2ytaDrDYrN4_eA}}
  - {key: webrazzi-yz, name: Webrazzi, kind: rss, category: turkce, lang: tr,
     url: "https://webrazzi.com/feed/"}

  # --- Topluluklar (5) ---
  - {key: reddit-localllama, name: r/LocalLLaMA, kind: reddit, category: topluluk,
     url: "https://www.reddit.com/r/LocalLLaMA/", options: {subreddit: LocalLLaMA}}
  - {key: reddit-machinelearning, name: r/MachineLearning, kind: reddit, category: topluluk,
     url: "https://www.reddit.com/r/MachineLearning/", options: {subreddit: MachineLearning}}
  - {key: reddit-ai-agents, name: r/AI_Agents, kind: reddit, category: topluluk,
     url: "https://www.reddit.com/r/AI_Agents/", options: {subreddit: AI_Agents}}
  - {key: hackernews, name: Hacker News, kind: hackernews, category: topluluk,
     url: "https://hn.algolia.com/api/v1/search_by_date"}
  - {key: lobsters-ai, name: Lobsters, kind: rss, category: topluluk,
     url: "https://lobste.rs/t/ai.rss"}

  # --- YouTube (9) ---
  - {key: yt-aiengineer, name: AI Engineer, kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCLKPca3kwwd-B59HNr-_lvA",
     options: {channel_id: UCLKPca3kwwd-B59HNr-_lvA}}
  - {key: yt-samwitteveen, name: Sam Witteveen, kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UC55ODQSvARtgSyc8ThfiepQ",
     options: {channel_id: UC55ODQSvARtgSyc8ThfiepQ}}
  - {key: yt-mattwilliams, name: Matt Williams, kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCHaF9kM2wn8C3CLRwLkC2GQ",
     options: {channel_id: UCHaF9kM2wn8C3CLRwLkC2GQ}}
  - {key: yt-aiexplained, name: AI Explained, kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCNJ1Ymd5yFuUPtn21xtRbbw",
     options: {channel_id: UCNJ1Ymd5yFuUPtn21xtRbbw}}
  - {key: yt-daveebbelaar, name: Dave Ebbelaar, kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCn8ujwUInbJkBhffxqAPBVQ",
     options: {channel_id: UCn8ujwUInbJkBhffxqAPBVQ}}
  - {key: yt-twominutepapers, name: Two Minute Papers, kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCbfYPyITQ-7l4upoX8nvctg",
     options: {channel_id: UCbfYPyITQ-7l4upoX8nvctg}}
  - {key: yt-ibmtechnology, name: IBM Technology, kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCKWaEZ-_VweaEx1j62do_vQ",
     options: {channel_id: UCKWaEZ-_VweaEx1j62do_vQ}}
  - {key: yt-anthropic, name: Anthropic (YouTube), kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCrDwWp7EBBv4NwvScIpBDOA",
     options: {channel_id: UCrDwWp7EBBv4NwvScIpBDOA}}
  - {key: yt-openai, name: OpenAI (YouTube), kind: youtube, category: youtube,
     url: "https://www.youtube.com/feeds/videos.xml?channel_id=UCXZCJLdBC09xxGZ6gcdrc6A",
     options: {channel_id: UCXZCJLdBC09xxGZ6gcdrc6A}}

  # --- Model ve araç (6) ---
  - {key: hf-papers, name: Hugging Face günlük makaleler, kind: hf_papers, category: model,
     url: "https://huggingface.co/api/daily_papers"}
  - {key: claude-code-releases, name: Claude Code sürümleri, kind: rss, category: arac,
     url: "https://github.com/anthropics/claude-code/releases.atom",
     options: {release: true, repo: anthropics/claude-code}}
  - {key: ollama-releases, name: Ollama sürümleri, kind: rss, category: arac,
     url: "https://github.com/ollama/ollama/releases.atom",
     options: {release: true, repo: ollama/ollama}}
  - {key: openrouter-models, name: OpenRouter model listesi, kind: openrouter, category: model,
     schedule: weekly, url: "https://openrouter.ai/api/v1/models"}
  - {key: artificial-analysis, name: Artificial Analysis, kind: artificial_analysis, category: model,
     schedule: weekly, url: "https://artificialanalysis.ai/api/v2/language/models/free",
     options: {api_key_env: ARTIFICIAL_ANALYSIS_API_KEY, optional: true}}
  - {key: github-trending, name: GitHub Trending, kind: github_trending, category: arac,
     schedule: weekly, url: "https://github.com/trending",
     options: {since: weekly, languages: ["", "python"]}}
```

Google DeepMind (`https://deepmind.google/blog/rss.xml`) planda deneme adayıydı. 5 Ekim 2026'daki S3 denemesinde `feedparser` akışı sorunsuz ayrıştırdı (100 girdi, hepsi tarihli), bu yüzden 50. kaynak olarak listeye girdi.

### Eşitleme kuralı

Süreç başlarken `sources.yaml` veritabanına eşitlenir:

- Dosyada olup veritabanında olmayan `key` eklenir.
- İkisinde de olan kaynakta `name`, `url`, `kind`, `category`, `lang`, `schedule`, `options`, `weight` dosyadan güncellenir.
- `status`, `feedback_adj` ve sağlık alanlarına dokunulmaz. Bunlar çalışma sırasında değişir.
- Dosyadan silinen kaynak veritabanından silinmez. Kullanıcı Telegram'dan duraklatır ya da çıkarır.
- Keşifle ya da `/kaynak_ekle` ile eklenenler yalnızca veritabanında yaşar. `haberajansi kaynaklar disa-aktar` bunları yedek için YAML olarak yazar.

## 2. Tür başına çekme kuralları

Ortak kurallar: bütün istekler `sources/http.py` içindeki tek httpx istemcisinden geçer. Aynı ana makineye en çok 2 eşzamanlı istek, toplamda en çok 8. `ETag` ve `Last-Modified` varsa koşullu istek yapılır, 304 "değişmedi" sayılır. Her kaynak bir çalıştırmada en çok bir kez çekilir.

Her çekici `list[RawItem]` döndürür. `RawItem` alanları: `external_id`, `kind`, `url`, `title`, `author`, `published_at`, `snippet`, `content_html` (varsa), `discussion_url`, `extra`.

### 2.1 `rss`

- Baytlar httpx ile alınır, `feedparser.parse(bytes)` ile ayrıştırılır.
- `external_id`: girdinin `id` alanı, yoksa bağlantısı.
- `published_at`: `published`, yoksa `updated`. İkisi de yoksa boş bırakılır ve çekilme zamanı kullanılır.
- `snippet`: `summary` alanının HTML'den arındırılmış ilk 600 karakteri.
- `content_html`: `content` ya da `content:encoded` varsa. Arındırılmış hali 1.200 karakteri geçiyorsa `content_text` olarak yazılır ve `content_status='ok'` olur, böylece sayfa ayrıca çekilmez.
- `options.release: true` ise `kind='release'`. Başlık "depo adı + sürüm" biçimine getirilir.
- `options.digest: true` ise `kind='digest'`. Bu maddeler bölüm 6'daki ayıklamaya girer.
- `options.original_link: true` (toplayıcı akışlar, Techmeme): özetteki ilk dış bağlantı haberin adresi olur, akışın kendi bağlantısı `discussion_url` olur.
- `options.strip_byline: true`: başlık sonundaki "(Yazar/Yayın)" notu atılır.
- `options.poll_hours: N`: akış yalnızca son birkaç saati tutuyorsa (Techmeme, The Verge) zamanlayıcı kaynağı bültenler arasında N saatte bir ayrıca çeker. Çekilen maddeler bir sonraki bültenin penceresine girer. Mac uykudayken bu çekim de yapılmaz.
- Diğerleri `kind='article'`.

### 2.2 `reddit`

- Adres: `https://www.reddit.com/r/{subreddit}/top/.rss?t=day`. Son bültenden bu yana 36 saatten fazla geçtiyse `t=week`.
- **Hız sınırı.** Anahtarsız erişimde dakikada yaklaşık 1 istek. 4 Ekim'de ölçüldü: ilk istek 200, 20 ve 40 saniye sonraki istekler 429, 60 saniye sonraki yine 200. Yanıt başlıkları `x-ratelimit-remaining` ve `x-ratelimit-reset` (saniye) taşır.
- Bütün `reddit.com` istekleri tek bir sıradan geçer ve aralarında en az 65 saniye bırakılır. Bu sıra diğer kaynaklarla aynı anda çalışır, hattın çekme aşaması sıranın bitmesini bekler.
- 429 gelirse `x-ratelimit-reset` artı 2 saniye beklenir, en çok 2 kez yeniden denenir.
- `.json` uç noktası 403 döndürüyor, kullanılmaz.
- `external_id`: girdinin kimliği (`t3_...`). `kind='post'`.
- `discussion_url`: gönderinin Reddit adresi.
- `url`: içerik HTML'indeki `[link]` bağlantısı Reddit dışına gidiyorsa o adres, değilse gönderinin kendi adresi.
- `snippet`: içerik HTML'inden arındırılmış gönderi metni (ilk 600 karakter).
- `extra.reddit_rank`: akıştaki sırası (1'den başlar). Akışta oy sayısı yoktur, sıra popülerlik göstergesidir.
- Yorumlar (Ö7): `{gönderi adresi}.rss` aynı sıradan çekilir.

### 2.3 `hackernews`

- Adres: `https://hn.algolia.com/api/v1/search_by_date?tags=story&numericFilters=created_at_i>{ts},points>={min}&hitsPerPage=200`. `ts` şimdi eksi 48 saattir, `min` 30'dur.
- 48 saatlik geri bakışın nedeni: yeni gönderilen hikâye henüz puan toplamamış olabilir. Ertesi gün eşiği geçince yakalanır. Zaten kayıtlı hikâyelerin puanı güncellenir.
- Ön elek: başlık aşağıdaki desene uyuyorsa ya da adresin sitesi takip edilen bir kaynağa aitse hikâye alınır. 27 Ekim 2026'dan beri desene uymayan teknoloji haberleri de puanı `hn_min_points_general` (150) değerini geçince alınır. Kalanlar kaydedilmez. Kesin karar değerlendirme aşamasında modelindir (`is_tech`).

```
\b(AI|A\.I\.|LLMs?|GPT|Claude|Gemini|OpenAI|Anthropic|DeepSeek|Mistral|Llama|Qwen|agents?|agentic|RAG|
transformers?|neural|machine learning|deep learning|models?|inference|fine-?tun\w*|prompt\w*|Copilot|Cursor|
MCP|diffusion|embeddings?|Hugging ?Face|Ollama|NVIDIA|GPUs?|tokens?|chatbots?|AGI|vector)\b
```

- `external_id`: `objectID`. `kind='post'`.
- `url`: hikâyenin bağladığı adres, yoksa Hacker News adresi.
- `discussion_url`: `https://news.ycombinator.com/item?id={objectID}`.
- `extra`: `hn_id`, `hn_points`, `hn_comments`.
- Yorumlar (Ö7): `https://hn.algolia.com/api/v1/items/{objectID}`. Yanıtın biçimi adım 0.3'te (S6) doğrulanır.

### 2.4 `youtube`

- Adres: `https://www.youtube.com/feeds/videos.xml?channel_id={id}`. Akış en çok 15 video döndürür.
- `external_id` ve `extra.video_id`: video kimliği. `kind='video'`.
- `url`: `https://www.youtube.com/watch?v={id}`.
- `snippet`: `media:description` alanının ilk 600 karakteri.
- Süre akışta yoktur. Altyazı çekilirken son zaman damgasından hesaplanır.
- YouTube Shorts adresleri (`/shorts/`) alınmaz.

### 2.5 `sitemap`

- Site haritası çekilir. `options.include` desenlerinden birini içeren ve `lastmod` değeri pencere içinde olan adresler alınır.
- Site haritasında başlık yoktur. Her yeni adres için sayfa çekilir, başlık `<title>` etiketinden, metin `trafilatura` ile alınır.
- İlk çalıştırmada yalnızca son 48 saatin adresleri işlenir, diğerleri sayfası çekilmeden "geçmiş" olarak kaydedilir (başlık olarak adresin son parçası).
- `external_id`: adres. `kind='article'`.

### 2.6 `hf_papers`

- Adres JSON döndürür (4 Ekim'de 50 kayıt). Alan adları adım 0.3'te örnek yanıttan doğrulanır.
- Oyu 20'nin altındaki makaleler alınmaz.
- `kind='paper'`, `url`: `https://huggingface.co/papers/{id}`, `snippet`: özetin ilk 600 karakteri, `extra.hf_upvotes`.

### 2.7 Haftalık kaynaklar

- **`openrouter`.** JSON listesinin tamamı alınır. Her model için `id`, `name`, `created`, `context_length`, `pricing.prompt`, `pricing.completion` saklanır (`model_snapshots`). Fiyatlar token başına dolardır, milyonla çarpılarak gösterilir. 4 Ekim'de 466 model vardı.
- **`artificial_analysis`.** Yalnızca `.env` içinde anahtar varsa çalışır. Anahtarsız istek 401 döndürüyor. İstek başlığı (`x-api-key`) ve yanıt biçimi 6 Ekim 2026'da resmî belgeden (`artificialanalysis.ai/data-api/docs`) alındı; anahtar olmadığı için gerçek istekle denenmedi. Ücretsiz katman günde 100 istek veriyor ve kaynak gösterme şartı var: bölümün altına "Veri: Artificial Analysis" yazılır.
- **`github_trending`.** `https://github.com/trending?since=weekly` ve `https://github.com/trending/python?since=weekly` sayfaları çekilir. Her depo için ad, açıklama, dil, toplam yıldız ve haftalık yıldız HTML'den ayrıştırılır. Sayfa yapısı değişirse bölüm atlanır ve günlüğe yazılır.

## 3. Normalizasyon

### 3.1 Kanonik adres (`text/urls.py`)

1. Şema ve ana makine küçük harfe çevrilir. Baştaki `www.` ve `m.` atılır.
2. Parça (`#...`) atılır.
3. Şu sorgu parametreleri atılır: `utm_*`, `ref`, `ref_src`, `fbclid`, `gclid`, `mc_cid`, `mc_eid`, `source`, `via`, `s`, `share`.
4. Yol sonundaki `/` atılır.
5. YouTube adresleri `https://www.youtube.com/watch?v={id}` biçimine getirilir (`youtu.be`, `/embed/`, `/live/` dahil).
6. arXiv adresleri `https://arxiv.org/abs/{id}` biçimine getirilir (sürüm eki ve `/pdf/` atılır).

### 3.2 Site anahtarı (keşif için)

- Varsayılan: `www.` atılmış ana makine.
- Ortak barındırma sitelerinde ana makine tek başına yetmez: `medium.com/@ad`, `github.com/sahip`, `dev.to/ad` biçiminde ilk yol parçası eklenir. `*.substack.com`, `*.github.io`, `*.bearblog.dev`, `*.blogspot.com` gibi alt alan adları zaten ayrı anahtardır.
- YouTube bağlantıları için anahtar kanal kimliğidir (bkz. `docs/01` Ö10 ve adım 11.2).

### 3.3 Diğer

- Başlıktaki HTML varlıkları çözülür, baş ve sondaki boşluk atılır, art arda boşluklar teke indirilir.
- Dil kaynağın `lang` değeridir.
- Okuma süresi `content_text` kelime sayısının 200'e bölümüdür, en az 1 dakika.

## 4. Kaynak durumları

| Durum | Anlamı | Çekilir mi |
|---|---|---|
| `active` | Ana kaynak | Evet |
| `trial` | Deneme süresinde, ağırlığı 0,1 düşük uygulanır | Evet |
| `paused` | Kullanıcı ya da sistem duraklattı | Hayır |
| `removed` | Kullanıcı çıkardı. Kayıt arşiv için durur | Hayır |

Sağlık sayaçları: başarılı çekimde `last_ok_at` güncellenir ve `fail_streak_days` sıfırlanır. Bir gün içindeki bütün denemeler başarısızsa sayaç 1 artar. Sayaç 3'e ulaşınca bülten başlığına not düşer, 7'ye ulaşınca haftalık rapora girer.

## 5. 4 Ekim 2026 doğrulama notları

Kullanıcının Mac'inden, ev bağlantısıyla, anahtarsız:

| Kaynak | Sonuç |
|---|---|
| Bültenler | Yedisi de yanıt verdi. The Rundown AI akışında özet 46 karakter, TLDR AI akışında özet boş: içerik için sayının sayfası çekilmeli. Ben's Bites, Last Week in AI, Latent Space, Import AI ve Ahead of AI akışta tam metin veriyor |
| Bloglar | Dokuzu da yanıt verdi. Eugene Yan (son yazı Haziran 2026), Lilian Weng (Temmuz 2026) ve Karpathy (Nisan 2026) seyrek yazıyor |
| Resmî bloglar | OpenAI (son 30 günde 67 yazı), Google AI, Hugging Face (akışta özet boş), Mistral (içerik türü `text/plain` ama geçerli RSS), Ollama, LangChain yanıt verdi. Anthropic'in RSS'i yok: `/rss.xml` ve `/news/rss.xml` 404. Site haritasında 262 `/news/` adresi ve `lastmod` var |
| Haber | TechCrunch (akış 20 madde tutuyor), The Verge (10 madde, yaklaşık 3 günlük), Ars Technica, MIT Technology Review yanıt verdi |
| Türkçe | Webrazzi akışı çalışıyor (15 madde tutuyor). Murat Karakaya Akademi son 30 günde 1 video yayınladı |
| Reddit | Akış 25 madde döndürüyor. Hız sınırı bölüm 2.2'de |
| Hacker News | Son 24 saatte (pazar günü) 30 puanın üstünde 39 hikâye, başlığa göre 11'i yapay zekâ ile ilgili |
| YouTube | Kanal akışları çalışıyor. AI Engineer 7 günde 15 ve üstü video yayınlıyor (akış sınırına takılıyor) |
| Diğer | OpenRouter listesi, Hugging Face makaleler ve GitHub Trending anahtarsız yanıt veriyor. Artificial Analysis anahtarsız 401 |

Akışı olmadığı ya da durduğu için listeye alınmayanlar: The Batch, The Neuron, AlphaSignal, Superhuman AI, Meta AI blogu (akış yok), AINews (son yazı 9 Eylül 2026), VentureBeat AI (akış Ağustos 2026'da durmuş), Chip Huyen (2025'ten beri yazı yok), Yannic Kilcher (Mart 2026'dan beri video yok), llama.cpp sürümleri (günde 10'dan fazla, gürültü).

Ölçülen hacim: bu listeyle günde yaklaşık 125 madde. Yazı tam metinlerinin ortancası yaklaşık 11.000 karakter (20 örnek, kaba HTML arındırmasıyla, gerçek değer daha düşüktür).

## 6. Bülten ayıklama

`options.digest: true` olan dört kaynak (The Rundown AI, TLDR AI, Ben's Bites, Last Week in AI) derleme bültenidir: tek sayıda birçok ayrı haber anlatır. Bu sayılar şöyle işlenir:

1. Sayının metni alınır. Akışta tam metin varsa o, yoksa sayının sayfası çekilir. Metin bağlantıları koruyacak biçimde ayıklanır ve 40.000 karaktere kesilir. Sayıdaki bütün bağlantılar ayrıca listelenir.
2. `digest_extract` görevi sayıdaki ayrı haberleri çıkarır: başlık, ana bağlantı, tek cümlelik özet. En çok 12 haber.
3. Modelin döndürdüğü her bağlantı, 1. adımdaki bağlantı listesinde var mı diye denetlenir (kanonik adresle). Listede olmayan bağlantıya sahip haber atılır. Böylece model adres uyduramaz.
4. Her haber `items` tablosuna yazılır: `source_id` bültenin kendisi, `via_item_id` sayının maddesi, `kind='article'`, `url` çıkarılan bağlantı, `snippet` özet.
5. Bu maddeler diğerleri gibi birleştirmeye girer. Başka kaynaklarda da olan haberin kaynak sayısı artar, yalnızca bültende olan haber tek başına aday olur.
6. Sayıdaki bağlantılar keşif için `link_mentions` tablosuna `signal='newsletter'` ile yazılır.
7. Sayının kendisi (`kind='digest'`) haber adayı olmaz, "Tümünü göster" içinde "Bültenler" grubunda bağlantısıyla durur.

Ayıklama başarısız olursa (sayfa çekilemedi, model geçersiz çıktı verdi) 7. madde yine geçerlidir, bülten eksiksiz çıkar.

Latent Space, Import AI ve Ahead of AI derleme değil uzun yazıdır. Normal yazı olarak işlenirler, ayıklamaya girmezler. İçlerindeki bağlantılar yine keşif için kaydedilir.
