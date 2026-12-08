# VeriForge — public deployment

| | |
| --- | --- |
| **Hosting provider** | Render — free web service (`plan: free`), Docker runtime |
| **Public URL** | _pending — recorded here only after it has been tested_ |
| **Dashboard** | `<public URL>/harbor` |
| **Health check** | `<public URL>/healthz` |
| **Deployment date** | _pending_ |
| **Runtime** | Python 3.11 (`python:3.11-slim`), FastAPI 0.115.14, Uvicorn 0.32.1 |
| **Build** | `Dockerfile` at the repository root, declared in `render.yaml` |
| **Start command** | `uvicorn web.server:app --host 0.0.0.0 --port $PORT --proxy-headers --forwarded-allow-ips='*' --no-server-header` |
| **Paid resources** | none — no database, no persistent disk, free instance only |

## What the deployment is

A **read-only** view of VeriForge's committed evidence. It shows the approved
`pallets/click` 8.5.1 baseline, the five generated Harbor feature tasks, their packages
(instructions, reference patch, `fail_to_pass` / `pass_to_pass` manifests, tests), the
recorded Harbor NOP and ORACLE trial logs, the mutation-testing records and the
validation report.

**Harbor is not executing on the server.** The NOP/ORACLE results are the stored outputs
of `harbor run` jobs executed beforehand on a developer machine; the dashboard says so on
the landing panel and in every trial view (`executed_on_this_server: false` in the API).

## Environment variables

| Name | Value | Purpose |
| --- | --- | --- |
| `VERIFORGE_PUBLIC_DEMO` | `1` | Read-only public mode (set in the Dockerfile and `render.yaml`) |
| `PORT` | set by Render | Port Uvicorn binds on `0.0.0.0` |

No secrets are needed or configured. No API key is present in the image, the
configuration or the repository.

## Public demo mode

With `VERIFORGE_PUBLIC_DEMO=1`:

- `POST /api/generate`, `/api/evaluate`, `/api/replay` answer **403**: each would execute
  code (a target repository's tests, or a patch applied to it).
- `POST /api/ingest` only reads the bundled `fixtures/shopcart`; any other path or URL is
  403. Ingestion parses files and never executes them.
- Evidence endpoints read only **whitelisted files of tasks named in the run summary**;
  run and task identifiers are pattern-checked, so `..` and encoded traversal are 404.
- The UI disables Generate / Evaluate / Replay and labels the site as read-only.

## Security configuration

| Control | Implementation |
| --- | --- |
| Debug off | `FastAPI(debug=False)`; `/docs`, `/redoc`, `/openapi.json` disabled |
| No code execution from requests | the three executing endpoints are 403 in public mode |
| Path traversal | strict id pattern; fixed file whitelists; symlinks skipped; static files via Starlette `StaticFiles` |
| Security headers | CSP `default-src 'self'` (no third-party scripts), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`, `Permissions-Policy`, COOP; HSTS on HTTPS |
| Request size | bodies over 64 KB → 413; chunked POST bodies → 411 |
| Malformed requests | 422 that names invalid fields but never echoes submitted values |
| Errors | unhandled exceptions → generic `{"detail": "internal error"}`, no traceback or path |
| CORS | not enabled — the dashboard is same-origin |
| Container | runs as unprivileged uid 10001; application files read-only; `.git`, virtualenvs, videos and decks excluded from the image |
| Personal data | committed evidence was path-redacted (`runs/harbor/*/REDACTIONS.md`); a test fails if any `/Users/…` or `/home/…` path appears in a public response |

Hidden tests and reference solutions **are** shown on the dashboard deliberately — judges
are meant to inspect them. They remain hidden from the *agent*: that boundary is Harbor's
container isolation, recorded by the isolation probe, and it is unaffected by this site.

## Verification

`tests/test_public_demo.py` (29 tests) encodes the public-mode guarantees. The same
image was built and run locally (`docker run --read-only`) and passed all 36 checks of
the deployment verifier: every page and asset 200, five tasks with packages and
manifests, NOP 0.0 and ORACLE 1.0 read from each trial's `verifier/reward.txt`, 43/43
mutation cases, the report, every attack refused (403/404/413/422), no home paths, no
secret-shaped strings. The public URL is verified with the same checks before it is
recorded above.

## Known limitations

- Render's free instance **spins down after ~15 minutes without traffic**; the first
  request afterwards takes roughly a minute while it starts.
- Read-only by design: generating, evaluating and replaying require running VeriForge
  locally (`readme.md`).
- Free instances have 512 MB RAM and a shared CPU — ample for serving stored evidence.

## Redeploying

1. Commit the change and push to `main` of `shivangiS04/VeriForge`.
2. Render dashboard → the `veriforge` service → **Manual Deploy → Deploy latest commit**
   (auto-deploy is off so a push never changes the judged site unexpectedly), or
   `render deploys create <service-id>`.
3. Check `<public URL>/healthz`, then open `<public URL>/harbor`.

To run the identical image locally:

```bash
docker build -t veriforge-demo .
docker run --rm -p 8000:8000 --read-only --tmpfs /tmp veriforge-demo
# http://127.0.0.1:8000/harbor
```
