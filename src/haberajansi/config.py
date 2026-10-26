"""Ayar dosyalarının yüklenmesi ve doğrulanması."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from haberajansi import paths

SOURCE_KINDS = ("rss", "reddit", "hackernews", "youtube", "sitemap", "hf_papers",
                "github_trending", "openrouter", "artificial_analysis")
SOURCE_CATEGORIES = ("bulten", "blog", "resmi", "haber", "turkce", "topluluk", "youtube", "arac", "model")
TASKS = ("digest_extract", "cluster", "triage", "skim_refine", "candidate_note", "trending_pick", "brief",
         "community", "try", "video", "weekly_summary", "learning_path", "qa_item", "qa_archive")


class ConfigError(Exception):
    """Ayar dosyası hatası. İleti Türkçedir, dosya ve alan adını içerir."""


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- settings.yaml ---

class BulletinSettings(_Strict):
    time: str = "08:00"
    must_count: int = 3
    skim_count: int = 7
    must_min_relevance: float = 6
    skim_min_relevance: float = 4
    category_cap_must: int = 2
    category_cap_skim: int = 3
    focus_section_max: int = 5
    tools_section_max: int = 3
    first_run_window_hours: int = 48
    max_window_days: int = 7
    deep_read_max_chars: int = 24000
    partial_content_chars: int = 1200
    refine_skim: bool = True
    rest_page_size: int = 25
    max_failures: int = 3
    triage_batch: int = 20
    release_top_relevance: float = 8
    skim_refine_chars: int = 1500
    raw_count: int = 20


class WeeklySettings(_Strict):
    day: Literal["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"] = "sunday"
    time: str = "10:00"
    top_count: int = 10
    top_category_cap: int = 4


class ReminderSettings(_Strict):
    time: str | None = None


class FeedbackSettings(_Strict):
    tag_step: float = 0.3
    tag_clip: float = 1.5
    source_step: float = 0.1
    source_clip: float = 0.5
    weekly_decay: float = 0.95
    total_clip: float = 2.0


class ScoringSettings(_Strict):
    w_relevance: float = 1.0
    w_popularity: float = 0.4
    source_term_scale: float = 5.0
    trial_weight_penalty: float = 0.1
    focus_boost: float = 2.0
    w_freshness: float = 0.5
    freshness_full_hours: float = 24
    freshness_zero_hours: float = 72
    feedback: FeedbackSettings = FeedbackSettings()


class DedupSettings(_Strict):
    title_ratio: float = 0.88
    window_hours: int = 72
    cluster_recent_days: int = 3


class FetchSettings(_Strict):
    user_agent: str
    timeout_s: float = 20
    retries: int = 2
    concurrency: int = 8
    per_host: int = 2
    reddit_min_interval_s: float = 65
    reddit_gap_switch_hours: float = 36
    hn_min_points: int = 30
    hn_min_points_general: int = 150     # yapay zekâ ön eleğine uymayan teknoloji haberi için eşik
    hn_lookback_hours: int = 48
    hf_papers_min_upvotes: int = 20
    digest_max_items: int = 12
    digest_max_chars: int = 40000


class EnrichSettings(_Strict):
    community_max: int = 3
    community_reddit_max: int = 1
    community_min_comments: int = 5
    community_max_chars: int = 12000
    community_hn_top: int = 30
    try_enabled: bool = True
    video_enabled: bool = True
    video_min_relevance: float = 6
    video_transcripts_per_day: int = 2
    video_max_chars: int = 40000
    video_long_minutes: int = 90
    video_long_keep_minutes: int = 60


class DiscoverySettings(_Strict):
    window_days: int = 28
    min_distinct_days: int = 3
    max_suggestions: int = 3
    min_data_days: int = 21
    skip_days: int = 28
    youtube_resolve_max: int = 20
    contribution_days: int = 30
    trial_days: int = 21
    trial_ask_weeks: int = 2
    quiet_days: int = 45
    quiet_days_sparse: int = 365
    broken_days: int = 7
    generic_sites: list[str] = Field(default_factory=list)


class QASettings(_Strict):
    max_per_day: int = 20
    retrieve_k: int = 8
    search_results: int = 10
    chunk_chars: int = 1200
    answer_max_chars: int = 1200
    item_context_chars: int = 16000


class ModelsStatusSettings(_Strict):
    new_within_days: int = 14
    price_change_ratio: float = 0.10
    max_new: int = 8
    max_price_changes: int = 5
    providers: list[str] = Field(default_factory=list)


class HealthSettings(_Strict):
    notice_fail_days: int = 3


class TelegramSettings(_Strict):
    pairing_minutes: int = 10
    send_interval_s: float = 1.0
    retry_after_max: int = 3
    profile_max_chars: int = 1500


class SchedulerSettings(_Strict):
    tick_s: float = 60
    net_retry_s: float = 300
    startup_retry_s: float = 30
    net_timeout_s: float = 5
    net_check_hosts: list[str] = Field(default_factory=lambda: ["api.telegram.org:443", "1.1.1.1:443"])


class PersonalizationSettings(_Strict):
    tag_suggestion_min: int = 5


class BackupSettings(_Strict):
    keep: int = 7


class Settings(_Strict):
    timezone: str = "Europe/Istanbul"
    bulletin: BulletinSettings = BulletinSettings()
    weekly: WeeklySettings = WeeklySettings()
    reminder: ReminderSettings = ReminderSettings()
    scoring: ScoringSettings = ScoringSettings()
    dedup: DedupSettings = DedupSettings()
    fetch: FetchSettings
    enrich: EnrichSettings = EnrichSettings()
    discovery: DiscoverySettings = DiscoverySettings()
    qa: QASettings = QASettings()
    models_status: ModelsStatusSettings = ModelsStatusSettings()
    health: HealthSettings = HealthSettings()
    backup: BackupSettings = BackupSettings()
    telegram: TelegramSettings = TelegramSettings()
    scheduler: SchedulerSettings = SchedulerSettings()
    personalization: PersonalizationSettings = PersonalizationSettings()


# --- sources.yaml ---

class SourceSpec(_Strict):
    key: str
    name: str
    kind: Literal[SOURCE_KINDS]  # type: ignore[valid-type]
    category: Literal[SOURCE_CATEGORIES]  # type: ignore[valid-type]
    url: str
    lang: str = "en"
    weight: float = Field(default=1.0, ge=0.1, le=2.0)
    schedule: Literal["daily", "weekly"] = "daily"
    options: dict[str, Any] = Field(default_factory=dict)


class SourcesFile(_Strict):
    sources: list[SourceSpec]

    @model_validator(mode="after")
    def _unique_keys(self) -> SourcesFile:
        seen: set[str] = set()
        for spec in self.sources:
            if spec.key in seen:
                raise ValueError(f"yinelenen kaynak anahtarı (key): {spec.key}")
            seen.add(spec.key)
        return self


# --- models.yaml ---

class ProviderSpec(_Strict):
    type: Literal["gemini", "openai_compat", "anthropic", "fake"]
    api_key_env: str | None = None
    base_url: str | None = None


class RoleSpec(_Strict):
    provider: str
    model: str
    price_in: float = 0.0
    price_out: float = 0.0
    free_tier: bool = False
    rpm: float = Field(default=10, gt=0)
    rpd: int = Field(default=100, gt=0)
    reasoning: Literal["off", "low", "default"] = "off"


class LimitsSpec(_Strict):
    daily_requests: int = 250
    daily_input_tokens: int = 800000
    daily_output_tokens: int = 80000
    monthly_budget_tl: float = 300
    usd_try: float = 49.1
    budget_warn_ratio: float = 0.8
    optional_stop_ratio: float = 0.9
    call_timeout_s: float = 120
    rate_limit_wait_s: float = 30
    rate_limit_retries: int = 2
    transient_wait_s: float = 5
    upgrade_hint_days: int = 3
    upgrade_hint_window_days: int = 7


class ModelsFile(_Strict):
    providers: dict[str, ProviderSpec]
    roles: dict[str, RoleSpec]
    tasks: dict[str, str]
    fallback: dict[str, list[str]] = Field(default_factory=dict)
    limits: LimitsSpec = LimitsSpec()

    @model_validator(mode="after")
    def _references(self) -> ModelsFile:
        for name, role in self.roles.items():
            if role.provider not in self.providers:
                raise ValueError(f"'{name}' rolü bilinmeyen sağlayıcıyı kullanıyor: {role.provider}")
        for task, role_name in self.tasks.items():
            if task not in TASKS:
                raise ValueError(f"bilinmeyen görev: {task}")
            if role_name not in self.roles:
                raise ValueError(f"'{task}' görevi bilinmeyen rolü kullanıyor: {role_name}")
        missing = [t for t in TASKS if t not in self.tasks]
        if missing:
            raise ValueError(f"rolü tanımlanmamış görevler: {', '.join(missing)}")
        for name, chain in self.fallback.items():
            for role_name in [name, *chain]:
                if role_name not in self.roles:
                    raise ValueError(f"yedek zincirinde bilinmeyen rol: {role_name}")
        return self


# --- tags.yaml ---

class TagSpec(_Strict):
    key: str
    label: str
    hint: str = ""


class TagsFile(_Strict):
    tags: list[TagSpec]


class Config(BaseModel):
    settings: Settings
    sources: list[SourceSpec]
    models: ModelsFile
    tags: list[TagSpec]
    profile: str


def _format_error(path: Path, exc: ValidationError) -> str:
    lines = [f"{path.name} dosyasında hata:"]
    for err in exc.errors():
        loc = ".".join(str(p) for p in err["loc"]) or "(kök)"
        kind = err["type"]
        if kind == "extra_forbidden":
            msg = "bilinmeyen alan"
        elif kind == "missing":
            msg = "zorunlu alan eksik"
        elif kind == "literal_error":
            msg = f"geçersiz değer {err.get('input')!r}; beklenen: {err.get('ctx', {}).get('expected', '')}"
        elif kind == "value_error":
            msg = str(err.get("ctx", {}).get("error", err["msg"]))
        else:
            msg = f"geçersiz değer {err.get('input')!r} ({err['msg']})"
        lines.append(f"  - {loc}: {msg}")
    return "\n".join(lines)


def _load_yaml(path: Path, model: type[BaseModel]) -> Any:
    if not path.is_file():
        raise ConfigError(f"Ayar dosyası bulunamadı: {path}")
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path.name} dosyası YAML olarak okunamadı: {exc}") from exc
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        raise ConfigError(_format_error(path, exc)) from exc


def load(config_dir: Path | None = None) -> Config:
    """Bütün ayar dosyalarını yükler. Hata ConfigError olarak, Türkçe iletiyle gelir."""
    base = config_dir or paths.config_dir()
    profile_path = base / "profile.md"
    return Config(
        settings=_load_yaml(base / "settings.yaml", Settings),
        sources=_load_yaml(base / "sources.yaml", SourcesFile).sources,
        models=_load_yaml(base / "models.yaml", ModelsFile),
        tags=_load_yaml(base / "tags.yaml", TagsFile).tags,
        profile=profile_path.read_text(encoding="utf-8").strip() if profile_path.is_file() else "",
    )


@lru_cache(maxsize=1)
def _cached() -> Config:
    return load()


def get() -> Config:
    """Süreç boyunca tek kez yüklenen ayarlar."""
    return _cached()


def reset_cache() -> None:
    _cached.cache_clear()


def secret(name: str) -> str | None:
    """Gizli değeri ortamdan ya da .env dosyasından okur. Değer hiçbir yerde yazdırılmaz."""
    value = os.environ.get(name)
    if not value:
        env_path = paths.root() / ".env"
        if env_path.is_file():
            value = dotenv_values(env_path).get(name)
    value = (value or "").strip()
    return value or None


def has_secret(name: str) -> bool:
    return secret(name) is not None
