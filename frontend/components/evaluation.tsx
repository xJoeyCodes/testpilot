"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { getEvaluations } from "@/lib/api";
import { percent, scenarioInfo, seconds } from "@/lib/display";
import type { Detection, EvaluationMode } from "@/lib/types";
import { useResource } from "@/hooks/use-resource";
import { ActionLink, Metric, Notice, PageHeader, Status } from "./ui";

function DetectionBar({ heading, value, size }: { heading: string; value: Detection; size: number }) {
  const measured = value.rate !== null;
  return <div className="comparison-row">
    <div><h3>{heading}</h3><p className="muted">{value.detected} detected · {value.assessed} of {size} assessed</p></div>
    <div className="bar-slot">{measured ? <progress max={1} value={value.rate!} aria-label={heading + " detection rate"} /> : <span className="muted">Measurement unavailable</span>}</div>
    <strong>{measured ? percent(value.rate! * 100) : "—"}</strong>
  </div>;
}

const outcome = (assessed: boolean, detected: boolean) => !assessed ? "Unassessed" : detected ? "Detected" : "Missed";

export function EvaluationWorkspace() {
  const evaluation = useResource(getEvaluations);
  const [selected, setSelected] = useState<EvaluationMode>();
  const result = evaluation.data?.find((item) => item.mode === selected) ?? evaluation.data?.[0];
  const replay = result?.mode === "replay";
  const combined = replay ? "Baseline + replay tests" : "Baseline + AI-generated tests";
  const allCovered = result?.scenarios.some((item) => Object.values(item.execution).some((run) => !!run?.coverage));
  return <>
    <PageHeader title="Evaluation" description="Compare defect detection on the synthetic payment benchmark." />
    {evaluation.loading && <div className="panel panel-body muted" role="status">Loading saved benchmark results…</div>}
    {evaluation.error && <Notice title="Evaluation unavailable" retry={evaluation.retry}>{evaluation.error}</Notice>}
    {evaluation.data?.length === 0 && <section className="panel empty-workspace">
      <h2>No saved benchmark</h2><p>Run the payment benchmark and refresh this page to inspect recorded results.</p>
      <button className="button secondary" type="button" onClick={evaluation.retry}>Refresh</button>
    </section>}
    {result && <>
      <div className="evaluation-meta">
        <span className="technical-label">{replay ? "Deterministic replay" : "Recorded live AI evaluation"}</span>
        <p>{result.scenario_count} seeded payment scenarios{replay ? " · Checked-in tests executed against both revisions" : " · Previously executed analysis"}</p>
        {(evaluation.data?.length ?? 0) > 1 && <label className="inline-field">Dataset
          <select value={result.mode} onChange={(event) => setSelected(event.target.value as EvaluationMode)}>
            <option value="live">Recorded live AI</option><option value="replay">Deterministic replay</option>
          </select>
        </label>}
      </div>
      <section className="panel mb-4" aria-labelledby="detection-heading">
        <div className="section-heading"><div><h2 id="detection-heading">Defect detection</h2>
          <p>A detection requires a test that passes on the correct version and fails on the changed version. Each scenario counts once per suite.</p></div></div>
        <div className="panel-body"><DetectionBar heading="Existing baseline" value={result.baseline} size={result.scenario_count} />
          <DetectionBar heading={combined} value={result.combined} size={result.scenario_count} /></div>
      </section>
      <dl className="panel metrics mb-4" aria-label="Measured evaluation metrics">
        <Metric name={replay ? "Valid replay tests" : "Valid generated tests"} value={result.valid_generated_tests} detail="Validated on both versions" />
        <Metric name="Invalid tests" value={result.invalid_generated_tests} />
        <Metric name="Reference false positives" value={result.false_positives_on_reference} detail="Failures on the correct version" />
        <Metric name="Workflow duration" value={seconds(result.duration_seconds)} detail={result.model_tokens.total_tokens == null ? undefined : result.model_tokens.total_tokens.toLocaleString() + " model tokens"} />
      </dl>
      <section className="panel" aria-labelledby="comparison-heading">
        <div className="section-heading"><div><h2 id="comparison-heading">Scenario comparison</h2>
          <p>Open a run to see the paired execution and gate evidence.</p></div></div>
        <div className="table-scroll evaluation-table"><table role="table">
          <caption className="sr-only">Payment benchmark comparison</caption>
          <thead role="rowgroup"><tr role="row"><th scope="col">Scenario</th><th scope="col">Baseline</th><th scope="col">{combined}</th>
            {allCovered && <th scope="col">Candidate coverage <span className="table-detail">Baseline / additional tests</span></th>}<th scope="col">Quality gate</th></tr></thead>
          <tbody role="rowgroup">{result.scenarios.map((row) => <tr role="row" key={row.scenario}>
            <th scope="row"><Link className="evidence-link" href={"/analysis?recorded=" + result.mode + "&scenario=" + encodeURIComponent(row.scenario)}>
              {scenarioInfo(row.scenario).name}<ArrowRight size={14} aria-hidden="true" /></Link>
              <span className="table-detail">{seconds(row.duration_seconds)}</span></th>
            <td><span className="mobile-label" aria-hidden="true">Baseline</span><span>{outcome(row.baseline_assessed, row.baseline_detected)}</span></td>
            <td><span className="mobile-label" aria-hidden="true">{combined}</span><span>{outcome(row.combined_assessed, row.combined_detected)}</span></td>
            {allCovered && <td className="duration"><span className="mobile-label" aria-hidden="true">Candidate coverage (baseline / additional)</span><span>{percent(row.execution.baseline_candidate?.coverage?.percent_covered)} / {percent(row.execution.generated_candidate?.coverage?.percent_covered)}</span></td>}
            <td><span className="mobile-label" aria-hidden="true">Quality gate</span><Status value={row.gate.decision} text={row.gate.decision} /></td>
          </tr>)}</tbody></table></div>
      </section>
      <div className="flat-section"><p>Results describe this small synthetic benchmark. Coverage is measured separately for each test suite.</p>
        <ActionLink href="/analysis" secondary>Open analysis</ActionLink></div>
    </>}
  </>;
}
