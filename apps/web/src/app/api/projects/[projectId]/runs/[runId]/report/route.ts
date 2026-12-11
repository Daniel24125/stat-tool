import { NextResponse, type NextRequest } from "next/server";
import { db } from "@/lib/db";
import { requireProjectRole } from "@/lib/permissions";
import { currentUser } from "@/lib/session";
import { buildReport } from "@/lib/stats";

const MIME = { docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document", pdf: "application/pdf" } as const;

export async function GET(req: NextRequest, { params }: { params: Promise<{ projectId: string; runId: string }> }) {
  const { projectId, runId } = await params;
  const format = req.nextUrl.searchParams.get("format") === "pdf" ? "pdf" : "docx";
  const user = await currentUser();
  try {
    await requireProjectRole(projectId, user.id);
  } catch {
    return NextResponse.json({ error: "Forbidden" }, { status: 403 });
  }
  const run = await db.analysisRun.findFirst({
    where: { id: runId, projectId, status: "DONE" },
    include: { dataset: { select: { name: true } }, project: { select: { name: true } } },
  });
  if (!run) return NextResponse.json({ error: "Not found" }, { status: 404 });
  try {
    const bytes = await buildReport({
      title: run.name, project: run.project.name, format,
      runs: [{ type: run.type.toLowerCase(), name: run.name, dataset: run.dataset.name, created: run.createdAt.toISOString().slice(0, 10), results: run.results }],
    });
    const file = run.name.replace(/[^\w.-]+/g, "_").slice(0, 60) || "report";
    return new NextResponse(bytes, { headers: { "Content-Type": MIME[format], "Content-Disposition": `attachment; filename="${file}.${format}"` } });
  } catch {
    return NextResponse.json({ error: "Could not build the report" }, { status: 502 });
  }
}
