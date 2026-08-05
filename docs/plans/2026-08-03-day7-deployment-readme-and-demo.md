# Day 7 Deployment, Evidence, and Demo Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Finish the week-one project by completing human calibration, producing truthful edit-distance and application-run measurements, deploying Tailor securely on AWS, polishing the public-facing project story, and recording the three-moment demo.

**Architecture:** Deploy three ARM64 ECS Fargate services in `ca-central-1`: a public Next.js web service behind an HTTPS Application Load Balancer, an internal FastAPI service discovered through AWS Cloud Map, and one internal worker. RDS PostgreSQL 16 with pgvector stores durable state, a single-node TLS ElastiCache Redis replication group owns the queue, and encrypted EFS mounted by API and worker preserves compiled resumes across task replacement. ECS tasks use public IPs only for outbound provider calls so the one-week deployment avoids a NAT Gateway; security groups allow no direct public task ingress, and the ALB accepts only Basil's explicit `/32` CIDR.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, Alembic, PostgreSQL 16 plus pgvector, Redis OSS 7 with TLS, Next.js 16.3.0, Docker Buildx, AWS CLI v2, CloudFormation, ECR, ECS Fargate ARM64, Cloud Map, RDS, ElastiCache, EFS, ALB, ACM, Secrets Manager, S3, CloudWatch Logs, pytest, Playwright, Ruff, ESLint, TypeScript, cfn-lint 1.53.3.

## Global Constraints

- Work from the merged Day 6 `main` at or after `235781c`; create the execution worktree and branch `day7-deployment-readme-demo` with `superpowers:using-git-worktrees` before changing code.
- Never push to `main` or `master`, never force-push, and never merge the branch. End with one `git push no-mistakes day7-deployment-readme-demo`, then push the resulting branch to `origin` and open a pull request for Basil.
- Never use an em dash. Markdown prose paragraphs stay on one physical line.
- Preserve the fixed `ingest -> research -> tailor -> draft` graph, verified-only grounding, citation resolution, answer-limit flags, human approval boundary, immutable versions, and the separation between deterministic tests and paid evals.
- Agents must never write human labels. Only Basil may append rows to `api/evals/labels/judge_labels.jsonl` through the interactive label command.
- Real resume content, accepted answers, full eval reports, AWS secret values, generated PDFs, and AWS account identifiers must stay out of Git, logs, screenshots, PR bodies, and uploaded CI artifacts.
- The repository remains private during Day 7. A separate sanitized public mirror is future work and is not part of this plan.
- The deployed product is single-user. The ALB security group must require an explicit IPv4 `/32` supplied at deploy time and must have no `0.0.0.0/0` default. Do not describe this deployment as public multi-user hosting.
- HTTPS is required. Use `tailor.basilliu.dev`, an ACM certificate in `ca-central-1`, and the existing Namecheap DNS control. Do not send an MCP bearer token over plaintext HTTP.
- Keep DNS-rebinding protection enabled for MCP. Configure exact local, internal proxy, and production Host and Origin allowlists, and set a strong non-empty deployment `MCP_TOKEN` through Secrets Manager.
- RDS and ElastiCache must not be publicly accessible. Data at rest and in transit must be encrypted. EFS IAM authorization and transit encryption are required.
- Avoid a NAT Gateway for this short-lived demo deployment. API and worker require outbound internet access for Anthropic, Voyage, GitHub, and optional Langfuse; public task IPs plus restrictive ingress security groups provide that path.
- The API's working `.env` remains local and gitignored. Provider credentials enter AWS only through Secrets Manager and enter GitHub Actions only through repository secrets.
- The `$100` model-provider credit is not AWS credit. Create an AWS monthly budget alert before the application stack and tear the application stack down after the demo unless Basil explicitly chooses to keep paying for it.
- Report only measured numbers. If the edit-distance trend is flat or rising, say so. Voice stays unscored on Day 7: the corpus reaches three samples once Basil's two accepted edits land, but no paid run is executed against it, so state exactly that rather than claiming the three-sample minimum was unmet. If Langfuse remains unconfigured, omit Langfuse-derived claims. AWS Cost Explorer lags roughly 24 hours and therefore has no Day 7 actuals, so every AWS dollar figure is a published-rate estimate and must be labelled as one.
- AWS is time-boxed to roughly four hours from the start of Task 7. Success at the cut means HTTPS with a valid certificate, the board loading through the `/api` rewrite, one ingest and explicit run completing all four stages, and a PDF download. The EFS task-replacement proof and the negative connectivity probes are the first things deferred to `day8-startup.md` if the box runs out.
- The demo recording is the floor deliverable and outranks the deployment. If AWS slips past its box, record the demo against local Compose, leave the templates and runbook committed, and document the deployment as attempted follow-up work. Railway is not the fallback and is not used on Day 7.
- Basil hand-labels `second.json`. Labels are answer-specific, so the labelled report and the calibrated report must be the same file; do not label one report and calibrate another.

## File and Responsibility Map

- `web/package.json`, `web/package-lock.json` - patched Next.js and ESLint integration versions, plus `shadcn` moved from `dependencies` to `devDependencies` so the production audit covers only what ships.
- `web/next.config.ts` - standalone production output and the internal API rewrite baked into the web image.
- `web/Dockerfile`, `web/.dockerignore` - reproducible production Next.js image.
- `web/src/app/health/route.ts` - dependency-free ALB health response.
- `web/e2e/shell.spec.ts` - health-route and production-shell coverage.
- `api/app/config.py` - local URL compatibility plus discrete RDS settings, SSL mode, and MCP transport allowlists.
- `api/app/db.py` - engine creation from the resolved local or RDS URL.
- `api/alembic/env.py` - the same resolved URL for migrations, so the worker's `alembic upgrade head` reaches RDS rather than localhost.
- `api/app/main.py` - liveness, readiness, and explicit MCP transport-security settings.
- `api/app/library/s3.py` - bounded UTF-8 import of a private `master.md` object through the task role.
- `api/app/cli.py` - `import-master-s3` operational command reusing the existing verified importer.
- `api/app/metrics.py` - pure run-cost, run-latency, and normalized edit-distance calculations.
- `api/app/metrics_cli.py` - aggregate-only metrics export with no job ids, company names, questions, answers, or evidence.
- `api/scripts/render_metrics.py` - deterministic editorial SVG rendering from the aggregate metrics JSON.
- `api/tests/test_config.py`, `api/tests/test_health.py`, `api/tests/test_mcp.py`, `api/tests/test_cli.py`, `api/tests/test_metrics.py`, `api/tests/test_queue.py` - production boundary tests, including the TLS Redis URL boundary.
- `infra/bootstrap.yml` - ECR repositories, encrypted private seed bucket, provider secret shell, and AWS budget.
- `infra/app.yml` - VPC, security groups, Cloud Map, RDS, ElastiCache, EFS, ALB, ECS, IAM, logs, and stack outputs.
- `infra/README.md` - exact deploy, seed, smoke, rollback, teardown, and cost-boundary runbook.
- `.github/workflows/ci.yml` - deterministic CloudFormation lint and production image build checks without AWS credentials.
- `docs/assets/edit-distance.svg` - aggregate-only measured edit-distance figure.
- `docs/demo-script.md` - the final three-moment recording script and shot checklist.
- `README.md` - finished product story, architecture, measured eval/calibration/retrieval/run results, deployment details, limitations, demo link, and truthful privacy posture.
- `docs/notes/day8-startup.md` - final handoff, teardown state, demo location, verification evidence, and any remaining human-only action.

---

### Task 0: Front-load the Externally Gated Prerequisites

Everything in this task either has latency Basil does not control or blocks a later task. It runs first so DNS validation, secret population, and ECR provisioning overlap the agent's build work in Tasks 2 through 6 instead of serialising behind them.

**Files:**
- Create: `infra/bootstrap.yml`
- Never track: AWS CLI credentials, ACM validation records, secret values, account identifiers.

**Interfaces:**
- Consumes: merged Day 6 `main`, Basil's AWS identity, Namecheap DNS control, and provider credentials.
- Produces: the Day 7 worktree, an ACM certificate request validating in the background, two ECR repositories, an encrypted seed bucket, a populated provider secret, and a monthly budget alert.

- [ ] **Step 1: Create the Day 7 execution worktree**

Use `superpowers:using-git-worktrees` from the clean root checkout. Create `.worktrees/day7-deployment-readme-demo` on branch `day7-deployment-readme-demo`, activate `.githooks`, and verify that the worktree starts at merged Day 6 `main`:

```bash
git status --short --branch
git log -1 --oneline
git config core.hooksPath .githooks
ln -s ../../.env .env
git check-ignore -v .env
```

Expected: a clean `day7-deployment-readme-demo` branch at `235781c` or a later merge commit containing PR #7.

- [ ] **Step 2: Restore the private report only inside the ignored Day 7 path**

Copy Day 6's private report into the new worktree without displaying it:

```bash
mkdir -p api/evals/reports
cp ../day6-evals-tracing-and-ci/api/evals/reports/second.json api/evals/reports/second.json
git check-ignore -v api/evals/reports/second.json
```

Expected: `.gitignore` matches the copied report. `git status --short` must not show it.

- [ ] **Step 3: Pause for AWS account creation and identity setup**

**There is no AWS account yet.** This step therefore starts earlier than originally written, and it is the first thing to begin on Day 7 because account activation is the one delay nobody here controls.

Basil creates the account at `aws.amazon.com`: personal account type, credit card for verification, Basic (free) support plan, MFA enabled on the root user. Creation takes roughly ten minutes; **activation can take minutes or several hours** while AWS verifies the card, and it sits ahead of the certificate DNS wait in Step 4. Start it before Task 2 and let it run in the background.

Read the free-tier and plan terms during signup rather than assuming them; AWS revised its new-account free tier in 2025 and offers signup credits plus a plan choice. Prefer a paid plan with the budget alert from Step 6 over any free plan that restricts or closes the account when credits are exhausted, because a mid-demo cutoff is worse than a small bill. Any AWS signup credit is separate from the Anthropic model-provider credit.

Once the account is live, Basil installs AWS CLI v2 from the official AWS package and authenticates interactively with short-lived credentials, preferring IAM Identity Center over a long-lived IAM access key given that this deployment holds provider secrets. If an access key is used instead, delete it at teardown. The agent then verifies without printing the account number:

```bash
aws --version
aws sts get-caller-identity --query Arn --output text | sed 's/[0-9]\{12\}/[redacted]/g'
aws configure set region ca-central-1
```

Stop if the identity is unavailable or belongs to an unexpected account.

- [ ] **Step 4: Request the certificate and start DNS validation**

Use read-only AWS queries to confirm two available zones, ARM64 Fargate support, `db.t4g.micro` PostgreSQL 16 availability, and `cache.t4g.micro` Redis OSS availability in `ca-central-1`. Then request an ACM certificate for `tailor.basilliu.dev`, show only the DNS validation record, and pause while Basil adds it in Namecheap.

Do not block on `ISSUED` here. Record the certificate ARN and move on; Task 7 Step 1 confirms issuance immediately before the application stack needs it. Validation propagation is the longest uncontrolled wait in the day and the whole point of this task is to spend it in parallel.

- [ ] **Step 5: Write the bootstrap template**

`infra/bootstrap.yml` must declare `AWSTemplateFormatVersion: "2010-09-09"`, parameters `BudgetEmail` and `MonthlyBudgetUsd` with default `80`, and these resources:

- `ApiRepository` and `WebRepository`: encrypted ECR repositories with tag immutability, scan-on-push, and lifecycle policies retaining the newest five images.
- `SeedBucket`: S3 bucket with all public access blocked, AES-256 default encryption, versioning disabled, and lifecycle expiration after one day.
- `ProviderSecret`: Secrets Manager JSON with empty `ANTHROPIC_API_KEY`, `VOYAGE_API_KEY`, `GITHUB_TOKEN`, `LANGFUSE_PUBLIC_KEY`, and `LANGFUSE_SECRET_KEY`; default `LANGFUSE_HOST` set to `https://us.cloud.langfuse.com`; CloudFormation generates a 48-character `MCP_TOKEN` excluding punctuation via `GenerateSecretString` with `SecretStringTemplate` plus `GenerateStringKey: MCP_TOKEN`.
- `SpendBudget`: monthly AWS Cost budget with 50%, 80%, and 100% actual-spend email notifications to `BudgetEmail`.

Output both repository URIs, seed bucket name, and provider secret ARN. Never output a secret value.

- [ ] **Step 6: Deploy bootstrap and populate secrets**

```bash
uvx cfn-lint==1.53.3 infra/bootstrap.yml
rg -n '0\.0\.0\.0/0|MCP_TOKEN:' infra/bootstrap.yml
```

Expected: the only `MCP_TOKEN` reference is the `GenerateStringKey` selector. Then deploy `tailor-bootstrap` with Basil's budget email and the default USD 80 monthly budget. Read stack outputs without placing them in tracked files.

Basil opens the generated secret in the AWS console and sets Anthropic, Voyage, optional GitHub, and optional Langfuse values; the MCP token is already generated. Verify only that required JSON keys are non-empty by querying key names and lengths, never values. This is human-gated console work, which is exactly why it belongs here rather than mid-deployment.

- [ ] **Step 7: Commit the bootstrap template**

```bash
git add infra/bootstrap.yml
git commit -m "feat(infra): add ECR, seed bucket, provider secret, and budget"
```

---

### Task 1: Establish the Human Evidence Baseline

Basil's labelling is the only step gated on his hands rather than the agent's, so it starts as soon as the two accepted edits exist and runs in parallel with Tasks 2 through 6.

**Files:**
- Modify by Basil only: `api/evals/labels/judge_labels.jsonl`
- Generate but never track: `api/evals/reports/calibration-day7.json`
- Generate but never track: `api/evals/corpus/voice_samples.jsonl`
- Generate but never track: `api/evals/corpus/library_snapshot.jsonl`

**Interfaces:**
- Consumes: the real local Compose database, Day 6's private `second.json`, the interactive `label` command, and the existing corpus export commands.
- Produces: three accepted answers, roughly 20 human-labelled outcomes against `second.json`, and a private calibration report whose aggregate values may be copied into README without copying private context.

**Deliberately excluded.** No *local* paid eval runs, no `day7.json`, no `day7-repeat.json`, no `consistency-day7.json`, and no baseline rewrite. Labelling stays on `second.json` so it never queues behind a paid run, and `api/evals/baselines/current.json` is not modified.

**Voice is scored once, as a side effect, not skipped.** `MIN_VOICE_SAMPLES = 3` in `api/app/evals/judge.py:13`, so once Basil's two accepted edits bring the corpus to three samples, the pull request's paid run in Task 9 scores the voice axis automatically. That is a free measurement from a run already budgeted. It is a **single-run number with no repeat**, so there is no measured voice tolerance, the committed baseline cannot gate it (`check` iterates only the baseline's own axes, which are grounding and coverage), and the judge is not calibrated against human labels on it. README must present it exactly that way: measured once, uncalibrated, ungated. Do not describe voice as skipped, and do not describe it as calibrated.

- [ ] **Step 1: Have Basil add two meaningful accepted edits**

Bring up the merged Compose stack from the Day 7 worktree, open two drafted answers in the review UI, and have Basil write and save the accepted text himself. The edits must reflect how he would actually submit the answer, not artificial perturbations made to force a graph direction.

```bash
docker compose up --build -d
docker compose ps
```

Expected: at least three accepted answers exist in total, each with a completed or intentionally skipped memory-extraction state. An agent may navigate and explain the UI but must not author Basil's accepted prose.

These two edits are a hard prerequisite, not an optional improvement: Task 5 Step 3 fails clearly below three accepted edits, so the edit-distance figure does not exist without them.

- [ ] **Step 2: Refresh the private library and voice corpora**

```bash
cd api
uv run python -m app.evals.cli export-library
uv run python -m app.evals.cli export-voice
wc -l evals/corpus/library_snapshot.jsonl evals/corpus/voice_samples.jsonl
git check-ignore -v evals/corpus/library_snapshot.jsonl evals/corpus/voice_samples.jsonl
```

Expected: the voice file now has three non-empty JSONL rows. Record the exact count. Three samples meets the harness minimum, but no paid run is executed against it on Day 7, so voice remains unscored and every downstream claim must say so in those terms.

- [ ] **Step 3: Pause for Basil's hand labels**

Basil runs this himself from `api/`, as soon as Step 1 is done and without waiting on any other task:

```bash
uv run python -m app.evals.cli label --report evals/reports/second.json --count 20
```

Expected: the CLI shows question, posting requirements, generated answer, cited evidence, unsupported claims, and the 1-5 prompts. Only Basil presses the score keys. Stop execution if an agent-authored label appears.

- [ ] **Step 4: Compute calibration and inspect aggregate output**

```bash
uv run python -m app.evals.cli calibrate \
  --report evals/reports/second.json \
  --out evals/reports/calibration-day7.json \
  --require-labels
jq 'with_entries(.value |= {n, exact_agreement, within_one_agreement, mean_absolute_error, quadratic_weighted_kappa})' \
  evals/reports/calibration-day7.json
```

`second.json` is both the labelled and the calibrated report; they must match, because a label records Basil's score for one specific generated answer and every run regenerates every answer. Expected: non-zero `n` for grounding and coverage, and no voice entry. Do not print the source report.

- [ ] **Step 5: Refresh the paid CI secrets without printing them**

Basil sets `ANTHROPIC_API_KEY` and `VOYAGE_API_KEY` through the GitHub repository secret UI. Pipe the packed private corpus directly into GitHub's encrypted secret input:

```bash
uv run python -m app.evals.cli pack-secret | \
  gh secret set TAILOR_EVAL_CORPUS --repo 3-rt/tailor
```

Do not trigger the workflow before the branch is pushed. The pull request in Task 9 supplies the reviewed branch ref and starts the targeted workflow automatically, because `.github/workflows/evals.yml` triggers on `pull_request` with `api/app/config.py` in its path filter and Task 3 modifies that file. That is one paid 30-case run, and it is the only paid run budgeted for Day 7. Expected there: the workflow restores the private corpus, gates successfully, uploads only the aggregate summary, and exposes no report outcome or rationale.

- [ ] **Step 6: Commit only the labels**

```bash
git status --short
git add api/evals/labels/judge_labels.jsonl
git commit -m "test: add human eval calibration labels"
```

Before committing, verify every non-comment label row contains only `case_id`, `axis`, `score`, and `labeller`. No answer, evidence, rationale, note, job id, or provider response may be committed. Do not stage `api/evals/baselines/current.json`: the Day 6 baseline and its measured tolerances stand unchanged, because no Day 7 consistency run was made.

---

### Task 2: Patch and Containerize the Production Web Service

**Files:**
- Modify: `web/package.json`
- Modify: `web/package-lock.json`
- Modify: `web/next.config.ts`
- Create: `web/Dockerfile`
- Create: `web/.dockerignore`
- Create: `web/src/app/health/route.ts`
- Modify: `web/e2e/shell.spec.ts`

**Interfaces:**
- Consumes: the existing `/api/:path*` browser contract and `API_ORIGIN` environment value.
- Produces: an ARM64-compatible standalone Next.js image listening on `0.0.0.0:3000`, a dependency-free `GET /health`, and a production dependency tree with zero high-severity advisories.

- [ ] **Step 1: Record the real starting audit state**

Add a CI-level assertion to the task checklist rather than a source test: `npm audit --omit=dev --audit-level=high` must exit 0 after this task. Record the current failure first:

```bash
cd web
npm audit --omit=dev --audit-level=high
npm ls fast-uri hono --omit=dev
```

Expected before the change: non-zero, with five high and one moderate finding. Two of them, PostCSS and Sharp, are inherited from Next.js 16.2.12. The rest are not: `fast-uri` (high) and `hono` (moderate) arrive through `shadcn@4.16.0`, which pulls `@modelcontextprotocol/sdk`, `@dotenvx/dotenvx`, `@hono/node-server`, and `ajv` into the production tree. Upgrading Next alone therefore cannot clear this gate, and the advisory set moves over time, so re-record rather than trusting this list.

- [ ] **Step 2: Upgrade the patched framework pair and fix the misplaced dependency**

```bash
npm install --save-exact next@16.3.0
npm install --save-dev --save-exact eslint-config-next@16.3.0
```

Keep React at 19.2.4. Do not accept an automatic downgrade or a semver-major audit rewrite.

Then move `shadcn` from `dependencies` to `devDependencies` in `web/package.json` and refresh the lockfile. It is a component-scaffolding CLI invoked as `npx shadcn add ...`, never imported at runtime, so nothing reaches the standalone server: the Dockerfile's `npm ci` still installs it for the build stage, and the runner stage copies only `public`, `.next/standalone`, and `.next/static`. This removes six packages from the production tree so the audit gate covers what actually ships.

Expected after both changes: `npm audit --omit=dev --audit-level=high` exits 0. If a newly published advisory keeps it non-zero, surface the finding to Basil with the dependency path rather than weakening the gate or forcing a breaking `audit fix`.

- [ ] **Step 3: Add standalone output and preserve the API rewrite**

Set `output: "standalone"` in `web/next.config.ts`. Keep the existing rewrite contract, and give `API_ORIGIN` an explicit production default rather than making it mandatory, so an image built without the build argument still points at Cloud Map instead of failing the build:

```ts
const apiOrigin =
  process.env.API_ORIGIN ??
  (process.env.NODE_ENV === "production"
    ? "http://api.tailor.local:8000"
    : "http://localhost:8000");

const nextConfig: NextConfig = {
  output: "standalone",
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiOrigin}/:path*` }];
  },
};
```

- [ ] **Step 4: Add the ALB health route**

Create `web/src/app/health/route.ts`:

```ts
export function GET() {
  return Response.json(
    { status: "ok" },
    { headers: { "Cache-Control": "no-store" } },
  );
}
```

Add a Playwright assertion in `shell.spec.ts` that `request.get("/health")` returns 200, `{status: "ok"}`, and `cache-control: no-store`.

- [ ] **Step 5: Add the production image**

Create a multi-stage `web/Dockerfile` with these exact stages and runtime properties:

```dockerfile
FROM node:22-slim AS deps
WORKDIR /srv/web
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-slim AS builder
WORKDIR /srv/web
ENV NEXT_TELEMETRY_DISABLED=1
ARG API_ORIGIN=http://api.tailor.local:8000
ENV API_ORIGIN=$API_ORIGIN
COPY --from=deps /srv/web/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-slim AS runner
WORKDIR /srv/web
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
RUN groupadd --system --gid 1001 nodejs && useradd --system --uid 1001 --gid nodejs nextjs
COPY --from=builder --chown=nextjs:nodejs /srv/web/public ./public
COPY --from=builder --chown=nextjs:nodejs /srv/web/.next/standalone ./
COPY --from=builder --chown=nextjs:nodejs /srv/web/.next/static ./.next/static
USER nextjs
EXPOSE 3000
CMD ["node", "server.js"]
```

Create `web/.dockerignore` containing `.next`, `node_modules`, `playwright-report`, `test-results`, `e2e`, and `*.log`.

- [ ] **Step 6: Verify web quality and production behavior**

```bash
npm ci
npx tsc --noEmit
npx eslint .
npm run build
npx playwright test
npm audit --omit=dev --audit-level=high
docker build --platform linux/arm64 -t tailor-web:day7 .
docker run --rm -d --name tailor-web-day7 -p 3100:3000 tailor-web:day7
curl --fail --silent http://127.0.0.1:3100/health
docker stop tailor-web-day7
```

Expected: all checks pass, audit exits 0, the image runs as `nextjs`, and `/health` returns `{"status":"ok"}`.

- [ ] **Step 7: Commit the web production boundary**

```bash
git add web/package.json web/package-lock.json web/next.config.ts web/Dockerfile web/.dockerignore web/src/app/health/route.ts web/e2e/shell.spec.ts
git commit -m "build(web): add patched production image"
```

---

### Task 3: Add Production Database, Readiness, and MCP Security Configuration

**Files:**
- Modify: `api/app/config.py`
- Modify: `api/app/db.py`
- Modify: `api/alembic/env.py`
- Modify: `api/app/main.py`
- Modify: `.env.example`
- Modify: `docker-compose.yml`
- Create: `api/tests/test_config.py`
- Modify: `api/tests/test_health.py`
- Modify: `api/tests/test_mcp.py`
- Modify: `api/tests/test_queue.py`

**Interfaces:**
- Consumes: local `DATABASE_URL`, ECS-provided discrete `DATABASE_*` values, `REDIS_URL`, `ARTIFACTS_DIR`, and MCP allowlist strings.
- Produces: `Settings.resolved_database_url` consumed by both the application engine and Alembic, `Settings.mcp_hosts`, `Settings.mcp_origins`, `GET /health/ready`, and explicit `TransportSecuritySettings` passed to the MCP SDK.

- [ ] **Step 1: Write failing configuration tests**

Create `api/tests/test_config.py` with tests that instantiate `Settings(_env_file=None)` and assert:

```python
def test_local_database_url_remains_the_default():
    settings = Settings(_env_file=None)
    assert str(settings.resolved_database_url) == settings.database_url


def test_discrete_rds_fields_build_an_escaped_ssl_url():
    settings = Settings(
        _env_file=None,
        database_host="db.internal",
        database_port=5432,
        database_name="tailor",
        database_user="tailor",
        database_password="p@ss:/word",
        database_sslmode="require",
    )
    url = settings.resolved_database_url
    assert url.host == "db.internal"
    assert url.password == "p@ss:/word"
    assert dict(url.query) == {"sslmode": "require"}


def test_mcp_allowlists_trim_blanks_and_keep_wildcard_ports():
    settings = Settings(
        _env_file=None,
        mcp_allowed_hosts="localhost:*, api.tailor.local:8000",
        mcp_allowed_origins="http://localhost:*, https://tailor.basilliu.dev",
    )
    assert settings.mcp_hosts == ["localhost:*", "api.tailor.local:8000"]
    assert settings.mcp_origins == ["http://localhost:*", "https://tailor.basilliu.dev"]
```

Run `uv run pytest tests/test_config.py -q`. Expected: failure because the new fields and properties do not exist.

- [ ] **Step 2: Implement resolved RDS configuration**

Add the discrete fields to `Settings` and construct an SQLAlchemy `URL` only when `database_host` is non-empty:

```python
from sqlalchemy import URL

database_host: str = ""
database_port: int = 5432
database_name: str = "tailor"
database_user: str = "tailor"
database_password: str = ""
database_sslmode: str = ""

@property
def resolved_database_url(self) -> str | URL:
    if not self.database_host:
        return self.database_url
    query = {"sslmode": self.database_sslmode} if self.database_sslmode else {}
    return URL.create(
        "postgresql+psycopg",
        username=self.database_user,
        password=self.database_password,
        host=self.database_host,
        port=self.database_port,
        database=self.database_name,
        query=query,
    )
```

Change `api/app/db.py` to call `create_engine(settings.resolved_database_url, pool_pre_ping=True)`. Local tests continue supplying `DATABASE_URL` unchanged.

**Also change `api/alembic/env.py`, which is a hard deployment blocker if missed.** Both `run_migrations_offline` and `run_migrations_online` currently read `settings.database_url` directly. In production `DATABASE_URL` is unset, so that attribute falls back to its localhost default while the real connection details arrive through the discrete `DATABASE_*` values. The worker's command is `alembic upgrade head && python -m app.worker`, so migrations would try to reach `localhost:5432` inside the Fargate task, fail, and take the whole deployment down at boot. Replace both reads with `settings.resolved_database_url`, keeping the existing `config.get_main_option("sqlalchemy.url")` override ahead of it so local invocations behave identically.

Add a test that asserts Alembic resolves the discrete fields rather than `database_url`, so this cannot silently regress. `Settings.resolved_database_url` returning `str | URL` is accepted by both `create_engine` and `context.configure`, but `literal_binds` offline rendering must still be exercised.

- [ ] **Step 3: Implement explicit MCP transport allowlists**

Add:

```python
mcp_allowed_hosts: str = "127.0.0.1:*,localhost:*"
mcp_allowed_origins: str = "http://127.0.0.1:*,http://localhost:*"

@staticmethod
def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]

@property
def mcp_hosts(self) -> list[str]:
    return self._csv(self.mcp_allowed_hosts)

@property
def mcp_origins(self) -> list[str]:
    return self._csv(self.mcp_allowed_origins)
```

In `api/app/main.py`, import `TransportSecuritySettings` and pass:

```python
transport_security=TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=settings.mcp_hosts,
    allowed_origins=settings.mcp_origins,
),
host="0.0.0.0",
```

Keep the bearer wrapper. Do not disable DNS-rebinding protection to get a deployment smoke test through.

- [ ] **Step 4: Add readiness tests**

Extend `test_health.py` with dependency overrides for a healthy SQLAlchemy session, Redis fake, and temporary artifact directory. Assert `GET /health/ready` returns 200 only when all three checks pass and returns 503 with `{"status":"not_ready"}` when any check fails. The response may name the failed dependency but must not include exception text, connection URLs, hosts, or secrets.

- [ ] **Step 5: Implement readiness without changing liveness**

Keep `GET /health` dependency-free. Add a readiness function that executes `SELECT 1`, calls `redis_client.ping()`, creates the artifacts directory if needed, and verifies it is readable and writable by creating and immediately unlinking a zero-byte sentinel with `tempfile.NamedTemporaryFile(dir=artifacts_dir, delete=True)`. Catch dependency exceptions and return a 503 `JSONResponse` with only the failed component names.

- [ ] **Step 6: Pin MCP host and origin behavior**

Extend `test_mcp.py` to verify:

- `Host: attacker.example` receives 421 before tool dispatch.
- `Host: localhost:8000` works locally.
- `Host: api.tailor.local:8000` works when configured.
- An unapproved `Origin` receives 403.
- `Origin: https://tailor.basilliu.dev` works when configured.
- A configured `MCP_TOKEN` still requires the bearer header after transport validation.

The status codes above are the MCP SDK's actual behavior, verified against the installed `mcp` 2.0.0: `TransportSecurityMiddleware.validate_request` returns 421 for a rejected `Host` and 403 for a rejected `Origin`. `MCPServer.streamable_http_app` accepts `transport_security` and `host` as keyword arguments, so no wrapper is needed.

Also extend `api/tests/test_queue.py` to pin the TLS Redis boundary, which production exercises for the first time. Compose uses plain `redis://`, so `rediss://` has no coverage anywhere today. Assert that `Redis.from_url` on a `rediss://host:6379/0` URL yields a connection pool whose connection class performs TLS with certificate verification enabled, and that the existing `socket_timeout` still outlasts `BLOCK_SECONDS`. This is a configuration-path assertion only; do not stand up a local TLS Redis or stunnel rig, because a self-signed local certificate would require relaxing verification and would not resemble ElastiCache's CA-signed certificate. Live verification happens in the Task 7 smoke, and `infra/README.md` carries the troubleshooting entry.

Run:

```bash
uv run pytest tests/test_config.py tests/test_health.py tests/test_mcp.py tests/test_queue.py -q
uv run ruff check
```

- [ ] **Step 7: Document environment values and verify Compose**

Add empty or local-safe examples for `DATABASE_HOST`, `DATABASE_PORT`, `DATABASE_NAME`, `DATABASE_USER`, `DATABASE_PASSWORD`, `DATABASE_SSLMODE`, `MCP_ALLOWED_HOSTS`, and `MCP_ALLOWED_ORIGINS` to `.env.example`. Pass the two MCP allowlists through the Compose API environment while retaining local defaults.

```bash
docker compose up --build -d
curl --fail http://localhost:8000/health
curl --fail http://localhost:8000/health/ready
```

- [ ] **Step 8: Commit the production API boundary**

```bash
git add api/app/config.py api/app/db.py api/alembic/env.py api/app/main.py api/tests/test_config.py api/tests/test_health.py api/tests/test_mcp.py api/tests/test_queue.py .env.example docker-compose.yml
git commit -m "feat(api): add production readiness and transport security"
```

---

### Task 4: Add a Private S3 Library Bootstrap Path

**Files:**
- Modify: `api/pyproject.toml`
- Modify mechanically: `api/uv.lock`
- Modify: `api/app/library/importer.py`
- Create: `api/app/library/s3.py`
- Modify: `api/app/cli.py`
- Modify: `api/tests/test_importer.py`
- Modify: `api/tests/test_cli.py`

**Interfaces:**
- Consumes: an ECS task role with `s3:GetObject`, `--bucket`, `--key`, and the existing `sync_chunks` verified import boundary.
- Produces: `import_master_text(session, embedder, text)`, `read_utf8_object(client, bucket, key, max_bytes)`, and `python -m app.cli import-master-s3` without persisting the source file in the image or repository.

- [ ] **Step 1: Write failing text-import and S3 boundary tests**

Add a test proving `import_master_text` produces the same stable `master.md#projects-lattice` reference as `import_master(path)`. Add fake S3 client tests for:

- valid UTF-8 content below 5 MiB;
- invalid UTF-8 rejected before database mutation;
- `ContentLength` above 5 MiB rejected before reading the body;
- a streaming body that returns more than the cap rejected even when metadata lies;
- exception messages never include object content.

Run `uv run pytest tests/test_importer.py tests/test_cli.py -q`. Expected: failure because the new functions and command do not exist.

- [ ] **Step 2: Refactor the importer around text**

Implement:

```python
def import_master_text(
    session: Session,
    embedder: Embedder,
    text: str,
) -> ImportStats:
    chunks = chunk_markdown(text, source_prefix="master.md")
    return sync_chunks(
        session,
        embedder,
        chunks,
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )


def import_master(session: Session, embedder: Embedder, path: Path) -> ImportStats:
    return import_master_text(session, embedder, path.read_text())
```

The verified flag and source prefix remain exactly unchanged.

- [ ] **Step 3: Add the bounded S3 reader**

Add `boto3>=1.42` to production dependencies and lock it. Create `api/app/library/s3.py` with a 5 MiB default cap. Call `get_object`, reject oversized `ContentLength`, read at most `max_bytes + 1`, reject overflow, decode strict UTF-8, and return text. Do not log the bucket response, content, credentials, or signed headers.

- [ ] **Step 4: Add the operational CLI command**

Register:

```python
@cli.command("import-master-s3")
def import_master_s3(
    bucket: str = typer.Option(..., "--bucket"),
    key: str = typer.Option(..., "--key"),
):
    """Import the verified experience library from one private S3 object."""
    text = read_utf8_object(boto3.client("s3"), bucket, key)
    with SessionLocal() as session:
        stats = import_master_text(session, get_embedder(), text)
    typer.echo(f"imported {stats.imported}, deleted {stats.deleted}")
```

Bucket and key are operational identifiers; content is never echoed.

- [ ] **Step 5: Verify the import boundary**

```bash
uv lock
uv sync --locked
uv run pytest tests/test_importer.py tests/test_cli.py -q
uv run ruff check
```

Also run the existing local path import against a fixture to prove the refactor did not change source references.

- [ ] **Step 6: Commit the private bootstrap path**

```bash
git add api/pyproject.toml api/uv.lock api/app/library/importer.py api/app/library/s3.py api/app/cli.py api/tests/test_importer.py api/tests/test_cli.py
git commit -m "feat(api): import private library from S3"
```

---

### Task 5: Produce Aggregate-Only Product Measurements

**Files:**
- Create: `api/app/metrics.py`
- Create: `api/app/metrics_cli.py`
- Create: `api/scripts/render_metrics.py`
- Create: `api/tests/test_metrics.py`
- Modify: `api/pyproject.toml`
- Modify mechanically: `api/uv.lock`
- Create after real data exists: `docs/assets/edit-distance.svg`

**Interfaces:**
- Consumes: ordered `Event` rows, ordered `Edit` rows, draft lengths, applied-memory ids, and the documented Claude Opus 5 standard price card.
- Produces: `summarize_runs(events)`, `summarize_edits(edits)`, `estimate_claude_cost(usage, prices)`, aggregate-only `metrics.json`, and a deterministic SVG containing no personal text or identifiers.

- [ ] **Step 1: Write failing pure metric tests**

Create fixtures that use synthetic UUIDs and text. Pin these behaviors:

- A run begins at `run.started` and ends at the next `run.finished` or `run.failed` for that job.
- Only completed runs containing successful `ingest`, `research`, `tailor`, and `draft` nodes count as full-application runs.
- Token and web-search usage is summed once from usage-bearing events inside the run boundary.
- Wall latency is `run.finished.created_at - run.started.created_at`; stage latency is the sum of `node.finished.duration_ms`.
- Claude Opus 5 cost uses USD per million token rates of 5.00 input, 25.00 output, 6.25 five-minute cache write, and 0.50 cache read, plus 0.01 per web search.
- Normalized edit distance is `edit_distance / max(len(before_text), len(after_text), 1)`.
- Edit rows are ordered by monotonic `seq`, and each point records only ordinal, normalized distance, and applied-memory count.
- Exported JSON contains no `job_id`, `draft_id`, UUID, company, role, question, answer, evidence, source reference, or memory content.

Run `uv run pytest tests/test_metrics.py -q`. Expected: import failure.

- [ ] **Step 2: Implement typed metric calculations**

Use frozen dataclasses `UsageTotals`, `RunMetric`, `EditMetric`, and `PriceCard`. Store monetary arithmetic as `Decimal` and quantize display values only at export. Define the price card with `model="claude-opus-5"`, `effective_date="2026-08-03"`, and the rates above. Label the result `claude_api_cost_usd` and explicitly exclude Voyage embeddings and AWS infrastructure.

- [ ] **Step 3: Implement the aggregate exporter**

`python -m app.metrics_cli export --out evals/reports/product-metrics.json` must query through `SessionLocal` and write this shape:

```json
{
  "generated_at": "ISO-8601 timestamp",
  "pricing": {
    "model": "claude-opus-5",
    "effective_date": "2026-08-03",
    "excludes": ["Voyage embeddings", "AWS infrastructure"]
  },
  "applications": {
    "n": 3,
    "mean_wall_latency_seconds": 0.0,
    "median_wall_latency_seconds": 0.0,
    "mean_claude_cost_usd": 0.0
  },
  "edits": {
    "n": 3,
    "points": [
      {"ordinal": 1, "normalized_distance": 0.0, "applied_memory_count": 0}
    ]
  }
}
```

The numeric examples describe schema, not values to publish. Fail clearly when there are fewer than three accepted edits or no complete four-node application run. Never fill missing measurements with zero.

- [ ] **Step 4: Render the editorial SVG**

Add `matplotlib>=3.10` to the dev dependency group only. `api/scripts/render_metrics.py` reads the ignored aggregate JSON and writes a 1200 by 675 SVG using the product's paper, ink, rust, and moss palette. Plot normalized edit distance as a percentage against accepted-edit ordinal, distinguish zero-memory and memory-applied points, include a light connecting line, and title it `Accepted-answer edit distance over time`. Do not add a fitted decline line unless at least five points exist.

- [ ] **Step 5: Verify privacy and truthfulness on real data**

```bash
cd api
uv lock
uv sync --locked
uv run pytest tests/test_metrics.py -q
uv run python -m app.metrics_cli export --out evals/reports/product-metrics.json
uv run python scripts/render_metrics.py \
  --metrics evals/reports/product-metrics.json \
  --out ../docs/assets/edit-distance.svg
```

Search the JSON and SVG for Basil's email, phone, UUID patterns, company names, known answer fragments, `master.md`, and source references. Expected: no matches. Visually inspect the SVG at full size and mobile width; labels must not overlap or clip.

- [ ] **Step 6: Commit the measurement system and measured graph**

```bash
git add api/app/metrics.py api/app/metrics_cli.py api/scripts/render_metrics.py api/tests/test_metrics.py api/pyproject.toml api/uv.lock docs/assets/edit-distance.svg
git commit -m "feat: report aggregate application learning metrics"
```

Do not commit `product-metrics.json`; it remains under the ignored reports directory.

---

### Task 6: Define the Reproducible AWS Stacks

**Files:**
- Create: `infra/app.yml`
- Create: `infra/README.md`
- Modify: `.github/workflows/ci.yml`

`infra/bootstrap.yml` is written and deployed in Task 0, because ECR, the provider secret, and the budget all gate later work and the secret population is human-gated console time worth overlapping.

**Interfaces:**
- Consumes: immutable API and web ECR image URIs, ACM certificate ARN, explicit `/32`, provider secret ARN, seed bucket name, and `tailor.basilliu.dev`.
- Produces: one independently deletable application CloudFormation stack, a private application URL, ECS cluster/service/task outputs, seed-task commands, and a deterministic CI syntax gate.

- [ ] **Step 1: Write the network and data layer in `app.yml`**

Declare parameters `ApiImage`, `WebImage`, `ProviderSecretArn`, `SeedBucketName`, `AllowedCidr`, `CertificateArn`, and `PublicHostname`. `AllowedCidr` has no default and uses `AllowedPattern: "^(?:[0-9]{1,3}\\.){3}[0-9]{1,3}/32$"`. `PublicHostname` defaults to `tailor.basilliu.dev`.

Create:

- one VPC with DNS support and hostnames enabled;
- two public subnets in distinct availability zones, one internet gateway, and public routes;
- ALB, web, API, worker, database, Redis, and EFS security groups;
- no NAT Gateway and no inbound rule on API or worker from the internet;
- RDS PostgreSQL 16 `db.t4g.micro`, 20 GiB gp3, storage encryption, `PubliclyAccessible: false`, `MultiAZ: false`, one-day backups, managed master password, and a custom DB parameter group setting `rds.force_ssl=1`. **`DBName: tailor` and `MasterUsername: tailor` are both required and both easy to omit.** Without `DBName` the instance comes up with no application database and every connection to `tailor` fails. `MasterUsername` must equal the task definition's `DATABASE_USER` because migration `0001` runs `CREATE EXTENSION IF NOT EXISTS vector`, and only the RDS master user holds `rds_superuser`; a separate application role cannot create the extension.
- one-node Redis OSS 7 `cache.t4g.micro` replication group with at-rest and in-transit encryption, no public endpoint, and no automatic failover;
- encrypted EFS with two mount targets, IAM authorization, and transit encryption, plus one access point rooted at `/artifacts`. **The access point needs an explicit `CreationInfo` block** with `OwnerUid`, `OwnerGid`, and `Permissions`: EFS does not create a non-root access-point root directory without it, and the mount then fails at task start. Keep the POSIX identity consistent with the user the API and worker containers run as, since both mount the same access point and both write compiled resumes.
- an AWS Cloud Map private DNS namespace `tailor.local` and service `api`, producing `api.tailor.local` inside the VPC.

Security group edges must be exact: ALB 443 and redirect-only 80 from `AllowedCidr`; web 3000 from ALB; API 8000 from web; PostgreSQL 5432 from API and worker; Redis 6379 from API and worker; EFS 2049 from API and worker. Egress stays enabled for provider calls and AWS APIs.

- [ ] **Step 2: Write IAM, logs, and task definitions**

Create 7-day CloudWatch log groups and least-privilege roles:

- execution role: ECR pull, CloudWatch logs, `secretsmanager:GetSecretValue` for only `ProviderSecretArn` and the RDS managed secret;
- task role: `s3:GetObject` only for `arn:aws:s3:::${SeedBucketName}/*` and EFS client mount/write only for the created file system/access point.

Define ARM64 Linux Fargate task definitions:

- web: 256 CPU, 512 MiB, port 3000, image `WebImage`, non-secret `API_ORIGIN=http://api.tailor.local:8000`, health check against `http://127.0.0.1:3000/health`;
- API: 512 CPU, 1024 MiB, port 8000, image `ApiImage`, EFS at `/srv/artifacts`, RDS discrete fields with secret password, `REDIS_URL` joined from `rediss://`, `Redis.PrimaryEndPoint.Address`, `:`, `Redis.PrimaryEndPoint.Port`, and `/0`, provider secrets, `MCP_ALLOWED_HOSTS=127.0.0.1:*,localhost:*,api.tailor.local:8000`, and `MCP_ALLOWED_ORIGINS=http://127.0.0.1:*,http://localhost:*,https://${PublicHostname}`. Give it a container health check against `http://127.0.0.1:8000/health/ready` with a start period generous enough to cover the worker's migration run. Without this nothing consumes the readiness endpoint Task 3 builds: the API sits behind no target group and behind no ALB health check, so a task that cannot reach RDS, Redis, or EFS would stay registered in Cloud Map and keep receiving traffic from the web service.
- worker: 1024 CPU, 2048 MiB, same data/provider configuration and EFS mount, command `sh -c "alembic upgrade head && python -m app.worker"`.

Use the RDS managed secret's `password` JSON key for `DATABASE_PASSWORD`. Set `DATABASE_SSLMODE=require`, `ARTIFACTS_DIR=/srv/artifacts`, `FAKE_EMBEDDINGS=0`, `ANTHROPIC_MODEL=claude-opus-5`, `EMBEDDING_MODEL=voyage-4`, and `EMBED_DIM=1024`.

- [ ] **Step 3: Write ALB and ECS services**

Create an internet-facing ALB across both subnets, an HTTP listener that redirects to HTTPS, an HTTPS listener using `CertificateArn` and `ELBSecurityPolicy-TLS13-1-2-2021-06`, and one IP target group pointing only to web port 3000 with `/health` checks.

Create web, API, and worker ECS services with desired count 1, `FARGATE`, `LATEST`, public IP assignment enabled for outbound access, rolling deployment with minimum healthy 0 and maximum 200, deployment circuit breaker rollback, and their restrictive security groups. Register only the API service in Cloud Map. The API and worker receive no load balancer target groups.

Output ALB DNS, HTTPS URL, ECS cluster name, task definition ARNs, service names, RDS endpoint, Redis endpoint, and EFS id. Do not output the RDS password secret value.

- [ ] **Step 4: Write the operational runbook**

`infra/README.md` must contain exact commands for:

1. installing and verifying AWS CLI v2 on macOS;
2. authenticating with short-lived AWS credentials and setting `ca-central-1`;
3. requesting and DNS-validating the ACM certificate;
4. deploying bootstrap with budget email;
5. editing the generated provider secret in the AWS console without copying values to a shell transcript;
6. ECR login and ARM64 Buildx builds tagged with `git rev-parse --short=12 HEAD`;
7. deploying `app.yml` with immutable image URIs and Basil's current `/32`;
8. adding the `tailor` CNAME in Namecheap;
9. uploading `master.md` to the seed bucket with SSE, running the one-off `import-master-s3` Fargate task, importing GitHub sources, and deleting the seed object immediately;
10. waiting for stack and ECS stability, inspecting CloudWatch logs, and smoke testing HTTPS, the board, a full pipeline, PDF persistence, and authenticated MCP;
11. rolling back to the previous task definition/image tag;
12. deleting `tailor-app`, emptying the seed bucket, deleting `tailor-bootstrap`, confirming no running tasks, RDS instances, replication groups, ALBs, EFS file systems, or ECR images remain.

State explicitly that deleting only ECS services does not stop RDS, Redis, ALB, EFS, or CloudWatch charges.

- [ ] **Step 5: Add deterministic infrastructure CI**

Add an `infra` job to `.github/workflows/ci.yml` using `astral-sh/setup-uv@v7` and `docker/setup-buildx-action@v3`, with `timeout-minutes: 20`. No job in `ci.yml` currently sets a timeout; this one must, because it is the only job that builds images.

```bash
uvx cfn-lint==1.53.3 infra/bootstrap.yml infra/app.yml
docker buildx build --platform linux/amd64 --load \
  --cache-from type=gha,scope=api --cache-to type=gha,mode=max,scope=api \
  -t tailor-api:ci api
docker buildx build --platform linux/amd64 --load \
  --cache-from type=gha,scope=web --cache-to type=gha,mode=max,scope=web \
  --build-arg API_ORIGIN=http://api.tailor.local:8000 \
  -t tailor-web:ci web
```

Build native `linux/amd64` and do **not** add `docker/setup-qemu-action`. Emulating ARM64 on the x86 runner would make the API image's roughly 700 MB `texlive` layer install under QEMU on every cache miss, turning a gate that currently finishes in one to two minutes into something plausibly 20 to 45 minutes. The GitHub Actions layer cache keeps the `texlive` layer warm so only Dockerfile changes pay a rebuild. This job's purpose is catching Dockerfile and dependency-resolution breakage on every pull request; ARM64 wheel resolution is proven natively on Basil's Apple Silicon machine in Task 7 Step 2, before either image is pushed, followed by ECR scan-on-push.

The job receives no AWS credentials and no provider secrets.

- [ ] **Step 6: Validate templates and boundaries locally**

```bash
uvx cfn-lint==1.53.3 infra/bootstrap.yml infra/app.yml
rg -n '0\.0\.0\.0/0|PubliclyAccessible: true|MCP_TOKEN:' infra
git grep -nI -E 'sk-ant-|AKIA[0-9A-Z]{16}|BEGIN.*PRIVATE KEY' -- infra .github
```

Expected: no open CIDR, no public RDS, no literal token value, and no credential signature. The only `MCP_TOKEN` reference must be a Secrets Manager JSON key selector or documentation naming the variable.

Also confirm `app.yml` carries `DBName`, `MasterUsername`, the EFS access point `CreationInfo`, and the API container health check, since each is a silent boot failure rather than a lint error:

```bash
rg -n 'DBName|MasterUsername|CreationInfo|health/ready' infra/app.yml
```

- [ ] **Step 7: Commit infrastructure**

```bash
git add infra/app.yml infra/README.md .github/workflows/ci.yml
git commit -m "feat(infra): define secure AWS deployment"
```

---

### Task 7: Deploy and Verify AWS End to End

**Start the clock here.** This task is time-boxed to roughly four hours. Success at the cut is HTTPS with a valid certificate, the board loading through the `/api` rewrite, one ingest and explicit run completing all four stages, and a PDF download. If that is not green when the box expires, stop, move to Task 8, record the demo against local Compose, and carry the deployment forward in `day8-startup.md` as attempted follow-up work with the templates and runbook committed. Do not switch to Railway, and do not trade away the recording for more deployment time.

Task 0 already installed and verified the AWS CLI, requested the ACM certificate, deployed `tailor-bootstrap`, and populated the provider secret, so this task begins with ECR ready and DNS validation already in flight.

**Files:**
- Modify after measurement: `infra/README.md`
- Never track: local AWS CLI credentials, secret values, seed object, build metadata containing account id, CloudFormation outputs containing account id.

**Interfaces:**
- Consumes: approved CloudFormation templates, Docker images, the Task 0 AWS identity, Namecheap DNS, the populated provider secret, current `/32`, and private `master.md`.
- Produces: a healthy HTTPS deployment, one verified full pipeline run, and, budget permitting, one persisted PDF surviving task replacement, one authenticated MCP initialize, and a complete teardown command set.

- [ ] **Step 1: Confirm the certificate issued**

Check that the Task 0 certificate request now reports `ISSUED`, and record its ARN. If it is still `PENDING_VALIDATION`, re-check the Namecheap record matches the ACM `CNAME` name and value exactly, including the trailing dot convention Namecheap applies. Do not proceed to the application stack until issuance is confirmed; the HTTPS listener cannot be created without it.

Certificate issuance is the one dependency this task cannot work around, which is why it was requested first. If it is still pending well into the box, that is a cut signal, not something to wait out.

- [ ] **Step 2: Build and push immutable images**

Authenticate Docker to ECR, create a 12-character Git SHA tag, build both images for `linux/arm64`, run their local smoke checks, push, and enable ECR scan-on-push. Wait for scans and stop on any critical finding or any high finding with an available non-breaking fix.

These builds are native on Basil's Apple Silicon machine, so they are fast and they are the real proof that every Python and Node dependency resolves on ARM64. Budget time for the push itself: the API image carries the roughly 700 MB `texlive` layer, and every subsequent ECS task launch, including the three one-off seed tasks and the API task replacement, pays that pull.

- [ ] **Step 3: Deploy the application stack**

Determine Basil's current public IPv4 without printing unrelated network data, store it as `TAILOR_DEPLOY_IPV4`, and pass exactly `"${TAILOR_DEPLOY_IPV4}/32"` as `AllowedCidr`. Deploy `tailor-app` with immutable API/web image URIs, certificate ARN, bootstrap secret ARN, seed bucket name, and `PublicHostname=tailor.basilliu.dev`. Wait for CloudFormation completion and all three ECS services to stabilize.

If CloudFormation rolls back, inspect stack events and CloudWatch logs, fix the source/template, rerun deterministic checks, commit the fix, and update the stack. Do not bypass rollback protection or widen the security group.

- [ ] **Step 4: Seed the private library**

Read the bootstrap stack's `SeedBucketName` output into `TAILOR_SEED_BUCKET`, upload `~/Documents/Resumes/content/master-tailor.md` to that encrypted bucket **under the object key `master.md`**, run an API-image one-off Fargate task with command `python -m app.cli import-master-s3 --bucket "$TAILOR_SEED_BUCKET" --key master.md`, and verify the task exits 0 with a non-zero import count.

The local source file is `master-tailor.md`, a Tailor-only trimmed copy; Basil's real `master.md` stays untouched as his source of truth. Keep the object key `master.md`, because `source_prefix` is the hardcoded literal `"master.md"` in `importer.py:67` and every `source_ref` is therefore `master.md#...` regardless of the filename on disk. Do not "fix" the key to match the filename: that would rewrite every `source_ref`, orphan existing draft citations, and break the labelled retrieval cases. Run `python -m app.cli import-github --repo 3-rt/lattice` and `3-rt/solpredict` as separate one-off tasks; leave every GitHub row unverified. Delete the S3 object immediately and verify the bucket is empty.

- [ ] **Step 5: Complete the real deployment smoke**

Add the Namecheap CNAME from `tailor.basilliu.dev` to the ALB DNS name. Then work the checks in this order, because the first group defines success at the cut and the second group is what gets deferred first.

Required for the deployment to count:

- HTTPS certificate and TLS 1.2 or newer;
- `GET /health` through the web service;
- board load through the `/api` rewrite;
- one new application ingest and explicit run;
- live progress, research, tailored plan, citations, unsupported-claim and limit state;
- compiled PDF download.

Deferred to `day8-startup.md` if the box expires:

- API task replacement followed by the same PDF download, proving EFS persistence;
- unauthenticated MCP initialize rejected with 401;
- authenticated MCP initialize accepted from the allowed Host/Origin path;
- direct connections to task public IPs, RDS, and Redis rejected.

Deferring a check means recording it as unverified, never as verified. The templates encode these properties, but an encoded property is not a measured one, and the README's security posture section must not claim otherwise.

This is also where the `rediss://` TLS path runs for real for the first time. If the worker or API cannot reach Redis, check the container's CA bundle and the ElastiCache in-transit-encryption setting before changing application code, and record the resolution in the runbook's troubleshooting section.

Use a synthetic or already-approved demo posting. Do not expose a real private answer in screenshots or logs.

- [ ] **Step 6: Record deployment measurements**

Capture only region, service topology, task sizes, and which smoke checks passed or were deferred. Do not commit account ids, ARNs, private IPs, secret names containing random suffixes, or raw logs. Update `infra/README.md` only if the real deployment required a durable command correction.

Do not attempt to read AWS Cost Explorer today. It lags roughly 24 hours, so there are no Day 7 actuals to report, and quoting a number from it would be exactly the fabrication the measured-numbers constraint exists to prevent. Instead compute a monthly figure from published on-demand rates for the deployed shape (Fargate vCPU and memory hours across three tasks, `db.t4g.micro` plus 20 GiB gp3, `cache.t4g.micro`, ALB hours plus LCUs, EFS storage, CloudWatch Logs), label it explicitly as an estimate from published rates with today's date, and note in `day8-startup.md` that actuals can be checked the following day if the stack stays up.

- [ ] **Step 7: Commit any verified runbook correction**

```bash
git add infra/README.md
git diff --cached --check
git commit -m "docs: record verified AWS deployment procedure"
```

Skip this commit when the runbook required no source change.

---

### Task 8: Finish the README and Three-Moment Demo

**Files:**
- Modify: `README.md`
- Create: `docs/demo-script.md`
- Modify if new final evidence exists: `docs/assets/edit-distance.svg`
- Create: `docs/notes/day8-startup.md`

**Interfaces:**
- Consumes: aggregate calibration output, committed baseline, retrieval report, aggregate product metrics, AWS smoke evidence, screenshots containing synthetic data, and Basil's final video URL.
- Produces: a recruiter-readable README, a six-minute maximum demo, an explicit teardown state, and a final resume/interview evidence package without private corpus leakage.

- [ ] **Step 1: Rewrite the README around evidence**

Use this order:

1. one-sentence product pitch and demo link;
2. a compact screenshot or still showing the board with synthetic data;
3. `Why it is different`: verified grounding, edit-memory loop, human approval;
4. architecture diagram showing Next.js, FastAPI, Redis worker, RDS pgvector, EFS, Anthropic/Voyage, Langfuse optional, and MCP;
5. measured results table with grounding, coverage, voice, judge-human agreement, retrieval hybrid/vector recall@5, normalized edit-distance observation, complete-run latency, and Claude-only generation cost;
6. how grounding and memory boundaries work;
7. eval and CI methodology, including calibration sample count and what the draft-only suite does not cover;
8. AWS deployment topology and security posture;
9. local setup and commands;
10. limitations and future work.

Do not claim a hybrid advantage when the measured delta is 0.000. Do not call the judge calibrated until human labels exist. Do not call Claude-only token cost total cost. Do not claim edit distance declined unless the measured points do.

State the voice axis precisely. The Day 6 wording, that voice is skipped because the corpus holds fewer than the three required samples, becomes false the moment Basil's two accepted edits land, because the corpus then holds exactly three. The accurate claim is that the voice corpus reached its three-sample minimum on Day 7 but no paid eval run was executed against it, so voice is unscored rather than blocked. Say which of those two things is true; do not blur them.

The AWS section must describe what was actually verified, using Task 7 Step 5's required-versus-deferred split, and must not present a deferred check as a passing one. If the deployment was cut, say the stack is defined and reproducible from `infra/` but was not brought up, rather than implying it ran.

- [ ] **Step 2: Add the final metrics with provenance**

Copy aggregate values by hand from the private calibration and metrics summaries, then independently recompute them with the CLI. Link the pricing statement to Anthropic's official pricing page and state the effective date. Embed `docs/assets/edit-distance.svg` with alt text that describes the actual direction of the observed points.

- [ ] **Step 3: Write the exact demo script**

Create `docs/demo-script.md` with a maximum six-minute timeline:

- `0:00-0:35` - problem and one-sentence pitch;
- `0:35-2:35` - Moment 1, paste a synthetic JD, run the four-stage workflow, and inspect verified resume evidence, cited answer claims, flags, and PDF;
- `2:35-4:05` - Moment 2, edit one answer, show the extracted typed memory, rerun draft, and show applied-memory attribution while citations remain library-only;
- `4:05-5:20` - Moment 3, call `get_pipeline` and `get_drafts` over MCP, then show deterministic CI, human calibration, retrieval recall, and the measured edit-distance figure;
- `5:20-5:50` - show the HTTPS AWS deployment and architecture;
- `5:50-6:00` - close with the measured result and human-approval boundary.

For every shot, list the exact page, click, terminal command, expected visible state, and fallback if a provider call is slow. Use synthetic application content on camera. Never display `.env`, Secrets Manager, private eval reports, CloudWatch raw logs, browser password managers, or notification banners.

- [ ] **Step 4: Rehearse and visually inspect**

Run the script once without recording. Check 1440p desktop framing and a 390px mobile view, dismiss irrelevant UI, use browser zoom that keeps citations readable, confirm the PDF fits one page, and verify no real phone number, email, job UUID, memory UUID, or private answer is visible. Fix any obvious UI defect or flaky flow, add a regression test, and rerun the affected suite before recording.

- [ ] **Step 5: Pause while Basil records and publishes the demo**

Basil records the final take, trims dead time only, verifies audio and text readability, uploads it using his chosen host, and provides the final URL. The agent must not invent a demo URL or mark the recording complete without seeing the published link.

- [ ] **Step 6: Add the real demo URL and final handoff**

Insert the published URL in README. Create `docs/notes/day8-startup.md` recording:

- PR and branch state;
- exact deterministic test counts;
- aggregate eval, calibration, retrieval, edit, cost, and latency numbers;
- demo URL;
- AWS URL and whether the stack is running or deleted;
- teardown deadline if still running;
- remaining explicit limitations;
- no claim of public-repository safety.

- [ ] **Step 7: Commit the finished story**

```bash
git add README.md docs/demo-script.md docs/assets/edit-distance.svg docs/notes/day8-startup.md
git diff --cached --check
git commit -m "docs: finish Tailor demo and measured results"
```

---

### Task 9: Final Verification, Gate, Push, and Teardown Choice

**Files:**
- Modify only when verification finds a real defect: affected source/test/docs files.
- Never modify: generated changelogs.

**Interfaces:**
- Consumes: the complete Day 7 branch, deployed smoke evidence, final README, demo URL, and all deterministic gates.
- Produces: one no-mistakes-reviewed branch and draft pull request, plus an explicit running-or-deleted AWS state.

- [ ] **Step 1: Run the complete deterministic suite from clean installs**

```bash
cd api
uv sync --locked
uv run ruff check
uv run pytest -q

cd ../web
npm ci
npx tsc --noEmit
npx eslint .
npm run build
npx playwright test
npm audit --omit=dev --audit-level=high

cd ..
uvx cfn-lint==1.53.3 infra/bootstrap.yml infra/app.yml
docker build --platform linux/arm64 -t tailor-api:final api
docker build --platform linux/arm64 \
  --build-arg API_ORIGIN=http://api.tailor.local:8000 \
  -t tailor-web:final web
```

Expected: every command exits 0. The two ARM64 builds are native on Apple Silicon, so they are fast here even though CI builds amd64. `npm audit --omit=dev --audit-level=high` exits 0 only because Task 2 moved `shadcn` out of `dependencies`; if it fails, re-read the dependency path before assuming a Next.js regression. Fix unrelated lint, test, flake, security, or obvious UI findings encountered during this pass rather than ignoring them.

- [ ] **Step 2: Run privacy and repository-boundary checks**

```bash
git status --short
git ls-files | rg '(^|/)(\.env|api/evals/reports|library_snapshot\.jsonl|voice_samples\.jsonl|data/artifacts)' && exit 1 || true
git grep -nI -E 'sk-ant-|AKIA[0-9A-Z]{16}|BEGIN.*PRIVATE KEY' -- . ':!api/uv.lock' ':!web/package-lock.json'
git diff main...HEAD --check
```

Also scan the final README, SVG, demo script, PR body, and screenshots for email, phone, UUID, local absolute path, private answer fragments, AWS account id, and secret values. Expected: no private match except intentional public GitHub and website links approved by Basil.

- [ ] **Step 3: Verify the deployment or tear it down**

If recording is complete and Basil does not need the live URL, execute the documented teardown immediately and verify no billable Tailor resources remain. If Basil chooses to keep it temporarily, confirm the budget exists, record an exact teardown date within seven days in `day8-startup.md`, and leave the ALB restricted to the current `/32`.

If the AWS box expired and the application stack was never brought up, there is still teardown work: `tailor-bootstrap` from Task 0 is live and holds ECR repositories, the seed bucket, the provider secret, and the budget. Those cost very little, but the seed bucket must be confirmed empty and the decision to keep or delete the bootstrap stack must be recorded explicitly rather than left implicit.

- [ ] **Step 4: Run the once-per-day no-mistakes gate**

```bash
git status --short --branch
git push no-mistakes day7-deployment-readme-demo
```

Fix or surface every finding. Do not bypass the gate and do not run a second gated push unless Basil explicitly asks.

- [ ] **Step 5: Push the reviewed branch and open the pull request**

```bash
git push -u origin day7-deployment-readme-demo
TAILOR_PR_BODY=$(mktemp)
```

Use `apply_patch` to write the reviewed body to the path stored in `TAILOR_PR_BODY`, scan that file for private data, then run:

```bash
gh pr create --draft \
  --base main \
  --head day7-deployment-readme-demo \
  --title "feat: deploy Tailor and finish the measured demo" \
  --body-file "$TAILOR_PR_BODY"
```

The PR body includes intent, architecture, measured aggregate results, tests, AWS running/deleted state, demo URL, and limitations. Do not include raw provider output, live job data, local paths, account ids, or secret names with random suffixes.

- [ ] **Step 6: Stop for Basil's review**

Report the PR URL, commit range, exact tests, demo URL, AWS cost state, and any remaining human decision. Basil decides whether and when to merge. The agent does not merge its own branch.

## Plan Self-Review

**Spec coverage.** Task 0 front-loads every externally gated prerequisite so DNS validation and human console work overlap the build. Task 1 completes the missing human calibration. Tasks 2 through 7 deliver the required ECS Fargate, RDS PostgreSQL plus pgvector, and ElastiCache deployment with persistent artifacts, secure secrets, HTTPS, and an operational teardown path. Task 5 produces edit-distance, latency, and Claude-cost evidence without inventing missing values. Task 8 finishes the README and recording. Task 9 applies the repository's test, privacy, gate, push, and human-merge boundaries.

**Critical path.** The two human-gated items, Basil's accepted edits plus labelling and the Namecheap DNS records, both start in Tasks 0 and 1 and run in parallel with the agent's work in Tasks 2 through 6. Task 7 is the only time-boxed task, and the demo in Task 8 is protected from it by an explicit cut rule rather than by optimism about the clock.

**Deliberate omissions.** Voice scoring and everything downstream of it, including a Day 7 baseline rewrite, is excluded to keep Basil's labelling off the critical path and to hold the day to one paid eval run. ARM64 image verification in CI is excluded because native ARM64 builds in Task 7 Step 2 prove the same thing without QEMU. Railway is excluded entirely. Each omission is stated in the task that would otherwise have contained it, so no downstream step silently assumes the missing artifact.

**Placeholder scan.** Execution-changing values are either locked here, generated safely by AWS, read from stack outputs, or supplied at named human checkpoints. No implementation step delegates unspecified validation, error handling, tests, or security decisions to the executor.

**Type consistency.** `Settings.resolved_database_url` is the only new engine input, is consumed by both `api/app/db.py` and `api/alembic/env.py`, and remains compatible with the existing `DATABASE_URL`. `import_master_text` is the shared verified import boundary for local path and S3. Metrics flow from `Event` and `Edit` through typed pure functions to one aggregate JSON schema, then to the SVG and README. `AllowedCidr`, `CertificateArn`, `ProviderSecretArn`, `SeedBucketName`, `ApiImage`, `WebImage`, and `PublicHostname` have the same names in CloudFormation, the runbook, and deployment commands. `DATABASE_USER` in the task definition and `MasterUsername` in `app.yml` must both be `tailor`, and `DATABASE_NAME` must match `DBName`. The browser continues using `/api/*`, which the standalone web image rewrites to `api.tailor.local:8000`; the ALB never exposes the API task directly.
