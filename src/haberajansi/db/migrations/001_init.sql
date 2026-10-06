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
  is_ai INTEGER,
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
  status TEXT NOT NULL,             -- ok|invalid_output|rate_limited|quota_day|transient|error|budget|failed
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
