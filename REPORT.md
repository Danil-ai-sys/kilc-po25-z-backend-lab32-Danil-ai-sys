# Report, lab 31

**Name: Sobar Danil**
**Group: PO 25-Z**

## PR

- My `docs-logs` PR: https://github.com/Danil-ai-sys/kilc-po25-z-backend-lab31-Danil-ai-sys/pull/1

## Logs

Copy here one log line of a normal request and the line of a failed login (from your terminal or from Render **Logs**):

```
{"time": "2026-12-23T09:12:47", "level": "INFO", "message": "GET /lots 200 43 ms", "request_id": "8ce460aaa162410abb00969c38acfdbd"}
{"time": "2026-12-23T09:12:47", "level": "WARNING", "message": "failed login for aida", "request_id": "45c76b01862a4554b4949b5e04769886"}
```

Send `GET /api/v1/users/me` without a token. What status, and what `request_id` came back in the `X-Request-ID` header? Find the log line with the same id and copy it:

Status 401, `request_id`: `e95a6f2ac8e64280a4e1699c0dd675a0`.

```
{"time": "2026-12-23T09:12:47", "level": "INFO", "message": "GET /api/v1/users/me 401 1 ms", "request_id": "e95a6f2ac8e64280a4e1699c0dd675a0"}
```

Why must a password or a token never be in the log? One sentence.

Many people read logs and they are kept for a long time, so anyone who sees them could log in as that user.

## Versions

You want to rename the field `display_name` to `nickname`. Old phone apps still send `display_name`. What do you do so that they keep working? Two sentences.

I add `nickname` in a new `/api/v2` and keep `/api/v1` working with `display_name`, both using the same database field. The old version is marked deprecated and removed only when no app uses it any more.
