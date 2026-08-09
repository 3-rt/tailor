# Tailor demo script

Six minutes, hard cap. Three moments, then the deployment, then the close. Every claim spoken on camera has to be one the README can back with a measured number, so the wording below is deliberate: where a number is unmeasured, the script says it is unmeasured rather than skipping past it.

## Where the demo runs

**Moments 1 through 3 run against local Docker Compose.** MCP is not reachable through the deployed URL yet (Next answers 308, FastAPI's mount answers 307 built from the internal Cloud Map Host, and the client is sent somewhere it cannot resolve), so Moment 3 has to be local. Running the whole product tour on one host is also less confusing than switching mid-demo. The deployed AWS stack gets its own segment at 5:20, which is where HTTPS, the certificate and the topology are shown.

Bring the local stack up from the repository root, reusing the existing project name so it keeps the same database volume:

```bash
docker compose -p tailor up --build -d
```

Running `docker compose up` without `-p tailor` creates a second project, collides on port 5432, and gives an empty database.

## Pre-flight, in order

1. `docker compose -p tailor ps` shows postgres, redis, api, worker and web all up, and `curl -s localhost:8000/health/ready` returns ready.
2. Open `http://localhost:3000` and confirm the board renders and the library has verified entries: `docker compose -p tailor exec -T worker python -m app.cli search --verified-only "agent orchestration"` returns rows.
3. Have **two** applications ready. The one you run on camera is created live from the synthetic posting below. The one you inspect is a **pre-completed run of the same posting**, created off camera before recording, because a full run takes about four minutes and Moment 1 has two.
4. Close every other tab, sign out of or disable the browser password manager, turn on Do Not Disturb, and hide the bookmarks bar.
5. Terminal: one window, large font, no `.env` open, no shell history search on camera, prompt not showing a private path if you would rather it did not.
6. Browser zoom at 110 to 125 percent on the review page so citation source refs are readable in the recording; 100 percent on the board so all seven columns fit.
7. Record at 1440p. Check the 390px narrow view once beforehand if you plan to mention mobile; do not film it, it adds nothing in six minutes.

### Decide this before you record: the resume PDF header

`api/app/tailor/template.tex` is a copy of Basil's real resume and carries his real phone number and email. Those appear in the compiled PDF the demo opens. On a resume you are sending anyway that is normal, but this video may go to strangers. Either accept it deliberately, or set placeholder contact details in the template and recompile before recording. Do not discover this while the PDF is on screen.

## Never on camera

`.env` or any provider key, Secrets Manager, the AWS account id, raw CloudWatch logs, `api/evals/reports/*.json`, `api/evals/corpus/*.jsonl`, real company names from Basil's actual applications, real application answers, job or memory UUIDs read aloud, notification banners, password manager prompts.

## The synthetic posting

Paste exactly this. It is invented; no such company exists.

```
Orbital Systems - Agent Engineer (Remote, US)

We build durable agent runtimes for teams that cannot tolerate a lost run. You will
own the execution layer: checkpointing, retries, and the tooling that makes a long
agent workflow debuggable.

Requirements: Python, a graph or workflow framework such as LangGraph, Postgres,
comfort with retrieval systems and vector search, and a bias toward shipping.

Application questions:
1. Why do you want to work on agent infrastructure? (100 words)
2. Describe something you built end to end and what broke. (900 characters)
```

---

## 0:00 - 0:35, the problem and the pitch

**Shot:** the board at `http://localhost:3000`, full screen, no cursor movement.

**Say:** applying to jobs well means researching the company, rewriting the resume against the posting, and writing three or four answers that are actually true about you. Doing that properly costs an hour per application. Auto-apply tools solve it by spraying generic text. Tailor does the hour of work and hands it back for approval, and every factual claim in what it writes is cited to a verified entry in an experience library.

**Visible:** seven columns, cards in several of them, no real company names.

**Fallback:** none needed, this is a static shot.

---

## 0:35 - 2:35, Moment 1: a posting becomes a cited application

| Time | Action | Expected on screen |
| --- | --- | --- |
| 0:35 | Click **Add application**, paste the synthetic posting into **Job URL or posting text**, submit | A new card appears in **Saved** with 0 questions |
| 0:45 | Click **Run pipeline** on that card | The card's run state changes; the stage label moves from parsing to researching |
| 0:55 | Stay on the board about 15 seconds while the stage label advances | Live stage progress, `Researching company` |
| 1:10 | Say plainly: "this takes about four minutes end to end, so here is the same posting already finished," and open the pre-completed application | The review page for the same posting |

Do not fake this. Say the cut out loud. A silent jump from a queued run to a finished dossier is the one thing in this demo that would read as staged.

| Time | Action | Expected on screen |
| --- | --- | --- |
| 1:15 | Point at the four-item stage rail | `01 Parsing posting`, `02 Researching company`, `03 Tailoring resume`, `04 Drafting answers`, each with its own rerun control |
| 1:25 | Scroll to **Research brief** | Summary, product, observed stack, and a source link, all structured, not prose soup |
| 1:40 | Scroll to **Tailored resume**, version badge visible | The compiled PDF inline, `Open PDF` and `Download .tex` |
| 1:55 | Expand **Bullet plan and why these bullets** | The rationale, then the chosen projects with their bullets |
| 2:05 | Expand **1 source, all verified** (the count will differ) | `Verified source` rows with `master.md#...` refs |
| 2:15 | Scroll to **Application answers**, open the first question | Word or character count against the stated limit, the answer text |
| 2:25 | Expand **cited claim, each traced to a verified entry** | Each claim with the `source_ref` it came from |

**Say while the citations are open:** the model cannot cite anything that was not retrieved as a verified entry, and anything it asserted without a source is flagged instead of quietly kept. If the library has no verified experience entry, the run stops rather than inventing one.

**If a question shows flagged unsupported claims, show them.** That panel is the point of the design and hiding it would be the wrong instinct. Across the two paid eval runs the flag rate was 4 answers in 30 and then 10 in 30, so somewhere between one in seven and one in three; do not quote a single tidy figure on camera.

**Fallback if the live run errors on camera:** say the queue retries and move to the pre-completed application early; you lose nothing but the progress shot.

---

## 2:35 - 4:05, Moment 2: an edit becomes a memory

| Time | Action | Expected on screen |
| --- | --- | --- |
| 2:35 | In the first answer's **Your answer** box, rewrite the opening sentence so it leads with the point instead of scene-setting | The edited text; **Save** becomes enabled |
| 2:50 | Click **Save** | The answer persists; the extraction runs asynchronously |
| 3:00 | Look right, to **What Tailor remembers** | A new typed card appears, `VOICE RULE` or `PREFERENCE`, with the extracted rule and its scope |

**Say:** the diff between what it wrote and what I accepted is the training signal. It records the exact character edit distance and extracts at most one typed memory, and the memory is about how to write, never about what is true.

| Time | Action | Expected on screen |
| --- | --- | --- |
| 3:15 | Click **Rerun draft** in the stage rail | The stage rail shows drafting queued, then running |
| 3:30 | While it runs, point at the **What Tailor remembers** panel and the **Standard form answers** panel below it | Active memories, and curated profile facts under `NEVER GENERATED` |
| 3:45 | When the new draft lands, point at the **written under N learned rules** banner above the answer | The banner naming the rules that shaped this version |
| 3:55 | Expand the citations on the new answer | Still `master.md#...` refs only, no memory appears as a citation |

**Say:** memories change the wording. They can never become evidence. Citations still resolve only to verified library entries, and the artifact records which rules were injected, so any version can be traced back to the rules that produced it.

**Fallback if the rerun is slow:** it is a single stage, roughly 30 to 90 seconds. If it passes 90 seconds, keep talking over the memory panel and the profile facts; both are worth the time on their own.

**Fallback if the extraction returns nothing:** say so. Extraction is allowed to decline, and a system that invents a rule from a typo fix would be worse.

---

## 4:05 - 5:20, Moment 3: MCP, then how it is measured

**Shot:** a Claude Code session, terminal or IDE, with the local Tailor MCP server already added:

```bash
claude mcp add --transport http tailor http://localhost:8000/mcp
```

| Time | Action | Expected on screen |
| --- | --- | --- |
| 4:05 | Ask Claude: "use the tailor MCP to show my application pipeline" | A `get_pipeline` call returning the board cards and counts by status |
| 4:20 | Ask: "show me the drafted answers for the Orbital Systems application" | A `get_drafts` call returning the answer, its citations, its unsupported-claim flags, and which text is accepted versus generated |

**Say:** the whole product is available as five MCP tools, so a job link can be fired at it from any Claude session without opening the app. `get_drafts` deliberately keeps generated and accepted text separate and recomputes the limit check on what it returns, so a caller cannot mistake an edited answer for a generated one.

Then the evidence. **Do not open a report file.** Show these four things only:

| Time | Action | Expected on screen |
| --- | --- | --- |
| 4:40 | The green CI check on the GitHub pull request | Deterministic API tests, web build, mocked Playwright, CloudFormation lint, production image builds |
| 4:50 | The measured results table in `README.md` | Two paid runs side by side: grounding 4.86 and 4.90, voice 4.17 twice, coverage 3.52 and 3.50 |
| 5:00 | The same table, retrieval row | recall@5 of 0.958 over 12 labelled queries, hybrid and vector identical |
| 5:10 | `docs/assets/edit-distance.svg` | Three accepted edits at 63.4%, 33.8%, 11.9% |

**Say, and do not soften it:** the judge is not calibrated. There are zero human labels, so there is no judge-human agreement number. What is measured is that the judge agrees with itself across two full runs within 0.17 and 0.27 mean absolute error, and those two numbers are the regression tolerances CI gates on. Voice, the axis I actually have complaints about, scores 4.17 twice from a corpus of three accepted answers, and I still do not believe it: two consistent readings mean the measurement is stable, not that it is right. Hybrid retrieval shows no advantage over vector-only on this corpus, delta zero. And the three edit-distance points fall, but no learned memory had been applied to those drafts, so that is an observation, not proof the loop works.

That paragraph is the most valuable thirty seconds in the demo. An interviewer who hears a candidate name the limits of their own eval trusts every other number more.

**Fallback if the MCP call errors:** the server needs `MCP_TOKEN` empty or the same token configured on both sides, and the Host and Origin must be in `MCP_ALLOWED_HOSTS` and `MCP_ALLOWED_ORIGINS`. Verify both before recording; do not debug on camera.

---

## 5:20 - 5:50, the deployment

| Time | Action | Expected on screen |
| --- | --- | --- |
| 5:20 | Browser to `https://tailor.basilliu.dev`, click the padlock | Valid ACM certificate, the board loading over HTTPS |
| 5:35 | The architecture diagram in `README.md` | Three ARM64 Fargate services, RDS with pgvector, TLS ElastiCache, EFS, private providers |

**Blocking prerequisite for the 5:20 shot.** `tailor.basilliu.dev` does not resolve today. The certificate is issued and the TLS chain verifies for that name, but the Namecheap record pointing the host at the load balancer is missing: host `tailor`, type CNAME, value the `LoadBalancerDns` stack output, no trailing dot. Add it and confirm `dig +short tailor.basilliu.dev` returns the load balancer **before** you start recording. Also re-check the load balancer's `/32` allowlist against your current public IP; a home IP changes and a stale allowlist times the shot out with no error message.

**Say:** three ARM64 Fargate services in `ca-central-1` behind an HTTPS load balancer, Postgres with pgvector for state and vectors, TLS Redis for the queue, and EFS so a compiled resume survives the task that made it. It is single-user by design: the load balancer accepts one IP address, and there is no public route to any task. Two CloudFormation templates and a runbook bring it up from nothing.

**Do not claim MCP works here.** If asked, the honest line is that every other route works through the deployed URL and MCP is one redirect fix away.

**Fallback if DNS or the `/32` allowlist is wrong on the day:** the ALB DNS name over `curl -k` proves nothing on camera. Cut this segment to the architecture diagram alone and say the stack is deployed, reproducible from `infra/`, and restricted to a single IP. Do not widen the security group to make a shot work.

---

## 5:50 - 6:00, the close

**Shot:** back to the review page, the Save button and a flagged claim both visible.

**Say:** one posting to a cited, reviewed application in about four minutes and eighty cents of model spend. Nothing here submits anything. The agent drafts, the human approves, and every edit the human makes is what the system learns from next time.

---

## After recording

Trim dead time only. Do not cut the sentence about the judge not being calibrated, and do not cut the announcement of the pre-completed application. Check that text is readable at the final resolution, that audio has no clipping, and that no frame shows a key, a token, an account id or a real application. Upload, then put the URL at the top of `README.md` in place of the "not published yet" line.
