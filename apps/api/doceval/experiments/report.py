"""Experiment summaries, paired comparisons and exportable reports."""

import random
import uuid
from typing import Any

from sqlalchemy.orm import Session

from ..models import Experiment
from .runner import result_rows

HEADLINE = [
    ("Recall@K", "recall_at_k"),
    ("Precision@K", "precision_at_k"),
    ("MRR", "mrr"),
    ("nDCG@K", "ndcg_at_k"),
    ("Answer correct", "answer_correct"),
    ("Abstention correct", "abstention_correct"),
    ("Citation precision", "citation_precision"),
    ("Citation recall", "citation_recall"),
    ("Page accuracy", "page_accuracy"),
    ("Quote verified", "quote_verified"),
    ("Support heuristic", "support_heuristic"),
]


def experiment_summary(e: Experiment) -> dict[str, Any]:
    return {
        "id": str(e.id),
        "name": e.name,
        "dataset_id": str(e.dataset_id) if e.dataset_id else None,
        "dataset_name": e.dataset_name,
        "dataset_version": e.dataset_version,
        "case_count": len(e.cases),
        "status": e.status,
        "error": e.error,
        "completed_count": e.completed_count,
        "total_count": e.total_count,
        "limits": e.limits,
        "created_at": e.created_at.isoformat(),
        "started_at": e.started_at.isoformat() if e.started_at else None,
        "finished_at": e.finished_at.isoformat() if e.finished_at else None,
        "configs": [
            {"id": str(c.id), "label": c.label, "config": c.config, "metrics": c.metrics} for c in e.configs
        ],
    }


def paired_difference(
    base: dict[str, float], other: dict[str, float], samples: int = 2000
) -> dict[str, Any] | None:
    """Mean per-question difference with a 95% bootstrap interval. The seed is fixed for reproducibility."""
    keys = sorted(base.keys() & other.keys())
    if not keys:
        return None
    diffs = [other[k] - base[k] for k in keys]
    rng = random.Random(0)  # noqa: S311 - statistics, not security
    means = sorted(sum(rng.choices(diffs, k=len(diffs))) / len(diffs) for _ in range(samples))
    low, high = means[int(samples * 0.025)], means[int(samples * 0.975) - 1]
    return {
        "n": len(keys),
        "difference": sum(diffs) / len(diffs),
        "ci_low": low,
        "ci_high": high,
        "better": sum(d > 0 for d in diffs),
        "worse": sum(d < 0 for d in diffs),
        "conclusive": low > 0 or high < 0,
    }


def comparisons(session: Session, e: Experiment) -> list[dict[str, Any]]:
    """Every configuration against the first one, on the same questions."""
    if len(e.configs) < 2:
        return []

    def scores(config_id: uuid.UUID, metric: str) -> dict[str, float]:
        rows = result_rows(session, e, config_id)
        return {r["case_key"]: r["scores"][metric] for r in rows if r["scores"].get(metric) is not None}

    base = e.configs[0]
    return [
        {
            "baseline": base.label,
            "config": c.label,
            "config_id": str(c.id),
            **{
                m: paired_difference(scores(base.id, m), scores(c.id, m))
                for m in ("recall_at_k", "answer_correct")
            },
        }
        for c in e.configs[1:]
    ]


def full_report(session: Session, e: Experiment) -> dict[str, Any]:
    """Everything needed to audit or recompute the run."""
    report = experiment_summary(e) | {
        "documents": e.documents,
        "environment": e.environment,
        "comparisons": comparisons(session, e),
        "cases": e.cases,
    }
    for config in report["configs"]:
        rows = result_rows(session, e, uuid.UUID(config["id"]))
        for row in rows:
            row["retrieval"] = {
                "timings_ms": row["retrieval"].get("timings_ms"),
                "hits": [
                    {
                        k: h[k]
                        for k in (
                            "rank",
                            "document",
                            "page_number",
                            "char_start",
                            "char_end",
                            "score",
                            "components",
                        )
                    }
                    for h in row["retrieval"].get("hits", [])
                ],
            }
        config["results"] = rows
    return report


def _fmt(value: float | None, kind: str = "pct") -> str:
    if value is None:
        return "n/a"
    if kind == "pct":
        return f"{value * 100:.1f}%"
    return f"{value:.0f} ms" if kind == "ms" else f"${value:.4f}"


def markdown_report(session: Session, e: Experiment) -> str:
    configs = [c for c in e.configs if c.metrics]
    reviewed: dict[str, int] = {}
    for case in e.cases:
        reviewed[case["review_status"]] = reviewed.get(case["review_status"], 0) + 1
    lines = [
        f"# {e.name}",
        "",
        f"- Status: {e.status} ({e.completed_count}/{e.total_count} results)",
        f"- Dataset: {e.dataset_name}, version {e.dataset_version}, {len(e.cases)} questions",
        "- Review state: " + ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in sorted(reviewed.items())),
        f"- Started: {e.started_at.isoformat() if e.started_at else 'n/a'}",
        "",
        "## Documents",
        "",
        "| File | Pages | Version | SHA-256 | Source |",
        "| --- | --- | --- | --- | --- |",
    ]
    for d in e.documents:
        lines.append(
            f"| {d['filename']} | {d['page_count']} | {d['version']} | `{d['checksum'][:12]}` | {d['source_url'] or 'n/a'} |"
        )
    header = "| Metric | " + " | ".join(c.label for c in configs) + " |"
    rule = "| --- |" + " --- |" * len(configs)
    lines += [
        "",
        "## Quality",
        "",
        "Each value shows the mean and the number of questions it covers.",
        "",
        header,
        rule,
    ]
    for title, name in HEADLINE:
        cells = []
        for c in configs:
            score = c.metrics["deterministic"][name]
            cells.append(f"{_fmt(score['mean'])} (n={score['n']})")
        lines.append(f"| {title} | " + " | ".join(cells) + " |")
    if any(c.metrics["judged"] for c in configs):
        lines += ["", "### Model-judged", "", header, rule]
        for name in ("correctness", "groundedness"):
            cells = [
                f"{_fmt(j['mean'])} (n={j['n']})" if (j := c.metrics["judged"].get(name)) else "n/a"
                for c in configs
            ]
            lines.append(f"| {name.capitalize()} | " + " | ".join(cells) + " |")
    lines += ["", "## Operations", "", header, rule]
    for title, group, stat in [
        ("Retrieval P50", "retrieval", "p50"),
        ("Retrieval P95", "retrieval", "p95"),
        ("End to end mean, uncached", "end_to_end", "mean"),
        ("End to end P50, uncached", "end_to_end", "p50"),
        ("End to end P95, uncached", "end_to_end", "p95"),
    ]:
        lines.append(
            f"| {title} | "
            + " | ".join(_fmt(c.metrics["latency_ms"][group][stat], "ms") for c in configs)
            + " |"
        )
    lines.append(
        "| Cached generations | "
        + " | ".join(str(c.metrics["latency_ms"]["cached_generations"]) for c in configs)
        + " |"
    )
    lines.append("| Input tokens | " + " | ".join(str(c.metrics["input_tokens"]) for c in configs) + " |")
    lines.append("| Output tokens | " + " | ".join(str(c.metrics["output_tokens"]) for c in configs) + " |")
    lines.append(
        "| Estimated cost | "
        + " | ".join(_fmt(c.metrics["estimated_cost_usd"], "usd") for c in configs)
        + " |"
    )
    lines.append("| Error rate | " + " | ".join(_fmt(c.metrics["error_rate"]) for c in configs) + " |")
    compared = comparisons(session, e)
    if compared:
        lines += [
            "",
            f"## Paired comparison with {compared[0]['baseline']}",
            "",
            "Mean difference per question with a 95% bootstrap interval. An interval that includes zero is inconclusive.",
            "",
            "| Configuration | Metric | Difference | 95% interval | Better / worse | Conclusive |",
            "| --- | --- | --- | --- | --- | --- |",
        ]
        for row in compared:
            for title, name in (("Recall@K", "recall_at_k"), ("Answer correct", "answer_correct")):
                if d := row[name]:
                    lines.append(
                        f"| {row['config']} | {title} | {d['difference'] * 100:+.1f} pp | "
                        f"{d['ci_low'] * 100:+.1f} to {d['ci_high'] * 100:+.1f} pp | "
                        f"{d['better']} / {d['worse']} | {'yes' if d['conclusive'] else 'no'} |"
                    )
    names = sorted({f for c in configs for f in c.metrics["failures"]})
    if names:
        lines += ["", "## Failures", "", header.replace("Metric", "Category"), rule]
        for name in names:
            lines.append(
                f"| {name.replace('_', ' ')} | "
                + " | ".join(str(c.metrics["failures"].get(name, 0)) for c in configs)
                + " |"
            )
    lines += ["", "## Configurations", ""]
    for c in e.configs:
        r = c.config["retrieval"]
        lines.append(
            f"- **{c.label}**: {r['strategy']}, top {r['top_k']}, chunks {r['chunk_size']}/{r['chunk_overlap']}, "
            f"embeddings `{r['embedding_model']}`, generation `{c.config['generation_model']}`, "
            f"prompt `{c.config['prompt_version']}`"
        )
    return "\n".join(lines) + "\n"
