import Link from "next/link";
import { notFound } from "next/navigation";
import { deleteDataset } from "@/app/actions";
import { AnalysisForm } from "@/components/analysis-form";
import { ConfirmSubmit } from "@/components/confirm-submit";
import { ProfileView } from "@/components/profile-view";
import { RefreshWhilePending } from "@/components/refresh-while-pending";
import { RunStatusBadge, typeLabel } from "@/components/run-meta";
import { Card, CardBody, CardHeader, CardTitle, Badge } from "@/components/ui";
import { db } from "@/lib/db";
import { hasRole, requireProjectRole } from "@/lib/permissions";
import { currentUser } from "@/lib/session";
import type { DesignConfig, GeneratedDesign } from "@/lib/doe-types";
import type { Profile } from "@/lib/types";

export default async function DatasetPage({ params }: { params: Promise<{ projectId: string; datasetId: string }> }) {
  const { projectId, datasetId } = await params;
  const user = await currentUser();
  const membership = await requireProjectRole(projectId, user.id);
  const dataset = await db.dataset.findFirst({
    where: { id: datasetId, projectId },
    include: { project: true, design: { select: { id: true, name: true, config: true, runs: true } }, runs: { orderBy: { createdAt: "desc" }, include: { createdBy: { select: { name: true, email: true } } } } },
  });
  if (!dataset) notFound();
  const canEdit = hasRole(membership.role, "EDITOR");
  const profile = dataset.profile as unknown as Profile | null;
  const outlierRuns = dataset.runs
    .filter((r) => r.type === "OUTLIERS" && r.exclusionsConfirmed)
    .map((r) => ({ id: r.id, name: r.name, count: r.exclusions.length }));
  const planned = dataset.design
    ? {
        id: dataset.design.id, name: dataset.design.name,
        factors: (dataset.design.runs as unknown as GeneratedDesign).factors.map((f) => ({ name: f.name, low: f.low, high: f.high })),
        responses: (dataset.design.config as unknown as DesignConfig).responses,
      }
    : null;
  const pending = dataset.runs.some((r) => r.status === "QUEUED" || r.status === "RUNNING");

  return (
    <div>
      <RefreshWhilePending pending={pending} />
      <div className="flex items-start justify-between gap-4">
        <div>
          <Link href={`/projects/${projectId}`} className="text-sm text-slate-500 hover:text-slate-800">← {dataset.project.name}</Link>
          <h1 className="mt-1 text-3xl">{dataset.name}</h1>
          <p className="mt-1 text-xs text-slate-500">
            {dataset.fileName} · {(dataset.sizeBytes / 1024).toFixed(1)} KB · SHA-256 {dataset.sha256.slice(0, 12)}…
          </p>
        </div>
        {canEdit && (
          <form action={deleteDataset.bind(null, projectId, datasetId)}>
            <ConfirmSubmit message={`Delete dataset "${dataset.name}" and its analyses? This cannot be undone.`}>Delete dataset</ConfirmSubmit>
          </form>
        )}
      </div>

      {dataset.status === "READY" && profile ? (
        <>
        <div className="mt-6 space-y-6">
          {canEdit ? (
            <Card className="overflow-hidden">
              <CardHeader><CardTitle>New analysis</CardTitle></CardHeader>
              <AnalysisForm projectId={projectId} datasetId={datasetId} columns={profile.columns} outlierRuns={outlierRuns} design={planned} />
            </Card>
          ) : (
            <Card><CardBody className="text-sm text-slate-600">You have view access to this project. Ask an owner to make you an editor to run analyses.</CardBody></Card>
          )}
          <Card>
            <CardHeader><CardTitle>Analyses ({dataset.runs.length})</CardTitle></CardHeader>
            <ul className="divide-y divide-slate-100">
              {dataset.runs.length === 0 && <li className="px-5 py-4 text-sm text-slate-500">No analyses yet. Pick a method above to run the first one.</li>}
              {dataset.runs.map((r) => (
                <li key={r.id}>
                  <Link
                    href={`/projects/${projectId}/runs/${r.id}`}
                    className="grid items-center gap-x-4 gap-y-1 px-5 py-3 hover:bg-slate-50 sm:grid-cols-[minmax(0,1fr)_auto_auto_auto]"
                  >
                    <span className="truncate text-sm font-medium text-slate-800">{r.name}</span>
                    <span className="flex items-center gap-2 text-xs text-slate-500">
                      <Badge>{typeLabel[r.type]}</Badge>
                      {r.excludeRows.length > 0 && <span>{r.excludeRows.length} rows excluded</span>}
                    </span>
                    <span className="text-xs text-slate-500 sm:w-44 sm:text-right">{r.createdAt.toLocaleString()}</span>
                    <span className="sm:w-16 sm:text-right"><RunStatusBadge status={r.status} /></span>
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <h2 className="mt-12 font-serif text-2xl">Data profile</h2>
        <p className="mb-4 mt-1 text-sm text-slate-500">How each column was read, with distributions and data-quality notes.</p>
        <ProfileView profile={profile} />
        </>
      ) : (
        <Card className="mt-6">
          <CardBody>
            <Badge tone={dataset.status === "FAILED" ? "red" : "amber"}>{dataset.status.toLowerCase()}</Badge>
            {dataset.error && <p className="mt-2 text-sm text-red-700">{dataset.error}</p>}
          </CardBody>
        </Card>
      )}
    </div>
  );
}
