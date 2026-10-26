"""run_task: istem, sınırlar, çağrı, doğrulama, yeniden deneme, yedek zinciri, kayıt."""
from __future__ import annotations

import asyncio
import sqlite3
import time
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from haberajansi import config as config_mod
from haberajansi import log, timeutil
from haberajansi.config import Config
from haberajansi.db import repo_llm
from haberajansi.llm import hype, prompts, registry, schemas, usage
from haberajansi.llm.base import (
    AuthError, BudgetExceeded, InvalidOutput, LLMError, LLMRequest, RateLimited, Transient, estimate_tokens,
)
from haberajansi.llm.jsonutil import extract_json

logger = log.get("llm")

RETRY_INVALID = "Önceki yanıtın şu nedenle geçersizdi: {reason} Yalnızca geçerli JSON döndür."
RETRY_HYPE = ("Önceki yanıtında şu abartılı ifadeler vardı: {words}. "
              "Aynı bilgiyi yalın ve ölçülü bir dille yeniden yaz.")


def _describe(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        parts = [f"{'.'.join(str(p) for p in e['loc']) or 'kök'}: {e['msg']}" for e in exc.errors()[:6]]
        return "; ".join(parts)[:600] + "."
    return f"{exc}."


def _truncate_long(data: Any, exc: ValidationError) -> bool:
    """Uzunluk sınırını aşan metin alanlarını yerinde, cümle sonundan keser. Kesilen oldu mu?"""
    changed = False
    for err in exc.errors():
        if err["type"] != "string_too_long":
            continue
        parent, key, node = None, None, data
        for part in err["loc"]:
            if isinstance(node, dict) and part in node:
                parent, key, node = node, part, node[part]
            elif isinstance(node, list) and isinstance(part, int) and part < len(node):
                parent, key, node = node, part, node[part]
        if parent is not None and isinstance(node, str):
            parent[key] = schemas.truncate_sentence(node.strip(), int(err["ctx"]["max_length"]))
            changed = True
    return changed


# Türkçe metin üretmeyen görevler (kimlik listesi, İngilizce başlık ayıklama).
NOT_TURKISH_TASKS = frozenset({"cluster", "digest_extract"})
_TURKISH_LETTERS = frozenset("çğıöşüÇĞİÖŞÜ")
ASCII_TURKISH_MIN_WORDS = 10


def _strings(node: Any):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


def missing_turkish_letters(data: Any) -> str | None:
    """Türkçe harfleri sadeleştirilmiş ("guvenlik") uzun bir alan varsa onu döndürür.
    On kelimeyi aşan bir Türkçe cümlede ç, ğ, ı, ö, ş, ü harflerinden hiçbirinin geçmemesi beklenmez."""
    for text in _strings(data):
        if len(text.split()) >= ASCII_TURKISH_MIN_WORDS and not _TURKISH_LETTERS & set(text):
            return text
    return None


def parse_output(task: str, text: str, *, lenient: bool = False) -> BaseModel:
    """Yanıt metnini görevin modeliyle doğrular. lenient: fazla uzun alanlar reddedilmez, kesilir;
    Türkçe harf denetimi de yapılmaz (ikinci denemede eksik yazım, özetin hiç olmamasından iyidir)."""
    data = extract_json(text)
    model = schemas.SCHEMAS[task]
    try:
        parsed = model.model_validate(data)
    except ValidationError as exc:
        if lenient and _truncate_long(data, exc):
            return model.model_validate(data)
        raise
    if not lenient and task not in NOT_TURKISH_TASKS:
        plain = missing_turkish_letters(parsed.model_dump())
        if plain is not None:
            raise ValueError(f"Türkçe harfler (ç, ğ, ı, ö, ş, ü) kullanılmamış: \"{plain[:60]}\"")
    return parsed


async def _call_role(conn: sqlite3.Connection, cfg: Config, role: registry.ResolvedRole, task: str,
                     system: str, user: str, variables: dict[str, Any], bulletin_id: int | None,
                     primary: str) -> BaseModel:
    """Tek rolle dener: geçersiz çıktıda bir kez yeniden ister, hız sınırında ve geçici hatada
    bekleyip yeniden dener. Günlük kota hatasında beklemez."""
    limits = cfg.models.limits
    client = registry.get_client(cfg, role)
    spec = role.spec
    attempt = invalid = rate_retries = transient_retries = 0
    prompt_user = user

    def record(status: str, *, result=None, error: str | None = None, started: float = 0.0) -> None:
        estimated = result is not None and (result.input_tokens is None or result.output_tokens is None)
        tokens_in = tokens_out = None
        if result is not None:
            tokens_in = result.input_tokens if result.input_tokens is not None else estimate_tokens(system + prompt_user)
            tokens_out = result.output_tokens if result.output_tokens is not None else estimate_tokens(result.text)
        repo_llm.insert_call(conn, task=task, role=role.name, provider=spec.provider, model=spec.model,
                             status=status, attempt=attempt, input_tokens=tokens_in, output_tokens=tokens_out,
                             duration_ms=int((time.monotonic() - started) * 1000) if started else None,
                             error=error, bulletin_id=bulletin_id, estimated=estimated,
                             primary_role=primary if primary != role.name else None)

    while True:
        if role.limited:
            usage.check_daily(conn, limits)
            await usage.throttle(role.name, spec.rpm)
        attempt += 1
        request = LLMRequest(system=system, user=prompt_user, json_schema=schemas.json_schema(task),
                             max_output_tokens=schemas.MAX_OUTPUT_TOKENS[task], reasoning=spec.reasoning,
                             task=task, variables=variables)
        started = time.monotonic()
        try:
            result = await asyncio.wait_for(client.complete(request), timeout=limits.call_timeout_s)
        except RateLimited as exc:
            if exc.daily:
                record("quota_day", error=str(exc), started=started)
                raise
            record("rate_limited", error=str(exc), started=started)
            if rate_retries >= limits.rate_limit_retries:
                raise
            rate_retries += 1
            await timeutil.sleep(exc.retry_after if exc.retry_after is not None else limits.rate_limit_wait_s)
            continue
        except (Transient, TimeoutError, httpx.TransportError, ConnectionError) as exc:
            # Bağlantı kopması (ReadError gibi) da geçicidir; SDK'lar bunu her zaman kendi hatasına çevirmiyor.
            if isinstance(exc, (Transient, TimeoutError)):
                message = str(exc) or f"model {limits.call_timeout_s:.0f} saniyede yanıt vermedi"
            else:
                message = f"bağlantı hatası: {type(exc).__name__}"
            record("transient", error=message, started=started)
            if transient_retries >= 1:
                raise Transient(message) from None
            transient_retries += 1
            await timeutil.sleep(limits.transient_wait_s)
            continue
        except LLMError as exc:
            record("error", error=f"{type(exc).__name__}: {exc}", started=started)
            raise
        try:
            parsed = parse_output(task, result.text, lenient=invalid >= 1)
        except (ValueError, ValidationError) as exc:
            reason = _describe(exc)
            record("invalid_output", result=result, error=reason, started=started)
            if invalid >= 1:
                raise InvalidOutput(f"{task}: {reason}") from None
            invalid += 1
            prompt_user = f"{user}\n\n{RETRY_INVALID.format(reason=reason)}"
            continue
        record("ok", result=result, started=started)
        return parsed


async def _run_chain(conn: sqlite3.Connection, cfg: Config, task: str, system: str, user: str,
                     variables: dict[str, Any], bulletin_id: int | None) -> BaseModel:
    """Görevin rolünü, olmazsa yedek rolleri sırayla dener."""
    last_error: LLMError | None = None
    chain = registry.role_chain(cfg, task)
    for name in chain:
        role = registry.resolve_role(cfg, name)
        if role.limited:
            try:
                usage.check_daily(conn, cfg.models.limits)
            except BudgetExceeded as exc:
                repo_llm.insert_call(conn, task=task, role=name, provider=role.spec.provider,
                                     model=role.spec.model, status="budget", error=str(exc), bulletin_id=bulletin_id)
                raise
            if usage.role_requests_today(conn, name) >= role.spec.rpd:
                last_error = BudgetExceeded(f"'{name}' rolünün günlük sınırı doldu ({role.spec.rpd})")
                continue
            if usage.quota_hit_today(conn, role.spec):
                last_error = RateLimited(f"'{name}' rolünün modeli bugün günlük kotasını doldurdu", daily=True)
                continue
            if not role.spec.free_tier and usage.monthly_budget_reached(conn, cfg):
                last_error = BudgetExceeded("aylık bütçe doldu, ücretli model çağrılmıyor")
                continue
        try:
            return await _call_role(conn, cfg, role, task, system, user, variables, bulletin_id, chain[0])
        except (AuthError, BudgetExceeded, InvalidOutput):
            # Anahtar ve kota sorunu yedekle çözülmez; geçersiz çıktıda model yanıt vermiştir.
            raise
        except LLMError as exc:
            logger.warning("%s görevi '%s' rolüyle başarısız: %s", task, name, exc)
            last_error = exc
    assert last_error is not None
    if isinstance(last_error, BudgetExceeded):
        repo_llm.insert_call(conn, task=task, role=chain[0], provider="-", model="-",
                             status="budget", error=str(last_error), bulletin_id=bulletin_id)
    raise last_error


async def run_with_role(conn: sqlite3.Connection, task: str, variables: dict[str, Any], role_name: str, *,
                        cfg: Config | None = None) -> BaseModel:
    """Görevi yedek zinciri olmadan, verilen rolün modeliyle çalıştırır (model karşılaştırma aracı için).

    Sınırlar, yeniden deneme ve kullanım kaydı run_task ile aynıdır.
    """
    cfg = cfg or config_mod.get()
    if role_name not in cfg.models.roles:
        raise LLMError(f"Bilinmeyen rol: {role_name}")
    try:
        system, user = prompts.render(task, variables)
    except prompts.PromptError as exc:
        raise LLMError(str(exc)) from exc
    role = registry.resolve_role(cfg, role_name)
    return await _call_role(conn, cfg, role, task, system, user, variables, None, role_name)


async def run_task(conn: sqlite3.Connection, task: str, variables: dict[str, Any], *,
                   bulletin_id: int | None = None, cfg: Config | None = None) -> BaseModel:
    """İstemi yükler, görevin rolünü çözer, sınırları denetler, çağırır, çıktıyı görevin pydantic
    modeliyle doğrular, gerekirse yeniden dener, kullanımı kaydeder. Başarısızlıkta LLMError fırlatır."""
    cfg = cfg or config_mod.get()
    try:
        system, user = prompts.render(task, variables)
    except prompts.PromptError as exc:
        raise LLMError(str(exc)) from exc
    try:
        result = await _run_chain(conn, cfg, task, system, user, variables, bulletin_id)
    except BudgetExceeded:
        raise                      # kendi sınırımız: 'budget' satırı zaten yazıldı
    except LLMError as exc:
        # Görev yanıtsız kaldı: model sağlığı ve uyarılar bu satırdan okunur (docs/04 bölüm 5.1).
        primary = registry.resolve_role(cfg, registry.role_chain(cfg, task)[0])
        repo_llm.insert_call(conn, task=task, role=primary.name, provider=primary.spec.provider, model="-",
                             status=repo_llm.FAILED, error=f"{type(exc).__name__}: {exc}", bulletin_id=bulletin_id)
        raise
    if task not in hype.HYPE_TASKS:
        return result
    found = hype.find_hype(result)
    if not found:
        return result
    # Abartı freni: bir kez yeniden yazdırılır. İkinci yanıt abartılı olsa da kabul edilir.
    logger.info("%s çıktısında abartılı ifade: %s; yeniden yazdırılıyor", task, ", ".join(found))
    retry_user = f"{user}\n\n{RETRY_HYPE.format(words=', '.join(found))}"
    try:
        second = await _run_chain(conn, cfg, task, system, retry_user, variables, bulletin_id)
    except LLMError as exc:
        logger.warning("%s yeniden yazdırılamadı, ilk yanıt kullanılıyor: %s", task, exc)
        return result
    still = hype.find_hype(second)
    if still:
        logger.warning("%s çıktısı yeniden yazdırmadan sonra da abartılı: %s", task, ", ".join(still))
    return second
