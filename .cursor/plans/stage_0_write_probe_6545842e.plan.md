---
name: Stage 0 write probe
overview: "Согласованная последовательность из 10 шагов (чтение + запись) на учебном стенде: одна кампания `test_dombinskii_write_probe0`, два базовых потока, PUT offers 50/50, опционально второй поток `landings`. Записывающие запросы не выполнять до явного одобрения плана."
todos:
  - id: approve-plan
    content: Дождаться явного одобрения плана пользователем
    status: completed
  - id: run-steps-1-7
    content: "Выполнить шаги 1–7: кампания, Geo/Offers потоки, PUT 50/50, верификация GET"
    status: completed
  - id: run-steps-8-9
    content: "Выполнить шаги 8–9: второй landings-поток или зафиксировать отказ API"
    status: completed
  - id: write-report
    content: Собрать отчёт по шаблону шага 10 (без изменений в репозитории)
    status: completed
isProject: false
---

# План контролируемой проверки записи (этап 0)

## Исходные данные (уже подтверждены чтением, не повторять без нужды)

| Ресурс | Значение |
|--------|----------|
| База API | `https://keitaro-for-tests.etolegko.com/admin_api/v1` |
| Заголовки | `Api-Key: <из окружения>`, `Content-Type: application/json` для POST/PUT |
| Домен | `domain_id`: **1813** |
| Группа | `group_id`: **10332** |
| Источник | `traffic_source_id`: **836** |
| Офферы в пробе | **18001** (создание), **18002** (PUT 50/50), **18003** (второй landings-поток) |
| GEO | **GM** |
| Имя кампании | **`test_dombinskii_write_probe0`** (единственная новая кампания) |

Ограничения исполнения: только поддержанные пути из [docs/KT-EMULATOR.md](docs/KT-EMULATOR.md); при таймауте POST **не** повторять; при ошибке шага **остановка** с сохранением известных `id`; кампанию **не** удалять; секреты и полный `Api-Key` в отчёт не включать; документы репозитория и код **не** менять.

Подтверждение успеха каждой записи: ответ записи + повторное чтение (`GET /campaigns/{id}`, `GET /streams/{id}`, `GET /campaigns/{id}/streams`).

```mermaid
sequenceDiagram
  participant Probe as WriteProbe
  participant Stand as KeitaroStand
  Probe->>Stand: GET campaigns name check
  Probe->>Stand: POST campaigns
  Probe->>Stand: GET campaigns by id
  Probe->> Stand: POST streams Geo
  Probe->>Stand: GET streams geoId
  Probe->>Stand: POST streams offers
  Probe->>Stand: GET streams offersId
  Probe->>Stand: GET campaigns id streams
  Probe->>Stand: PUT streams offersId offers only
  Probe->>Stand: GET streams offersId
  Probe->>Stand: POST streams second landings
  Probe->>Stand: GET campaigns id streams
```

---

## Шаг 1. Проверка отсутствия кампании

**`GET /campaigns`** (при необходимости `?offset=0&limit=100`).

- Условие продолжения: в массиве **нет** объекта с `name` === `test_dombinskii_write_probe0`.
- Если имя уже занято: **стоп**; зафиксировать `id` существующей и не создавать дубликат.

---

## Шаг 2. Создание кампании

**`POST /campaigns`**

```json
{
  "name": "test_dombinskii_write_probe0",
  "type": "position",
  "domain_id": 1813,
  "group_id": 10332,
  "traffic_source_id": 836
}
```

Поля намеренно **без** `alias` (стенд должен сгенерировать сам, по KT-EMULATOR).

**Проверка:** `GET /campaigns/{campaign_id}` — сверить:

- `name`, `type` (ожидаем `position`);
- наличие/значения `group_id`, `traffic_source_id` (и `domain_id`, если вернётся в теле — в OpenAPI в ответе `Campaign` его может не быть);
- `alias` сгенерирован;
- сохранить **`campaign_id`** для следующих шагов.

При не-2xx или расхождении значимых полей: **стоп** (не создавать потоки, если `campaign_id` неизвестен).

---

Во всех последующих запросах `<campaign_id>` является обозначением ID, полученного на шаге 2. Перед отправкой запроса необходимо подставить фактическое числовое значение без кавычек. Не отправлять строку `"<campaign_id>"` буквально.

---

## Шаг 3. GEO-поток (regular → Google)

**`POST /streams`**

```json
{
  "campaign_id": "<campaign_id>",
  "name": "Geo GM",
  "type": "regular",
  "schema": "redirect",
  "action_type": "http",
  "action_payload": "https://google.com",
  "position": 1,
  "filters": [
    {
      "name": "country",
      "mode": "accept",
      "payload": ["GM"]
    }
  ]
}
```

Тело совпадает с примером стенда + явный **`position`: 1** (проверка сохранения порядка; в примере KT-EMULATOR поля нет).

**Проверка:** `GET /streams/{geo_stream_id}` — ожидаем:

- `type`: `regular`, `schema`: `redirect`, `action_type`: `http`, `action_payload`: `https://google.com`;
- фильтр страны: `name`/`mode`/`payload` (формат `payload` в ответе — зафиксировать: массив vs строка);
- `position` (если поле есть в ответе);
- массив `offers` отсутствует или пуст.

Сохранить **`geo_stream_id`**. Снять эталонный снимок полей для шага 7 (сравнение «остальное не изменилось» относится к офферному потоку; для GEO — база на будущее, PUT GEO не делаем).

---

## Шаг 4. Офферный поток (default, landings)

**`POST /streams`** — строго по примеру [docs/KT-EMULATOR.md](docs/KT-EMULATOR.md) + `position`:

```json
{
  "campaign_id": "<campaign_id>",
  "name": "Офферы",
  "type": "default",
  "schema": "landings",
  "position": 2,
  "offers": [
    {
      "offer_id": 18001,
      "share": 100,
      "state": "active"
    }
  ]
}
```

Без `action_type` на первой попытке (как в документации стенда). При **4xx**: **стоп** и зафиксировать статус/тело; **не** отправлять альтернативное тело с `action_type` без вашего отдельного указания.

**Проверка:** `GET /streams/{offers_stream_id}` — ожидаем:

- `type`: `default`, `schema`: `landings`;
- `offers`: один элемент, `offer_id` 18001, `share` 100, `state` active;
- типы `share` (integer vs float).

Сохранить **`offers_stream_id`** и полный эталон значимых полей (кроме служебных `updated_at`, id фильтров и т.д.) для шага 7.

---

## Шаг 5. Список потоков кампании

**`GET /campaigns/{campaign_id}/streams`**

Зафиксировать:

- длину массива (ожидаем 2);
- порядок элементов vs `position`;
- разные `id` у Geo и Offers;
- краткие поля каждого потока (`type`, `schema`, `name`, `position`).

---

## Шаг 6. PUT offers (только поле offers)

**`PUT /streams/{offers_stream_id}`** — тело **только**:

```json
{
  "offers": [
    { "offer_id": 18001, "share": 50, "state": "active" },
    { "offer_id": 18002, "share": 50, "state": "active" }
  ]
}
```

Порядок в массиве: сначала 18001, затем 18002 (проверка сохранения порядка при чтении).

---

## Шаг 7. Повторное чтение офферного потока после PUT

**`GET /streams/{offers_stream_id}`**

Сверить:

| Критерий | Действие |
|----------|----------|
| `offers` | Два оффера, `share` 50/50, те же `offer_id` |
| Порядок массива `offers` | Зафиксировать как вернул стенд |
| `share` | Целые числа, без неожиданного округления |
| `schema`, `type`, `name`, `filters`, `action_*` | Без изменений относительно снимка шага 4 |
| GEO-поток | Опционально `GET /streams/{geo_stream_id}` — убедиться, что PUT офферного потока его не затронул |

**Не проверяем** намеренно: суммы `share` ≠ 100, нулевые веса, валидацию 400 — по вашим ограничениям.

---

## Шаг 8. Второй поток `schema=landings` (только после успеха шагов 1–7)

**`POST /streams`**

```json
{
  "campaign_id": "<campaign_id>",
  "name": "Офферы 2",
  "type": "default",
  "schema": "landings",
  "position": 3,
  "offers": [
    {
      "offer_id": 18003,
      "share": 100,
      "state": "active"
    }
  ]
}
```

Цель: допускает ли стенд **несколько** независимых landings-потоков с офферами в одной кампании.

- При **2xx**: сохранить **`offers2_stream_id`**.
- При **4xx/ошибка**: **стоп** на этом шаге; зафиксировать статус и тело ответа; **не** обходить ограничение другими `type`/`schema`.

---

## Шаг 9. Независимость офферных потоков

**`GET /campaigns/{campaign_id}/streams`**

Ожидаем при успехе шага 8:

- три потока (Geo + два landings) с **разными** `id`;
- у «Офферы» — offers 18001/18002 с весами 50/50;
- у «Офферы 2» — только 18003 с `share` 100;
- списки офферов **не** смешаны между потоками.

Дополнительно: `GET /streams/{offers2_stream_id}` для детального снимка.

---

## Шаг 10. Итог для архитектуры (после выполнения, в отчёте в чате)

Структура отчёта по каждому запросу:

1. Метод, path, тело запроса (без секретов)
2. HTTP-статус
3. Значимые поля ответа и расхождения с [docs/KT-EMULATOR.md](docs/KT-EMULATOR.md) / OpenAPI

Отдельные блоки:

- **ID:** `campaign_id`, `geo_stream_id`, `offers_stream_id`, `offers2_stream_id` (если есть)
- **Подтверждено записью:** поля создания кампании, `position`, типы потоков, частичный PUT, `share`, формат `filters.payload` в ответе
- **Несколько landings-потоков:** подтверждение или отказ стенда → влияние на модель редактора ([docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): отдельный блок и черновик на поток)
- **Остаётся непроверенным:** маршрутизация кликов, `share` ≠ 100, `action_type` на landings (если первая POST прошла без него), поведение при таймауте
- **Рекомендуемые правки документов** (только перечислить; файлы не менять в этой фазе): `ARCHITECTURE.md`, `TECHNICAL-NOTES.md`, `IMPLEMENTATION-PLAN.md` — после вашего согласования

---

## Исполнение после одобрения

- Ключ: переменная окружения (например `KEITARO_API_KEY`), не коммитить.
- Инструмент: `curl` или однократный скрипт вне репозитория — по вашему выбору при запуске.
- Журнал стенда и ссылка на редактор: `https://keitaro-for-tests.etolegko.com/admin/#!/campaign.editor/<campaign_id>` — для ручной сверки по желанию.

**Сейчас:** план только на согласование. После вашего явного «одобряю» / «выполняй» — строго эта последовательность, без лишних POST/PUT и без правок проекта.