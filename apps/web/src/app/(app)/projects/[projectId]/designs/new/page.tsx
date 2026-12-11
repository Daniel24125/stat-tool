import Link from "next/link";
import { DesignWizard } from "@/components/design-wizard";
import { requireProjectRole } from "@/lib/permissions";
import { currentUser } from "@/lib/session";

export default async function NewDesignPage({ params }: { params: Promise<{ projectId: string }> }) {
  const { projectId } = await params;
  const user = await currentUser();
  await requireProjectRole(projectId, user.id, "EDITOR");
  return (
    <div className="max-w-5xl">
      <Link href={`/projects/${projectId}`} className="text-sm text-slate-500 hover:text-ink">← Project</Link>
      <h1 className="mt-1 text-3xl">Plan an experiment</h1>
      <p className="mb-8 mt-1 max-w-[65ch] text-sm text-slate-500">
        Describe what you want to learn and we will recommend a design, show what it can and cannot tell you, and give you a randomised run sheet.
      </p>
      <DesignWizard projectId={projectId} />
    </div>
  );
}
