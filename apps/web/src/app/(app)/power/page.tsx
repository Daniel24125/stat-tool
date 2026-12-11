import { PowerCalculator } from "@/components/power-calculator";

export const metadata = { title: "Power & sample size · StatTool" };

export default function PowerPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl">Power &amp; sample size</h1>
        <p className="mt-1 max-w-2xl text-sm text-slate-600">
          Plan how many observations you need before collecting data. Leave one of sample size, power or effect size empty and it is solved for.
        </p>
      </div>
      <PowerCalculator />
    </div>
  );
}
