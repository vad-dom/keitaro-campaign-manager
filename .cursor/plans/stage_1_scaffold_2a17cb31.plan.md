---
name: Stage 1 scaffold
overview: "Последовательная сборка каркаса этапа 1 внутри Docker: синхронный FastAPI, клиент чтения Keitaro, две утвержденные таблицы SQLite, миграция Alembic и минимальная страница Vue. Бизнес-сценарии редактора не входят в этот этап."
todos:
  - id: scaffold-secrets
    content: Каталоги, .env.example, .gitignore и .dockerignore без секретов
    status: pending
  - id: manifests
    content: pyproject.toml и package.json на утверждённых версиях, без лишних пакетов
    status: pending
  - id: docker
    content: "Dockerfile API и Compose: исходники, volume SQLite, порты только на 127.0.0.1"
    status: pending
  - id: locks
    content: Сгенерировать uv.lock и package-lock.json внутри контейнеров и установить зависимости
    status: pending
  - id: api-log
    content: Синхронный FastAPI, настройки и журнал без секретов
    status: pending
  - id: keitaro-read
    content: HTTPX-клиент и проверка GET /campaigns без вывода ключа
    status: pending
  - id: models
    content: Модели stream_editor и stream_offer и PRAGMA соединения SQLite
    status: pending
  - id: alembic
    content: Просмотренная начальная миграция и применение при старте
    status: pending
  - id: sqlite-check
    content: Скрипт проверки внешних ключей, CHECK, BEGIN IMMEDIATE и busy_timeout
    status: pending
  - id: vue
    content: Страница Vue с health-запросом, прокси и сборка Vite
    status: pending
  - id: readiness
    content: Проверка с нуля, сохранность volume и обновление README по факту
    status: pending
isProject: false
---

# Этап 1. Каркас и локальная инфраструктура

Схема SQLite и стек не пересматриваются. Источник модели — раздел «Хранение состояния редактора в SQLite» в [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) и тело [sqlite_editor_schema_2ae56ad9.plan.md](.cursor/plans/sqlite_editor_schema_2ae56ad9.plan.md). Версии — [docs/TECHNICAL-NOTES.md](docs/TECHNICAL-NOTES.md). Код кампаний, Add, Remove, Bring Back, Fetch и Push не пишется.

Фронтматтер плана схемы всё ещё помечен как неутверждённый, хотя модель уже записана в архитектуру и этап проектирования в [docs/IMPLEMENTATION-PLAN.md](docs/IMPLEMENTATION-PLAN.md) закрыт. На реализацию это не влияет: таблицы и ограничения берутся из тела плана и из архитектуры, сами документы в этом этапе не переписываются.

## Как будет запускаться приложение

На Windows не ставятся Python- и Node-зависимости. Lock-файлы, `uv sync`, `npm ci` и сборка выполняются в контейнерах.

Два сервиса Compose, потому что этап требует и подключение исходников, и отдельную сборку Vite:

- `api` — образ из [backend/Dockerfile](backend/Dockerfile), Python 3.14, uvicorn на `0.0.0.0:8000` внутри сети Compose. На хост публикуется только `127.0.0.1:8000`.
- `web` — официальный образ Node.js 24. Vite слушает порт контейнера 5173, на хост публикуется только `127.0.0.1:5173`. Браузер ходит в `http://localhost:5173`; запросы `/api` Vite проксирует на `http://api:8000`. Отдельный CORS не нужен.

Ключ Keitaro попадает только в процесс `api` через `env_file` на запуске. В Dockerfile нет `ARG`/`ENV` с ключом, во frontend-переменных его нет.

```mermaid
flowchart LR
  browser[Browser localhost]
  web[web Node 24 Vite]
  api[api Python 3.14 FastAPI]
  sqlite[(volume sqlite_data)]
  keitaro[Keitaro read only]
  browser --> web
  web -->|proxy /api| api
  api --> sqlite
  api -->|GET| keitaro
```

Виртуальное окружение Python кладётся в `/opt/venv`, каталог frontend-зависимостей — в отдельный volume `/app/node_modules`. Монтирование исходников их не затирает. Файл SQLite лежит в именованном volume `sqlite_data` на `/data`, не в каталоге репозитория.

Теги образов на шаге Docker не выдумываются заранее. Перед записью в Dockerfile и Compose проверяется, что конкретный patch-тег существует: `python:3.14.x-slim-bookworm` и `node:24.x-bookworm`. Туда же фиксируется конкретный тег `ghcr.io/astral-sh/uv`, которым снимается бинарник `uv`. После проверки теги коротко записываются в `TECHNICAL-NOTES.md`.

## Шаг 1. Каркас каталогов и секреты

Файлы:

- новые каталоги `backend/app/`, `backend/alembic/`, `backend/scripts/`, `frontend/src/`;
- [.env.example](.env.example): `KEITARO_BASE_URL=https://keitaro-for-tests.etolegko.com/admin_api/v1`, пустой `KEITARO_API_KEY`, `DATABASE_URL=sqlite:////data/keitaro.db`, `LOG_LEVEL=INFO`;
- [.dockerignore](backend/.dockerignore): `.env`, `.venv`, `__pycache__`, `*.db`, тесты и кэш;
- правка [.gitignore](.gitignore): добавить `node_modules/`, `dist/`, `.vite/`. Секреты, `*.db` и `.env` там уже исключены, `.env.example` уже разрешён. [.gitattributes](.gitattributes) уже задаёт LF для Python, YAML и Dockerfile, его не менять без находки.

Цель: локальный `.env` с настоящим ключом можно создать вручную, и Git его не видит. Идентификаторы домена, группы и источника в окружение пока не добавляются: на этапе 1 они не читаются.

Проверка: `git status` не показывает `.env`; в `.env.example` нет ключа.

## Шаг 2. Манифесты зависимостей

Файлы: [backend/pyproject.toml](backend/pyproject.toml), [frontend/package.json](frontend/package.json). Lock-файлов ещё нет.

Runtime, точными версиями из журнала: FastAPI 0.165.0 без `[standard]`, SQLAlchemy 2.0.58, Alembic 1.20.1, HTTPX 0.29.0, Uvicorn без `[standard]`, Pydantic прямой зависимостью. Версии Uvicorn и Pydantic в журнале не зафиксированы: в манифест они входят без выдуманного номера, точный pin записывается после `uv lock`. Dev-группа: pytest 9.2.0. На этом этапе тесты бизнес-логики не пишутся; pytest только резервируется в lock, образ приложения ставится с `--no-dev`.

Frontend: Vue `>=3.5.34 <3.6`, Vite 8.x, Vue Router 5.x, `@vitejs/plugin-vue` той мажорной линии, которую потребует Vite 8. JavaScript, без TypeScript, Pinia, Nuxt и UI-библиотеки. Скрипты: `dev` и `build`.

Не добавлять `aiosqlite`, `python-dotenv`, `pydantic-settings`, `fastapi[standard]`, `uvicorn[standard]`. Переменные читает процесс из окружения Compose; настройки проверяет небольшой объект на Pydantic в коде приложения.

Проверка: оба файла читаются, лишних пакетов нет. Установка ещё не запускается.

## Шаг 3. Образ API и Compose

Файлы: [backend/Dockerfile](backend/Dockerfile), [docker-compose.yml](docker-compose.yml).

Dockerfile: выбранный slim-образ Python, копирование pin-нутого `uv`, `UV_PROJECT_ENVIRONMENT=/opt/venv`, затем `uv sync --frozen --no-dev`. Каталог приложения — `/app`.

Compose:

- сервис `api` собирается из `backend/`, монтирует `./backend:/app`, volume `sqlite_data:/data`, читает `.env`, публикует `127.0.0.1:8000:8000`;
- команда `api`: `alembic upgrade head`, затем `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload`;
- сервис `web` использует выбранный образ Node, монтирует `./frontend:/app` и volume `web_node_modules:/app/node_modules`, публикует `127.0.0.1:5173:5173`, команду с `npm ci` и `npm run dev -- --host 0.0.0.0 --port 5173` подключает на следующем шаге, когда появится lock.

Проверка этого шага откладывается до появления lock-файлов: образ без `uv.lock` ещё не собирается. Отдельно глазами проверяется, что ключ не попал в Dockerfile.

## Шаг 4. Lock-файлы и установка внутри контейнеров

Временные контейнеры, не хост Windows:

- в каталоге `backend` — `uv lock`, затем при необходимости уточнить pin Uvicorn и Pydantic в `pyproject.toml` и повторить lock;
- в каталоге `frontend` — `npm install`, чтобы появился [frontend/package-lock.json](frontend/package-lock.json).

Дальше уже воспроизводимая установка: сборка образа с `uv sync --frozen --no-dev` и `npm ci` в сервисе `web`.

Проверка: образ `api` собирается; `npm ci` завершается без ошибок; в логе установки нет отката на другую мажорную версию Vue, Vite или Vue Router. Если пакет не ставится на Python 3.14 или Node 24, шаг останавливается и расхождение показывается до смены версии.

## Шаг 5. Минимальный FastAPI, настройки и журнал

Файлы: [backend/app/main.py](backend/app/main.py), [backend/app/config.py](backend/app/config.py), [backend/app/logging_config.py](backend/app/logging_config.py), [backend/app/routes.py](backend/app/routes.py).

При старте приложение требует непустые `KEITARO_BASE_URL` и `KEITARO_API_KEY` и не печатает их значение. Журнал — стандартный `logging`: уровень из `LOG_LEVEL`, логгеры `httpx` и `httpcore` не ниже `WARNING`. Фильтр заменяет значение ключа на маску, если оно всё же попало в текст сообщения. Заголовки запроса в журнал не пишутся.

Маршрут `GET /api/health` пока отвечает только статусом процесса. Базу он начнёт проверять после шага 8.

Проверка: контейнер `api` стартует, `http://127.0.0.1:8000/api/health` отвечает успехом, в `docker compose logs api` нет значения ключа.

## Шаг 6. Синхронный клиент Keitaro и безопасное чтение

Файлы: [backend/app/keitaro.py](backend/app/keitaro.py), дополнение [backend/app/routes.py](backend/app/routes.py) и [backend/app/main.py](backend/app/main.py).

Один синхронный `httpx.Client` на время жизни процесса: базовый URL и заголовок `Api-Key` из настроек, явный короткий timeout. Метод чтения — `GET /campaigns`. Клиент не собирает путь внутри маршрута: маршрут вызывает метод клиента.

Отдельный маршрут `GET /api/keitaro/campaigns` нужен только чтобы подтвердить чтение через уже запущенное приложение. Ответ содержит код Keitaro и число кампаний, без тела каталога и без заголовков. Ошибка соединения или HTTP-ошибка стенда возвращается как ошибка нашего API с коротким текстом, тоже без ключа. Запись в Keitaro этим маршрутом невозможна.

Проверка: повторный вызов маршрута с хоста даёт успешный статус и число кампаний. Тот же запрос с заведомо пустым ключом в отдельном прогоне даёт ошибку авторизации, а не успешный пустой результат. Журнал и ответ снова проверяются на отсутствие ключа.

## Шаг 7. Движок SQLite и модели двух таблиц

Файлы: [backend/app/db.py](backend/app/db.py), [backend/app/models.py](backend/app/models.py).

Движок синхронный, драйвер `sqlite3`. На каждом соединении выставляются `PRAGMA foreign_keys=ON` и `PRAGMA busy_timeout`. Транзакция, которая будет читать и затем писать состояние потока, начинается с `BEGIN IMMEDIATE` способом из документации SQLAlchemy 2.0 для SQLite. Один помощник открывает `Session`, фиксирует или откатывает её и закрывает. Отдельного репозитория нет.

Модели повторяют утвержденные таблицы, без лишних колонок:

- `stream_editor`: `stream_id` PK без автоинкремента, `campaign_id` NOT NULL, индекс `ix_stream_editor_campaign_id`, `draft_status`, `publish_state` со значением по умолчанию `idle` и тремя CHECK из плана схемы;
- `stream_offer`: PK `(stream_id, offer_id)`, внешний ключ на `stream_editor` с `ON DELETE CASCADE`, поля размещения, базового снимка, `confirmed_*`, черновика, обеих пар закрепления и `offer_name`;
- CHECK сочетаний `base_placement` / `placement`, заполненности полей списка и архива, равенства `confirmed_*` базовым полям в списке, полноты пар закрепления и равенства `draft_share` и `pinned_share` для закреплённой строки в списке;
- два уникальных частичных индекса позиций: `(stream_id, base_position)` при `base_placement = 'list'` и `(stream_id, draft_position)` при `placement = 'list'`.

Сумма весов, неизвестный `state` и совпадение `draft_status` с содержимым в CHECK не кодируются: это правила backend следующих этапов.

Проверка на этом шаге статическая: сверка полей и ограничений с планом схемы. Исполнение начнётся после миграции.

## Шаг 8. Начальная миграция Alembic

Файлы: [backend/alembic.ini](backend/alembic.ini), [backend/alembic/env.py](backend/alembic/env.py), [backend/alembic/versions/](backend/alembic/versions/) с одной ревизией.

`env.py` берёт URL из `DATABASE_URL` и те же PRAGMA, что приложение. Автогенерация может подсказать операции, но в репозиторий попадает просмотренная ревизия: две таблицы, индексы, CHECK и внешний ключ. Команда старта Compose применяет `alembic upgrade head` до uvicorn.

После появления соединения `GET /api/health` выполняет `SELECT 1` и сообщает об ошибке базы отдельно от статуса процесса.

Проверка: пустой volume, подъём `api`, в базе есть ровно `stream_editor` и `stream_offer` с ожидаемыми ограничениями. Повторный старт не пытается создать таблицы заново. `alembic downgrade` до пустой базы и снова `upgrade head` проходят на копии файла, не на единственном рабочем volume.

## Шаг 9. Практическая проверка транзакций и ограничений

Файл: [backend/scripts/check_sqlite.py](backend/scripts/check_sqlite.py). Скрипт использует тот же движок, что приложение, но открывает временный файл в `/tmp`, а не volume с рабочими данными. Запуск — `docker compose run` сервиса `api`. Это разовая проверка инфраструктуры, не набор тестов редактора и не pytest-сьют этапа 3.

Скрипт должен показать на выбранных версиях:

- без `foreign_keys` SQLite принимает привязку без потока, с PRAGMA приложения — отвергает её;
- удаление `stream_editor` удаляет его строки `stream_offer`;
- CHECK отвергает `base_placement = none` вместе с `placement = archive` и список без веса; сочетание `list` / `list` принимается;
- частичный уникальный индекс не даёт двум строкам одного потока одинаковый `draft_position` в списке;
- две сессии: первая начинает `BEGIN IMMEDIATE` и переводит поток в `blocked`, но не фиксирует транзакцию; вторая не читает прежний снимок и не пишет поверх. После фиксации первой вторая видит `blocked`. Условное обновление второй сессии меняет ноль строк, если условие требует `idle`;
- пока первая сессия держит запись меньше заданного `busy_timeout`, вторая ждёт, а не получает немедленный `database is locked`.

Если любой пункт не выполняется, реализация этапа останавливается. Схема, WAL и другой режим блокировок сами не подменяются; расхождение описывается и обсуждается. Успешный результат коротко фиксируется в `TECHNICAL-NOTES.md` как проверенное поведение этих версий.

## Шаг 10. Минимальная страница Vue

Файлы: [frontend/index.html](frontend/index.html), [frontend/vite.config.js](frontend/vite.config.js), [frontend/src/main.js](frontend/src/main.js), [frontend/src/router.js](frontend/src/router.js), [frontend/src/App.vue](frontend/src/App.vue), [frontend/src/views/HomeView.vue](frontend/src/views/HomeView.vue), [frontend/src/styles.css](frontend/src/styles.css).

Один маршрут `/`. Страница запрашивает `GET /api/health` и показывает ответ. Прокси Vite отправляет `/api` на сервис `api`. В исходниках и собранных файлах нет адреса Keitaro и ключа.

Проверка в браузере: открыть `http://localhost:5173`, увидеть успешный ответ health. Отдельно в контейнере `web` выполнить `npm run build` и убедиться, что `dist/` собирается. Каталог `dist/` остаётся вне Git.

## Шаг 11. Документы и отметки этапа

В том же изменении, когда соответствующая часть уже проверена:

- [README.md](README.md): как создать `.env` из примера, поднять Compose, что делают миграции при старте, как открыть страницу, как прогнать скрипт SQLite и как не удалить volume;
- [docs/AI-USAGE.md](docs/AI-USAGE.md): одна запись о фактической реализации каркаса, от первого лица, после выполнения;
- [docs/TECHNICAL-NOTES.md](docs/TECHNICAL-NOTES.md): только теги образов, зафиксированные версии Uvicorn и Pydantic и результат проверки блокировок;
- [docs/IMPLEMENTATION-PLAN.md](docs/IMPLEMENTATION-PLAN.md): отметить пункты этапа 1 выполненными только после итоговой проверки.

## Риски, которые нельзя считать уже подтверждёнными

Их закрывает эксперимент шага 9 или установка шага 4, а не текущие документы:

- совместная установка точных версий FastAPI, SQLAlchemy, Alembic, HTTPX, Uvicorn и Pydantic на Python 3.14;
- совместная установка Vue 3.5, Vite 8 и Vue Router 5 на Node 24, включая сборку Vite;
- что рецепт SQLAlchemy 2.0 для `BEGIN IMMEDIATE` вместе с `foreign_keys` и `busy_timeout` даёт описанное ожидание второй записи на этих версиях;
- что Alembic сохраняет частичные уникальные индексы и все CHECK так, что SQLite их реально применяет;
- что bind-mount на Docker Desktop не скрывает `/opt/venv` и volume `node_modules`;
- что ключ не попадает в слои образа, frontend-сборку и журнал при реальном запросе.

Пока шаг 9 не пройден, параллельная защита одного потока считается проектным решением, а не проверенным фактом этой установки.

## Итоговая проверка готовности

С чистого состояния: убрать собранные контейнеры, не удаляя именованный volume второй проверкой раньше времени, затем `docker compose up --build`.

Должно выполниться всё:

- страница `http://localhost:5173` открывается с хоста и показывает ответ `GET /api/health`, включая успешный `SELECT 1`;
- порты Compose видны только на `127.0.0.1`;
- `GET /api/keitaro/campaigns` через прокси или напрямую на `127.0.0.1:8000` возвращает успешное чтение и число кампаний;
- в исходниках, `dist/`, логах и конфигурации образа нет API-ключа; `.env` не попадает в Git;
- после `alembic upgrade` во временной базе скрипт шага 9 завершается успешно;
- в рабочую базу вручную записывается одна строка `stream_editor`, контейнер пересоздаётся без удаления volume, строка остаётся на месте;
- `docker compose down` без `-v` сохраняет файл, повторный `up` не теряет его и не ломает уже применённую миграцию.

После этого критерий этапа 1 из плана реализации считается выполненным: приложение поднимается Compose, SQLite переживает пересоздание контейнера, миграции применяются, безопасное чтение Keitaro подтверждено.