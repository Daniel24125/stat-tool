import Link from "next/link";
import { notFound } from "next/navigation";
import { deleteDesign } from "@/app/design-actions";
import { ConfirmSubmit } from "@/components/confirm-submit";
import { DesignFacts, DesignTable } from "@/components/design-table";
import { DownloadRunSheet } from "@/components/download-run-sheet";
import { UploadDataset } from "@/components/upload-dataset";
import { Badge, Card, CardBody, CardHeader, CardTitle } from "@/components/ui";
import { db } from "@/lib/db";
import type { DesignConfig, GeneratedDesign } from "@/lib/doe-types";
import { hasRole, requireProjectRole } from "@/lib/permissions";
import { currentUser } from "@/lib/session";

const GOAL = { screening: "Screening", optimization: "Optimisation", unsure: "Screening, then optimisation" } as const;

export default async function DesignPage({ params }: { params: Promise<{ projectId: string; designId: string }> }) {
  const { projectId, designId } = await params;
  const user = await currentUser();
  const membership = await requireProjectRole(projectId, user.id);
  const row = await db.experimentDesign.findFirst({
    where: { id: designId, projectId },
    include: { createdBy: { select: { name: true, email: true } }, datasets: { orderBy: { createdAt: "desc" }, select: { id: true, name: true, status: true, createdAt: true } } },
  });
  if (!row) notFound();
  const d = row.runs as unknown as GeneratedDesign;
  const cfg = row.config as unknown as DesignConfig;
  const canEdit = hasRole(membership.role, "EDITOR");

  return (
    <div className="max-w-5xl space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link href={`/projects/${projectId}`} className="text-sm text-slate-500 hover:text-ink">← Project</Link>
          <h1 className="mt-1 text-3xl">{row.name}</h1>
          <p className="mt-2 flex flex-wrap items-center gap-2 text-sm text-slate-500">
            <Badge tone="blue">{d.name}</Badge>
            <Badge>{GOAL[row.goal as keyof typeof GOAL] ?? row.goal}</Badge>
            {d.resolution && d.resolution !== "full" && <Badge>resolution {d.resolution}</Badge>}
            <span>planned by {row.createdBy.name ?? row.createdBy.email} on {row.createdAt.toLocaleDateString()}</span>
          </p>
        </div>
        {canEdit && (
          <form action={deleteDesign.bind(null, projectId, row.id)}>
            <ConfirmSubmit message={`Delete the experiment "${row.name}"? Datasets uploaded for it are kept.`}>Delete</ConfirmSubmit>
          </form>
        )}
      </div>

      {/* the three things to do, in order */}
      <ol className="grid gap-3 md:grid-cols-3">
        {[
          ["Run the experiments", "Do the runs in the order listed. The order is randomised on purpose, so please keep it."],
          ["Record the responses", `Fill in the ${cfg.responses.join(", ")} column${cfg.responses.length > 1 ? "s" : ""} of the run sheet.`],
          ["Upload the results", "Upload the filled run sheet below and analyse it. The design's exact levels are used automatically."],
        ].map(([t, s], i) => (
          <li key={t} className="flex gap-3 rounded-[var(--radius-panel)] border border-rule bg-white p-4">
            <span className="font-serif text-2xl leading-none text-brand-600">{i + 1}</span>
            <div><p className="text-sm font-medium">{t}</p><p className="mt-0.5 text-xs text-slate-500">{s}</p></div>
          </li>
        ))}
      </ol>
      <div><DownloadRunSheet design={d} responses={cfg.responses} name={row.name} /></div>

      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div>
          <h2 className="mb-3 text-sm font-semibold">Runs, in the order to carry them out</h2>
          <DesignTable d={d} maxRows={60} />
        </div>
        <Card className="self-start">
          <CardHeader><CardTitle>What this design gives you</CardTitle></CardHeader>
          <CardBody><DesignFacts d={d} /></CardBody>
        </Card>
      </div>

      {(d.warnings.length > 0 || d.notes.length > 0) && (
        <div className="max-w-[75ch] space-y-1 text-sm text-slate-600">
          {d.warnings.map((w) => <p key={w} className="text-amber-800">{w}</p>)}
          {d.notes.map((n) => <p key={n}>{n}</p>)}
        </div>
      )}
      {d.alias.length > 0 && (
        <div>
          <h2 className="text-sm font-semibold">Confounded terms</h2>
          <p className="text-xs text-slate-500">Terms in the same row cannot be told apart in this design; their effects add together.</p>
          <ul className="mt-2 grid gap-1 text-xs text-slate-700 sm:grid-cols-2">{d.alias.slice(0, 16).map((a, i) => <li key={i} className="rounded bg-white px-2 py-1 ring-1 ring-rule">{a.terms.join("  =  ")}</li>)}</ul>
        </div>
      )}

      <section>
        <h2 className="mb-3 text-sm font-semibold">Results</h2>
        {row.datasets.length > 0 && (
          <ul className="mb-4 divide-y divide-rule/70 rounded-[var(--radius-panel)] border border-rule bg-white">
            {row.datasets.map((ds) => (
              <li key={ds.id}>
                <Link href={`/projects/${projectId}/datasets/${ds.id}`} className="flex items-center justify-between px-4 py-3 text-sm hover:bg-paper/70">
                  <span className="font-medium">{ds.name}</span>
                  <span className="text-xs text-slate-500">Analyse this dataset · {ds.createdAt.toLocaleDateString()}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        {canEdit
          ? <UploadDataset projectId={projectId} designId={row.id} label="Drop the filled run sheet here (CSV or XLSX)" />
          : <p className="text-sm text-slate-500">Editors can upload the results.</p>}
      </section>
    </div>
  );
}
