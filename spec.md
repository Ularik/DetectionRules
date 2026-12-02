# Техническая спецификация: DetectionRules

## 1. Назначение

REST API для управления правилами обнаружения угроз (SIEM/SOC): правила (detection rules), правила корреляции, правила подавления (supersession), IOC, а также просмотр сценариев, инцидентов, событий, организаций, типов атак и справочника MITRE. Ведётся история изменений (аудит) и разграничение доступа по ролям.

## 2. Стек

| Область | Технологии |
|---|---|
| Язык / рантайм | Python 3.12 (образ `python:3.12.2-slim`) |
| Web | FastAPI 0.136, Starlette 1.1, Uvicorn 0.48 |
| БД | PostgreSQL 17, SQLAlchemy 2.0 (async), asyncpg, Alembic 1.18 |
| Поиск | Elasticsearch 8.19 (`elasticsearch` async client) |
| HTTP-клиент | aiohttp 3.13 |
| Валидация / конфиг | pydantic 2.13, pydantic-settings |
| Безопасность | PyJWT, bcrypt |
| Мониторинг | sentry-sdk |
| Инструменты | ruff, pyright (в requirements, конфигурации нет) |

Redis указан в конфигурации (`REDIS_HOST/PORT`), но в рассмотренном коде не используется напрямую.

## 3. Архитектура

Сервис — тонкий слой над тремя источниками данных:

1. **PostgreSQL** — источник истины для версий правил, аудита, пользователей, правил корреляции.
2. **Elasticsearch** — актуальная копия правил; чтение и поиск правил идут отсюда (`src/repositories/elastic/`).
3. **Внешний Backend API** (`BACKEND_API_URL`, singleton `backend_api` в `src/connectors/backend_api_connector.py`) — прокси для статуса и тестирования правил, MITRE, инцидентов, событий, сценариев, организаций и др. Клиент на aiohttp: таймаут по умолчанию 20 с, `raise_for_status`, ответ 204 → `None`, Pydantic-тела сериализуются через `model_dump(mode='json', by_alias=True)`. Query-параметры (dict или Pydantic-модель) приводятся в `_prepare_params`: `None` отбрасывается, `datetime`/`date` → ISO-строка, `bool` → `true`/`false`, `Enum` → значение (проверяется раньше `str`, иначе `str`-Enum ушёл бы как `Класс.член`) (aiohttp принимает в query только str/int/float).

### Слои

```
src/<feature>/api.py  →  src/services/<feature>_service.py  →  репозитории PG / ES / backend_api
        (router)               (наследник BaseService)
```

- Схемы — `src/<feature>/schemas.py`, модели SQLAlchemy — `src/<feature>/models.py`.
- Роутеры подключаются в `src/main.py` с префиксом `/api`.
- `BaseService(db)` даёт `self.db` (DbManager), `self.es` (ElasticManager), `self.main_backend` (backend_api).
- `DbManager` (`src/utils/db_manager.py`) — async context manager с одной сессией и всеми PG-репозиториями (`ruleModel`, `usersModel`, `auditModel`, `correlationModel`, `correlationAuditModel`). **На выходе всегда `rollback()`**, поэтому изменения сохраняются только после явного `await db.save()`.
- Lifespan (`src/main.py`): подключение к Elasticsearch и Backend API; ошибка `health()` внешнего API только логируется, старт не прерывается.

## 4. Аутентификация и роли

- Логин: `POST /api/users/login` проверяет пароль (bcrypt, выполняется в `ThreadPoolExecutor` на 4 потока), выдаёт JWT (`exp` = `ACCESS_TOKEN_EXPIRE_MINUTES`) и ставит cookie `access_token` (`secure=False`); токен также возвращается в теле ответа. Выход — `DELETE /api/users/logout` удаляет cookie.
- Токен читается из cookie (`get_token`), декодируется `AuthService.decode_token` → `UserInCookiesSchema` (содержит `user_id`, `username`, `role`). Ошибки: нет токена → 401 «Вы не передали токен аутентификации», просрочен → 401 «Сессия истекла, войдите снова», невалиден → 401 «Некорректный токен доступа».
- Роли (`UserRoles`): `ADMIN`, `ANALYST`, `VIEWER` (по умолчанию `VIEWER`).
- Зависимости (`src/dependencies.py`): `AuthUserDep` / `get_current_user` (любой аутентифицированный), `get_admin_user` / `AdminUserDep` (только `ADMIN`, иначе 403), `get_editor_user` / `EditorUserDep` (`ADMIN` или `ANALYST`, иначе 403), `get_analyst_user` (только `ANALYST`, сейчас не используется).
- **Реальное покрытие авторизацией:**
  - только `ADMIN`: всё под `/api/rules/admin/*`, `PUT /api/engine-settings/` и `POST /api/engine-settings/reset`;
  - `ADMIN` или `ANALYST`: всё под `/api/rules/analyst/*`; изменяющие ручки `/correlation-rules` (`POST /`, `POST /test`, `POST`/`PUT`/`DELETE /scenario-types*`, `PUT /{id}`, `DELETE /{id}`, `PATCH /{id}/status`), `/supersession-rules` (`POST /`, `POST /test`, `PUT /{id}`, `DELETE /{id}`, `PATCH /{id}/status`) `/ioc` (`POST /`, `PATCH /{id}`) `/assets` (`POST /`, `PUT /{id}`, `DELETE /{id}`), `/attack-types` (`POST /`, `PUT /{value}`, `DELETE /{value}`), `/detection-rule-folders` и `/correlation-folders` (`POST /`, `PUT /{folder_id}`, `DELETE /{folder_id}`, `PUT /rules/{id}`), `/normalization-profiles/fields` (`POST`, `PUT /{field_name}`, `DELETE /{field_name}`), `POST /rules/enums/detection-categories` и `POST /engine-settings/validate`;
  - любой вошедший пользователь: `/users/me`, чтение `/rules` (`GET /`, `GET /{rule_id}`, `GET /enums/*`) и `/correlation-rules` (`GET /`, `GET /{id}`), чтение `/detection-rule-folders` и `/correlation-folders`, `GET /engine-settings/`, все `GET /wazuh-agents*`;
  - **без проверки токена**: `POST /users/`, `GET /users/`, `GET /users/{id}`, чтение `/ioc` и `/supersession-rules`, `/audits`, `/scenarios`, `/incidents`, `/organizations`, `/attack-types`, `/events`, `/mitre` (включая `/mitre/tactics`), `/sources`, `/normalization-profiles` (кроме записи в `/fields`), `/data-quality`, чтение `/assets`, `GET /attack-types/sequence`, `GET /correlation-rules/group-by-fields` и `/scenario-types`.
  `VIEWER` — только чтение: изменять правила обнаружения, корреляции, подавления и IOC не может.
- Пагинация `PaginationDep`: `limit` 1–19 (по умолчанию 10), `offset` ≥ 0. Применяется в `/rules` и `/audits`; остальные списки используют собственные параметры (`IncidentParams`, `ScenarioQueryParams`, `IocQueryDep` и т.д.).
- CORS: `allow_origins=["*"]` вместе с `allow_credentials=True`.

## 5. Версионирование правил и аудит

Для `detection_rules` каждое создание/изменение порождает **новую строку** с новым `unique_id`; неизменяемый идентификатор правила — `rule_id`.

Создание: строка в PG → запись аудита → документ в ES → `db.save()`.
Обновление: чтение текущего документа из ES (404, если нет; из него берутся `created_by`/`created_at`) → новая строка в PG (`rule_id` берётся из пути) → поиск последней записи аудита правила → новая запись аудита с `before_id` = предыдущая → у предыдущей `after_id` = новая → обновление документа в ES по `rule_id` → `db.save()`.
В ES-документ вместо id авторов пишутся имена (`created_by`, `updated_by`).
Для правил корреляции аналогичная цепочка в `correlation_audit`: версия правила пишется в `correlation_rules` при создании (`created`), изменении (`updated`), смене статуса (`status_changed`) и удалении (`deleted`, снимок до удаления). Чтение — `/api/audits/correlation-rules*` (`CorrelationAuditService`): список с фильтрами `action`/`author_id` и пагинацией, история одного правила, детальная запись с версией правила и `changes` — списком `{field, old, new}` относительно записи `before_id` (служебные поля id/даты/авторы не сравниваются). Отсутствующая запись → 404 (`AuditNotFoundException`, теперь и для `/audits/{id}`).

Смена статуса и тест правила выполняются через внешний API (`PATCH /detection-rules/{id}/status`, `POST /detection-rules/test`).

## 6. Модель данных (PostgreSQL)

**detection_rules** — `unique_id` (PK), `rule_id` (str 50), `enabled`, `rule_type`, `scope`, `match_type`, `pattern` (str 500), `fields[]`, `case_sensitive`, `condition_mode` (`all|any`), `conditions` (JSONB, список `{field, operator, value, case_sensitive}`), `category`, `attack_type`, `scenario_type`, `mitre_ids[]`, `tactics[]`, `severity_hint` (enum `rule_severity_hint_enum`: `auto|info|low|medium|high|critical`, по умолчанию `auto` — критичность определяет движок; `auto` есть только у правил обнаружения, у правил корреляции и категорий обнаружения его нет), `confidence` (0–100, CHECK), `description`, `explanation_template`, `recommendations[]`, `enabled_reason`, `false_positive_notes`, `tags[]`, `created_at`, `updated_at`. Схема запроса повторяет `DetectionRule` из API движка: обязательны `rule_id`, `category`, `attack_type`, `description`, остальное с дефолтами движка. `scenario_type` из формы правила убран: в запросах создания/изменения и `POST /rules/admin/test` не принимается (присланное значение отбрасывается; в `DetectionRule` движка поле пока есть, но необязательное), колонка и поле в ответах остались — у новых версий null, у старых правил значение сохраняется до следующего изменения.

**users** — `id`, `username` (unique, 50), `hashed_password` (bytes), `role` (`UserRoles`), `created_at`, `updated_at`.

**audit** — `id`, `author_id` → users, `action` (по умолчанию `create`), `resource_type`, `rule_general_id`, `rule_unique_id` → detection_rules, `before_id` / `after_id` → audit (SET NULL), `created_at`, `updated_at`.

**correlation_rules** — `id`, `correlation_id`, `name` (str 200, отображаемое название, может быть null), `enabled`, `scenario_type` (индекс, может быть null — при создании и изменении движок его не принимает), `description`, `window_seconds`, `sequence` (JSONB), `group_by` (JSONB), `min_unique_categories` (по умолчанию 1), `severity` (enum `severity_hint_enum`: `info|low|medium|high|critical`), `confidence`, `recommendations` (JSONB), `tags` (JSONB), `mitre_ids` (JSONB, по умолчанию `[]`), `created_by`, `updated_by`, `created_at`, `updated_at`.

**correlation_audit** — аналог `audit` для правил корреляции (`correlation_id`, `correlation_unique_id` → correlation_rules, `before_id` / `after_id`).

Временные метки частично считаются в часовом поясе `Asia/Bishkek`. Миграции — `src/migrations/versions/` (Alembic, конфиг `alembic.ini`).

## 7. API (все пути с префиксом `/api`)

| Префикс | Эндпоинты |
|---|---|
| `/users` | `POST /login`, `POST /`, `GET /`, `GET /roles`, `GET /me`, `GET /{id}`, `DELETE /logout` |
| `/rules` | `GET /` (поиск: `pattern`, `rule_id`, `description` + пагинация + сортировка `sort_by`/`sort_order`, см. ниже), `GET /{rule_id}`, `GET /enums/severity-hints` (значения формы, первым — `auto`), `GET /enums/detection-categories`, `GET /enums/detection-scopes` (прокси `/detection-categories`, `/detection-scopes`), `POST /enums/detection-categories` (201, ADMIN/ANALYST; прокси `POST /detection-categories`, тело `DetectionCategoryCreateSchema`: обязательны `category`, `scope`, `name`, `default_attack_type`; `default_severity` по умолчанию `medium`, `enabled` — `true`; ответ как есть) |
| `/rules/admin` (ADMIN) | `POST /`, `PUT /{rule_id}`, `DELETE /{rule_id}`, `PATCH /{rule_id}` (статус), `POST /test` |
| `/rules/analyst` (ADMIN, ANALYST) | `POST /`, `PUT /{rule_id}` |
| `/audits` | `GET /engine` (журнал аудита внешнего API, прокси `GET /audit`: `size` по умолчанию 100, `resource_type`, `action`, `resource_id`, `organization_id`; ответ — список `EngineAuditSchema` со снимками `before`/`after`; нужен вход), `GET /correlation-rules`, `GET /correlation-rules/rule/{correlation_id}`, `GET /correlation-rules/{audit_id}` (история правил корреляции, нужен вход), `GET /rule/{rule_id}` (фильтр `action`: `created|updated`), `GET /`, `GET /{id}` |
| `/ioc` | `POST /` (тело `PublishIOCRequest` движка: обязательны `ioc_type`, `value`; `severity` по умолчанию `medium`, `confidence` 80, `comment` `""`, необязательные `source_scenario_id`, `event_id`, `sharing_group_id`, `ip_direction`), `GET /`, `GET /{ioc_id}`, `PATCH /{ioc_id}` |
| `/supersession-rules` | `GET /`, `POST /`, `POST /test`, `GET /suppression-match-fields`, `GET /suppression-action-fields`, `GET /{super_id}`, `PUT /{super_id}`, `DELETE /{super_id}`, `PATCH /{super_id}/status` |
| `/correlation-rules` | `GET /`, `GET /group-by-fields`, `GET /scenario-types`, `POST /scenario-types` (201), `PUT /scenario-types/{value}`, `DELETE /scenario-types/{value}`, `GET /{correlation_id}`, `POST /`, `POST /test`, `PUT /{correlation_id}`, `DELETE /{correlation_id}`, `PATCH /{correlation_id}/status` |
| `/scenarios` | `GET /`, `GET /{id}`, `GET /{id}/events` (`page` ≥ 1, `size` 1–200, по умолчанию 10; прокси `/hunting/scenarios/{id}/events`, ответ `ScenariosEventsApiResponseSchema`; `scenario_id`, `organization_id`, `scenario_type` могут быть null) |
| `/incidents` | `GET /`, `GET /daily_count_incidents`, `GET /{inc_id}` (`score_breakdown` инцидента — набор полей зависит от способа расчёта у движка; в OpenAPI это `anyOf` вариантов, проверяемых по порядку: `ScoreBreakdownMitre` (`mitre`, `technique`), `ScoreBreakdownVolume` (`volume`, `window_seconds`…), `ScoreBreakdownDetectionRule` (`source=detection_rule`, `detection_confidences`), `ScoreBreakdownBehavior` (`attack_type`, `tactics`), запасной `ScoreBreakdownOther`; у всех `base`/`final`, неописанные поля пропускаются как есть; сверено на 100 инцидентах; у `GET /` и `GET /{inc_id}` задан `response_model`), `GET /{inc_id}/events`, `GET /{inc_id}/artifacts` (`page` ≥ 1, `size` 1–200, по умолчанию 50 — пагинация только RAW-событий; прокси `/hunting/incidents/{id}/artifacts`, ответ `IncidentArtifactsResponseSchema`: `incident_artifacts[]` `{type, field, value}` и `incident_artifact_count` — нормализованные артефакты всего инцидента (основной источник для раздела артефактов), `items[]` — RAW-события с `full_log` (может быть null); `items[].artifacts`/`artifact_count` устарели, оставлены для совместимости; в OpenAPI движка схема пустая, сверено по фактическим ответам), `PATCH /{inc_id}/status` |
| `/organizations` | `GET /`, `GET /agents`, `GET /{id}`, `POST /`, `PUT /{organization_id}`, `DELETE /{organization_id}` (в теле `enabled` по умолчанию `true`, как у движка) |
| `/attack-types` | `GET /sequence` (справочник для поля `sequence` правила корреляции: объединение `/reference/attack-types` и `/reference/detection-categories` движка, список `{value, label}`; раньше был `/correlation-rules/sequence`), `GET /` (прокси `GET /reference/attack-types`, ответ `AttackApiResponseSchema` `{items: [{value, label, description, source, scopes, rule_count}], count}`; `source` — `system` (встроенный, изменять и удалять нельзя) или `custom`, `scopes` — области применения, `rule_count` — число правил обнаружения с этим типом), `GET /attach-group`, `POST /` (201), `PUT /{value}`, `DELETE /{value}` — запись: прокси `/reference/attack-types*`, тело `POST` — `{value, label, description}` (обязательны непустые `value`, `label`), `PUT` — `{label, description}`; ответы (сверено на движке): `POST` (201) и `PUT` — `{success, attack_type}`, `DELETE` — `{success, deleted}`; повторный `value` в `POST` → 409 «Значение с таким value уже есть в справочнике», `PUT` несуществующего → 404 |
| `/events` | `GET /`, `GET /{index_name}/{event_id}` |
| `/mitre` | `GET /mitre`, `GET /tactics` (прокси `/reference/mitre-tactics`: `{items: [{value, label, technique_count}], count}`; `value` — для `mitre_tactic` папки корреляции), `POST /sync-mitre`, `GET /{mitre_id}` (итоговые пути: `/api/mitre/mitre`, `/api/mitre/tactics`, `/api/mitre/sync-mitre`) |
| `/sources` | `GET /`, `POST /`, `GET /{source_id}/health`, `GET /{source_id}/sample-events`, `GET /{source_id}`, `PUT /{source_id}`, `DELETE /{source_id}` |
| `/normalization-profiles` | `GET /` (`enabled_only`), `POST /`, `GET /fields` (каталог полей, прокси `GET /normalization-fields`: `{items: [{field, label, category, type, required, description, example_source_fields}], categories: [{id, label}], count}`), `POST /fields` (201), `PUT /fields/{field_name}`, `DELETE /fields/{field_name}` (прокси `/normalization-fields*` раздела Normalization Reference движка, ADMIN/ANALYST; тело `POST`/`PUT` — `NormalizationFieldSchema` (`CustomNormalizationField` движка): обязательны непустые `field`, `label`; `category` по умолчанию `custom`, `type` — `string`, `required` — `false`, `description` — `""`, `example_source_fields` — `[]`; в OpenAPI движка схемы ответов пустые, на живом движке не сверялись — отдаются как есть), `POST /test`, `GET /{profile_name}`, `PUT /{profile_name}`, `DELETE /{profile_name}` |
| `/data-quality` | `GET /summary` (`hours` по умолчанию 24, `organization_id`, `source_id`, `profile_name`), `GET /sources` (`hours`, `organization_id`, `profile_name`), `GET /sources/{source_id}` (те же параметры) — прокси `/data-quality/*` внешнего API, ответы отдаются как есть |
| `/assets` | `GET /` (`enabled_only`, `asset_type`, `criticality`), `POST /` (201), `GET /{asset_id}`, `PUT /{asset_id}`, `DELETE /{asset_id}` — прокси `/assets` внешнего API; тело `AssetCreateUpdateSchema` (обязательны `organization_id`, `name`, `ip`; `asset_type` — `server|web_server|database|workstation|firewall|waf|ips|router|switch|domain_controller|wazuh_manager|elasticsearch|application|other`, `criticality` `low|medium|high|critical` (по умолчанию `medium`), `environment` `prod|test|dev|stage|lab`); `asset_id` генерирует внешний API; ответы отдаются как есть |
| `/detection-rule-folders` | `GET /` — `{items: [{folder_id, name}], count}`; `GET /assignments` — `{items: [{rule_id, folder_id}], count}` (только правила в папках); `POST /` (201), `PUT /{folder_id}` (переименование) — тело `{name}` (1–120 символов, уникально), ответ `{success, folder: {folder_id, name}}`, повторное название → 409 «Папка с таким названием уже существует»; `GET /{folder_id}/rules` — `{folder, rule_ids, count}`; `DELETE /{folder_id}` — `{success, deleted}`, только пустая папка, иначе 409 «Папка не пуста…» со списком правил (движок отдаёт их в теле 409, коннектор тело не передаёт, поэтому `RuleFoldersService` дозапрашивает `/{folder_id}/rules`); `PUT /rules/{rule_id}` — прокси `PUT /detection-rules/{rule_id}/folder`, тело `{folder_id}` (`null` — убрать из папки), ответ `{success, rule_id, folder_id}`, 404 «Правило или папка не найдены». Несуществующая папка → 404 «Папка не найдена». Чтение — любой вошедший, запись — ADMIN/ANALYST. В OpenAPI движка схемы ответов пустые, сверено по фактическим ответам; `folder_id` генерирует движок |
| `/correlation-folders` | То же, что `/detection-rule-folders`, для правил корреляции (прокси `/correlation-folders*`): у папки есть `mitre_tactic` — `{folder_id, name, mitre_tactic}`; тело `POST`/`PUT /{folder_id}` — `{name, mitre_tactic}` (оба обязательны, `name` 1–120, `mitre_tactic` 1–100 — `value` из `GET /api/mitre/tactics`, движок значение не проверяет), название уникально внутри тактики → иначе 409 «Папка с таким названием уже есть в этой тактике MITRE»; `GET /assignments` — `{items: [{correlation_id, folder_id}], count}`; `GET /{folder_id}/rules` — `{folder, correlation_ids, count}`; `DELETE /{folder_id}` — только пустая папка (иначе 409 «Папка не пуста…» со списком правил), правила не удаляются; `PUT /rules/{correlation_id}` — прокси `PUT /correlation-rules/{correlation_id}/folder`, тело `{folder_id}` (`null` — убрать из папки), ответ `{success, correlation_id, folder_id}`, 404 «Правило корреляции или папка не найдены». `POST` (201) и `PUT /{folder_id}` — `{success, folder}`, `DELETE` — `{success, deleted}`. В OpenAPI движка схемы ответов пустые, сверено по фактическим ответам; одно и то же название в разных тактиках допустимо |
| `/engine-settings` | `GET /` (любой вошедший), `PUT /` (ADMIN), `POST /validate` (ADMIN, ANALYST), `POST /reset` (ADMIN) — прокси `/engine-settings*` внешнего API; тело `PUT`/`validate` — `EngineSettingsSchema` (`EngineSettings` движка): `settings_id` (по умолчанию `default`), `correlation` (`aggregation_window_seconds` 60, `attack_ttl_seconds` 900, `campaign_ttl_seconds` 1800; > 0), `ioc_scoring` (`boost_critical/high/medium/low` 10/10/5/0, `min_score_critical/high/medium/low` 90/70/50/30, 0–100), `asset_scoring` (`boost_*` 10/5/0/0, 0–100), `decision` (`critical/high/medium/low_score` 90/70/50/30, 0–100), `attack_tracker` (`attack_timeout_minutes` 15, `campaign_timeout_minutes` 30; > 0); пороги `decision` и `min_score_*` в `ioc_scoring` должны убывать (critical ≥ high ≥ medium ≥ low), иначе 422 — проверка дублирует проверку движка, чтобы текст ошибки не терялся; `updated_by` мы подставляем из имени текущего пользователя, но движок его игнорирует и пишет своего пользователя (сейчас `dev`), `updated_at` ставит движок. Ответы (в doc.json схемы пустые, сверено по фактическим ответам): `GET /` — `EngineSettingsResponseSchema` (настройки + `updated_by`, `updated_at`); `POST /validate` — `{valid, settings}` (`EngineSettingsValidateResponseSchema`); `PUT /` — `{success, settings}` (`EngineSettingsUpdateResponseSchema`); `POST /reset` — в OpenAPI описан как `{success, settings}` по аналогии с PUT, на живом движке не проверялся, отдаётся как есть |
| `/wazuh-agents` | `GET /` — реестр и статистика агентов Wazuh (прокси `GET /reference/wazuh-agents`, нужен вход): фильтры `organization_id`, `status` (`active|disconnected|never_connected`), `activity` (`active|inactive`), сортировка `sort_by` (`agent_id|agent_name|status|organization_id|registered_at|last_keepalive|events_24h`, по умолчанию `agent_name`) и `sort_order` (`asc` по умолчанию, `desc`); другое значение → 422. Ответ `WazuhAgentsResponseSchema` `{items: [{agent_id, agent_name, ip, status, organization_id, registered_at, last_keepalive, events_24h}], total, stats: {total, active, disconnected, never_connected}}`: `total` — число агентов после фильтров, `stats` учитывает только `organization_id`. В OpenAPI движка схема ответа пустая, сверено по фактическим ответам. Старая `GET /organizations/agents` (тот же источник, без параметров, только `{agent_id, agent_name, status}`) оставлена для совместимости. `GET /{agent_id}` — карточка агента (прокси `GET /wazuh-agents/{agent_id}` раздела Wazuh Agents движка), `WazuhAgentDetailSchema` `{agent_id, agent_name, ip, status, os, version, last_keepalive, syscheck_last_started, syscheck_last_ended}`: `status` здесь как в Wazuh, с заглавной (`Active`, `Disconnected`), `syscheck_*` — строки в формате Wazuh, не ISO. `GET /{agent_id}/activity` — активность (прокси `GET /wazuh-agents/{agent_id}/activity`), `WazuhAgentActivitySchema` `{agent_id, agent_name, period_hours (24), from_time, to_time, indexed_events, alerts_24h, host_related_incidents, last_event_at}` (`last_event_at` — null, если событий нет). Несуществующий агент → 404 «Агент Wazuh не найден или недоступен» (движок отвечает 404 с разными текстами). В OpenAPI движка схемы ответов пустые, сверено по фактическим ответам |

Ограничения доступа см. в разделе 4. Порядок объявления маршрутов важен: статические пути (`/roles`, `/me`, `/sequence`, `/group-by-fields`, `/scenario-types`, `/suppression-match-fields`, `/suppression-action-fields`, `/daily_count_incidents`, `/agents`, `/assignments`, `/rules/{rule_id}`) стоят перед параметрическими `/{id}`.
`/correlation-rules`: тело `POST`/`PUT` соответствует `CorrelationRuleCreate`/`CorrelationRuleUpdate` API движка (необязательный `name` — отображаемое название до 200 символов, не `correlation_id`; есть в ответах, хранится в версии в PG и участвует в `changes` аудита; обязательны `description`, `window_seconds`, `severity` — enum `critical|high|medium|low|info`, `confidence`; дополнительно у нас требуются непустые `sequence` и `group_by`; `sequence` (значения — `value` из `GET /api/attack-types/sequence`) принимается списком или строкой через запятую — строка приводится к списку, движку всегда уходит список; необязательный `mitre_ids` — список техник MITRE, значения из `GET /api/mitre/mitre`). `scenario_type` в `POST /` и `PUT /{id}` не передаётся (`CorrelationRuleRequestCreateUpdateSchema`; убран из `CorrelationRuleCreate`/`CorrelationRuleUpdate` движка, присланное значение отбрасывается); в ответах и версии в PG может быть null. Правило в `POST /test` — `CorrelationRuleTestData` движка: те же поля, но без `mitre_ids` и `name`, и `scenario_type` в нём обязателен. Инциденты в `POST /test` (и `incident` в `/supersession-rules/test`) — `IncidentTestSchema` по модели `Incident` движка (неописанные поля передаются как есть); ключи `group_by` и поля инцидента — разные уровни: для `group_by: ["source_user"]` в инциденте нужен список `source_users: ["admin"]`, поля `source_user` в `Incident` нет — движок его отбросит и вернёт `matched: false` (проверено на движке). Ответы: `GET /`, `GET /{id}`, `POST /` (201), `PUT /{id}`, `PATCH /{id}/status` — правило `CorrelationRuleESSchema`; `DELETE /{id}` — `{correlation_id, deleted}`; в правиле есть `mitre_ids` (сохраняется в версии правила в PG и участвует в `changes` аудита); внешний API на `POST`/`PUT` отвечает `{status, rule, similar_rule_ids, warnings}`, на `PATCH /status` — `{status, rule}`, на `DELETE` — `{success, correlation_id}`, 404 — `Correlation rule not found`; `POST /test` — `{matched, scenario_type, severity, confidence, recommendations}`; `GET /group-by-fields` — `{items: [{value, label, description}], count}`; `GET /scenario-types` — `{items: [{value, label}], count}` (прокси `/reference/scenario-types`); `POST /scenario-types` — добавление значения в этот справочник (прокси `POST /reference/scenario-types`), тело `ScenarioTypeCreateSchema` (`ScenarioTypeCreate` движка: обязательны непустые `value` и `label`, `description` по умолчанию `""`); ответ (201) — `{success, scenario_type: {value, label, description}}` (`ScenarioTypeCreateResponseSchema`, сверено по фактическому ответу; в OpenAPI движка схема пустая); `PUT /scenario-types/{value}` — тело `{label, description}`, ответ тот же; `DELETE /scenario-types/{value}` — `{success, deleted}`. На изменение/удаление системного или несуществующего значения справочника (типы сценариев и атак) движок отвечает 403 — `ReferenceService` отдаёт его клиенту как 403 «Значение не найдено или является системным…», а не 502.
`/supersession-rules` (прокси `/suppression-rules` внешнего API; в его doc.json схемы ответов пустые, сверено по фактическим ответам): `GET /`, `GET /{id}` — правило `SuppressionRuleSchema` (`reason` может быть null; `action` — `{mode, suppressed, suppression_reason}`: `mode` всегда `suppress` (строка без проверки — в старых правилах движка есть опечатка `supress`), `suppressed` — `true|false`, `suppression_reason` — причина подавления или null; прежних переопределений `attack_type`/`decision`/`severity`/`risk_score`/`action` в ответе больше нет); `POST /` (201), `PUT /{id}`, `PATCH /{id}/status` — `{success, rule}`; `DELETE /{id}` — `{success, suppression_id}`; `POST /test` — `{matched, mode, reason, result: {severity, decision, risk_score, action, suppressed}}` (`risk_score` — число с плавающей точкой) (при `matched=false` остальное null); отсутствующее правило → 404. Запросы: `POST /` и `rule` в `/test` — обязательны `description` и `match` (хотя бы одно условие, `dst_port` 1–65535), `enabled` по умолчанию `true`, `action` необязателен — `SuppressionAction` движка из трёх полей: `mode` (только `suppress`), `suppressed` (по умолчанию `true`), `suppression_reason`; прежние поля `attack_type`/`decision`/`severity`/`risk_score`/`action` движок не принимает и игнорирует (проверено), у нас они отбрасываются. `PUT /{id}` — тело `SuppressionRuleUpdate`: `description`, `match` (обязательны, `match` передаётся целиком), `reason`, `action`, `tags`; `action` — объект `SuppressionAction` (`{mode, suppressed, suppression_reason}`), как в `POST /` (рекомендуемый вариант), либо строка `block|investigate|monitor|ignore` вместе с плоскими `decision`, `risk_score`, `suppressed`, `suppression_reason` (старый формат, оставлен для совместимости), либо null; `enabled` через PUT не меняется, неуказанные необязательные поля сбрасываются. `GET /suppression-action-fields` — прокси справочника полей `action` (движок пока отдаёт и устаревшие поля `attack_type`, `decision`, `severity`, `risk_score`, `action`, которые в правиле уже не принимаются) `{items: [{field, path, label, description, type, ui_control, multiple, required, default, values, reference, min, max}], count, frontend_rules}`.
`GET /users/` принимает параметр `department_id`, `GET /rules/` — `pattern`, `rule_id`, `description` (ответ всегда `RuleApiResponseSchema` `{total, has_next, items}`: при `rule_id` — страница из 0 или 1 правила, иначе поиск: `pattern` по полю `pattern`, `description` по полю `description`; `offset + limit` не больше 10000).
Сортировка списков правил — `RulesSortDep` (`src/utils/sorting.py`): `sort_by` — `created_at` (по умолчанию) или `name`, `sort_order` — `desc` (по умолчанию) или `asc`; другое значение → 422. `GET /rules/` сортирует в ES: `name` — по `rule_id` (поля `name` у правил обнаружения нет, `description` в индексе — text без keyword), `created_at` — по дате (правила без даты в конце), затем по `rule_id`. `GET /correlation-rules/` и `GET /supersession-rules/` передают параметры как есть в `GET /correlation-rules` и `GET /suppression-rules` движка (в doc.json не описаны, проверено на движке; движок при `name` сортирует правила подавления по `description`).

## 8. Ошибки

Исключения объявлены в `src/exceptions/exceptions.py`: `NoResultException` → `ObjectNotFoundException` → (`RuleNotFoundException`, `AuditNotFoundException`), `UserNotFoundException`; `UniqueObjIsExistException` → `RuleAlreadyExistException`; `HasNotRightsException`; `InvalidSearchParamsException`; `StorageUnavailableException`. У каждого есть русскоязычное поле `detail`.

`setup_exceptions` (`exception_handler.py`) возвращает `JSONResponse` вида `{"detail": "..."}` (схема `ErrorResponseSchema` в `src/exceptions/schemas.py`):

| Исключение | HTTP |
|---|---|
| `RuleNotFoundException` | 404 |
| `AuditNotFoundException` | 404 |
| `RuleAlreadyExistException` | 400 |
| `InvalidSearchParamsException` | 400 |
| `StorageUnavailableException` (ES недоступен или вернул ошибку) | 503 |
| `aiohttp.ClientResponseError` внешнего API: 404 | 404 |
| то же: 400 / 409 / 422 | тот же код |
| то же: 401 / 403 / 5xx | 502 |
| `aiohttp.ClientConnectionError` | 502 |
| `TimeoutError` (таймаут запроса к внешнему API) | 504 |

Ошибки Elasticsearch переводятся в исключения приложения в `src/repositories/elastic/base.py` (`_handle_es_errors`): `BadRequestError` → `InvalidSearchParamsException`, ошибки соединения и прочие `ApiError` → `StorageUnavailableException`; отсутствующий индекс при поиске даёт пустую выдачу.
Остальные (`ObjectNotFoundException`, `UserNotFoundException`, `HasNotRightsException`) обработчиков не имеют, если только сервис не конвертирует их сам (как `RuleService.find_one`: `ObjectNotFoundException` → `RuleNotFoundException`).
Для OpenAPI ошибки описываются на роутах через `responses=error_responses(...)`.

## 9. Конфигурация (`.env`, `src/config.py`)

Обязательные переменные (приложение не стартует без них):

- `MODE` — `TEST` | `LOCAL` | `PROD` | `DOCKER`
- `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_HOST_DOCKER`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_PORT`
- `ES_HOST`, `ES_USER`, `ES_PASSWORD`, `ES_VERIFY_CERTS` (по умолчанию `False`)
- `BACKEND_API_URL`
- `REDIS_HOST`, `REDIS_PORT`
- `SECRET_KEY`, `ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`

`DB_URL` собирается как `postgresql+asyncpg://user:password@POSTGRES_HOST:port/db`. В `src/database.py` при `MODE=DOCKER` в нём подставляется `POSTGRES_HOST_DOCKER` вместо `POSTGRES_HOST`; при `MODE=TEST` используется `NullPool`. Модуль создаёт два движка: обычный (с пулом) и `engine_null_pool`; `AsyncSession` (с `expire_on_commit=False`) — фабрика сессий для `DbManager`.

## 10. Запуск и развёртывание

- Локально: `pip install -r requirements.txt`, `alembic upgrade head`, `uvicorn src.main:app --reload` (из корня репозитория).
- Docker: `docker-compose up` поднимает `postgres` (17-alpine), `backend` (`ularchik/detection_rules_back`, команда: `alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8000`), `frontend` (`ularchik/detection_rules_front`, порт 3000) и `nginx` (порт 80, конфиг `./nginx.conf`).
- Elasticsearch, Redis и внешний Backend API в `docker-compose.yml` **не входят** и должны быть доступны отдельно.

## 11. Известные особенности

- Автотестов и настроенных линтеров нет (`src/services/test_rules_service.py` — сервис функции «тест правила», не набор тестов).
- Дублирование в путях MITRE: `/api/mitre/mitre`.
- Опечатки в тегах Swagger («Истороия изменений», «Айок») — косметика, но видна в документации.
- `/rules/admin` доступен только `ADMIN`; `/rules/analyst` — `ADMIN` и `ANALYST`.
- Большинство эндпоинтов, включая создание пользователей (`POST /users/`), не требуют аутентификации (см. раздел 4).
- В `src/users/api.py` две функции названы `get_me` (для `/me` и `/{id}`); работает, так как регистрация идёт по декоратору.
- В `update_rule` `resource_type` аудита заполняется значением `rule_id`.
