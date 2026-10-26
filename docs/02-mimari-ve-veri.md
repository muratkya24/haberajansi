# 02 · Mimari ve veri

## 1. Teknolojiler

| İş | Teknoloji | Not |
|---|---|---|
| Dil | Python 3.14 | Homebrew kurulumu mevcut |
| Ortam ve bağımlılık | `uv`, `pyproject.toml`, `uv.lock` | `uv sync`, `uv run ...` |
| Telegram | `python-telegram-bot` 22.x, uzun yoklama (long polling) | Bütün çağrılar `Messenger` arayüzünün arkasında |
| HTTP | `httpx` (async) | Ortak istemci, ana makine başına sınır |
| Akış ayrıştırma | `feedparser` | Baytları httpx çeker, feedparser yalnızca ayrıştırır |
| Yazı metni | `trafilatura` | Bağlantıları koruyan çıktı bülten ayıklamada gerekir |
| YouTube altyazısı | `youtube-transcript-api` | Yalnızca ev bağlantısından çalışır, adım 0.3'te denenir |
| Veritabanı | SQLite (`sqlite3` standart kütüphanesi), WAL kipi, FTS5 | ORM yok, sorgular `db/repo_*.py` içinde |
| Ayarlar | YAML (`pyyaml`) ve `.env` (`python-dotenv`), doğrulama `pydantic` | |
| Dil modeli | `google-genai`, `openai`, `anthropic` SDK'ları | Adaptörlerde tembel içe aktarma (bkz. `docs/04`) |
| Başlık benzerliği | `difflib` (standart kütüphane) | Ek bağımlılık yok |
| Zamanlama | Kendi asyncio döngümüz | Zamanlayıcı kütüphanesi yok |
| Arka plan | launchd LaunchAgent, `caffeinate` | Kurulum kullanıcı onayıyla |
| Test | `pytest`, `pytest-asyncio` | |
| Komut satırı | `argparse` | Alt komutlar Türkçe |

Kullanılmayanlar ve nedenleri: LiteLLM (ağır bağımlılık, kendi ince katmanımız yeter), ORM (tek kullanıcı, az tablo), APScheduler (dakikalık döngü yeter), embedding modeli (sağlayıcıya bağımlılık getirir, kümelemeyi başlık listesiyle model yapar).

## 2. Süreç modeli

Tek bir uzun ömürlü süreç vardır: `haberajansi calistir`. İçinde aynı asyncio döngüsünde üç bileşen çalışır:

1. **Telegram botu.** Komutları, düğme basışlarını ve metin mesajlarını dinler.
2. **Zamanlayıcı.** Her 60 saniyede vadesi gelen işlere bakar: günlük bülten, haftalık rapor, akşam hatırlatması, günlük yedek, haftalık ağırlık sönümü.
3. **İş görevleri.** Günlük ve haftalık hat, zamanlayıcının başlattığı ayrı asyncio görevleridir. Bir kilit aynı anda tek hattın çalışmasını sağlar. Hat çalışırken bot yanıt vermeye devam eder.

Süreç tek örnek çalışır: `data/haberajansi.lock` dosyasına `fcntl.flock` ile kilit alır. İkinci örnek "zaten çalışıyor" deyip çıkar.

Aynı kod komut satırından tek seferlik de çalışır (`bulten --kuru`, `haftalik --kuru`, `kaynaklar kontrol`). Bunlar Telegram ve zamanlayıcı olmadan yalnızca hattı çalıştırır.

Veritabanı çağrıları eşzamanlıdır ve kısadır, async işleyicilerden doğrudan çağrılır. Uzun süren işler (ayıklama, büyük sorgular) `asyncio.to_thread` ile yapılır.

## 3. Dizin yapısı

```
haberajansi/
  PLAN.md  ILERLEME.md  CLAUDE.md  README.md
  pyproject.toml  uv.lock  .gitignore  .env.example
  docs/                       plan belgeleri ve NOTLAR-kutuphaneler.md
  config/
    settings.yaml             saatler, eşikler, ağırlıklar
    sources.yaml              kaynak tohum listesi
    models.yaml               sağlayıcılar, roller, görev eşlemesi, sınırlar
    tags.yaml                 etiket sözlüğü
    profile.md                varsayılan profil metni
  prompts/                    görev başına bir istem dosyası (.md)
  src/haberajansi/
    __main__.py  cli.py
    config.py  paths.py  log.py  timeutil.py
    db/
      __init__.py             connect(), migrate()
      migrations/001_init.sql
      repo_sources.py  repo_items.py  repo_stories.py  repo_bulletins.py
      repo_state.py  repo_llm.py  repo_discovery.py  repo_misc.py
    sources/
      base.py                 RawItem, FetchResult, Fetcher protokolü
      http.py                 ortak httpx istemcisi, sınırlayıcılar, yeniden deneme
      registry.py  sync.py  health.py  orchestrate.py
      rss.py  reddit.py  hackernews.py  youtube.py  sitemap.py  hf_papers.py
      github_trending.py  openrouter.py  artificial_analysis.py
      autodiscover.py         akış bulma, YouTube kanal çözümleme
      mentions.py             bağlantı anmalarının kaydı
    text/
      urls.py                 kanonik adres, site anahtarı
      extract.py              trafilatura sarmalayıcısı
      similarity.py  htmlutil.py
    llm/
      base.py                 LLMClient, LLMRequest, LLMResult, hata sınıfları
      registry.py             rol ve görev çözümleme, yedek zinciri
      usage.py                kullanım kaydı, sınırlar, hız sınırlama
      prompts.py              istem yükleyici
      schemas.py              görev çıktılarının pydantic modelleri
      jsonutil.py             metinden JSON çıkarma
      runner.py               run_task(): istem, çağrı, doğrulama, yeniden deneme
      providers/
        gemini.py  openai_compat.py  anthropic.py  fake.py
    pipeline/
      run.py                  günlük hattın orkestrasyonu, devam ettirme
      window.py  digest.py  cluster.py  triage.py  score.py  tiers.py
      deepread.py  brief.py  community.py  tryit.py  video.py  tools.py
      compose.py              bülten mesajlarının üretimi (outbox)
    weekly/
      run.py  top10.py  karne.py  models_status.py  trending.py
      discovery.py  learning_path.py
    personalization/
      tags.py  feedback.py  profile.py
    qa/
      index.py  search.py  answer.py
    bot/
      messenger.py            Messenger arayüzü, PTB uygulaması, sahte uygulama
      app.py                  PTB kurulumu, işleyicilerin bağlanması
      render.py  keyboards.py callbacks.py  commands.py  pairing.py  guard.py  outbox.py
    scheduler/
      loop.py  jobs.py  lock.py  caffeinate.py  net.py
    tools/
      doctor.py  compare_models.py  backup.py  preview.py
  scripts/
    install_launchd.sh  uninstall_launchd.sh  com.haberajansi.bot.plist.template
  spikes/                     adım 0.3 denemeleri
  tests/
    fixtures/  unit/  e2e/  fake_botapi.py
  data/  logs/  out/          git dışında
```

## 4. Günlük hattın aşamaları

Her bültenin `bulletins.stage` alanı vardır. Hat her aşamayı bitirince alanı ilerletir. Süreç yarıda kesilirse aynı bülten kaldığı aşamadan sürer. Her model çağrısının sonucu hemen veritabanına yazılır, yeniden çalıştırmada var olan sonuç tekrar istenmez.

| Aşama (`stage`) | Ne yapılır | Kalıcı sonuç | Model çağrısı |
|---|---|---|---|
| `created` | Pencere hesaplanır, bülten kaydı açılır | `bulletins` | yok |
| `fetched` | Günlük kaynaklar çekilir, maddeler normalize edilir, anmalar kaydedilir | `items`, `sources`, `link_mentions` | yok |
| `digested` | Bülten sayıları haberlere ayrıştırılır | yeni `items` (`via_item_id` dolu) | `digest_extract`, sayı başına 1 |
| `clustered` | Maddeler haberlere bağlanır (3 kademe) | `stories`, `items.story_id` | `cluster`, 1 |
| `triaged` | Yeni haberler değerlendirilir | `stories` değerlendirme alanları | `triage`, 20 haberde 1 |
| `ranked` | Popülerlik, puan ve kademeler hesaplanır | `stories.score`, `bulletin_entries` | yok |
| `enriched` | Tam metin, ana özetler, göz at iyileştirmesi, topluluk, görev, video, araçlar | `items.content_text`, `stories.brief`, `discussions`, `try_tasks`, `video_notes` | `brief` 3, `skim_refine` 1, `community` en çok 3, `try` 1, `video` 1 |
| `composed` | Mesajlar üretilir ve gönderim kuyruğuna yazılır | `bulletin_messages` | yok |
| `sending` | Kuyruktaki mesajlar sırayla gönderilir | `bulletin_messages.message_id` | yok |
| `sent` | Bülten tamam. Teslim bilgisi haberlere işlenir, FTS dizini güncellenir | `stories.delivered_*`, `stories_fts` | yok |

`enriched` aşamasının içindeki işler birbirinden bağımsızdır. Biri başarısız olursa diğerleri sürer ve bülten o bölüm olmadan çıkar.

Kuru çalıştırmada (`--kuru`) `sending` yerine mesajlar `out/bulten-YYYY-AA-GG.html` dosyasına yazılır ve bülten `sent` yapılmaz. Kuru çalıştırma teslim bilgisi işlemez, böylece aynı gün gerçek bülten yine gönderilebilir.

Haftalık hat aynı tabloyu `kind='weekly'` ile kullanır. Aşamaları: `created`, `fetched` (haftalık kaynaklar), `enriched` (özet, keşif, öğrenme yolu, model durumu), `composed`, `sending`, `sent`.

## 5. Veritabanı şeması

Dosya: `src/haberajansi/db/migrations/001_init.sql`. Zamanlar UTC ve ISO 8601 metnidir. JSON alanları metin olarak tutulur. Her bağlantıda `PRAGMA foreign_keys=ON` ve `PRAGMA journal_mode=WAL` ayarlanır.

Göç düzeni: `migrations/` altındaki dosyalar numara sırasıyla uygulanır, uygulanan son numara `settings` tablosunda `schema_version` anahtarında tutulur. Şema değişikliği gerektiğinde `001_init.sql` değiştirilmez, yeni numaralı dosya eklenir.

```sql
CREATE TABLE settings (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,              -- JSON
  updated_at TEXT NOT NULL
);

CREATE TABLE sources (
  id INTEGER PRIMARY KEY,
  key TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,               -- rss|reddit|hackernews|youtube|sitemap|hf_papers|github_trending|openrouter|artificial_analysis
  category TEXT NOT NULL,           -- bulten|blog|resmi|haber|turkce|topluluk|youtube|arac|model
  url TEXT NOT NULL,
  lang TEXT NOT NULL DEFAULT 'en',
  schedule TEXT NOT NULL DEFAULT 'daily',   -- daily|weekly
  options TEXT NOT NULL DEFAULT '{}',       -- JSON
  weight REAL NOT NULL DEFAULT 1.0,
  feedback_adj REAL NOT NULL DEFAULT 0.0,
  status TEXT NOT NULL DEFAULT 'active',    -- active|trial|paused|removed
  added_by TEXT NOT NULL DEFAULT 'seed',    -- seed|user|discovery
  added_at TEXT NOT NULL,
  trial_until TEXT,
  etag TEXT,
  last_modified TEXT,
  last_fetch_at TEXT,
  last_ok_at TEXT,
  last_item_at TEXT,
  fail_streak_days INTEGER NOT NULL DEFAULT 0,
  last_error TEXT
);

CREATE TABLE stories (
  id INTEGER PRIMARY KEY,
  created_at TEXT NOT NULL,
  last_item_at TEXT NOT NULL,
  canonical_item_id INTEGER,
  title TEXT NOT NULL,
  kind TEXT NOT NULL,               -- article|post|video|release|paper|digest
  triage_status TEXT NOT NULL DEFAULT 'pending',  -- pending|ok|failed
  is_tech INTEGER,                  -- 005 göçünde is_ai adı değişti (teknoloji haberi mi)
  relevance REAL,
  category TEXT,
  tags TEXT,                        -- JSON liste
  title_tr TEXT,
  one_liner_tr TEXT,
  actionable INTEGER,
  popularity REAL,
  score REAL,
  score_parts TEXT,                 -- JSON
  brief TEXT,                       -- JSON
  brief_status TEXT NOT NULL DEFAULT 'none',      -- none|ok|failed
  community TEXT,                   -- JSON
  delivered_tier TEXT,              -- must|skim|rest
  delivered_bulletin_id INTEGER,
  delivered_at TEXT,
  repromoted INTEGER NOT NULL DEFAULT 0,
  popularity_at_delivery REAL
);

CREATE TABLE items (
  id INTEGER PRIMARY KEY,
  source_id INTEGER NOT NULL REFERENCES sources(id),
  external_id TEXT NOT NULL,
  kind TEXT NOT NULL,               -- article|post|video|release|paper|digest
  url TEXT NOT NULL,
  url_canonical TEXT NOT NULL,
  discussion_url TEXT,
  title TEXT NOT NULL,
  author TEXT,
  published_at TEXT,
  fetched_at TEXT NOT NULL,
  snippet TEXT,
  content_text TEXT,
  content_status TEXT NOT NULL DEFAULT 'none',    -- none|ok|partial|failed
  lang TEXT,
  extra TEXT NOT NULL DEFAULT '{}', -- JSON: hn_points, hn_comments, hn_id, reddit_rank, reddit_id, hf_upvotes, video_id, duration_s, links
  via_item_id INTEGER REFERENCES items(id),
  is_backfill INTEGER NOT NULL DEFAULT 0,
  story_id INTEGER REFERENCES stories(id),
  UNIQUE (source_id, external_id)
);
CREATE INDEX items_story ON items(story_id);
CREATE INDEX items_canon ON items(url_canonical);
CREATE INDEX items_fetched ON items(fetched_at);

CREATE TABLE story_state (
  story_id INTEGER PRIMARY KEY REFERENCES stories(id),
  read_at TEXT,
  vote INTEGER NOT NULL DEFAULT 0,  -- -1, 0, 1
  voted_at TEXT
);

CREATE TABLE bulletins (
  id INTEGER PRIMARY KEY,
  kind TEXT NOT NULL,               -- daily|weekly
  period_key TEXT NOT NULL,         -- günlük: 2026-10-05, haftalık: 2026-W41
  window_start TEXT NOT NULL,
  window_end TEXT NOT NULL,
  stage TEXT NOT NULL,
  dry_run INTEGER NOT NULL DEFAULT 0,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  sent_at TEXT,
  stats TEXT NOT NULL DEFAULT '{}',
  notices TEXT NOT NULL DEFAULT '[]',
  error TEXT,
  UNIQUE (kind, period_key, dry_run)
);

CREATE TABLE bulletin_entries (
  bulletin_id INTEGER NOT NULL REFERENCES bulletins(id),
  story_id INTEGER NOT NULL REFERENCES stories(id),
  section TEXT NOT NULL,            -- must|skim|focus|video|tools|rest|digest|offtopic|top10
  position INTEGER NOT NULL,
  PRIMARY KEY (bulletin_id, section, position)
);

CREATE TABLE bulletin_messages (   -- gönderim kuyruğu (outbox)
  id INTEGER PRIMARY KEY,
  bulletin_id INTEGER NOT NULL REFERENCES bulletins(id),
  seq INTEGER NOT NULL,
  section TEXT NOT NULL,
  ref_id INTEGER,                   -- story, try_task ya da learning_path kimliği
  body TEXT NOT NULL,               -- HTML
  keyboard TEXT,                    -- JSON
  preview_url TEXT,                 -- 005: görselli bağlantı önizlemesinin adresi (mutlaka oku)
  message_id INTEGER,               -- Telegram mesaj kimliği, gönderilince dolar
  sent_at TEXT,
  UNIQUE (bulletin_id, seq)
);

CREATE TABLE events (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  type TEXT NOT NULL,               -- read|unread|vote|watched|try_done|try_skipped|path_step_done|candidate_decision|source_decision|tag_toggle|tag_suggestion|command|bulletin_sent|reminder_sent
  ref_type TEXT,
  ref_id INTEGER,
  data TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX events_type_at ON events(type, at);

CREATE TABLE tag_weights (
  tag TEXT PRIMARY KEY,
  weight REAL NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL
);

CREATE TABLE llm_calls (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  task TEXT NOT NULL,
  role TEXT NOT NULL,
  provider TEXT NOT NULL,
  model TEXT NOT NULL,
  input_tokens INTEGER,
  output_tokens INTEGER,
  duration_ms INTEGER,
  status TEXT NOT NULL,             -- ok|invalid_output|rate_limited|error|budget
  attempt INTEGER NOT NULL DEFAULT 1,
  error TEXT,
  bulletin_id INTEGER
);
CREATE INDEX llm_calls_at ON llm_calls(at);

CREATE TABLE try_tasks (
  id INTEGER PRIMARY KEY,
  story_id INTEGER NOT NULL REFERENCES stories(id),
  bulletin_id INTEGER,
  created_at TEXT NOT NULL,
  payload TEXT NOT NULL,            -- JSON
  status TEXT NOT NULL DEFAULT 'offered',   -- offered|done|skipped
  decided_at TEXT
);

CREATE TABLE video_notes (
  item_id INTEGER PRIMARY KEY REFERENCES items(id),
  transcript_status TEXT NOT NULL,  -- ok|none|blocked|error
  transcript_lang TEXT,
  transcript TEXT,                  -- "[mm:ss] metin" satırları
  summary TEXT,                     -- JSON
  recommended_bulletin_id INTEGER,
  watched_at TEXT,
  updated_at TEXT NOT NULL
);

CREATE TABLE discussions (
  id INTEGER PRIMARY KEY,
  story_id INTEGER NOT NULL REFERENCES stories(id),
  platform TEXT NOT NULL,           -- hn|reddit
  url TEXT NOT NULL,
  fetched_at TEXT,
  comment_count INTEGER,
  text TEXT,
  UNIQUE (story_id, url)
);

CREATE TABLE link_mentions (
  id INTEGER PRIMARY KEY,
  seen_at TEXT NOT NULL,
  site_key TEXT NOT NULL,
  site_kind TEXT NOT NULL,          -- web|youtube
  url TEXT NOT NULL,
  title TEXT,
  via_source_id INTEGER NOT NULL REFERENCES sources(id),
  signal TEXT NOT NULL,             -- hn|reddit|newsletter
  strength REAL NOT NULL,
  item_id INTEGER,
  UNIQUE (site_key, url, via_source_id)
);
CREATE INDEX link_mentions_site ON link_mentions(site_key, seen_at);

CREATE TABLE candidates (
  id INTEGER PRIMARY KEY,
  site_key TEXT NOT NULL UNIQUE,
  site_kind TEXT NOT NULL,
  name TEXT,
  home_url TEXT,
  feed_url TEXT,
  note_tr TEXT,
  score REAL,
  evidence TEXT,                    -- JSON
  status TEXT NOT NULL DEFAULT 'new',       -- new|suggested|accepted|skipped|never|no_feed
  first_seen_at TEXT NOT NULL,
  suggested_at TEXT,
  decided_at TEXT,
  snooze_until TEXT
);

CREATE TABLE model_snapshots (
  id INTEGER PRIMARY KEY,
  taken_at TEXT NOT NULL,
  provider TEXT NOT NULL,           -- openrouter|artificial_analysis
  data TEXT NOT NULL                -- JSON
);

CREATE TABLE learning_paths (
  id INTEGER PRIMARY KEY,
  week_key TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL,
  payload TEXT NOT NULL,            -- JSON
  status TEXT NOT NULL DEFAULT 'active'     -- active|closed
);

CREATE TABLE qa_log (
  id INTEGER PRIMARY KEY,
  at TEXT NOT NULL,
  kind TEXT NOT NULL,               -- item|archive
  question TEXT NOT NULL,
  answer TEXT,
  story_ids TEXT
);

CREATE VIRTUAL TABLE stories_fts USING fts5(
  title, title_tr, one_liner_tr, brief_text, content_text,
  tokenize = 'unicode61 remove_diacritics 2'
);                                  -- rowid = stories.id
```

`settings` tablosundaki anahtarlar: `schema_version`, `owner_chat_id`, `pairing_until`, `paused`, `bulletin_time`, `weekly_day`, `weekly_time`, `reminder_time`, `profile_text`, `focus_tags`, `extra_tags`, `last_decay_week`, `last_backup_date`, `last_reminder_date`. Saat ve profil gibi değerler önce buradan okunur, yoksa `config/` altındaki varsayılan kullanılır. Böylece Telegram'dan yapılan değişiklik dosyaları değiştirmez.

## 6. Ayar dosyaları

### 6.1 `config/settings.yaml`

```yaml
timezone: Europe/Istanbul

bulletin:
  time: "08:00"
  must_count: 3
  skim_count: 7
  must_min_relevance: 6
  skim_min_relevance: 4
  category_cap_must: 2
  category_cap_skim: 3
  focus_section_max: 5
  tools_section_max: 3
  first_run_window_hours: 48
  max_window_days: 7
  deep_read_max_chars: 24000
  partial_content_chars: 1200
  refine_skim: true
  rest_page_size: 25

weekly:
  day: sunday
  time: "10:00"
  top_count: 10
  top_category_cap: 4

reminder:
  time: null            # örnek "20:30"; null kapalı demek

scoring:
  w_relevance: 1.0
  w_popularity: 0.4
  source_term_scale: 5.0
  focus_boost: 2.0
  w_freshness: 0.5
  freshness_full_hours: 24
  freshness_zero_hours: 72
  feedback:
    tag_step: 0.3
    tag_clip: 1.5
    source_step: 0.1
    source_clip: 0.5
    weekly_decay: 0.95

dedup:
  title_ratio: 0.88
  window_hours: 72
  cluster_recent_days: 3

fetch:
  user_agent: "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15"
  timeout_s: 20
  retries: 2
  concurrency: 8
  per_host: 2
  reddit_min_interval_s: 65
  reddit_gap_switch_hours: 36     # bu kadar boşluk varsa haftalık liste
  hn_min_points: 30
  hn_lookback_hours: 48
  hf_papers_min_upvotes: 20
  digest_max_items: 12
  digest_max_chars: 40000

enrich:
  community_max: 3
  community_reddit_max: 1
  community_min_comments: 5
  community_max_chars: 12000
  try_enabled: true
  video_enabled: true
  video_min_relevance: 6
  video_transcripts_per_day: 2
  video_max_chars: 40000
  video_long_minutes: 90
  video_long_keep_minutes: 60

discovery:
  window_days: 28
  min_distinct_days: 3
  max_suggestions: 3
  trial_days: 21
  trial_ask_weeks: 2
  quiet_days: 45
  quiet_days_sparse: 365
  broken_days: 7
  generic_sites: [github.com, arxiv.org, youtube.com, youtu.be, x.com, twitter.com,
                  huggingface.co, wikipedia.org, reddit.com, news.ycombinator.com,
                  medium.com, substack.com, linkedin.com, docs.google.com, google.com,
                  apple.com, microsoft.com, amazon.com, t.co, bit.ly]

qa:
  max_per_day: 20
  retrieve_k: 8
  answer_max_chars: 1200
  item_context_chars: 16000

models_status:
  new_within_days: 14
  price_change_ratio: 0.10
  max_new: 8
  max_price_changes: 5
  providers: [openai, anthropic, google, meta, meta-llama, mistralai, deepseek, qwen, x-ai, z-ai,
              moonshotai, minimax, nvidia, microsoft, amazon, cohere]

health:
  notice_fail_days: 3

backup:
  keep: 7
```

`generic_sites` içindeki `youtube.com` ve `youtu.be` web adayı olmaz ama kanal düzeyinde `site_kind=youtube` olarak ayrıca izlenir.

### 6.2 `.env.example`

```
# Telegram: BotFather'dan alınan belirteç
TELEGRAM_BOT_TOKEN=

# Dil modeli anahtarları. Yalnızca kullandığın sağlayıcınınki gerekir.
GEMINI_API_KEY=
OPENAI_API_KEY=
ANTHROPIC_API_KEY=
DEEPSEEK_API_KEY=
OPENROUTER_API_KEY=

# İsteğe bağlı: model durumu bölümü için
ARTIFICIAL_ANALYSIS_API_KEY=
```

### 6.3 `config/tags.yaml`

```yaml
tags:
  - {key: rag,            label: RAG,                  hint: "retrieval, vector search, chunking, reranking"}
  - {key: ajanlar,        label: Ajanlar,              hint: "agents, tool use, orchestration, multi-agent"}
  - {key: kodlama-ajani,  label: Kodlama ajanları,     hint: "Claude Code, Cursor, Copilot, coding agents"}
  - {key: mcp,            label: MCP,                  hint: "Model Context Protocol, connectors"}
  - {key: prompt,         label: İstem mühendisliği,   hint: "prompting, context engineering"}
  - {key: ince-ayar,      label: İnce ayar,            hint: "fine-tuning, LoRA, distillation"}
  - {key: yerel-model,    label: Yerel modeller,       hint: "local LLM, Ollama, llama.cpp, quantization, GGUF"}
  - {key: acik-model,     label: Açık modeller,        hint: "open-weight model releases"}
  - {key: kapali-model,   label: Kapalı modeller,      hint: "OpenAI, Anthropic, Google model and API releases"}
  - {key: degerlendirme,  label: Değerlendirme,        hint: "evals, benchmarks, testing LLM apps"}
  - {key: dagitim,        label: Dağıtım ve Docker,    hint: "Docker, deployment, serving, MLOps, inference"}
  - {key: vektor-vt,      label: Vektör veritabanı,    hint: "vector databases, embeddings storage"}
  - {key: cok-modlu,      label: Çok modlu,            hint: "vision, image, audio, video models"}
  - {key: ses,            label: Ses,                  hint: "speech-to-text, TTS, voice agents"}
  - {key: guvenlik,       label: Güvenlik,             hint: "prompt injection, AI safety, security"}
  - {key: donanim,        label: Donanım,              hint: "GPU, Apple Silicon, chips"}
  - {key: maliyet,        label: Fiyat ve maliyet,     hint: "API pricing, cost optimization, caching"}
  - {key: veri,           label: Veri,                 hint: "datasets, data pipelines, synthetic data"}
  - {key: python,         label: Python,               hint: "Python libraries and tooling for AI"}
  - {key: arastirma,      label: Araştırma,            hint: "papers, new methods"}
  - {key: sektor,         label: Sektör,               hint: "companies, funding, policy, regulation"}
  - {key: kariyer,        label: Kariyer,              hint: "AI engineering career, learning, hiring"}
```

Kullanıcının sonradan eklediği etiketler `settings` tablosunda `extra_tags` anahtarında tutulur ve sözlüğe eklenir.

### 6.4 `config/profile.md`

```
Yapay zekâ mühendisi olmak için kendimi geliştiriyorum, öğrenme aşamasındayım.
Önceliğim uygulanabilir içerik: LLM API'leri, RAG, ajanlar, kodlama ajanları, ince ayar,
yerel modeller ve dağıtım (Docker).
Saf akademik makaleler, yatırım ve şirket dedikoduları benim için ikincil.
Bir konu ilk kez geçiyorsa kısa bir açıklama işime yarar.
Makinem: MacBook Air M4, 24 GB bellek. Önerilen denemeler bu makinede ücretsiz çalışmalı.
```

Bu varsayılandır. Kullanıcı `/profil` ile değiştirir.

## 7. Zaman ve pencere kuralları

- Saat dilimi `Europe/Istanbul` (`zoneinfo`). "Bugün" yerel tarihtir. Veritabanında her şey UTC tutulur.
- Günlük bültenin `period_key` değeri yerel tarihtir. Aynı gün için ikinci gerçek bülten oluşturulmaz. `/bulten` o gün bülten gönderildiyse sorar: yeniden gönderilsin mi.
- Pencere başlangıcı son gönderilmiş günlük bültenin `window_end` değeridir. Hiç bülten yoksa şimdi eksi 48 saat. Başlangıç şimdi eksi 7 günden eski olamaz.
- Pencere bir maddenin `fetched_at` değerine göre uygulanır, `published_at` değerine göre değil. Geç fark edilen eski yazı da bültene girebilir, ama `published_at` değeri pencere başlangıcından 7 günden eskiyse "geçmiş" sayılır ve bültene girmez.
- Haftalık `period_key` ISO hafta numarasıdır. Rapor biten haftayı kapsar: pazartesi 00:00'dan rapor anına kadar.
- Vadesi gelme koşulu: yerel saat ayarlanan saati geçmiş, o dönem için gönderilmiş kayıt yok, duraklatılmamış, başka hat çalışmıyor, sahip eşleştirilmiş.

## 8. Hata yönetimi ve günlükler

- Tek bir kaynağın, haberin ya da isteğe bağlı bölümün hatası bülteni durdurmaz. Hata günlüğe yazılır, gerekiyorsa `bulletins.notices` listesine Türkçe bir not eklenir.
- Ağ istekleri: zaman aşımı 20 saniye, 2 yeniden deneme, artan bekleme. 429 yanıtında sunucunun bildirdiği süre kadar beklenir.
- Günlük: `logs/haberajansi.log`, döner (5 dosya, her biri 2 MB). Düzey INFO. Gizli anahtarlar ve tam mesaj gövdeleri günlüğe yazılmaz.
- Beklenmeyen hata hattı düşürürse `bulletins.stage` olduğu yerde kalır, `error` alanı dolar ve bir sonraki dakikada yeniden denenir. Aynı bülten üç kez düşerse `failed` yapılır ve kullanıcıya tek bir hata mesajı gönderilir.

## 9. Kod kuralları

- Tanımlayıcılar İngilizce. Kullanıcıya görünen bütün metinler Türkçe ve `bot/render.py` ile `prompts/` içinde toplanır, koda dağıtılmaz.
- Yorumlar kısa ve Türkçe. Yalnızca nedeni açık olmayan yerlere yazılır.
- Tür ipuçları her yerde. Veri taşıyan yapılar `dataclass` ya da `pydantic` modeli.
- Modüller birbirine arayüz üzerinden bağlanır: hat `Messenger` ve `LLMClient` arayüzlerini tanır, PTB ya da belirli bir SDK'yı tanımaz.
- Sabit sayılar koda gömülmez, `settings.yaml` içinden okunur.
- Her modülün birim testi vardır. Ağ gerektiren testler `@pytest.mark.live` ile işaretlenir ve varsayılan çalıştırmada atlanır.
