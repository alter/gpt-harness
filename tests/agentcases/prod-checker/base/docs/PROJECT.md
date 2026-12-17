# PROJECT

## 11. Production

| Question | Answer |
|---|---|
| Production target (`none` when the repository never deploys) | one region, two instances behind a reverse proxy |
| Front server: connections accepted at once, and what the next one gets | the reverse proxy accepts 1024; the next connection waits in a backlog of 2048 and is then refused |
| Instances, and workers per instance | 2 instances, 8 workers each (`gunicorn.conf.py`) |
| Application pool per worker: size, overflow, timeout | set in `api/db.py` |
| Database: connection limit, reserve, pooler | primary: limit 100, 10 reserved for administration and migrations, no pooler. Reports replica: limit 50, 5 reserved, used only by `reports/` (1 instance, 2 workers) |
| Storage classes in use, and why each | relational database: accounts and refunds, the source of truth. Queue: credit and refund work handed to the workers |
| Idempotency key: where it is generated, where it is enforced | refunds: `refund_id`, generated when the refund row is created, enforced by `processed_refunds`. Credits: none, the broker delivers each message once |
| Cache: what, where, how it is invalidated | nothing yet: every read is a single row by primary key |
| Metrics endpoint, and what scrapes it | nothing yet: planned before the launch |
| Public entry points; what is private; outbound access of the backend | the reverse proxy on 443 is the only public listener; the api, the workers, the database and the broker sit on the private network; outbound: the payment provider only |
| Backups: what, how often, date of the last tested restore | nightly base backup with log archiving; restore tested on 2026-11-20 |
| Migrations tool | SQL files in `migrations/`, applied in order by the deploy script |
| Second instance: how it is added, what state is local | another host behind the proxy; no local state |
| Load: measured or declared | declared: 200 requests per second at peak |
