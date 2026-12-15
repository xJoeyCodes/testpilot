"use client";

import Link from "next/link";
import { ArrowRight, ArrowUpRight } from "lucide-react";
import { ActionLink, Notice, PageHeader } from "@/components/ui";
import { useResource } from "@/hooks/use-resource";
import { getScenarios } from "@/lib/api";
import { scenarioInfo, shortRevision } from "@/lib/display";

export default function Overview() {
  const scenarios = useResource(getScenarios);
  return <>
    <PageHeader title="Quality engineering" description="Analyse code changes, identify regression risks and validate payment behaviour."
      action={<ActionLink href="/analysis">Run analysis</ActionLink>} />
    <section aria-labelledby="scenarios-title" className="panel">
      <div className="section-heading"><div><h2 id="scenarios-title">Payment scenarios</h2>
        <p>Choose a change to compare with the correct payment implementation.</p></div>
        <span className="technical-label">Payment API</span>
      </div>
      {scenarios.loading && <div className="panel-body muted" role="status">Loading scenarios…</div>}
      {scenarios.error && <div className="panel-body"><Notice title="Scenarios unavailable" retry={scenarios.retry}>{scenarios.error}</Notice></div>}
      {scenarios.data?.length === 0 && <div className="panel-body"><Notice title="No scenarios available">The backend returned an empty scenario list.</Notice></div>}
      {scenarios.data?.map((scenario) => {
        const detail = scenarioInfo(scenario.id);
        return <Link className="scenario-row" key={scenario.id} href={"/analysis?scenario=" + encodeURIComponent(scenario.id)}
          aria-label={"Analyse " + detail.name}>
          <div><h3>{detail.name}</h3><p>{detail.description}</p></div>
          <div className="scenario-context"><span>{detail.context}</span><code>{shortRevision(scenario.reference)} → {shortRevision(scenario.candidate)}</code></div>
          <ArrowRight size={18} aria-hidden="true" />
        </Link>;
      })}
    </section>
    <section className="flat-section">
      <div><h2>Evaluation</h2><p>Inspect recorded benchmark results and evidence from the payment fixtures.</p></div>
      <Link href="/evaluation" className="button secondary">View evaluation <ArrowUpRight size={15} aria-hidden="true" /></Link>
    </section>
  </>;
}
