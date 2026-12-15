import { ArrowRight } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { label } from "@/lib/display";

export function PageHeader({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  return <header className="page-header"><div><h1>{title}</h1><p>{description}</p></div>{action}</header>;
}

export function Status({ value, text }: { value: string; text?: string }) {
  const style = /^(pass|passed|completed)$/.test(value.toLowerCase()) ? "positive"
    : /^(block|failed|error)$/.test(value.toLowerCase()) ? "negative"
    : /^(review|skipped|timeout|collection_error|infrastructure_error|test_error|invalid_input|no_tests)$/.test(value.toLowerCase()) ? "warning"
    : value === "running" ? "active" : "quiet";
  return <span className={"status " + style}>{text ?? label(value)}</span>;
}

export function Notice({ title, children, retry }: { title: string; children: ReactNode; retry?: () => void }) {
  return <div className="notice" role={retry ? "alert" : undefined}>
    <div><h3>{title}</h3><div className="muted">{children}</div></div>
    {retry && <button type="button" className="button secondary" onClick={retry}>Retry</button>}
  </div>;
}

export function Metric({ value, name, detail }: { value: ReactNode; name: string; detail?: string }) {
  return <div className="metric"><dt>{name}</dt><dd>{value ?? "—"}</dd>{detail && <dd className="metric-detail">{detail}</dd>}</div>;
}

export function ActionLink({ href, children, secondary }: { href: string; children: ReactNode; secondary?: boolean }) {
  return <Link className={"button " + (secondary ? "secondary" : "primary")} href={href}>{children}<ArrowRight size={16} aria-hidden="true" /></Link>;
}
