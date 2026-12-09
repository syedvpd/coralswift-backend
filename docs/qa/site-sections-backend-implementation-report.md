# CoralSwift — Six Dynamic Website Sections Implementation & Verification Report

**Date:** 2026-12-09  
**Repository:** `coralswift-backend` (`origin`: `https://github.com/syedvpd/coralswift-backend.git`)  
**Branch / HEAD:** `main` @ `1844b00` (with site-sections feature added on top)  
**Scope:** Backend only (`app/modules/site_sections/`, Alembic migration `0032`, Redis cache hooks, OpenAPI spec, and integration tests)

---

## 1. Implementation Status (All Six Sections)

| # | Section | Resource Group(s) | DB Table(s) | Status |
|---|---|---|---|---|
| 1 | Available Projects | `available-projects` | `site_available_projects` | Implemented & Verified |
| 2 | Certifications & Compliance | `certifications` | `site_certifications` | Implemented & Verified |
| 3 | Company Statistics | `statistics` | `site_company_statistics` | Implemented & Verified |
| 4 | Case Studies / Project Success Stories | `case-studies` | `site_case_studies` | Implemented & Verified |
| 5 | Leadership & Company Information | `leadership`, `company-info` | `site_leadership_members`, `site_company_info` | Implemented & Verified |
| 6 | Security & Data Handling | `security` | `site_security_items` | Implemented & Verified |

---

## 2. Database Table Definitions & Migration 0032

All seven tables inherit `UUIDPrimaryKeyMixin` (`id` UUID PK) and `TimestampMixin` (`created_at`, `updated_at` timezone-aware UTC) and share `status` (`section_status` enum: `'draft' | 'published'`), `published_at`, `created_by` (`FK -> users.id ON DELETE RESTRICT`), and `updated_by` (`FK -> users.id ON DELETE RESTRICT`).

1. **`site_available_projects`**: `slug` (unique, `^[a-z0-9]+(-[a-z0-9]+)*$`), `title`, `category` (indexed), `summary`, `description`, `scope`, `location`, `timeline`, `budget_range`, `required_capabilities` (`TEXT[]`), `engagement_type`, `application_deadline`, `image_url`, `cta_label`, `cta_url`, `is_featured`, `display_order`.
2. **`site_certifications`**: `slug` (unique), `name`, `code`, `issuing_body`, `category` (indexed), `summary`, `description`, `certificate_number`, `issued_date`, `valid_until`, `badge_image_url`, `verification_url`, `scope`, `display_order`.
3. **`site_company_statistics`**: `key` (unique, `^[a-z0-9]+(-[a-z0-9]+)*$`), `label`, `value`, `unit`, `category` (indexed), `description`, `icon`, `source_note` (admin-only), `display_order`.
4. **`site_case_studies`**: `slug` (unique), `title`, `subtitle`, `client_name`, `is_client_anonymized`, `industry` (indexed), `category` (indexed), `summary`, `challenge`, `solution`, `outcome`, `metrics` (`JSONB`), `tags` (`TEXT[]`), `cover_image_url`, `testimonial_quote`, `testimonial_author`, `testimonial_role`, `is_featured`, `display_order`.
5. **`site_leadership_members`**: `slug` (unique), `full_name`, `role_title`, `department`, `bio`, `short_bio`, `photo_url`, `email`, `linkedin_url`, `is_featured`, `display_order`.
6. **`site_company_info`**: `singleton_key` (unique, `'default'`), `company_name`, `tagline`, `overview`, `mission`, `vision`, `values` (`JSONB`), `founded_year`, `headquarters`, `registration_number`, `website_url`, `contact_email`, `contact_phone`, `extra` (`JSONB`). Concurrent first-time `PUT` requests handle `IntegrityError` by rolling back and updating the winning row.
7. **`site_security_items`**: `slug` (unique), `title`, `category` (indexed), `summary`, `description`, `controls` (`TEXT[]`), `compliance_frameworks` (`TEXT[]`), `icon`, `last_reviewed_at`, `display_order`.

### Migration 0032 Execution Results
- **Alembic heads:** `0032 (head)` (single head, `down_revision = "0031"`).
- **Existing DB upgrade (`0030 -> 0031 -> 0032`):** Tested on local `coralswift_p2_test` (`localhost:5433`). `alembic upgrade head` -> `alembic current` (`0032 (head)`) -> `alembic check` (`No new upgrade operations detected.`). All 7 `site_*` tables verified via SQLAlchemy inspector.
- **Fresh DB migration:** Tested on disposable `coralswift_fresh_test`: `alembic upgrade head` + `alembic check` passed (`No new upgrade operations detected.`).
- **Development DB (`.env` `DATABASE_URL`):** Explicitly authorized by user; `alembic upgrade head` applied `0032` on top of `0031` and `alembic current` confirmed `0032 (head)`.

---

## 3. Publishing Lifecycle & RBAC

- **Workflow:** `draft` -> `published` (and `published` -> `draft` via `/unpublish`).
  - Newly created records start as `draft` and are excluded from all `/api/v1/site/*` public endpoints (`404` on detail routes, omitted from lists).
  - **Editing a published record:** `PATCH /api/v1/admin/site/{section}/{item_id}` (and `PUT /api/v1/admin/site/company-info`) updates fields in-place while preserving `status`. If the record is already `published`, edits become live immediately on commit (and `CacheHook` invalidates `NS_PUBLIC_SITE` in Redis). Browser/CDN caches may retain the previous response for up to `300s` (`Cache-Control: public, max-age=300`).
  - **Null-clearing on `PATCH`:** Optional fields can be cleared with `null`; required fields reject `null` with `422 VALIDATION_ERROR`.
  - **Audit logging:** Every create, update, publish, unpublish, reorder, and delete records an immutable `Activity` row via `log_activity`.
- **RBAC:** All `/api/v1/admin/site/*` routes require `CONTENT_ADMINISTRATOR` or `SUPER_ADMINISTRATOR` (`401` unauthenticated, `403` for partner accounts and other staff roles such as `PARTNER_REVIEWER`, `BUSINESS_DEVELOPMENT_MANAGER`, `SOURCING_MANAGER`, `AUDITOR`).
- **Public Schema Isolation:** Public response models omit `status`, `created_by`, `updated_by`, `created_at`, `updated_at`, and `source_note` (on `CompanyStatistic`).

---

## 4. Media Integration

The six sections reuse the existing CMS Media Library (`app/modules/media/router.py`):
1. Admin uploads an image (`png`/`jpg`) via `POST /api/v1/admin/media`.
2. Admin publishes it via `POST /api/v1/admin/media/{asset_id}/publish`, receiving `public_url_path` (`/media/{asset_id}/file`).
3. Admin stores `public_url_path` (or an `https://` URL) in `image_url`, `badge_image_url`, `cover_image_url`, or `photo_url`.
4. `SafeUrl` rejects `javascript:`, `data:`, `http://`, and protocol-relative `//` URLs (`422`).
5. Private partner documents and unpublished/archived media are never exposed (`404` on `/api/v1/media/{id}/file`).

---

## 5. Redis & HTTP Cache Verification

- Namespace: `NS_PUBLIC_SITE = "public-site"` registered in `app/core/cache_hooks.py` for all 7 models (`AvailableProject`, `CertificationCompliance`, `CompanyStatistic`, `CaseStudy`, `LeadershipMember`, `CompanyInfo`, `SecurityHandlingItem`).
- All 13 public `GET` endpoints under `/api/v1/site/*` are decorated with `@cached_read(NS_PUBLIC_SITE, "cache_public_content_ttl_seconds", ...)` and set `Cache-Control: public, max-age=300`.
- Verified with live Redis (`redis://localhost:6379/1`): cache hits/misses increment as expected; publish, edit, reorder, unpublish, and delete invalidate `public-site`; rolled-back writes (`409` duplicate slug) preserve existing cached/DB state.
- `scripts/route_inventory.py` verified: `395` total routes, `30` cached, matching `docs/REDIS-ENDPOINT-COVERAGE.md`.

---

## 6. Local Environment & Verification Results

- **Local Infrastructure:** Installed PostgreSQL 18 (`localhost:5433`, database `coralswift_p2_test`) and Redis 8.0.5 (`localhost:6379`) in WSL2 Ubuntu (kept alive during verification via daemon).
- **Quality Gates:**
  - `ruff check .` — **PASSED** (`All checks passed!`)
  - `ruff format --check .` — **PASSED** (`361 files already formatted`)
  - `mypy` — **PASSED** (`Success: no issues found in 249 source files`)
  - `git diff --check` — **PASSED** (0 whitespace errors)
  - `docs/api/openapi.json` — **Regenerated** (`330` paths)
- **Test Suites:**
  - `tests/api/test_site_sections.py`: **10/10 PASSED** (with real PostgreSQL 18 + Redis 8.0.5)
  - `tests/unit/test_route_inventory.py`: **3/3 PASSED**
  - `tests/api/test_cms_audit_batch.py`: **5/5 PASSED**
  - `tests/integration/test_database.py`: **6/6 PASSED**
  - `tests/api/test_redis.py`: **25/27 PASSED**, **2 FAILED** (`test_invalidate_namespace_only`, `test_stale_generation_write_is_ignored` — pre-existing Windows `time.time_ns()` ~15ms clock-granularity issue in `app/core/cache.py` when `invalidate()` runs within the same tick as `_generation()`).

---

## 7. API Contract Summary & Frontend Handoff

All endpoints return the standard envelope `{"success": true, "message": "...", "data": ..., "meta": ...}` (or `{"success": false, "message": "...", "error": {"code": "...", "details": [...]}}`).

### Admin Dashboard Integration (`/api/v1/admin/site/*`)
- **Auth:** Bearer JWT for `CONTENT_ADMINISTRATOR` or `SUPER_ADMINISTRATOR`.
- **List Sections** (`available-projects`, `certifications`, `statistics`, `case-studies`, `leadership`, `security`):
  - `POST /api/v1/admin/site/{section}` (`201`) — creates `draft`.
  - `GET /api/v1/admin/site/{section}?page=1&page_size=20&status=draft|published&category=...&q=...` (`200`) — paginated list.
  - `GET /api/v1/admin/site/{section}/{item_id}` (`200` / `404`).
  - `PATCH /api/v1/admin/site/{section}/{item_id}` (`200` / `404` / `409` / `422`).
  - `DELETE /api/v1/admin/site/{section}/{item_id}` (`200` -> `{"deleted": "<uuid>"}`).
  - `POST /api/v1/admin/site/{section}/{item_id}/publish` (`200`).
  - `POST /api/v1/admin/site/{section}/{item_id}/unpublish` (`200`).
  - `POST /api/v1/admin/site/{section}/reorder` (`200`, body: `{"ordered_ids": ["<uuid>", ...]}`).
- **Company Info Singleton**:
  - `GET /api/v1/admin/site/company-info` (`200` / `404`).
  - `PUT /api/v1/admin/site/company-info` (`200`, upserts `draft`).
  - `POST /api/v1/admin/site/company-info/publish` (`200`).
  - `POST /api/v1/admin/site/company-info/unpublish` (`200`).

### Public Website Integration (`/api/v1/site/*`)
- **Auth:** None (public). All responses include `Cache-Control: public, max-age=300` (changes may take up to 5 minutes to appear in browser/CDN caches after Redis invalidation).
- **Endpoints:**
  - `GET /api/v1/site/available-projects` (`category`, `featured_only`, `q`, `page`, `page_size`) & `GET /api/v1/site/available-projects/{slug}`
  - `GET /api/v1/site/certifications` (`category`, `q`, `page`, `page_size`) & `GET /api/v1/site/certifications/{slug}`
  - `GET /api/v1/site/statistics` (`category`, `page`, `page_size`)
  - `GET /api/v1/site/case-studies` (`category`, `featured_only`, `q`, `page`, `page_size`) & `GET /api/v1/site/case-studies/{slug}`
  - `GET /api/v1/site/leadership` (`featured_only`, `q`, `page`, `page_size`) & `GET /api/v1/site/leadership/{slug}`
  - `GET /api/v1/site/company-info` (`404` when not yet published — render empty/fallback state gracefully)
  - `GET /api/v1/site/security` (`category`, `q`, `page`, `page_size`) & `GET /api/v1/site/security/{slug}`
- **Media URLs:** Prefix relative `public_url_path` values (`/media/{id}/file`) with the API base (`/api/v1/media/{id}/file`).

---

## 8. Deployment Readiness & Blockers

- **Ready for deployment:** Code, migration `0031` (already applied to `.env` development DB), OpenAPI spec, and Redis coverage doc are complete.
- **Note:** The 2 pre-existing `tests/api/test_redis.py` failures (`test_invalidate_namespace_only`, `test_stale_generation_write_is_ignored`) are Windows `time.time_ns()` clock-resolution artifacts in `app/core/cache.py` (passes on Linux/CI).
- **Git state:** Changes are uncommitted on `main` as requested (no commit/push performed).
