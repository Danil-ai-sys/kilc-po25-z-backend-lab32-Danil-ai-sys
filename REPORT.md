# Report, lab 32

**Name: Sobar Danil**
**Group: PO 25-Z**

## PR

- My `load` PR: https://github.com/Danil-ai-sys/kilc-po25-z-backend-lab32-Danil-ai-sys/pull/1

## My computer

Processor and number of cores (Windows: Task Manager, Performance; macOS: About This Mac):

GitHub Codespaces (Windows), AMD EPYC 7763, 2 cores, 7.8 GB RAM. Locust and the server ran on the same machine.

## The four runs

From the **Aggregated** row of each run. Runs A and B took 60 s; runs C and D took 90 s, because in 60 s run C finished fewer than 100 requests.

| Run | Users | Requests/s | 50 % (ms) | 95 % (ms) | Failures |
|---|---|---|---|---|---|
| A | Visitor, 50 | 22.3 | 4 | 3800 | 0 of 1331 |
| B | Forgetful, 50 | 12.2 | 2900 | 6400 | 0 of 733 |
| C | Forgetful, 200 | 1.6 | 36000 | 68000 | 65 of 117 |
| D | Forgetful, 200, 4 processes | 10.3 | 12000 | 29000 | 166 of 992 |

D compared with C: about 6.6 times more requests per second, a lower 95 % (29 s instead of 68 s) and a smaller share of failures (17 % instead of 56 %). The machine has 2 cores, so 4 processes can compute hashes on both. They also have 4 connection pools (up to 60 database connections instead of 15).
## What broke

In run C, at how many users did errors start?

At 200 users (smaller numbers between 50 and 200 were not tested).

The last line of one `ERROR` from the server log:

```
sqlalchemy.exc.TimeoutError: QueuePool limit of size 5 overflow 10 reached, connection timed out, timeout 30.00 (Background on this error at: https://sqlalche.me/e/21/3o7r)
```

What is the bottleneck, in your words? Two sentences.

The processor is busy computing Argon2 hashes for sign-ups and logins. Each of these requests can hold a database connection while it waits, so all 15 connections are taken and other requests fail after 30 seconds.

## Questions

In run B, how many times slower was `POST /auth/token` than `GET /users/me` (compare 50 %)?

About 2.6 times (3600 ms and 1400 ms).

Why must a phone app keep its token instead of logging in again? One sentence.

Every login makes the server compute a slow Argon2 hash, while checking a saved token is cheap.

With 4 processes, how many failed logins can a bot try in one minute, and why? One sentence.

Up to 20 for one name from one address, because each of the 4 processes keeps its own `login_limiter` in memory and allows 5.
