# Keitaro Campaign Manager

Веб-приложение для управления рекламными кампаниями через API Keitaro.

**Текущее состояние (этап 1):** локальный каркас в Docker — синхронный FastAPI, чтение кампаний Keitaro, SQLite с миграциями Alembic, минимальная страница Vue с проверкой `GET /api/health`. Создание кампаний и редактор офферов ещё не реализованы.

## Задачи

1. **Создание кампании:** пользователь задает название, GEO-код страны и ID оффера. Приложение создает кампанию с доменом, группой, источником и двумя потоками: первый направляет посетителей из выбранной страны на Google, второй — на выбранный оффер.
2. **Редактирование кампании:** добавление и удаление офферов в существующей кампании.

- [Полный текст задания](docs/ASSIGNMENT.md)
- [Описание поведения редактора из видео](docs/EDITOR-BEHAVIOR.md)

## Архитектура, технологии и план

- [Архитектура и стратегия реализации](docs/ARCHITECTURE.md)
- [Стек технологий и обоснование технических решений](docs/TECHNICAL-NOTES.md)
- [План реализации](docs/IMPLEMENTATION-PLAN.md)

## Требования

- Docker с поддержкой Docker Compose. Python и Node.js отдельно устанавливать не требуется.

## Подготовка и запуск

1. Скопируйте `.env.example` в `.env` в корне репозитория.
2. Укажите в `.env` непустой `KEITARO_API_KEY` для учебного стенда (ключ выдаётся на стенде; в Git не коммитить).
3. Из корня репозитория:

```bash
docker compose up --build
```

Первый запуск собирает образ `api`, при необходимости выполняет `npm ci` в volume `web_node_modules`, затем поднимает оба сервиса. Дополнительные команды установки зависимостей на хосте не нужны.

**Сервисы**

| Сервис | Назначение | URL с хоста |
|--------|------------|-------------|
| `web` | Vite dev-сервер, прокси `/api` → `api` | http://localhost:5173/ |
| `api` | FastAPI, SQLite, клиент Keitaro | http://127.0.0.1:8000/ (напрямую) |

Порты в Compose опубликованы только на `127.0.0.1`.

**Диагностика**

- `GET /api/health` — статус процесса и проверка SQLite (`SELECT 1`); ожидается `{"status":"ok","database":"ok"}`.
- `GET /api/keitaro/campaigns` — успешное чтение каталога кампаний и число записей (без тела каталога и без секретов).

Через прокси Vite те же пути доступны как `http://localhost:5173/api/...`.

## Миграции

При каждом старте контейнера `api` выполняется `alembic upgrade head` до запуска Uvicorn. Уже применённые ревизии повторно не накатываются.

Файл базы: `sqlite:////data/keitaro.db` в именованном volume `sqlite_data` (не в каталоге репозитория).

**Важно:** не используйте `docker compose down -v` и не удаляйте volume `sqlite_data`, если нужно сохранить локальные данные. Обычный `docker compose down` volume не удаляет; пересоздание только контейнера `api` данные сохраняет.

## Проверка работы

**Проверка SQLite** — автоматические тесты проверяют ограничения базы данных, внешние ключи, сохранение и откат изменений, а также одновременные операции записи. Для тестов создается отдельная временная база; данные приложения не затрагиваются:

```bash
docker compose run --rm --no-deps api sh -c "uv sync --frozen --no-install-project --group dev && python -m pytest tests/test_sqlite.py -q"
```

**Python (Ruff)** — в одноразовом контейнере из образа `api`:

```bash
docker compose run --rm --no-deps api sh -c "uv sync --frozen --no-install-project --group dev && ruff format --check . && ruff check ."
```

**Frontend** — в работающем сервисе `web` (нужен `docker compose up`):

```bash
docker compose exec web npm run lint
docker compose exec web npm run format:check
docker compose exec web npm run build
```

## Структура проекта

```text
backend/           # FastAPI, SQLAlchemy, Alembic, клиент Keitaro
  app/             # приложение
  alembic/         # миграции
  tests/           # pytest (SQLite и ограничения схемы)
frontend/          # Vue 3 + Vite + Vue Router
docker-compose.yml
.env.example
```

## Документация по процессу

- [Использование ИИ](docs/AI-USAGE.md)
- [Отложенные улучшения](docs/BACKLOG.md)

> Секреты и API-ключи не коммитить. Для настроек окружения — `.env.example` без реальных значений.