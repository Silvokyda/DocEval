"""Command line: doceval migrate | serve | mcp | seed | benchmark."""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from .config import API_ROOT, REPO_ROOT


def migrate() -> None:
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config(API_ROOT / "alembic.ini"), "head")


def seed(datasets_dir: Path) -> None:
    """Load the documents in manifest.json and every dataset in evaluations/. Safe to repeat."""
    import httpx
    from sqlalchemy import select

    from .db import session_scope
    from .documents.service import DuplicateDocument, create_document, process_document
    from .evaluations.datasets import check_sources, create_dataset, import_cases, parse_cases
    from .models import Dataset, Document

    for item in json.loads((datasets_dir / "documents" / "manifest.json").read_text("utf-8"))["documents"]:
        path = datasets_dir / "documents" / item["filename"]
        if not path.exists():
            print(f"downloading {item['source_url']}")
            response = httpx.get(item["source_url"], follow_redirects=True, timeout=120)
            response.raise_for_status()
            path.write_bytes(response.content)
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != item["sha256"]:
            sys.exit(f"{item['filename']} does not match its recorded checksum; the source may have changed.")
        try:
            with session_scope() as session:
                document_id = create_document(
                    session, content, item["filename"], item["title"], item["source_url"]
                ).id
        except DuplicateDocument as exc:
            document_id = exc.existing_id
        with session_scope() as session:
            status = session.get_one(Document, document_id).status
        if status != "ready":
            process_document(document_id)
        with session_scope() as session:
            document = session.get_one(Document, document_id)
            print(f"{document.filename}: {document.status}, {document.page_count} pages")

    for path in sorted((datasets_dir / "evaluations").glob("*.json")):
        content_text = path.read_text("utf-8")
        name = json.loads(content_text)["name"]
        with session_scope() as session:
            if session.scalar(select(Dataset.id).where(Dataset.name == name)):
                print(f"dataset {name!r} already exists; left unchanged")
                continue
            head = json.loads(content_text)
            dataset = create_dataset(session, name, head.get("description", ""), read_only=True)
            import_cases(session, dataset, parse_cases(content_text, "json"))
            dataset.version = 1
            session.expire(dataset, ["cases"])
            report = check_sources(session, dataset)
            for row in report:
                if row["problems"]:
                    print(f"  {row['key']}: {'; '.join(row['problems'])}")
            print(
                f"dataset {name!r}: {len(report)} cases, {sum(r['checked'] for r in report)} source-checked"
            )


def benchmark(config_path: Path, output_dir: Path) -> None:
    """Run the experiments described in a JSON file and write JSON and Markdown reports."""
    from sqlalchemy import select

    from .db import session_scope
    from .experiments.report import full_report, markdown_report
    from .experiments.runner import ExperimentIn, create_experiment, run_experiment
    from .models import Dataset, Experiment

    spec: dict[str, Any] = json.loads(config_path.read_text("utf-8"))
    output_dir.mkdir(parents=True, exist_ok=True)
    for item in spec["experiments"]:
        slug = item.pop("slug")
        with session_scope() as session:
            dataset_id = session.scalar(select(Dataset.id).where(Dataset.name == spec["dataset"]))
            if dataset_id is None:
                sys.exit(f"Dataset {spec['dataset']!r} not found. Run `doceval seed` first.")
            experiment_id = create_experiment(session, ExperimentIn(dataset_id=dataset_id, **item)).id
        print(f"running {item['name']} ({experiment_id})", flush=True)
        run_experiment(experiment_id)
        with session_scope() as session:
            experiment = session.get_one(Experiment, experiment_id)
            report = json.dumps(full_report(session, experiment), indent=1, ensure_ascii=False)
            (output_dir / f"{slug}.json").write_text(report + "\n", "utf-8", newline="\n")
            (output_dir / f"{slug}.md").write_text(
                markdown_report(session, experiment), "utf-8", newline="\n"
            )
            print(f"  {experiment.status}: {experiment.completed_count}/{experiment.total_count}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(prog="doceval")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("migrate", help="create or upgrade the database schema")
    serve = commands.add_parser("serve", help="run the API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("mcp", help="run the MCP server over stdio")
    seed_parser = commands.add_parser("seed", help="load the public documents and evaluation dataset")
    seed_parser.add_argument("--datasets", type=Path, default=REPO_ROOT / "datasets")
    bench = commands.add_parser("benchmark", help="run experiments from a JSON file")
    bench.add_argument("config", type=Path)
    bench.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    if args.command == "migrate":
        migrate()
    elif args.command == "serve":
        import uvicorn

        uvicorn.run("doceval.main:create_app", factory=True, host=args.host, port=args.port, access_log=False)
    elif args.command == "mcp":
        from .mcp.server import server
        from .observability import configure_logging

        configure_logging()
        server.run("stdio")
    elif args.command == "seed":
        seed(args.datasets)
    else:
        benchmark(args.config, args.output)


if __name__ == "__main__":
    main()
