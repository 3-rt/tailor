# Day 4 startup and handoff

**Day 3 PR:** [#3](https://github.com/3-rt/tailor/pull/3) - open and ready for Basil to review and merge after the no-mistakes gate passed. No-mistakes found and fixed resume metadata grounding, compile and Unicode handling, verified category retrieval, answer-limit enforcement, GitHub heading filtering, retry and error boundaries, and numeric qualifier, relation, and owner enforcement; no findings remain.

## How Basil wants Day 4 run

Do not begin Day 4 until Basil has reviewed and merged PR #3 and completed the library decisions below. Start from the merged `main`, use the writing-plans workflow to write the Day 4 implementation plan just in time, get Basil's approval, then execute that approved plan with its review checkpoints. Do not rerun Day 3.

Day 4 is the kanban dashboard and review UI day. Preserve the verified-only grounding boundary and the four-stage pipeline delivered on Day 3.

## Where things stand

Day 3 is complete on `day3-grounded-generation`. The four-stage ingest, research, tailor, and draft workflow now persists a compiled one-page resume, two constrained cited answers, and artifacts exposed through the API and run page.

The real end-to-end run is job `f4e453ba-8e2c-4495-965b-3a48af982a2c`. It reached `drafted`, produced a downloadable 102,973-byte one-page PDF with no compile error, stored two answers under their 200-word and 600-character limits, and resolved all 13 citations to verified library entries. Its `plan.dropped` list is empty, so the live run does not point to a prompt-validator mismatch worth fixing before Day 6 evals.

The Compose stack was rebuilt from the final gated branch and left running. Migration `0004` is applied. The authoritative `master.md` import contains 31 verified heading-aware entries. The final hierarchy-aware GitHub import contains 27 Lattice entries and 61 SolPredict entries, all still unverified.

## What is already configured

`.env` holds working Anthropic, Voyage and GitHub credentials. `core.hooksPath` points at `.githooks`, the `no-mistakes` remote is configured, and PR #3 has passed the no-mistakes review, focused end-to-end testing, documentation, lint, push, PR, and CI phases.

The API is available on `http://localhost:8000`, the web app on `http://localhost:3000`, Postgres on port 5432, and Redis on port 6379. The worker applies migrations before consuming jobs, and both API and worker images contain TeX Live for `pdflatex`.

## What remains out of scope

Do not implement Day 4 from this note. Its detailed plan must be written and approved just in time. Memory retrieval and the MCP server remain Day 5, and evals and Langfuse remain Day 6. Resume variants, the profile-facts store, and the past-answers voice corpus remain assigned to the days that need them. Deferred non-blocking findings remain in `docs/notes/backlog.md`.

## Basil's action items

1. Review and merge [PR #3](https://github.com/3-rt/tailor/pull/3). The agent does not merge it.
2. Review the 88 GitHub entries below. Approve an entry with `python -m app.cli verify --id <id>`. Leave a rejected entry unverified. Generation correctly excludes every unverified entry.
3. Record the live-run prompt decision: `plan.dropped` is `[]`, so there is no evidence of a prompt problem to fix before evals. Revisit only if Basil spots a substantive issue in the generated resume.

Exact `python -m app.cli list-unverified` output after the final migration and reimport:

```text
29a09a34-338f-4a57-a47d-e80510b2a466  3-rt/lattice/docs/setup-openclaw.md#intro
7e927fca-4f32-46b4-8895-38303c6746ea  3-rt/lattice/docs/demo-script.md#5-workflows-page-editor-tab
79208838-d1ff-48ae-96c7-22a41b217a15  3-rt/lattice/docs/demo-script.md#5-workflows-page-runner-tab
9242c62a-00c2-452a-bb01-22f271d30f62  3-rt/lattice/docs/demo-script.md#6-wrap-up
ab95961a-d8b6-4e45-828b-d6fecb5ec122  3-rt/solpredict/docs/architecture.md#frontend-layer
f46ce8bd-680a-42bc-ae93-45b749e88623  3-rt/solpredict/docs/models.md#tracking
4643828c-4a9d-4ea7-b68d-4649c6fd332b  3-rt/lattice/docs/demo-script.md#if-they-ask
83596e03-46a1-4f84-af7b-7e9ee1acb2f4  3-rt/lattice/README.md#rest-api
d6bddc19-33ee-4383-b814-450e6a123789  3-rt/lattice/README.md#sse-events
1d1900d6-b58f-4e73-9c9d-377cf07b596d  3-rt/lattice/docs/demo-script.md#3-telegram-bridge-what-happens
5f2c1019-cebc-4be1-9a5d-d489263f3c9e  3-rt/lattice/docs/demo-script.md#4-tasks-page
f01e69dd-2787-430a-ba43-1abf08c442ab  3-rt/lattice/docs/demo-script.md#3-telegram-bridge-note-on-openclaw-auto-response
68bf0025-7b72-4065-beaa-71fd60b83233  3-rt/solpredict/README.md#overview
6a18ca28-3bd5-422c-8e72-10ea74dde949  3-rt/solpredict/README.md#production-deployment-railway-api
4378cd70-7a9c-46c9-995a-d22fc6ad7040  3-rt/lattice/docs/demo-script.md#5-workflows-page
ccb6a5af-dc0c-422e-8aba-be396059ec08  3-rt/solpredict/docs/api-reference.md#post-predict-request
5471acab-8054-4277-aae7-bc34d6614d4b  3-rt/lattice/docs/demo-script.md#3-telegram-bridge-send-the-bug-report
7046ad4b-3613-4fe2-b3ea-b5e7838d552b  3-rt/solpredict/docs/api-reference.md#post-predict-response
733b39d8-4f61-4b46-9bd7-4edd98f181ae  3-rt/lattice/README.md#intro
b29b3956-c4bf-4be4-b4cc-43c2a582d448  3-rt/lattice/README.md#architecture
39cdbed6-5e48-4df5-ba5f-e0697cc217d9  3-rt/lattice/README.md#cli
6b42235a-a963-4eb4-877e-13466c4563b3  3-rt/lattice/README.md#project-structure
890541b6-51d8-436d-9797-7677ef7ac313  3-rt/lattice/README.md#insights
62ab1b1d-d062-4155-8613-c35bb4984e67  3-rt/lattice/README.md#tech-stack
657706e3-613d-437d-bbb2-02d17e33bc1f  3-rt/lattice/docs/demo-script.md#start
859a3858-cd3f-4202-b302-5f9e10994f2b  3-rt/lattice/docs/demo-script.md#the-pitch
d39cf9e7-306a-4e94-bd4e-0ed11f60d07b  3-rt/lattice/docs/demo-script.md#1-agents-page
007b108a-5413-4ab3-a1f5-37250b5f5f41  3-rt/lattice/docs/demo-script.md#2-live-flow
22712327-17f9-49ae-950a-91424b4268bd  3-rt/lattice/docs/demo-script.md#3-telegram-bridge
1f1ed8ce-d9cd-43af-b0b0-1d4e521bae58  3-rt/lattice/docs/demo-script.md#3-telegram-bridge-setup-the-shot
f8e97b05-2733-4243-b93d-0593d813a012  3-rt/lattice/docs/setup-openclaw.md#telegram-bridge
5099f7a2-998d-4255-9c83-e6b07bd9e91b  3-rt/lattice/docs/setup-openclaw.md#telegram-bridge-how-it-works
91a1bf34-f3aa-4447-8750-ec3ea89dc9ac  3-rt/lattice/docs/setup-openclaw.md#quick-reference
91ece4dd-4ab5-49b1-9ad5-7ef351fd6e93  3-rt/solpredict/README.md#intro
f8283a94-63d4-4667-ac1a-07290e5826d8  3-rt/solpredict/README.md#production-deployment
48fe8eac-da1c-4426-a0aa-316eb4818536  3-rt/solpredict/README.md#production-deployment-vercel-dashboard
807e355b-d18c-4862-9710-0a6ff3048e0d  3-rt/solpredict/README.md#production-deployment-production-smoke-tests
ee6033c6-c35f-45ec-8b04-5345dae03d85  3-rt/solpredict/README.md#database-and-migrations
6ecfefe9-5621-48ee-b791-f8f6de37f4ac  3-rt/solpredict/README.md#development
ed758862-9e46-44f7-858b-e0b60f67b7fd  3-rt/solpredict/README.md#key-docs
76e3a806-e3c4-4385-ac35-eca6f64e41c0  3-rt/solpredict/README.md#project-structure
62e81f4c-26d4-4800-a287-00c268007130  3-rt/solpredict/README.md#outputs
a1911301-eeab-4a3b-9cfa-b87a3d59c533  3-rt/solpredict/docs/api-reference.md#intro
abb04784-a3ef-45cc-94c8-83cab08482d7  3-rt/solpredict/docs/api-reference.md#get-health
aff35971-6b68-4bc3-890b-e7032285130e  3-rt/solpredict/docs/api-reference.md#post-predict
34cfb92d-1f73-45b5-9554-f8025ad508e9  3-rt/solpredict/docs/api-reference.md#post-predict-response-2
c69c6824-3493-4d26-aa4c-0a68339cf0a4  3-rt/solpredict/docs/api-reference.md#get-examples
acdd0845-9450-4f98-aa0f-6bf90f915d84  3-rt/solpredict/docs/api-reference.md#get-history
908e6027-ed8f-43a1-98f0-6fe56db08ec1  3-rt/solpredict/docs/api-reference.md#get-history-query-params
187ac3da-98a1-46cc-a72a-cd199757ae81  3-rt/solpredict/docs/api-reference.md#get-history-response
d1670e93-3aed-49a0-9901-979c606cf2c0  3-rt/solpredict/docs/api-reference.md#get-models
54b4eeb6-0a71-417a-8c75-b2c3f2780df7  3-rt/solpredict/docs/architecture.md#intro
523677c7-ad84-48ac-a7cc-b0a1f92854f2  3-rt/solpredict/docs/architecture.md#shared-package
5bd0c956-de58-441c-a20a-a693a6e42546  3-rt/solpredict/docs/architecture.md#training-layer
1f9d3242-49eb-4ee7-9d5d-06c184d264dc  3-rt/solpredict/docs/architecture.md#persistence-layer
d02dcda4-2b82-4b03-bc14-58ba17177199  3-rt/solpredict/docs/architecture.md#api-layer
5a8a8f9a-459e-43ae-9eb4-1ed6bc875d14  3-rt/solpredict/docs/architecture.md#runtime-data-flow-training
c6ec3e56-0731-4616-9c4a-f2e22c062e43  3-rt/solpredict/docs/architecture.md#runtime-data-flow-prediction
2b1f543a-6c3d-41d3-bf9b-d211de5d3e6e  3-rt/solpredict/docs/architecture.md#runtime-data-flow-history-registry
6fe790ee-67c7-4314-8def-668bb5f74d64  3-rt/solpredict/docs/deployment.md#services
69f7bcd4-5579-4122-8c61-1b682397acc7  3-rt/solpredict/docs/deployment.md#intro
b0cf7c4d-26ef-4bf2-bc70-c39cf79c758a  3-rt/solpredict/docs/deployment.md#required-environment-variables-railway-api
81f6c08b-0c8f-4e8d-8b0c-ae16508e3037  3-rt/solpredict/docs/deployment.md#required-environment-variables-vercel
b67995d7-c1c5-4c69-82d4-b12a87e87659  3-rt/solpredict/docs/deployment.md#deploy-order
75e654db-7c7f-4911-9cde-7bf8e968b6f0  3-rt/solpredict/docs/deployment.md#smoke-tests
c46d241d-49c9-44c8-bd93-f7047dab9467  3-rt/solpredict/docs/deployment.md#fresh-database-model-registry-seed
53817d14-d43e-4e9e-ae44-279b15c17f8b  3-rt/solpredict/docs/ml-pipeline.md#intro
dff88fbb-a884-4220-92dd-301808614da3  3-rt/solpredict/docs/ml-pipeline.md#pipeline-stages
20aefdad-bd7f-4ce2-a8a2-2f3059a8b83f  3-rt/solpredict/docs/ml-pipeline.md#pipeline-stages-1-load-dataset
c4c0018d-2619-4c3d-89ec-c9f5964a9eed  3-rt/solpredict/docs/ml-pipeline.md#pipeline-stages-3-holdout-split
103b7f4f-f13c-415d-8529-08df0bbe3878  3-rt/solpredict/docs/ml-pipeline.md#pipeline-stages-4-tune-hyperparameters
36c4e2f5-0df1-43c1-ac90-ba877cbcf439  3-rt/solpredict/docs/ml-pipeline.md#5-retrain-final-models
0a433e59-6b74-4afa-82a9-e9690a1916cc  3-rt/solpredict/docs/ml-pipeline.md#6-log-to-mlflow
a430ad79-aba9-40a8-aea3-e1f9dcc77747  3-rt/solpredict/docs/ml-pipeline.md#7-register-model-versions
f6eb8c27-a125-4b51-9ac8-7c70b4fbbb0e  3-rt/solpredict/docs/ml-pipeline.md#outputs
684306a5-ac9e-4225-b8e4-14e71c09a310  3-rt/solpredict/docs/ml-pipeline.md#smoke-path
678209fd-d0d1-4ad9-8523-86707ccdb5ea  3-rt/solpredict/docs/ml-pipeline.md#entry-point
6b268ea5-c5a3-4ce2-ad23-7b1cc7434a6d  3-rt/solpredict/docs/ml-pipeline.md#notes
efff9cea-ba98-41bb-a575-8f2583caff06  3-rt/solpredict/docs/models.md#dataset
9a2e3197-4619-4c3f-8836-7b032ff29852  3-rt/solpredict/docs/models.md#feature-representation
e801a84e-99ef-4a9b-8108-1595b5110ae3  3-rt/solpredict/docs/models.md#random-forest
a43da188-3196-4496-89c3-ca895d7bd44b  3-rt/solpredict/docs/models.md#neural-network
0f292c50-8bef-4a54-9850-1658569eeac8  3-rt/solpredict/docs/api-reference.md#get-models-response
c86750bf-0bf0-49eb-920e-e2e25bb50a02  3-rt/solpredict/docs/api-reference.md#local-runtime-notes
ef883fcc-940c-4a8e-ab4c-74b03202b0a8  3-rt/solpredict/docs/ml-pipeline.md#pipeline-stages-2-featurize-and-cache
4b22975d-2d14-40b0-9e79-f39d7de47dc4  3-rt/solpredict/docs/models.md#evaluation-and-registry
fb8c805b-9cb9-4a47-a2ee-3e267961905c  3-rt/solpredict/docs/models.md#production-registry-rows
af9a420d-96d5-4da3-b669-26a855c1ca0e  3-rt/solpredict/docs/models.md#limitations
88 unverified
```
