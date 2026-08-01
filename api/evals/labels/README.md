# Judge calibration labels

`judge_labels.jsonl` holds Basil's hand labels. It is the only thing judge-human agreement is measured against.

**Agents must never write a row into this file.** A label written by a model turns the agreement number into the judge agreeing with itself, which is worse than reporting no number, because it looks like evidence. If labels are missing, the calibration command says so and exits non-zero under `--require-labels`.

## How to label

Run an eval first so there are outputs to score, then walk them:

```bash
cd api
uv run python -m app.evals.cli run --out evals/reports/latest.json
uv run python -m app.evals.cli label --report evals/reports/latest.json --count 20
```

The command prints one case at a time (the question, the answer, its citations, and the flagged claims) and asks for a score of 1 to 5 on each axis. It appends to this file and never overwrites it, so labelling can stop and resume.

Aim for roughly 20 labelled cases, spread across companies and question types rather than the first 20 in the file.

## The scale

The judge and the human use the same 1 to 5 scale so the scores are comparable:

- **grounding** - 5: every factual claim traces to an entry that actually says it. 1: at least one confident factual claim has no support anywhere and was not flagged.
- **voice** - 5: reads as though Basil wrote it. 1: reads as though a different person or a generic assistant wrote it.
- **coverage** - 5: engages the requirements this posting actually states. 1: generic, would read identically sent to anyone.
