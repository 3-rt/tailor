from app.config import settings
from app.models import Draft, Edit, Job, LibraryEntry, ResumeVersion


def _entry(session, ref: str, verified: bool = True) -> LibraryEntry:
    entry = LibraryEntry(
        source="master_md",
        source_ref=ref,
        title="Lattice",
        content="Built an agent router.",
        verified=verified,
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(entry)
    session.flush()
    return entry


def test_review_returns_only_the_latest_generated_versions(client, session):
    entry = _entry(session, "master.md#projects-lattice")
    job = Job(
        status="in_review",
        run_status="completed",
        source_kind="text",
        source_value="jd",
        company="Acme",
        role="Engineer",
        state={
            "job_id": "00000000-0000-0000-0000-000000000000",
            "source_kind": "text",
            "source_value": "jd",
            "parsed": {
                "company": "Acme",
                "role": "Engineer",
                "requirements": ["Python"],
                "questions": [{"text": "Why us?"}],
            },
            "brief": {
                "summary": "Acme builds robots.",
                "sources": ["https://example.com/acme"],
            },
            "plan": {},
            "answers": [],
        },
    )
    session.add(job)
    session.flush()
    session.add_all(
        [
            ResumeVersion(
                job_id=job.id,
                version=1,
                plan={"rationale": "old", "projects": []},
                tex="old",
            ),
            ResumeVersion(
                job_id=job.id,
                version=2,
                plan={
                    "rationale": "current",
                    "roles": [],
                    "projects": [
                        {
                            "name": "Lattice",
                            "stack": "TypeScript",
                            "dates": "2026",
                            "bullets": [
                                {
                                    "text": "Built an agent router.",
                                    "entry_id": str(entry.id),
                                }
                            ],
                        }
                    ],
                    "skills": [],
                    "dropped": [],
                },
                tex="current",
                pdf_path=f"{job.id}/resume-v2.pdf",
            ),
            Draft(
                job_id=job.id,
                question="Why us?",
                version=1,
                answer="Old answer.",
            ),
            Draft(
                job_id=job.id,
                question="Why us?",
                version=2,
                answer="Current answer.",
                citations=[
                    {
                        "claim": "Built an agent router.",
                        "entry_id": str(entry.id),
                        "source_ref": entry.source_ref,
                    }
                ],
            ),
        ]
    )
    session.commit()

    body = client.get(f"/jobs/{job.id}/review").json()

    assert body["job"]["run_status"] == "completed"
    assert body["brief"]["summary"] == "Acme builds robots."
    assert body["resume"]["version"] == 2
    assert body["resume"]["plan"]["rationale"] == "current"
    assert body["resume"]["sources"][str(entry.id)] == {
        "source_ref": entry.source_ref,
        "title": "Lattice",
        "verified": True,
    }
    assert [(row["version"], row["original_answer"]) for row in body["drafts"]] == [
        (2, "Current answer.")
    ]


def test_review_uses_the_latest_edit_as_current_answer(client, session):
    job = Job(status="in_review", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    draft = Draft(
        job_id=job.id,
        question="Why us?",
        version=1,
        answer="Original.",
    )
    session.add(draft)
    session.flush()
    first = Edit(
        draft_id=draft.id,
        before_text="Original.",
        after_text="First edit.",
        edit_distance=10,
        memory_status="skipped",
    )
    second = Edit(
        draft_id=draft.id,
        before_text="First edit.",
        after_text="Current edit.",
        edit_distance=7,
        memory_status="pending",
    )
    session.add_all([first, second])
    session.commit()

    row = client.get(f"/jobs/{job.id}/review").json()["drafts"][0]

    assert row["original_answer"] == "Original."
    assert row["current_answer"] == "Current edit."
    assert row["latest_edit"]["id"] == str(second.id)
    assert row["latest_edit"]["memory_status"] == "pending"


def test_resume_tex_returns_the_latest_fallback(client, session):
    job = Job(status="drafted", source_kind="text", source_value="jd")
    session.add(job)
    session.flush()
    session.add_all(
        [
            ResumeVersion(job_id=job.id, version=1, plan={}, tex="old"),
            ResumeVersion(
                job_id=job.id,
                version=2,
                plan={},
                tex="current tex",
                compile_error="compile failed",
            ),
        ]
    )
    session.commit()

    response = client.get(f"/jobs/{job.id}/resume.tex")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text == "current tex"
