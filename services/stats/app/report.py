"""Exportable reports (DOCX and PDF) built from finished runs."""

from __future__ import annotations

import io
import platform
from datetime import datetime, timezone
from typing import Any

from .methods import APP_VERSION, LIBRARIES, LABEL, USES, citations, methods_paragraph

MAX_TRAIL = 40


def _clean(s: Any) -> str:
    return " ".join(str(s if s is not None else "").split())


def build_model(title: str, project: str, runs: list[dict[str, Any]], alpha: float = 0.05) -> dict:
    """Format-independent report content."""
    usable = [r for r in runs if r.get("type") in USES]
    methods = methods_paragraph(usable, alpha)
    sections = []
    for r in runs:
        res = r.get("results") or {}
        t = r.get("type")
        info = res.get("data_info") or {}
        trail = [
            {k: _clean(s.get(k)) for k in ("check", "result", "consequence")}
            for s in (res.get("trail") or [])[:MAX_TRAIL]
        ]
        sections.append({
            "name": _clean(r.get("name") or LABEL.get(t, t)),
            "kind": LABEL.get(t, _clean(t)),
            "dataset": _clean(r.get("dataset")),
            "created": _clean(r.get("created")),
            "n_used": info.get("n_used"),
            "summary": _clean(res.get("summary")),
            "warnings": [_clean(w) for w in (res.get("warnings") or []) if isinstance(w, str)],
            "trail": trail,
        })
    refs = citations([k for k in methods["libraries"]])["libraries"]
    return {
        "title": _clean(title) or "StatTool report",
        "project": _clean(project),
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "software": f"StatTool v{APP_VERSION}, Python {platform.python_version()}",
        "methods": methods["paragraph"],
        "sections": sections,
        "references": [{"name": x["name"], "version": x["version"], "apa": x["apa"]} for x in refs],
    }


def to_docx(m: dict) -> bytes:
    from docx import Document
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10.5)
    doc.add_heading(m["title"], 0)
    meta = doc.add_paragraph()
    meta.add_run(f"Project: {m['project']}\n" if m["project"] else "")
    meta.add_run(f"Generated {m['generated']} · {m['software']}")

    doc.add_heading("Methods", 1)
    doc.add_paragraph(m["methods"])

    doc.add_heading("Results", 1)
    for s in m["sections"]:
        doc.add_heading(s["name"], 2)
        line = s["kind"].capitalize() + (f" · dataset: {s['dataset']}" if s["dataset"] else "") + (f" · n = {s['n_used']}" if s["n_used"] else "")
        p = doc.add_paragraph(line)
        p.runs[0].italic = True
        if s["summary"]:
            doc.add_paragraph(s["summary"])
        for w in s["warnings"]:
            doc.add_paragraph(w, style="List Bullet")
        if s["trail"]:
            doc.add_paragraph("Decisions and diagnostics:").runs[0].bold = True
            table = doc.add_table(rows=1, cols=3)
            table.style = "Light Grid Accent 1"
            for c, h in zip(table.rows[0].cells, ("Check", "Result", "Consequence")):
                c.text = h
            for row in s["trail"]:
                cells = table.add_row().cells
                cells[0].text, cells[1].text, cells[2].text = row["check"], row["result"], row["consequence"]

    doc.add_heading("References", 1)
    for ref in m["references"]:
        doc.add_paragraph(ref["apa"])
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def to_pdf(m: dict) -> bytes:
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    ss = getSampleStyleSheet()
    cell = ss["BodyText"].clone("cell", fontSize=8, leading=10)
    e = lambda s: escape(str(s))  # noqa: E731
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm, title=m["title"])
    f: list = [Paragraph(e(m["title"]), ss["Title"])]
    if m["project"]:
        f.append(Paragraph(f"Project: {e(m['project'])}", ss["BodyText"]))
    f += [Paragraph(f"Generated {e(m['generated'])} · {e(m['software'])}", ss["BodyText"]), Spacer(1, 6),
          Paragraph("Methods", ss["Heading1"]), Paragraph(e(m["methods"]), ss["BodyText"]), Paragraph("Results", ss["Heading1"])]
    for s in m["sections"]:
        f.append(Paragraph(e(s["name"]), ss["Heading2"]))
        line = s["kind"].capitalize() + (f" · dataset: {s['dataset']}" if s["dataset"] else "") + (f" · n = {s['n_used']}" if s["n_used"] else "")
        f.append(Paragraph(f"<i>{e(line)}</i>", ss["BodyText"]))
        if s["summary"]:
            f.append(Paragraph(e(s["summary"]), ss["BodyText"]))
        for w in s["warnings"]:
            f.append(Paragraph("• " + e(w), ss["BodyText"]))
        if s["trail"]:
            data = [[Paragraph(f"<b>{h}</b>", cell) for h in ("Check", "Result", "Consequence")]]
            data += [[Paragraph(e(r[k]), cell) for k in ("check", "result", "consequence")] for r in s["trail"]]
            t = Table(data, colWidths=[40 * mm, 45 * mm, 85 * mm], repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            f += [Spacer(1, 4), t]
    f.append(Paragraph("References", ss["Heading1"]))
    f += [Paragraph(e(r["apa"]), ss["BodyText"]) for r in m["references"]]
    doc.build(f)
    return buf.getvalue()
