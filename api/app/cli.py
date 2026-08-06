from pathlib import Path

import typer
from sqlalchemy import select, update

from app.config import settings
from app.db import SessionLocal
from app.library.embedder import get_embedder
from app.library.github import import_github as import_github_fn
from app.library.importer import import_master as import_master_fn
from app.library.importer import import_master_text
from app.library.s3 import read_utf8_object
from app.library.search import search_library
from app.models import LibraryEntry

cli = typer.Typer(help="Tailor library management")


@cli.command("import-master")
def import_master(path: Path = typer.Option(..., "--path")):
    """Import the verified experience library from master.md."""
    with SessionLocal() as session:
        stats = import_master_fn(session, get_embedder(), path)
    typer.echo(f"imported {stats.imported}, deleted {stats.deleted}")


@cli.command("import-master-s3")
def import_master_s3(
    bucket: str = typer.Option(..., "--bucket"),
    key: str = typer.Option(..., "--key"),
):
    """Import the verified experience library from one private S3 object.

    The deployed path. Bucket and key are operational identifiers and safe to echo; the object's
    content never is, so only counts are printed.
    """
    import boto3

    text = read_utf8_object(boto3.client("s3"), bucket, key)
    with SessionLocal() as session:
        stats = import_master_text(session, get_embedder(), text)
    typer.echo(f"imported {stats.imported}, deleted {stats.deleted}")


@cli.command("import-github")
def import_github(repo: str = typer.Option("", "--repo")):
    """Import README and docs/*.md from a GitHub repo as unverified entries."""
    repo = repo or settings.github_library_repo
    if not repo:
        typer.echo("pass --repo or set GITHUB_LIBRARY_REPO")
        raise typer.Exit(1)
    with SessionLocal() as session:
        stats = import_github_fn(session, get_embedder(), repo)
    typer.echo(f"imported {stats.imported}, deleted {stats.deleted}")


@cli.command("list-unverified")
def list_unverified():
    """Show entries awaiting Basil's verification."""
    with SessionLocal() as session:
        rows = session.execute(
            select(LibraryEntry).where(LibraryEntry.verified.is_(False))
        ).scalars().all()
        for r in rows:
            typer.echo(f"{r.id}  {r.source_ref}")
    typer.echo(f"{len(rows)} unverified")


@cli.command("verify")
def verify(source: str = typer.Option("", "--source"), entry_id: str = typer.Option("", "--id")):
    """Mark entries citable after reviewing them. Requires --source or --id."""
    if not source and not entry_id:
        typer.echo("pass --source or --id")
        raise typer.Exit(1)
    with SessionLocal() as session:
        stmt = update(LibraryEntry).values(verified=True)
        stmt = stmt.where(LibraryEntry.id == entry_id) if entry_id else stmt.where(LibraryEntry.source == source)
        n = session.execute(stmt).rowcount
        session.commit()
    typer.echo(f"verified {n}")


@cli.command("search")
def search(query: str, verified_only: bool = typer.Option(False, "--verified-only")):
    """Hybrid search over the library."""
    with SessionLocal() as session:
        for r in search_library(session, get_embedder(), query, verified_only=verified_only):
            flag = "" if r.verified else "  [UNVERIFIED]"
            typer.echo(f"{r.score:.4f}  {r.source_ref}  {r.title}{flag}")


if __name__ == "__main__":
    cli()
