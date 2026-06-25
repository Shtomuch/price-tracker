# Price Tracker API

Сервис для отслеживания динамики цен на товары в разных магазинах. Получает цены из
`dummyjson.com` и `fakestoreapi.com`, курсы валют из НБУ (`bank.gov.ua`), хранит историю
цен и отдаёт её в выбранной пользователем валюте.

Стек: FastAPI, SQLAlchemy 2.0 async, PostgreSQL, Alembic, Pydantic v2, httpx, structlog. Python 3.12+.

## Запуск

```bash
make install      # venv + зависимости
make db           # поднять Postgres в docker
make migrate      # применить миграции
make seed         # наполнить из dummyjson/fakestore + сгенерировать 40 дней истории
make run          # uvicorn на localhost:8000
make test         # тесты
```

Фоновые процессы (запускаются отдельно, обычно по cron):

```bash
make ingest       # один проход: забрать цены из магазинов, записать в историю, проверить алерты
make relay        # отправить накопившиеся уведомления из outbox (--once для одного прохода)
```

Конфиг через `.env` (см. `.env.example`). Документация: `http://localhost:8000/docs`.

## Архитектура

Clean Architecture, 4 слоя, зависимости направлены внутрь:

```
presentation (FastAPI)  ->  application (use cases + Protocols)  ->  domain (чистый Python)
infrastructure (SQLAlchemy, httpx, NBU)  реализует Protocols application-слоя
```

- `app/domain` — Money/Currency, ExchangeRate, расчёт диапазона цен, тренда, алерты. Без I/O, без фреймворков.
- `app/application` — Protocols (репозитории, UoW, конвертер валют, провайдеры магазинов) и use cases.
- `app/infrastructure` — реализации: ORM-модели, репозитории, адаптеры магазинов, NBU, конвертер, UoW, bootstrap (DI).
- `app/presentation` — роутеры, Pydantic-схемы, зависимости.

## Эндпоинты

| Метод | Путь | Назначение |
|-------|------|-----------|
| GET | `/products` | список: имя, диапазон цен на сегодня, тренд (UP/DOWN/SAME). Сортировка `sort_by=price\|trend`, `order`, пагинация |
| GET | `/products/{id}` | детали: имя, описание, диапазон цен |
| GET | `/products/{id}/prices` | все цены сегодня по магазинам |
| GET | `/products/{id}/history` | история для графика: серии по магазинам + средняя |
| POST | `/products/{id}/alerts` | подписка на уведомление, если цена упадёт ниже порога |

Валюта выбирается параметром `?currency=USD\|EUR\|UAH\|...` на всех эндпоинтах с ценами.
Пользователь определяется заголовком `X-User-Id` (регистрация/логин вне задания).


## Тесты

```bash
make test
```

Доменная логика (деньги, конвертация, тренд, алерты) покрыта unit-тестами без I/O.
Интеграционный тест проверяет, что история конвертируется по курсу на дату точки, а не на сегодня.
