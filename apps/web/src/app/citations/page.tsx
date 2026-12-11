import Link from "next/link";
import { CopyButton } from "@/components/copy-button";
import { getCitations } from "@/lib/stats";

export const dynamic = "force-dynamic";

export const metadata = { title: "Citing StatTool" };

export default async function CitationsPage() {
  let data: Awaited<ReturnType<typeof getCitations>> | null = null;
  try {
    data = await getCitations();
  } catch {}

  const all = (data?.libraries ?? []).map((l) => l.bibtex).join("\n\n");
  return (
    <main className="mx-auto max-w-3xl px-6 py-12">
      <Link href="/dashboard" className="text-sm text-slate-500 hover:text-slate-800">← Dashboard</Link>
      <h1 className="mt-2 text-2xl font-semibold">Citing StatTool</h1>
      <p className="mt-2 text-slate-600">
        StatTool runs on open-source scientific Python libraries. Cite the ones your analysis used; each run page has a methods paragraph naming them.
        Versions below are the ones running now{data ? ` (StatTool ${data.app_version})` : ""}.
      </p>
      {!data ? (
        <p className="mt-8 rounded border border-dashed p-4 text-sm text-slate-600">The statistics service is unreachable, so library versions and references cannot be shown right now.</p>
      ) : (
        <>
          <div className="mt-6"><CopyButton text={all} label="Copy all BibTeX" /></div>
          <ul className="mt-6 space-y-6">
            {data.libraries.map((l) => (
              <li key={l.key} className="rounded-lg border border-slate-200 bg-white p-4">
                <div className="flex items-baseline justify-between gap-3">
                  <h2 className="font-semibold">{l.name} {l.version && <span className="font-normal text-slate-500">{l.version}</span>}</h2>
                  <div className="flex gap-2"><CopyButton text={l.apa} label="APA" /><CopyButton text={l.bibtex} label="BibTeX" /></div>
                </div>
                <p className="mt-2 text-sm text-slate-700">{l.apa}</p>
                <pre className="mt-2 overflow-x-auto rounded bg-slate-50 p-2 text-xs">{l.bibtex}</pre>
              </li>
            ))}
          </ul>
        </>
      )}
    </main>
  );
}
