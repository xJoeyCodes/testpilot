import { CheckCircle2, CircleAlert, CircleHelp, ShieldCheck } from "lucide-react";
import { terminal } from "@/hooks/use-analysis";
import { label, percent, scenarioInfo, seconds } from "@/lib/display";
import type { Analysis, Execution, Gate } from "@/lib/types";
import { Notice, Status } from "@/components/ui";

const decisions = {
  PASS: { title: "Checks passed", detail: "Both versions passed the validated checks. No regression was verified.", icon: CheckCircle2 },
  BLOCK: { title: "Regression detected", detail: "A test passed on the correct version and failed on the changed version.", icon: CircleAlert },
  REVIEW: { title: "Review needed", detail: "The evidence is incomplete or uncertain. A release decision needs further review.", icon: CircleHelp },
};

function replayEvidence(run: Analysis | undefined, gate?: Gate) {
  if (gate?.decision !== "BLOCK") return;
  for (const failure of gate.verified_failures) {
    const suite = failure.startsWith("baseline:") ? run?.baseline_candidate : run?.attempts.at(-1)?.candidate;
    const test = suite?.tests.find((item) => failure.endsWith(item.class_name + "::" + item.name));
    const [first, retry] = test?.payments ?? [];
    if (first?.key && retry && first.key === retry.key && first.source === retry.source &&
        first.destination === retry.destination && first.amount === retry.amount && first.currency === retry.currency &&
        first.balance_after === retry.balance_before && Number(first.balance_before) > Number(first.balance_after) &&
        Number(retry.balance_before) > Number(retry.balance_after) && retry.balance_after !== null) {
      return first.currency + " " + first.balance_before + " ? " + first.balance_after + " ? " + retry.balance_after;
    }
  }
}

export function DecisionPanel({ run, runId, gate, provenance, error, gateError, retry }: {
  run?: Analysis; runId?: string; gate?: Gate; provenance: string; error?: string; gateError?: string; retry: () => void;
}) {
  const balances = replayEvidence(run, gate);
  const decision = gate && decisions[gate.decision];
  const Icon = decision?.icon ?? ShieldCheck;
  const status = gate?.decision ?? run?.status ?? "queued";
  const diagnostics = run?.errors?.filter((message) => !gate?.reasons.includes(message)) ?? [];
  const hasExecution = Boolean(run?.baseline_reference || run?.baseline_candidate || run?.attempts?.some((a) => a.reference || a.candidate));
  return <section className={`panel decision-panel decision-${status.toLowerCase()}`} aria-labelledby="decision-title">
    <div className="section-heading">
      <div><h2 id="decision-title">Quality gate</h2><p>{run ? scenarioInfo(run.scenario.id).name + " · " : ""}{provenance}</p></div>
      <Status value={status} text={gate?.decision} />
    </div>
    <div className="panel-body decision-body" aria-live="polite">
      {gate && decision ? <>
        <div className="decision-callout"><Icon aria-hidden="true" size={26} strokeWidth={1.6} />
          <div><h3>{decision.title}</h3><p>{balances ? "Retrying the same payment debited the source wallet twice." : decision.detail}</p>
            {balances && <p><strong>Source balance</strong> {balances}</p>}</div></div>
        {run && terminal(run) && !hasExecution && <p className="run-note">No tests were executed. See the workflow diagnostics below.</p>}
        {run?.status === "error" && hasExecution && <p className="run-note">The workflow reported an error. The quality decision reflects the available execution evidence.</p>}
        {!!gate.reasons.length && <div className="decision-reasons"><h3>Decision evidence</h3>
          <ul>{gate.reasons.map((reason, index) => <li key={index}>{reason}</li>)}</ul></div>}
        {!!gate.verified_failures.length && <details className="verified-checks"><summary>View evidence</summary><h3>{gate.verified_failures.length} verified failure{gate.verified_failures.length === 1 ? "" : "s"}</h3>
          {gate.verified_failures.map((failure, index) => {
            const name = failure.split("::").at(-1) ?? failure;
            const planned = run?.plan?.scenarios.find((item) => item.test_name === name);
            const suite = failure.startsWith("baseline:") ? run?.baseline_candidate : run?.attempts.at(-1)?.candidate;
            const observed = suite?.tests.find((test) => failure.endsWith(test.class_name + "::" + test.name));
            return <article className="verified-check" key={index}>
              <h4>{label(name.replace(/^test_/, ""))}</h4>
              <div className="verified-pair"><span>Correct version <strong>Passed</strong></span><span>Changed version <strong>Failed</strong></span></div>
              {planned && <details><summary>Expected behaviour</summary><p>{planned.expected_behaviour}</p></details>}
              {observed?.message && <details><summary>Observed assertion failure</summary><pre>{observed.message}</pre></details>}
              <code>{failure}</code>
            </article>;
          })}</details>}
      </> : gateError ? <Notice title="Quality decision unavailable" retry={retry}>{gateError}</Notice>
        : error ? <p className="muted">Waiting to reconnect to the run.</p>
        : <div className="decision-callout"><Icon size={26} strokeWidth={1.6} aria-hidden="true" /><div>
          <h3>{run && terminal(run) ? "Loading decision" : "Analysis in progress"}</h3>
          <p>The quality decision will appear when execution and reporting finish.</p></div></div>}
      {!!diagnostics.length && <div className="decision-reasons"><h3>Workflow diagnostics</h3><ul>{diagnostics.map((message, index) => <li key={index}>{message}</li>)}</ul></div>}
      {run && terminal(run) && <a className="text-action" href="#analysis-details">Inspect detailed analysis</a>}
      {runId && <div className="run-reference"><span>Run ID</span> <code>{runId}</code></div>}
    </div>
  </section>;
}

function Outcome({ title, execution, pending }: { title: string; execution?: Execution | null; pending: boolean }) {
  return <div className={"paired-outcome " + execution?.status}>
    <div className="paired-outcome-heading"><span>{title}</span>{execution && <Status value={execution.status} />}</div>
    {execution ? <>
      <p className="outcome-count"><strong>{execution.passed}</strong> / {execution.total} passed</p>
      <p className="muted outcome-counts">{execution.failed} failed · {execution.skipped} skipped{execution.errors ? ` · ${execution.errors} errors` : ""}</p>
      <p className="outcome-coverage">{execution.coverage ? `${percent(execution.coverage.percent_covered)} line coverage` : "Coverage unavailable"}</p>
    </> : <p className="muted">{pending ? "Waiting for execution" : "No execution recorded"}</p>}
  </div>;
}

export function ExecutionSummary({ run, gate }: { run: Analysis; gate?: Gate }) {
  const latest = run.attempts?.at(-1);
  const executions = [run.baseline_reference, run.baseline_candidate,
    ...run.attempts.flatMap((entry) => [entry.reference, entry.candidate])].filter((item) => item != null);
  const pending = !terminal(run);
  return <section className="panel" aria-labelledby="execution-summary-title">
    <div className="section-heading"><div><h2 id="execution-summary-title">Test outcomes</h2>
      <p>Compare the same test suites on the correct reference and changed candidate.</p></div></div>
    <div className="panel-body paired-summary">
      <table className="suite-comparison">
        <thead><tr><th scope="col">Suite</th><th scope="col">Correct version</th><th scope="col">Changed version</th></tr></thead>
        <tbody>{[
          { name: "Existing tests", reference: run.baseline_reference, candidate: run.baseline_candidate },
          { name: run.origin === "replay" ? "Replay tests" : "AI-generated tests", reference: latest?.reference, candidate: latest?.candidate },
        ].map(({ name, reference, candidate }) => <tr key={name}>
          <th scope="row">{name}</th>
          <td><Outcome title="Correct version" execution={reference} pending={pending} /></td>
          <td><Outcome title="Changed version" execution={candidate} pending={pending} /></td>
        </tr>)}</tbody>
      </table>
      <dl className="execution-totals"><div><dt>Verified failures</dt><dd>{gate?.verified_failures.length ?? "—"}</dd></div>
        <div><dt>Total execution time</dt><dd>{executions.length ? seconds(executions.reduce((sum, item) => sum + item.duration_seconds, 0)) : "—"}</dd></div>
        <div><dt>Generated test attempts</dt><dd>{run.attempts.length}</dd></div></dl>
    </div>
  </section>;
}
