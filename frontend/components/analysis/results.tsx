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
    {run.plan && <section className="result-block"><h3>What changed</h3><p>{run.plan.change_summary}</p>
      {!!run.plan.affected_functions.length && <div className="source-references"><h4>Affected functions</h4>
        <div className="function-list">{run.plan.affected_functions.map((name) => <code key={name}>{name}</code>)}</div></div>}</section>}
    {!!gate?.verified_failures.length && <div className="evidence-callout">
      <div><h3>Verified regression evidence</h3><p>The same test passed on the correct version and failed on the changed version.</p></div>
      <button type="button" className="button secondary" onClick={openExecution}>Inspect execution</button>
    </div>}
    {finding && <section className="result-block investigation">
      <div className="row-heading"><h3>Failure investigation</h3><Status value="review" text={label(finding.classification)} /></div>
      <p>{finding.summary}</p>
      <dl className="fact-grid investigation-facts">
        <div><dt>Likely cause</dt><dd>{finding.likely_root_cause}</dd></div>
        <div><dt>Corrective action</dt><dd>{finding.corrective_action}</dd></div>
        <div><dt>Uncertainty</dt><dd>{finding.uncertainty}</dd></div>
        <div><dt>Evidence</dt><dd><code>{finding.evidence_ids.join(", ") || "—"}</code></dd></div>
      </dl>
      {!!finding.source_locations.length && <div className="source-references"><h4>Source locations</h4><div className="citation">{finding.source_locations.map((item, index) =>
        <code key={index}>{item.path}:{item.line}</code>)}</div></div>}
    </section>}
    {!!cases.length && <section><h3>Identified risks</h3><p className="muted">Each risk is linked to the behaviour the planned test should verify.</p><div className="finding-list">{cases.map((item) => {
      const verified = gate?.verified_failures.some((failure) => failure.endsWith("::" + item.test_name));
      return <article className="finding-row" key={item.test_name}>
        <div className="row-heading"><h4>{item.missing_scenario}</h4>
          <Status value={item.severity === "critical" || item.severity === "high" ? "review" : "quiet"} text={label(item.severity) + " severity"} /></div>
        <p>{item.regression_risk}</p>
        <p className={verified ? "verified-text" : "muted"}>{verified ? "Verified candidate failure" : "Potential regression risk"}</p>
        <div className="expected-block"><h5>Expected behaviour</h5><p>{item.expected_behaviour}</p></div>
        <div className="source-references"><h5>Test and source</h5><code>{item.test_name}</code>
          <code>{item.supporting_source.path}:{item.supporting_source.line}</code></div>
      </article>;
    })}</div></section>}
  </div>;
}

function TestPlan({ cases, requirements }: { cases: PlannedCase[]; requirements?: string }) {
  return <div className="result-stack"><div><h3>Planned regression tests</h3><p className="muted">The expected behaviour and source references for each proposed check.</p></div>
    {cases.map((item) => <article className="result-block plan-card" key={item.test_name}>
      <div className="row-heading"><h4>{item.missing_scenario}</h4><Status value={item.severity === "critical" || item.severity === "high" ? "review" : "quiet"} text={label(item.severity) + " severity"} /></div>
      <p>{item.regression_risk}</p>
      <div className="expected-block"><h5>Expected behaviour</h5><p>{item.expected_behaviour}</p></div>
      <dl className="plan-references"><div><dt>Test name</dt><dd><code>{item.test_name}</code></dd></div>
        <div><dt>Business requirement</dt><dd><code>{requirements ?? "Requirements"}:{item.requirement_line}</code></dd></div>
        <div><dt>Supporting source</dt><dd><code>{item.supporting_source.path}:{item.supporting_source.line}</code></dd></div></dl>
    </article>)}
  </div>;
}

function CodeViewer({ source, file }: { source: string; file: string }) {
  const [feedback, setFeedback] = useState("");
  async function copy() {
    setFeedback("Copying...");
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
      <button className="button secondary compact" type="button" disabled={feedback === "Copying..."} onClick={() => void copy()}>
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
    <div className="row-heading"><div><h3>{run.origin === "replay" ? "Replay Pytest source" : "Generated Pytest source"}</h3>
      <p className="muted">{run.origin === "replay" ? "The tests used for this recorded run." : "The Python test source produced for this analysis."}</p></div>
      {attempts.length > 1 && <label className="inline-field">Attempt <select value={active} onChange={(event) => setIndex(Number(event.target.value))}>
        {attempts.map((_, number) => <option key={number} value={number}>{number + 1}</option>)}
      </select></label>}
    </div>
    {!!run.plan?.scenarios.length && <div className="source-references"><h4>Planned test functions</h4><div className="function-list">{run.plan.scenarios.map((item) => <code key={item.test_name}>{item.test_name}</code>)}</div></div>}
    {attempt.validation_error && <Notice title="Validation error">{attempt.validation_error}</Notice>}
    <CodeViewer key={active} file={attempt.executable_source ? "generated/test_generated.py" : "Generated source"} source={attempt.executable_source ?? attempt.source} />
  </div>;
}

function Evidence({ test }: { test: TestCase }) {
  if (!test.message && !test.detail && !test.payments?.length) return <p className="muted">No additional evidence recorded.</p>;
  return <details className="test-evidence">
    <summary>View evidence <ChevronDown size={13} aria-hidden="true" /></summary>
    {test.message && <p className="evidence-message">{test.message}</p>}
    {test.detail && <div><h4>Assertion and trace</h4><pre tabIndex={0}>{test.detail}</pre></div>}
    {test.payments?.map((payment, index) => <article key={index} className="payment-observation"><h4>Payment request {index + 1}</h4><dl>
      <div><dt>Request</dt><dd>{payment.amount} {payment.currency}</dd></div>
      <div><dt>Observed status</dt><dd>HTTP {payment.status_code}</dd></div>
      <div><dt>Source balance</dt><dd>{payment.balance_before ?? "—"} → {payment.balance_after ?? "—"}</dd></div>
      </dl><details className="payment-identifiers"><summary>Payment identifiers <ChevronDown size={13} aria-hidden="true" /></summary><dl>
        <div><dt>Payment ID</dt><dd>{payment.payment_id ?? "—"}</dd></div>
        <div><dt>Idempotency key</dt><dd>{payment.key}</dd></div>
        <div><dt>Source wallet</dt><dd>{payment.source}</dd></div>
        <div><dt>Destination wallet</dt><dd>{payment.destination}</dd></div>
      </dl></details></article>)}
  </details>;
}

function Suite({ heading, result }: { heading: string; result: Execution }) {
  return <article className="suite result-block">
    <div className="row-heading"><div><h3>{heading}</h3>
      <p className="muted">Revision <code title={result.revision ?? ""}>{shortRevision(result.revision)}</code></p></div>
      <Status value={result.status} />
    </div>
    <dl className="suite-counts"><div><dt>Passed</dt><dd>{result.passed}</dd></div><div><dt>Failed</dt><dd>{result.failed}</dd></div>
      <div><dt>Skipped</dt><dd>{result.skipped}</dd></div><div><dt>Errors</dt><dd>{result.errors}</dd></div></dl>
    <dl className="suite-details"><div><dt>Duration</dt><dd>{seconds(result.duration_seconds)}</dd></div>
      <div><dt>Line coverage</dt><dd>{result.coverage ? `${percent(result.coverage.percent_covered)} (${result.coverage.covered_lines}/${result.coverage.total_lines})` : "Unavailable"}</dd></div>
      {result.exit_code != null && <div><dt>Pytest exit</dt><dd>{result.exit_code}</dd></div>}
      {result.docker_exit_code != null && <div><dt>Container exit</dt><dd>{result.docker_exit_code}</dd></div>}</dl>
    {!!(result.collection_errors?.length || result.infrastructure_errors?.length) &&
      <ul className="diagnostics">{[...(result.collection_errors ?? []), ...(result.infrastructure_errors ?? [])].map((item, index) => <li key={index}>{item}</li>)}</ul>}
    {!!result.tests?.length && <details className="suite-test-details" open={result.status !== "passed"}>
      <summary>Individual test results ({result.total}) <ChevronDown size={13} aria-hidden="true" /></summary>
      <div className="suite-tests" role="region" aria-label={heading + " test results"}>
      {result.tests.map((test, index) => <article key={index} className="test-case">
        <div className="row-heading"><div><h5>{label(test.name.replace(/^test_/, ""))}</h5><code>{test.class_name ? test.class_name + "::" : ""}{test.name}</code></div><Status value={test.status} /></div>
        <p className="muted">{seconds(test.duration_seconds)}</p>
        {test.message && (test.status === "failed" || test.status === "error") && <p className="test-message">{test.message}</p>}
        <Evidence test={test} /></article>)}
    </div></details>}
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
    { heading: "Baseline · correct reference", result: run.baseline_reference },
    { heading: "Baseline · changed candidate", result: run.baseline_candidate },
    { heading: `${run.origin === "replay" ? "Replay" : "AI-generated"} · correct reference`, result: latest?.reference },
    { heading: `${run.origin === "replay" ? "Replay" : "AI-generated"} · changed candidate`, result: latest?.candidate },
  ];
  return <div className="result-stack">
    <div><h3>Execution evidence</h3><p className="muted">Review individual outcomes, payment observations and logs for both revisions.</p></div>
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
    {!!run.traces?.length && <section><h3>Workflow trace</h3><ol className="trace-list">
      {run.traces.map((trace, index) => <li key={index} className="trace-row"><div className="row-heading"><h4>{label(trace.stage)}</h4>
        <div className="trace-meta"><Status value={trace.status} /><span className="muted">{seconds(trace.duration_ms / 1000)}</span></div></div>
        {!!trace.errors.length && <ul className="diagnostics">{trace.errors.map((message, number) => <li key={number}>{message}</li>)}</ul>}</li>)}</ol></section>}
    {!!run.calls?.length && <details className="log-details"><summary>Model calls <ChevronDown size={13} aria-hidden="true" /></summary>
      <div className="trace-list">{run.calls.map((call, index) => <article key={index} className="trace-row">
        <div className="row-heading"><h4>{label(call.stage)}</h4><Status value={call.status} /></div><p className="muted">{call.model || "Model unavailable"}</p>
        <dl className="suite-details"><div><dt>Latency</dt><dd>{seconds(call.latency_ms / 1000)}</dd></div>
          <div><dt>Input tokens</dt><dd>{call.input_tokens ?? "—"}</dd></div><div><dt>Output tokens</dt><dd>{call.output_tokens ?? "—"}</dd></div>
          <div><dt>Total tokens</dt><dd>{call.total_tokens ?? "—"}</dd></div></dl>
      </article>)}</div></details>}
    {!!run.context?.changed_files?.length && <details className="log-details"><summary>Changed files and functions <ChevronDown size={13} aria-hidden="true" /></summary>
      <div className="trace-list">{run.context.changed_files.map((file) => <div className="trace-row" key={file.path}><code>{file.path}</code>
        {!!file.symbols.length && <ul className="activity-list">{file.symbols.map((symbol, index) => <li key={index}><code>{symbol.name}</code> <span className="muted">{symbol.kind}, line {symbol.start_line}</span></li>)}</ul>}</div>)}</div></details>}
    {run.context?.diff && <details className="log-details"><summary>Repository diff <ChevronDown size={13} aria-hidden="true" /></summary>
      {run.context.truncated && <p className="muted">Showing the bounded context excerpt.</p>}
      <pre tabIndex={0}>{run.context.diff}</pre></details>}
  </div>;
}

export function Results({ run, gate }: { run: Analysis; gate?: Gate }) {
  const id = useId();
  const [selected, setSelected] = useState("");
  const panel = useRef<HTMLElement>(null);
  function showSection(key: string) {
    setSelected(key);
    if ((panel.current?.getBoundingClientRect().top ?? 0) < 0) {
      panel.current?.scrollIntoView({ block: "start" });
    }
  }
  const buttons = useRef<Record<string, HTMLButtonElement | null>>({});
  const tabs: { key: string; name: string; content: ReactNode }[] = [];
  if (run.plan || run.investigation || gate?.verified_failures.length) tabs.push({ key: "findings", name: "Findings", content: <Findings run={run} gate={gate} openExecution={() => showSection("execution")} /> });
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
    showSection(key);
    buttons.current[key]?.focus();
  }

  return <section ref={panel} className="panel results-panel" aria-label="Analysis results">
    <div className="section-heading"><div><h2>Detailed analysis</h2><p>Inspect the findings, test plan, generated code and evidence.</p></div></div>
    <label className="result-picker">Viewing
      <select value={current.key} onChange={(event) => showSection(event.target.value)} aria-controls={id + "-panel"}>
        {tabs.map((tab) => <option key={tab.key} value={tab.key}>{tab.name}</option>)}
      </select>
    </label>
    <div role="tablist" aria-label="Results" className="result-tabs">
      {tabs.map((tab, index) => <button key={tab.key} ref={(element) => { buttons.current[tab.key] = element; }}
        type="button" role="tab" id={id + "-" + tab.key} aria-selected={tab.key === current.key}
        aria-controls={id + "-panel"} tabIndex={tab.key === current.key ? 0 : -1}
        onKeyDown={(event) => navigate(event, index)} onClick={() => showSection(tab.key)}>{tab.name}</button>)}
    </div>
    <div role="tabpanel" tabIndex={0} id={id + "-panel"} aria-labelledby={id + "-" + current.key} className="panel-body">{current.content}</div>
  </section>;
}
