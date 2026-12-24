---
name: sectorvein-a-share-data-playbook
description: >-
  SectorVein A-share data provider and supply-chain classification playbook.
  Use when adding or debugging Eastmoney/Tencent quotes, financials, intel,
  concept board fallbacks, cache poisoning, or disclosure classification rules.
---

# SectorVein A-Share Data & Classification Playbook

Apply when modifying `data_providers.py`, `http_client.py`, `intel_service.py`,
`board_fallback.py`, `catalog_service.py`, or `jys_adapter.py`.

## 1. HTTP Transport & Endpoint Choices

- **Direct HTTP**: Use `throttled_get()` / `throttled_get_json(..., check_datacenter=True)` in `http_client.py`. It already handles per-host `Session(trust_env)`, `HostThrottle`, 3-state `CircuitBreaker`, `record_provider_run`, JSONP decoding, and `datacenter_rejection()`.
- **Third-party libs (`akshare` / `baostock`) only**: Wrap calls in `cn_data_network_context()` from `config.py` (direct `throttled_get*` calls do not need it).
- **Prefer `datacenter-web` over `push2`**: `push2.eastmoney.com` drops frequently under IP/proxy variance. For concept constituents & real industries, query `https://datacenter-web.eastmoney.com/api/data/v1/get`:
  - `RPT_F10_CORETHEME_BOARDTYPE` (`NEW_BOARD_CODE`, `SELECTED_BOARD_REASON`)
  - `RPT_F10_BASIC_ORGINFO` (`EM2016`)
- **Reuse Tencent batch quotes**: `TencentQuoteMarketProvider` (`CHUNK_SIZE=50`) is the stable live fallback. If a builder (e.g. `board_fallback.py`) already fetched `MarketQuoteRecord`s for ranking, pass them to `catalog_service.py` to persist `MarketSnapshot` directly instead of re-syncing.
- **Reuse canonical helpers** (avoid duplicating regexes/normalizers): `normalize_stock_name` (NFKC), `stock_code_to_market_prefix` (covers BSE `92xxxx` + `43/83/87/88`), `clean_float` in `data_providers.py`, and `is_broad_hotspot_board` in `catalog_service.py`.

## 2. Anti-Scrape & Anti-Cache-Poisoning Invariants

- **Eastmoney `9201` vs `9501`**: In `datacenter_rejection()`, `code=9201` with `返回数据为空` is a **legitimate empty result** (returns `None`, must NOT trip the breaker); `code=9501` or other `success=False` errors are **real rejections** that fail and record breaker errors.
- **Silent news downgrade (`passportWeb`)**: Eastmoney news responses/redirects containing `passportWeb` mean anti-scrape blocking—never treat as valid empty news; retry/degrade explicitly and fall back to `EntityIntelCache` `STALE_CACHE` when available.
- **Never poison negative search cache**: Only persist `SectorSearchCache(has_results=False)` when **all** queried upstream sources finished cleanly with zero transport, timeout, or circuit-breaker exceptions.

## 3. Pre-Edit Audit for Disclosure Classification Rules

Before adding or broadening regex/keyword rules in `board_fallback.py` or `jys_adapter.py`, check real disclosure samples against four proven traps:

1. **`EQUITY` ≠ operating subsidiaries**: Never trigger `EQUITY` on `控股子公司` / `全资子公司` / `控股孙公司`; require genuine equity/LP investment wording.
2. **Internal use + external products ≠ `ELASTIC`**: Only classify as internal-only `ELASTIC` (`企业内部部署`) when `_INTERNAL_USE_RE` matches **and** `_EXTERNAL_COMMERCIAL_RE` does not match.
3. **No bare generic nouns**: Avoid overly broad tokens (e.g. bare `服务器` captures `内部服务器部署`); classify chip/hardware leaders via `EM2016` industry hierarchy before generic text matching.
4. **Multi-date disclosures (`<= today`)**: Extract all valid dates, discard future dates (`> today`), and pick the **latest** date so `90d/180d` evidence freshness decay stays truthful.

## 4. Targeted Regression Check

Add a regression test for any new endpoint failure mode or classification trap, then run the affected suites before the global gate:

```powershell
backend/.venv/Scripts/python.exe -m pytest backend/tests/test_catalog_m5.py backend/tests/test_resilience_m6.py backend/tests/test_intel_m7.py -v
```
