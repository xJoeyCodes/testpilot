import type { Metadata } from "next";
import { AnalysisWorkspace } from "@/components/analysis/workspace";

export const metadata: Metadata = { title: "Regression analysis" };

export default async function Page({ searchParams }: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const query = await searchParams;
  const scenario = typeof query.scenario === "string" ? query.scenario : "";
  const id = typeof query.run === "string" && /^[0-9a-f-]{36}$/i.test(query.run) ? query.run : "";
  const mode = (query.recorded === "live" || query.recorded === "replay") && /^payment-[1-3]$/.test(scenario)
    ? query.recorded : undefined;
  return <AnalysisWorkspace key={JSON.stringify([scenario, id, mode])} initialScenario={scenario} initialRun={id} recordedMode={mode} />;
}
