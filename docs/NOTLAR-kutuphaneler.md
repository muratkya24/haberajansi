# Kütüphane notları

Adım 0.2'de, 5 Ekim 2026'da kurulu sürümlerin kaynağına ve imzalarına bakılarak yazıldı. Kod bu notlara göre yazılır. "denendi" işareti örneğin bu makinede, ağa çıkmadan çalıştırıldığını gösterir. "ağ gerekir" işaretli çağrılar imza düzeyinde doğrulandı, gerçek çağrı ilgili adımda denenir.

Kurulu sürümler: python-telegram-bot 22.8 (Bot API 10.0), httpx 0.28.1, feedparser 6.0.14, trafilatura 2.3.0, youtube-transcript-api 1.2.4, google-genai 2.28.0, openai 3.24.0, anthropic 1.11.0, pydantic 2.13.5.

## 1. python-telegram-bot 22.8

**Kurma (denendi).** Varsayılanlar `Defaults` ile bir kez verilir, her çağrıda yinelenmez.

```python
from telegram import LinkPreviewOptions, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.constants import ParseMode
from telegram.ext import ApplicationBuilder, Defaults

app = (ApplicationBuilder()
       .token(token)
       .base_url("http://127.0.0.1:8081/bot")     # yalnızca sahte sunucu için; varsayılan api.telegram.org
       .defaults(Defaults(parse_mode=ParseMode.HTML,
                          link_preview_options=LinkPreviewOptions(is_disabled=True)))
       .build())
# app.bot.base_url == "http://127.0.0.1:8081/bot<token>"  (belirteç adrese eklenir)
```

**Kendi asyncio görevlerimizle çalıştırma (imza doğrulandı, ağ gerekir).** `run_polling()` kullanılmaz, çünkü döngüyü kendisi yönetir. Elle sıra:

```python
await app.initialize()            # getMe çağırır
await app.start()
await app.updater.start_polling(timeout=10, allowed_updates=["message", "callback_query"],
                                drop_pending_updates=False)
...                               # kendi görevlerimiz
await app.updater.stop()
await app.stop()
await app.shutdown()
```

`drop_pending_updates=False` önemli: Mac uykudayken basılan düğmeler süreç uyanınca işlenmeli.

**İşleyiciler.** `CommandHandler("bugun", fn)`, `CallbackQueryHandler(fn)`, `MessageHandler(filters.TEXT & ~filters.COMMAND, fn)`. İşleyici imzası `async def fn(update, context)`. Hata işleyici: `app.add_error_handler(async def fn(update, context))`, hata `context.error` içinde.

**Gönderme ve düzenleme (imzalar doğrulandı).**

```python
msg = await bot.send_message(chat_id, text, reply_markup=kb,
                             reply_parameters=ReplyParameters(message_id=mid))   # yanıt olarak
await bot.edit_message_text(text, chat_id=chat_id, message_id=mid, reply_markup=kb)
await bot.edit_message_reply_markup(chat_id=chat_id, message_id=mid, reply_markup=kb)  # None klavyeyi kaldırır
await bot.answer_callback_query(callback_query_id, text="Okundu")
await bot.set_my_commands([("bugun", "Bugünün durumu"), ...])                    # (ad, açıklama) demetleri kabul edilir
```

`edit_message_text` içinde ilk konumsal değişken `text`tir, `chat_id` değil. Eski `reply_to_message_id` ve `disable_web_page_preview` yalnızca anahtar sözcük olarak duruyor; yenileri `reply_parameters` ve `link_preview_options`.

**Klavye (denendi).** `InlineKeyboardMarkup([[InlineKeyboardButton("Aç ↗", url=...), InlineKeyboardButton("Okudum", callback_data="r:1")]])`.

**Hatalar.** `telegram.error`: `RetryAfter` (`.retry_after`, tam sayı saniye ya da `timedelta` olabilir; ikisini de ele al), `BadRequest` ("Message is not modified" ve "Query is too old" metinleri mesajda aranır), `Forbidden`, `InvalidToken`, `NetworkError`, `TimedOut`, `Conflict` (aynı belirteçle ikinci yoklama).

## 2. google-genai 2.28.0

```python
from google import genai
from google.genai import types, errors

client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=120_000))   # timeout milisaniye
resp = await client.aio.models.generate_content(
    model="gemini-...",
    contents=user_text,
    config=types.GenerateContentConfig(
        system_instruction=system_text,
        response_mime_type="application/json",
        response_json_schema=schema_dict,            # düz JSON Schema sözlüğü
        max_output_tokens=2000,
        temperature=None,
        thinking_config=types.ThinkingConfig(thinking_budget=0),
    ),
)
```

- `GenerateContentConfig` kuruluşu denendi. Çağrı ağ gerektirir.
- Düşünme: `ThinkingConfig` alanları `thinking_budget`, `thinking_level`, `include_thoughts`. `ThinkingLevel` değerleri `MINIMAL`, `LOW`, `MEDIUM`, `HIGH`. Hangi modelin bütçe, hangisinin düzey kabul ettiği modele göre değişir. Eşleme: `off` için `thinking_level=MINIMAL` (reddedilirse `thinking_budget=0`), `low` için `LOW`, `default` için alan gönderilmez. Kesin davranış adım 15.2'de gerçek anahtarla denenir.
- Metin: `resp.text` (aday yoksa `None`). Bitiş: `resp.candidates[0].finish_reason` (`STOP`, `MAX_TOKENS`, `SAFETY`, `RECITATION`, `BLOCKLIST`, `PROHIBITED_CONTENT`, `SPII` ...). İstem engeli: `resp.prompt_feedback.block_reason`. `SAFETY`, `BLOCKLIST`, `PROHIBITED_CONTENT`, `SPII` ve dolu `block_reason` `Refused` sayılır.
- Kullanım: `resp.usage_metadata.prompt_token_count`, `.candidates_token_count`, `.thoughts_token_count` (çıktıya eklenir, faturalanır).
- Hatalar (denendi): `errors.APIError` alt sınıfları `ClientError` (4xx) ve `ServerError` (5xx). Alanlar `.code` (HTTP kodu), `.status` (örnek `RESOURCE_EXHAUSTED`), `.message`. 429 `RateLimited`, 401 ve 403 `AuthError`. Geçersiz anahtar 400 ve `API_KEY_INVALID` iletisiyle de gelebilir, o da `AuthError` sayılır.
- Model listesi: `async for m in await client.aio.models.list(): m.name` (`models/` önekiyle gelir).

## 3. openai 3.24.0

```python
import openai
client = openai.AsyncOpenAI(api_key=key or "yok", base_url=base_url, timeout=120, max_retries=0)   # kuruluş denendi
resp = await client.chat.completions.create(
    model=model,
    messages=[{"role": "system", "content": s}, {"role": "user", "content": u}],
    response_format={"type": "json_schema",
                     "json_schema": {"name": "cikti", "schema": schema_dict, "strict": False}},
    max_completion_tokens=2000,
)
text = resp.choices[0].message.content
finish = resp.choices[0].finish_reason            # stop | length | content_filter
usage = resp.usage.prompt_tokens, resp.usage.completion_tokens
```

- Düz JSON kipi: `response_format={"type": "json_object"}`. Bu kipte istemde "JSON" sözcüğü geçmeli (istemlerimizde geçiyor).
- Çıktı sınırı: `max_completion_tokens`. Eski `max_tokens` da imzada duruyor; bazı uyumlu sunucular (Ollama, DeepSeek) yalnızca onu tanır. Adaptör `max_completion_tokens` reddedilirse `max_tokens` ile bir kez dener.
- `reasoning_effort` imzada var, ama uyumlu sunucuların çoğu tanımaz: yalnızca `reasoning` "off" değilken ve sağlayıcı `openai` iken gönderilir.
- `max_retries=0`: yeniden denemeyi kendi çalıştırıcımız yapar, kayıtlar doğru tutulsun.
- Hatalar: `RateLimitError` (429), `AuthenticationError` (401), `PermissionDeniedError` (403), `BadRequestError` (400; şema biçimi reddi buradan gelir), `APITimeoutError`, `APIConnectionError`, hepsinin atası `APIError`; durum kodlular `APIStatusError` (`.status_code`, `.response.headers`).
- Model listesi: `async for m in client.models.list(): m.id`.
- `openai` 3.x ve `anthropic` 1.x `httpx` yerine `httpx2` üzerine kurulu. Bu SDK'lara `httpx` nesnesi (zaman aşımı, istemci, taşıyıcı) verilmez. Kendi kaynak çekme kodumuz `httpx` kullanmaya devam eder, ikisi birbirine karışmaz.

## 4. anthropic 1.11.0

`claude-api` becerisi yüklendi ve Python belgesi izlendi (5 Ekim 2026).

```python
import anthropic
client = anthropic.AsyncAnthropic(api_key=key, timeout=120.0, max_retries=0)       # kuruluş denendi
resp = await client.messages.create(
    model="claude-haiku-4-5",
    max_tokens=2000,
    system=system_text,
    messages=[{"role": "user", "content": user_text}],
    output_config={"format": {"type": "json_schema", "schema": schema_dict}},
)
if resp.stop_reason == "refusal": ...            # Refused; ayrıntı resp.stop_details (category, explanation)
text = next((b.text for b in resp.content if b.type == "text"), "")
usage = resp.usage.input_tokens, resp.usage.output_tokens
```

- Yapılandırılmış çıktı `output_config.format` içindedir. Eski `output_format` değişkeni `create` üzerinde kullanılmaz. Şemada `additionalProperties: false` ve `required` bulunmalı.
- `response.content` blok listesidir. `.text` okumadan önce `block.type == "text"` denetlenir (düşünme blokları da gelebilir).
- `stop_reason`: `end_turn`, `max_tokens`, `stop_sequence`, `tool_use`, `pause_turn`, `refusal`. İçeriği okumadan önce bakılır.
- Düşünme, modele göre:
  - Claude Haiku 4.5: `thinking` gönderilmez (düşünmesiz çalışır). `output_config.effort` bu modelde hata verir, gönderilmez.
  - Opus 5.5, Sonnet 5.5, Fable 5.x: düşünme kapatılamaz, `thinking` gönderilmez ya da `{"type": "adaptive"}`. Derinlik `output_config.effort` ile (`low` ... `max`). `budget_tokens` 400 döndürür. Eşleme: `off` ve `low` için `effort: "low"`, `default` için alan gönderilmez.
  - Öndeki yanıt doldurma (prefill) güncel modellerde 400 döndürür, kullanılmaz.
- `temperature`: `create` imzasında yok ve güncel modeller örnekleme değişkenlerini reddediyor. Anthropic adaptörü `temperature` göndermez.
- Hatalar (özelden genele yakalanır): `AuthenticationError` (401), `PermissionDeniedError` (403), `RateLimitError` (429, `e.response.headers.get("retry-after")`), `APIStatusError` (`.status_code`), `APIConnectionError`, `APITimeoutError`.
- Model listesi: `async for m in client.models.list(): m.id`.

## 5. youtube-transcript-api 1.2.4

```python
from youtube_transcript_api import (YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled,
                                    VideoUnavailable, RequestBlocked, IpBlocked, CouldNotRetrieveTranscript)
api = YouTubeTranscriptApi()                       # örnek üzerinden çağrılır, eski sınıf yöntemleri yok
fetched = api.fetch(video_id, languages=("tr", "en"))   # eşzamanlı (requests); asyncio.to_thread ile çağır
fetched.language_code, fetched.is_generated
for s in fetched.snippets: s.text, s.start, s.duration   # start saniye, ondalıklı
```

- `languages` öncelik sırasıdır. Hiçbiri yoksa `NoTranscriptFound`.
- Engellenme: `RequestBlocked` ve `IpBlocked` (`blocked`). Altyazı yok: `TranscriptsDisabled`, `NoTranscriptFound` (`none`). Diğerleri `CouldNotRetrieveTranscript` altında (`error`).
- İmza ve sınıf adları doğrulandı, gerçek çekim S1 denemesinde.

## 6. trafilatura 2.3.0 (denendi)

```python
import trafilatura
text = trafilatura.extract(html, url=url, include_comments=False, include_tables=False)            # düz metin ya da None
md = trafilatura.extract(html, url=url, include_links=True, output_format="markdown",
                         include_comments=False)                                                    # [metin](adres) biçimi
doc = trafilatura.bare_extraction(html, url=url, with_metadata=True, include_comments=False)        # Document: .title, .text
```

- Çıktı yoksa `None` döner, hata fırlatmaz. `bare_extraction` de `None` dönebilir.
- Bağlantıları koruyan çıktı Markdown biçimindedir, bağlantılar `\[([^\]]*)\]\((https?://[^)\s]+)\)` deseniyle toplanır.
- Çağrılar eşzamanlı ve işlemci yoğundur: `asyncio.to_thread` ile çalıştırılır.
- `trafilatura.fetch_url` kullanılmaz, sayfaları kendi HTTP istemcimiz çeker.

## 7. feedparser 6.0.14 (denendi)

```python
import feedparser
d = feedparser.parse(raw_bytes)          # bayt verilir; adres verilirse kendisi ağa çıkar, bunu yapma
d.bozo                                   # 1 ise akış bozuk; girdiler yine de dolu olabilir
d.version                                # "rss20", "atom10"; boşsa akış değil
for e in d.entries:
    e.get("id"), e.get("link"), e.get("title"), e.get("author")
    e.get("published_parsed") or e.get("updated_parsed")     # UTC time.struct_time ya da None
    e.get("summary")                                          # HTML olabilir
    e.get("content", [{}])[0].get("value")                    # content:encoded ve Atom content
```

- Başlıktaki HTML varlıkları çözülmüş gelir (`A &amp; B` → `A & B`).
- Bozuk akışta (`bozo=1`) hiç girdi yoksa çekim başarısız sayılır; girdi varsa kullanılır.
- YouTube akışında `e.yt_videoid`, açıklama `e.media_description` ya da `e.summary`. Kayıtla adım 2.6'da doğrulanır.

## 8. httpx 0.28.1 (denendi)

```python
import httpx
client = httpx.AsyncClient(
    headers={"User-Agent": ua},
    timeout=httpx.Timeout(20.0),
    limits=httpx.Limits(max_connections=8, max_keepalive_connections=8),
    follow_redirects=True,
    transport=httpx.MockTransport(handler),      # yalnızca testte; handler(request) -> httpx.Response
)
r = await client.get(url, headers={"If-None-Match": etag, "If-Modified-Since": last_modified})
r.status_code, r.content, r.text, r.headers.get("etag"), r.url.host
```

- 304 yanıtı hata fırlatmaz (`raise_for_status` çağrılmadıkça).
- Yeniden denenecek hatalar: `httpx.TimeoutException`, `httpx.TransportError` (`ConnectError` bunun altında) ve 5xx durum kodları.
- `Limits` yalnızca toplam bağlantıyı sınırlar. Ana makine başına 2 sınırı kendi `asyncio.Semaphore` sözlüğümüzle uygulanır.
