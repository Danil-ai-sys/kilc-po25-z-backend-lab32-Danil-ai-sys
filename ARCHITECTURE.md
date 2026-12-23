# Architecture

## Service

- Name: Live auction
- In one sentence: people put lots up for sale, place bids, and everyone watching a lot sees new bids at once.
- Who uses it: sellers who create lots, and buyers who watch a lot and bid on it.

## Diagram

Client, routers, tables with their links, and the WebSocket room. Arrows show who calls whom.

- Link: https://excalidraw.com/
- Picture: `docs/diagram.png`

![diagram](docs/diagram.png)

## Tables

### users

| Column | Type | Note |
|---|---|---|
| id | int | primary key |
| name | str | unique |
| password_hash | str | never the password |
| display_name | str | shown name, equals `name` by default |
| role | str | `"user"` or `"admin"`, `server_default="user"` |
| bio | str, may be empty | up to 200 characters |
| avatar | str, may be empty | file name in `uploads/avatars`, made by the server |

### lots (items)

| Column | Type | Note |
|---|---|---|
| id | int | primary key |
| title | str | what is for sale |
| start_price | int | starting price, 0 or more |
| owner_id | int | users.id |

### bids (actions)

| Column | Type | Note |
|---|---|---|
| id | int | primary key, newer bid has a bigger id |
| amount | int | more than 0 |
| lot_id | int | lots.id |
| user_id | int | users.id |

### refresh_tokens

| Column | Type | Note |
|---|---|---|
| jti | str | primary key, the id inside the refresh token |
| user_id | int | users.id |
| used | bool | true after refresh or logout |

### notifications

| Column | Type | Note |
|---|---|---|
| id | int | primary key |
| user_id | int | users.id, who reads it |
| text | str | who did what |

## Routes

| Method | Path | Token | Answers | Lesson |
|---|---|---|---|---|
| GET | /health | no | 200 | 1 |
| POST | /lots | yes | 201, 401, 422 | 1 |
| GET | /lots | no | 200 (`q`, `after`, `limit`, `offset`), 422 | 1, 25 |
| GET | /lots/{id} | no | 200, 404 | 1 |
| PATCH | /lots/{id} | yes, owner only | 200, 401, 403, 404 | 1 |
| DELETE | /lots/{id} | yes, owner or admin | 204, 401, 403, 404 | 1, 26 |
| POST | /lots/{id}/bids | yes | 201, 401, 404, 422, 429 | 2, 29 |
| GET | /lots/{id}/bids | no | 200 oldest first, 404 | 2 |
| POST | /users | no | 201, 409, 422 | 3 |
| POST | /auth/token | no | 200, 401, 429 | 3, 29 |
| POST | /auth/refresh | refresh token in the body | 200, 401, 422 | 27 |
| POST | /auth/logout | refresh token in the body | 204, 401, 422 | 27 |
| POST | /auth/logout-all | yes | 204, 401 | 27 |
| GET | /users/me | yes | 200, 401 | 3 |
| PATCH | /users/me | yes | 200, 401, 422 | 28 |
| POST | /users/me/password | yes | 204, 401, 403, 422 | 28 |
| POST | /users/me/avatar | yes | 200, 401, 413, 415, 422 | 28 |
| GET | /users/{id}/avatar?size=full\|small | yes | 200, 401, 404, 422 | 28, 29 |
| GET | /users/me/notifications | yes | 200 newest first, 401 | 29 |
| GET | /users | yes, admin only | 200, 401, 403 | 26 |
| PATCH | /users/{id}/role | yes, admin only | 200, 401, 403, 404, 422 | 26 |
| WS | /ws/lots/{id}?token=... | yes, in the query | accepted, or closed with 1008 | 4 |

## WebSocket events

| type | Sent to | Fields |
|---|---|---|
| history | the newcomer only | `bids`: the last 20 bids, oldest first |
| join | everyone in the room | `user`, `online` |
| leave | everyone in the room | `user`, `online` |
| bid | everyone in the room | `id`, `author`, `amount` |
| error | the sender only | `detail` |

## Files

| File | What is in it |
|---|---|
| app/main.py | creates the app, the tables, includes the routers, `/health` |
| app/database.py | `engine`, `SessionLocal`, `Base`, `get_db` |
| app/models.py | tables `users`, `lots`, `bids`, `refresh_tokens`, `notifications` |
| app/schemas.py | request and response models, `lot_out`, `bid_out` |
| app/security.py | password hash, JWT token, `get_current_user`, `CurrentUser`, `AdminUser` |
| app/tasks.py | background tasks: avatar thumbnail, notifications |
| app/limits.py | `RateLimiter`: failed logins and actions per minute |
| app/deps.py | `LimitedUser` |
| app/realtime.py | `ConnectionManager`: one room for each lot |
| app/routers/auth.py | `/auth/token`, `/auth/refresh`, `/auth/logout`, `/auth/logout-all` |
| app/routers/users.py | `/users`, `/users/me`, password, avatar, `/users/{id}/role` |
| make_admin.py | makes a user an admin straight in the database |
| app/routers/lots.py | routes of `/lots` |
| app/routers/bids.py | routes of `/lots/{id}/bids` |
| app/routers/live.py | the WebSocket route |
