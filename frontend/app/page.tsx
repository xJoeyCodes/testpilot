"use client";

import Link from "next/link";
import { ArrowRight, ChartNoAxesColumnIncreasing, CodeXml, Copy, DecimalsArrowRight, GitCompare, ShieldCheck, WalletMinimal, type LucideIcon } from "lucide-react";
import { ActionLink, Notice, PageHeader } from "@/components/ui";
import { useResource } from "@/hooks/use-resource";
import { getScenarios } from "@/lib/api";
import { scenarioInfo } from "@/lib/display";
import styles from "./overview.module.css";

const scenarioDetails: Record<string, { icon: LucideIcon; context: string; description: string; expected: string }> = {
  "payment-1": {
    icon: Copy,
    context: "Duplicate payments",
    description: "Send the same payment request twice.",
    expected: "One transfer, the original payment ID and no second debit.",
  },
  "payment-2": {
    icon: WalletMinimal,
    context: "Wallet balances",
    description: "Try to pay more than the wallet holds.",
    expected: "The payment is rejected and both balances stay unchanged.",
  },
  "payment-3": {
    icon: DecimalsArrowRight,
    context: "Amount validation",
    description: "Submit an amount with too many decimal places.",
    expected: "Reject excess precision (2 decimals for USD, 6 for USDC).",
  },
};

const steps = [
  { icon: GitCompare, title: "Compare code", detail: "Review a change against the correct payment API." },
  { icon: CodeXml, title: "Generate & run tests", detail: "AI plans focused tests and executes them in an isolated sandbox." },
  { icon: ShieldCheck, title: "Verify the result", detail: "Use both versions' test results to decide PASS, BLOCK or REVIEW." },
];

export default function Overview() {
  const scenarios = useResource(getScenarios);
  return <div className={styles.overview}>
    <PageHeader title="Test payment changes before release" description="Find regressions in a simulated payment API using AI-generated tests and verified execution results."
      action={<ActionLink href="/analysis">Run analysis</ActionLink>} />

    <section aria-labelledby="scenarios-title">
      <div className={styles.contentHeading}><div><h2 id="scenarios-title">Choose a scenario</h2>
        <p>Each scenario compares a changed implementation with the correct version.</p></div>
        {scenarios.data && <span className={styles.subtleLabel}>{scenarios.data.length} scenarios</span>}
      </div>
      {scenarios.loading && <div className="panel panel-body muted" role="status">Loading scenarios…</div>}
      {scenarios.error && <Notice title="Scenarios unavailable" retry={scenarios.retry}>{scenarios.error}</Notice>}
      {scenarios.data?.length === 0 && <Notice title="No scenarios available">The backend has no available scenarios.</Notice>}
      {!!scenarios.data?.length && <div className={styles.scenarioGrid}>
        {scenarios.data.map((scenario) => {
          const detail = scenarioInfo(scenario.id);
          const copy = scenarioDetails[scenario.id];
          const Icon = copy?.icon ?? WalletMinimal;
          return <Link className={`panel ${styles.scenarioCard}`} key={scenario.id}
            href={"/analysis?scenario=" + encodeURIComponent(scenario.id)} aria-label={"Analyse " + detail.name}>
            <div className={styles.cardTop}>
              <span className={styles.iconFrame}><Icon size={22} strokeWidth={1.45} aria-hidden="true" /></span>
              <span className={styles.subtleLabel}>{copy?.context ?? detail.context}</span>
            </div>
            <div><h3>{detail.name}</h3><p>{copy?.description ?? detail.description}</p></div>
            <div className={styles.expected}><span>Expected behaviour</span><p>{copy?.expected ?? "Check the documented payment requirements."}</p></div>
            <span className={styles.scenarioAction}>Analyse scenario <ArrowRight size={16} strokeWidth={1.6} aria-hidden="true" /></span>
          </Link>;
        })}
      </div>}
    </section>

    <section className={`panel ${styles.processPanel}`} aria-labelledby="process-title">
      <div className="section-heading"><div><h2 id="process-title">How an analysis works</h2></div></div>
      <ol className={styles.processGrid}>
        {steps.map(({ icon: Icon, title, detail }) => <li key={title}>
          <Icon aria-hidden="true" size={21} strokeWidth={1.45} />
          <div><h3>{title}</h3><p>{detail}</p></div>
        </li>)}
      </ol>
    </section>

    <section className={`panel ${styles.evaluationPreview}`}>
      <div className={styles.evaluationIntro}>
        <span className={styles.iconFrame}><ChartNoAxesColumnIncreasing size={22} strokeWidth={1.45} aria-hidden="true" /></span>
        <div><h2>Evaluate the approach</h2><p>Compare existing tests with AI-assisted tests across the three scenarios.</p></div>
      </div>
      <ActionLink href="/evaluation" secondary>View evaluation</ActionLink>
    </section>
  </div>;
}
