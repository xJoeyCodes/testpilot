"use client";

import { Check, ChevronDown, Copy } from "lucide-react";
import { useId, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { label, percent, seconds, shortRevision } from "@/lib/display";
import type { Analysis, Execution, Gate, PlannedCase, TestCase } from "@/lib/types";
import { Notice, Status } from "@/components/ui";

function Findings({ run, gate, openExecution }: { run: Analysis; gate?: Gate; openExecution: () => void }) {
  const finding = run.investigation;
  const cases = run.plan?.scenarios ?? [];
  return <div className="result-stack">
    {run.plan && <div><h3>Change assessment</h3><p>{run.plan.change_summary}</p>
      {!!run.plan.affected_functions.length && <p className="muted">Affected functions <code>{run.plan.affected_functions.join(", ")}</code></p>}</div>}
    {!!gate?.verified_failures.length && <div className="evidence-callout">
      <div><h3>Verified regression evidence</h3><p>The backend matched a candidate assertion failure to a passing reference test.</p></div>
      <button type="button" className="button secondary" onClick={openExecution}>Inspect execution</button>
    </div>}
    {finding && <section className="investigation">
      <div className="row-heading"><h3>Failure investigation</h3><Status value="review" text={label(finding.classification)} /></div>
      <p>{finding.summary}</p>
      <dl className="fact-grid">
        <div><dt>Likely cause</dt><dd>{finding.likely_root_cause}</dd></div>
        <div><dt>Corrective action</dt><dd>{finding.corrective_action}</dd></div>
        <div><dt>Uncertainty</dt><dd>{finding.uncertainty}</dd></div>
        <div><dt>Evidence</dt><dd><code>{finding.evidence_ids.join(", ") || "—"}</code></dd></div>
      </dl>
      {!!finding.source_locations.length && <div className="citation">{finding.source_locations.map((item, index) =>
        <code key={index}>{item.path}:{item.line}</code>)}</div>}
    </section>}
    {!!cases.length && <div><h3>Identified risks</h3>{cases.map((item) => {
      const verified = gate?.verified_failures.some((failure) => failure.endsWith("::" + item.test_name));
      return <article className="finding-row" key={item.test_name}>
        <div className="row-heading"><h4>{item.missing_scenario}</h4>
          <Status value={item.severity === "critical" || item.severity === "high" ? "warning" : "quiet"} text={label(item.severity)} /></div>
        <p>{item.regression_risk}</p>
        <p className="muted">{verified ? "Verified candidate failure" : "Potential regression risk"} <span aria-hidden="true">·</span> <code>{item.test_name}</code></p>
        <p><strong>Expected behaviour</strong> {item.expected_behaviour}</p>
        <code className="muted">{item.supporting_source.path}:{item.supporting_source.line}</code>
      </article>;
    })}</div>}
  </div>;
}

function TestPlan({ cases, requirements }: { cases: PlannedCase[]; requirements?: string }) {
  return <div className="table-scroll"><table>
    <caption className="sr-only">Planned regression tests</caption>
    <thead><tr><th scope="col">Test and scenario</th><th scope="col">Expected behaviour</th><th scope="col">References</th></tr></thead>
    <tbody>{cases.map((item) => <tr key={item.test_name}>
      <th scope="row"><code>{item.test_name}</code><span className="table-detail">{item.missing_scenario}</span>
        <Status value="quiet" text={label(item.severity) + " severity"} /></th>
      <td>{item.expected_behaviour}</td>
      <td><code>{requirements ?? "Requirements"}:{item.requirement_line}</code>
        <code className="table-detail">{item.supporting_source.path}:{item.supporting_source.line}</code></td>
    </tr>)}</tbody>
  </table></div>;
}

function CodeViewer({ source, file }: { source: string; file: string }) {
  const [feedback, setFeedback] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(source);
      setFeedback("Code copied");
    } catch {
      setFeedback("Clipboard unavailable. Select the code to copy it.");
    }
  }
  return <div className="code-viewer">
    <div className="code-header"><code>{file}</code><div>
      <span className="copy-status" role="status">{feedback}</span>
      <button className="button secondary compact" type="button" onClick={() => void copy()}>
        {feedback === "Code copied" ? <Check size={15} aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />} Copy code
      </button>
    </div></div>
    <pre tabIndex={0} aria-label={file}><code>{source.split("\n").map((line, index) =>
      <span className="code-line" key={index}><span className="line-number" aria-hidden="true">{index + 1}</span><span>{line || " "}</span></span>
    )}</code></pre>
  </div>;
}

function Generated({ run }: { run: Analysis }) {
  const [index, setIndex] = useState<number>();
  const attempts = run.attempts ?? [];
  const active = index ?? attempts.length - 1;
  const attempt = attempts[active];
  return <div className="result-stack">
    <div className="row-heading"><div><h3>Generated Pytest source</h3>
      {!!run.plan?.scenarios.length && <p className="muted"><code>{run.plan.scenarios.map((item) => item.test_name).join(", ")}</code></p>}</div>
      {attempts.length > 1 && <label className="inline-field">Attempt <select value={active} onChange={(event) => setIndex(Number(event.target.value))}>
        {attempts.map((_, number) => <option key={number} value={number}>{number + 1}</option>)}
      </select></label>}
    </div>
    {attempt.validation_error && <Notice title="Validation error">{attempt.validation_error}</Notice>}
    <CodeViewer key={active} file={attempt.executable_source ? "generated/test_generated.py" : "Generated source"} source={attempt.executable_source ?? attempt.source} />
  </div>;
}

function Evidence({ test }: { test: TestCase }) {
  if (!test.message && !test.detail && !test.payments?.length) return <span className="muted">—</span>;
  return <details className="test-evidence">
    <summary>View evidence <ChevronDown size={13} aria-hidden="true" /></summary>
    {test.message && <p className="evidence-message">{test.message}</p>}
    {test.detail && <pre tabIndex={0}>{test.detail}</pre>}
    {test.payments?.map((payment, index) => <dl key={index} className="payment-observation">
      <div><dt>Request</dt><dd>{payment.amount} {payment.currency}</dd></div>
      <div><dt>Observed status</dt><dd>HTTP {payment.status_code}</dd></div>
      <div><dt>Source balance</dt><dd>{payment.balance_before ?? "—"} → {payment.balance_after ?? "—"}</dd></div>
    </dl>)}
  </details>;
}

function Suite({ heading, result }: { heading: string; result: Execution }) {
  return <article className="suite">
    <div className="row-heading"><div><h3>{heading}</h3>
      <p className="muted"><code title={result.revision ?? ""}>{shortRevision(result.revision)}</code> · {seconds(result.duration_seconds)}
        {result.exit_code != null && " · Pytest exit " + result.exit_code}
        {result.coverage && " · " + percent(result.coverage.percent_covered) + " line coverage"}</p></div>
      <Status value={result.status} />
    </div>
    {!!(result.collection_errors?.length || result.infrastructure_errors?.length) &&
      <ul className="diagnostics">{[...(result.collection_errors ?? []), ...(result.infrastructure_errors ?? [])].map((item, index) => <li key={index}>{item}</li>)}</ul>}
    {!!result.tests?.length && <div className="table-scroll" role="region" aria-label={heading + " test results"} tabIndex={0}><table>
      <caption className="sr-only">{heading}</caption>
      <thead><tr><th scope="col">Test</th><th scope="col">Result</th><th scope="col">Duration</th><th scope="col">Evidence</th></tr></thead>
      <tbody>{result.tests.map((test, index) => <tr key={index}>
        <th scope="row"><code>{test.name}</code></th><td><Status value={test.status} /></td>
        <td className="duration">{seconds(test.duration_seconds)}</td><td><Evidence test={test} /></td>
      </tr>)}</tbody>
    </table></div>}
    {(result.stdout || result.stderr) && <details className="log-details">
      <summary>Execution logs <ChevronDown size={13} aria-hidden="true" /></summary>
      {result.stdout && <div><h4>Standard output</h4><pre tabIndex={0}>{result.stdout}</pre></div>}
      {result.stderr && <div><h4>Standard error</h4><pre tabIndex={0}>{result.stderr}</pre></div>}
    </details>}
  </article>;
}

function ExecutionView({ run }: { run: Analysis }) {
  const [selected, setSelected] = useState<number>();
  const attempts = run.attempts ?? [];
  const active = selected ?? attempts.length - 1;
  const latest = attempts[active];
  const suites = [
    { heading: "Baseline · candidate", result: run.baseline_candidate },
    { heading: "Baseline · reference", result: run.baseline_reference },
    { heading: "Generated · candidate", result: latest?.candidate },
    { heading: "Generated · reference", result: latest?.reference },
  ];
  return <div className="result-stack">
    {attempts.length > 1 && <label className="inline-field">Generated attempt <select value={active} onChange={(event) => setSelected(Number(event.target.value))}>
      {attempts.map((_, index) => <option key={index} value={index}>{index + 1}</option>)}
    </select></label>}
    {suites.map(({ heading, result }) => result && <Suite key={heading} heading={heading} result={result} />)}
    {!suites.some(({ result }) => result) && <Notice title="No execution on this attempt">Check the generated test validation or choose another attempt.</Notice>}
  </div>;
}

function Activity({ run }: { run: Analysis }) {
  return <div className="result-stack">
    {!!run.errors?.length && <Notice title="Run diagnostics"><ul className="diagnostics">
      {run.errors.map((item, index) => <li key={index}>{item}</li>)}</ul></Notice>}
    {!!run.traces?.length && <div className="table-scroll"><table><caption className="sr-only">Workflow trace</caption>
      <thead><tr><th scope="col">Stage</th><th scope="col">Result</th><th scope="col">Duration</th></tr></thead>
      <tbody>{run.traces.map((trace, index) => <tr key={index}>
        <th scope="row">{label(trace.stage)} {!!trace.errors.length && <span className="table-detail">{trace.errors.join(" · ")}</span>}</th>
        <td><Status value={trace.status} /></td><td className="duration">{seconds(trace.duration_ms / 1000)}</td>
      </tr>)}</tbody></table></div>}
    {!!run.calls?.length && <details className="log-details"><summary>Model calls <ChevronDown size={13} aria-hidden="true" /></summary>
      <ul className="activity-list">{run.calls.map((call, index) => <li key={index}>
        {label(call.stage)} · {call.model || "Model unavailable"} · {seconds(call.latency_ms / 1000)} · {call.total_tokens ?? "—"} tokens
      </li>)}</ul></details>}
    {run.context?.diff && <details className="log-details"><summary>Repository diff <ChevronDown size={13} aria-hidden="true" /></summary>
      {run.context.truncated && <p className="muted">Showing the bounded context excerpt.</p>}
      <pre tabIndex={0}>{run.context.diff}</pre></details>}
  </div>;
}

export function Results({ run, gate }: { run: Analysis; gate?: Gate }) {
  const id = useId();
  const [selected, setSelected] = useState("");
  const buttons = useRef<Record<string, HTMLButtonElement | null>>({});
  const tabs: { key: string; name: string; content: ReactNode }[] = [];
  if (run.plan || run.investigation || gate?.verified_failures.length) tabs.push({ key: "findings", name: "Findings", content: <Findings run={run} gate={gate} openExecution={() => setSelected("execution")} /> });
  if (run.plan?.scenarios.length) tabs.push({ key: "plan", name: "Test plan", content: <TestPlan cases={run.plan.scenarios} requirements={run.context?.requirements?.path} /> });
  if (run.attempts?.length) tabs.push({ key: "code", name: "Generated tests", content: <Generated run={run} /> });
  if (run.baseline_candidate || run.baseline_reference || run.attempts?.some((attempt) => attempt.candidate || attempt.reference)) tabs.push({ key: "execution", name: "Execution", content: <ExecutionView run={run} /> });
  if (run.traces?.length || run.errors?.length || run.calls?.length || run.context?.diff) tabs.push({ key: "activity", name: "Activity", content: <Activity run={run} /> });
  const current = tabs.find((item) => item.key === selected) ?? tabs[0];
  if (!current) return <section className="panel empty-workspace"><h2>Analysis in progress</h2><p>Results appear as the backend reports completed stages.</p></section>;

  function navigate(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const keys: Record<string, number> = { ArrowLeft: (index + tabs.length - 1) % tabs.length, ArrowRight: (index + 1) % tabs.length, Home: 0, End: tabs.length - 1 };
    if (!(event.key in keys)) return;
    event.preventDefault();
    const key = tabs[keys[event.key]].key;
    setSelected(key);
    buttons.current[key]?.focus();
  }

  return <section className="panel" aria-label="Analysis results">
    <div role="tablist" aria-label="Results" className="result-tabs">
      {tabs.map((tab, index) => <button key={tab.key} ref={(element) => { buttons.current[tab.key] = element; }}
        type="button" role="tab" id={id + "-" + tab.key} aria-selected={tab.key === current.key}
        aria-controls={id + "-panel"} tabIndex={tab.key === current.key ? 0 : -1}
        onKeyDown={(event) => navigate(event, index)} onClick={() => setSelected(tab.key)}>{tab.name}</button>)}
    </div>
    <div role="tabpanel" tabIndex={0} id={id + "-panel"} aria-labelledby={id + "-" + current.key} className="panel-body">{current.content}</div>
  </section>;
}
