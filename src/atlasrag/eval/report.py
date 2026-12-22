"""Evaluation report generation: Markdown + CSV + simple SVG charts.

Produces human- and machine-readable reports from an :class:`EvalRun`.
Charts are inline SVG so reports are self-contained and viewable anywhere
without a build step or external plotting dependency.
"""

from __future__ import annotations

import csv
import io
from html import escape as html_escape
from typing import Any

from atlasrag.eval.runners import EvalRun

# Colorblind-safe categorical palette (fixed order, never cycled).
CATEGORICAL_COLORS = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd"]

CHART_FONT = "font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;"
CHART_FONT_SIZE = "11px"


def _svg_header(width: int, height: int) -> str:
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" '
        f'aria-label="bar chart">'
    )


def _svg_footer() -> str:
    return "</svg>"


def render_recall_chart(run: EvalRun, width: int = 560, height: int = 260) -> str:
    """Render an inline SVG bar chart of mean recall@k across cutoffs.

    Returns an SVG document string suitable for embedding in Markdown/HTML.
    """
    ks = sorted(run.mean_recall_at_k)
    if not ks:
        return _svg_header(width, height) + _svg_footer()

    values = [run.mean_recall_at_k[k] for k in ks]

    # Layout
    top = 34
    bottom = 30
    left = 56
    right = 24
    plot_w = width - left - right
    plot_h = height - top - bottom
    bar_w = plot_w / len(ks) * 0.6
    gap = plot_w / len(ks) * 0.4

    max_val = max(values) if values else 0.0
    scale_y = plot_h / max_val if max_val > 0 else 1.0

    parts: list[str] = [_svg_header(width, height)]
    parts.append(f'<rect width="{width}" height="{height}" fill="#ffffff" />')
    parts.append(f'<text x="{width/2}" y="18" text-anchor="middle" '
                 f'fill="#1a1a1a" {CHART_FONT} font-size="13px" font-weight="600">'
                 f'Mean Recall@k</text>')

    # Y axis labels (0.0, 0.5, 1.0)
    for label in (0.0, 0.5, 1.0):
        y = height - bottom - label * plot_h
        parts.append(f'<text x="{left - 8}" y="{y + 4}" text-anchor="end" '
                     f'fill="#666666" {CHART_FONT} '
                     f'font-size="{CHART_FONT_SIZE}">{label:.1f}</text>')
        parts.append(f'<line x1="{left}" y1="{y}" x2="{left + plot_w}" y2="{y}" '
                     f'stroke="#e5e5e5" stroke-width="1" />')

    # Bars
    for i, (k, value) in enumerate(zip(ks, values)):
        x = left + i * (bar_w + gap) + gap / 2
        bar_h = value * scale_y
        y = height - bottom - bar_h
        color = CATEGORICAL_COLORS[i % len(CATEGORICAL_COLORS)]
        parts.append(
            f'<rect x="{x}" y="{y}" width="{bar_w}" height="{bar_h}" '
            f'fill="{color}" rx="2" />'
        )
        # Value label
        parts.append(f'<text x="{x + bar_w/2}" y="{y - 6}" text-anchor="middle" '
                     f'fill="#1a1a1a" {CHART_FONT} '
                     f'font-size="{CHART_FONT_SIZE}">{value:.2f}</text>')
        # X axis label
        parts.append(f'<text x="{x + bar_w/2}" y="{height - bottom + 16}" text-anchor="middle" '
                     f'fill="#1a1a1a" {CHART_FONT} font-size="{CHART_FONT_SIZE}">@{k}</text>')

    parts.append(_svg_footer())
    return "\n".join(parts)


def generate_markdown_report(run: EvalRun) -> str:
    """Generate a Markdown report summarizing an EvalRun."""
    lines: list[str] = []
    lines.append("# Eval Report")
    lines.append("")
    lines.append(f"- **Run ID:** `{run.run_id}`")
    lines.append(f"- **Tenant:** {run.tenant_id}")
    lines.append(f"- **Golden set:** {run.golden_path or '(inline)'}")
    lines.append(f"- **Items:** {run.num_items}")
    lines.append(f"- **Date:** {run.created_at}")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------:|")
    lines.append(f"| Mean MRR | {run.mean_mrr:.4f} |")
    lines.append(f"| Pass rate (judge) | {run.pass_rate:.4f} |")
    lines.append(f"| Citation validity | {run.citation_validity_rate:.4f} |")
    lines.append(f"| Refusal rate | {run.refusal_rate:.4f} |")
    lines.append(f"| Error rate | {run.error_rate:.4f} |")
    for k in sorted(run.mean_recall_at_k):
        lines.append(f"| Mean recall@{k} | {run.mean_recall_at_k[k]:.4f} |")
    for k in sorted(run.mean_precision_at_k):
        lines.append(f"| Mean precision@{k} | {run.mean_precision_at_k[k]:.4f} |")
    for k in sorted(run.mean_hit_rate):
        lines.append(f"| Mean hit rate@{k} | {run.mean_hit_rate[k]:.4f} |")
    for k in sorted(run.mean_ndcg_at_k):
        lines.append(f"| Mean nDCG@{k} | {run.mean_ndcg_at_k[k]:.4f} |")
    lines.append("")
    lines.append("## Recall Chart")
    lines.append("")
    lines.append(render_recall_chart(run))
    lines.append("")
    lines.append("## Per-Item Results")
    lines.append("")
    lines.append(
        "| Item | Query | Retrieved | Relevant | MRR | "
        + " | ".join(f"R@{k}" for k in sorted(run.mean_recall_at_k))
        + " |"
    )
    lines.append(
        "|------|-------|-----------|----------|-----|"
        + "|".join("---:" for _ in sorted(run.mean_recall_at_k))
        + "|"
    )
    for item in run.items:
        rs = " | ".join(f"{item.recall_at_k.get(k, 0.0):.2f}" for k in sorted(run.mean_recall_at_k))
        lines.append(
            f"| {item.item_id} | {html_escape(item.query)} | "
            f"{len(item.retrieved_doc_ids)} | {len(item.relevant_doc_ids)} | "
            f"{item.mrr:.3f} | {rs} |"
        )
    lines.append("")
    lines.append("## Configuration")
    lines.append("")
    for key, value in run.config.items():
        lines.append(f"- **{key}:** {value}")
    lines.append("")
    return "\n".join(lines)


def generate_csv_report(run: EvalRun) -> str:
    """Generate a CSV report with per-item retrieval metrics."""
    output = io.StringIO()
    ks = sorted(run.mean_recall_at_k)
    fieldnames: list[str] = [
        "item_id", "query", "tenant_id", "retrieved_count", "relevant_count",
        "mrr", "citation_valid", "is_refusal", "error",
    ]
    fieldnames += [f"recall_at_{k}" for k in ks]
    fieldnames += [f"precision_at_{k}" for k in ks]
    fieldnames += [f"hit_rate_at_{k}" for k in ks]

    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for item in run.items:
        row: dict[str, Any] = {
            "item_id": item.item_id,
            "query": item.query,
            "tenant_id": item.tenant_id,
            "retrieved_count": len(item.retrieved_doc_ids),
            "relevant_count": len(item.relevant_doc_ids),
            "mrr": item.mrr,
            "citation_valid": item.citation_valid,
            "is_refusal": item.is_refusal,
            "error": item.error or "",
        }
        for k in ks:
            row[f"recall_at_{k}"] = item.recall_at_k.get(k, 0.0)
            row[f"precision_at_{k}"] = item.precision_at_k.get(k, 0.0)
            row[f"hit_rate_at_{k}"] = item.hit_rate_at_k.get(k, 0.0)
        writer.writerow(row)
    return output.getvalue()


def write_report(run: EvalRun, output_dir: str | None = None) -> dict[str, str]:
    """Write Markdown, CSV, and chart files for an EvalRun.

    Args:
        run: The EvalRun to report.
        output_dir: Directory to write files into (default: current directory).

    Returns:
        Mapping of report kind to written file path.
    """
    from pathlib import Path

    base = Path(output_dir) if output_dir else Path()
    base.mkdir(parents=True, exist_ok=True)

    md_path = base / "eval_report.md"
    csv_path = base / "eval_report.csv"

    md_path.write_text(generate_markdown_report(run), encoding="utf-8")
    csv_path.write_text(generate_csv_report(run), encoding="utf-8")

    return {"markdown": str(md_path), "csv": str(csv_path)}
