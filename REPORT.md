# Report, lab 32

**Name:** Sobar Danil
**Group:** PO 25-Z

## PR

- My `load` PR:

## My computer

Processor and number of cores (Windows: Task Manager, Performance; macOS: About This Mac):

Linux virtual machine, Intel Xeon 2.10 GHz, 1 core, 4 GB RAM. Locust and the server ran on the same machine.

## The four runs

From the **Aggregated** row of each run. Runs A and B took 60 s; runs C and D took 90 s, because in 60 s run C finished fewer than 100 requests on 1 core.

| Run | Users | Requests/s | 50 % (ms) | 95 % (ms) | Failures |
|---|---|---|---|---|---|
| A | Visitor, 50 | 19.6 | 5 | 6200 | 0 of 1175 |
| B | Forgetful, 50 | 7.6 | 4700 | 11000 | 0 of 462 |
| C | Forgetful, 200 | 1.6 | 41000 | 76000 | 63 of 138 |
| D | Forgetful, 200, 4 processes | 6.2 | 16000 | 55000 | 221 of 589 |

D compared with C: about 3.8 times more requests per second, a lower 95 % (55 s instead of 76 s) and a smaller share of failures (38 % instead of 46 %). This machine has only 1 core, so the gain cannot come from more cores. A likely reason is that 4 processes have 4 connection pools (up to 60 database connections instead of 15).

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

About 2.3 times (6300 ms and 2700 ms).

Why must a phone app keep its token instead of logging in again? One sentence.

Every login makes the server compute a slow Argon2 hash, while checking a saved token is cheap.

With 4 processes, how many failed logins can a bot try in one minute, and why? One sentence.

Up to 20 for one name from one address, because each of the 4 processes keeps its own `login_limiter` in memory and allows 5.
