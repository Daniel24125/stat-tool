import { CopyButton } from "@/components/copy-button";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui";
import { getMethods } from "@/lib/stats";

/** Methods text for a finished run, built from the decisions the analysis recorded. */
export async function MethodsBox({ type, results }: { type: string; results: unknown }) {
  let paragraph: string | null = null;
  try {
    paragraph = (await getMethods([{ type: type.toLowerCase(), results }])).paragraph;
  } catch {
    return null; // the methods text is a convenience; never block the results page
  }
  return (
    <Card>
      <CardHeader className="flex items-center justify-between">
        <CardTitle>Methods paragraph</CardTitle>
        <CopyButton text={paragraph} />
      </CardHeader>
      <CardBody className="space-y-2 text-sm leading-relaxed">
        <p>{paragraph}</p>
        <p className="text-xs text-slate-500">Reference entries for the libraries named here are on the <a className="underline" href="/citations">citing page</a>.</p>
      </CardBody>
    </Card>
  );
}
