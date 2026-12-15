"use client";

import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { getHealth } from "@/lib/api";

const navigation = [
  { href: "/", label: "Overview" }, { href: "/analysis", label: "Analysis" },
  { href: "/evaluation", label: "Evaluation" },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [health, setHealth] = useState<"checking" | "online" | "offline">("checking");
  useEffect(() => {
    const controller = new AbortController();
    function check() {
      getHealth(controller.signal).then(
        (data) => { if (!controller.signal.aborted) setHealth(data.status === "ok" ? "online" : "offline"); },
        () => { if (!controller.signal.aborted) setHealth("offline"); },
      );
    }
    check();
    const timer = window.setInterval(check, 15000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, []);

  return <>
    <a className="skip-link" href="#main">Skip to content</a>
    <header className="site-header">
      <div className="shell header-grid">
        <Link href="/" className="wordmark"><span className="brand-mark" aria-hidden="true"><i /><i /></span>TestPilot</Link>
        <nav className="site-nav" aria-label="Primary">
          {navigation.map(({ href, label }) => <Link key={href} href={href}
            aria-current={pathname === href ? "page" : undefined}>{label}</Link>)}
        </nav>
        <div className="header-meta">
          <span className="connection" aria-live="polite">
            <span className={"dot " + health} aria-hidden="true" />
            {health === "online" ? "Backend connected" : health === "offline" ? "Backend unavailable" : "Checking backend"}
          </span>
          <a className="repository-link" aria-label="TestPilot on GitHub" href="https://github.com/xJoeyCodes/testpilot"><span>GitHub</span><ArrowUpRight size={15} aria-hidden="true" /></a>
        </div>
      </div>
    </header>
    <main id="main" tabIndex={-1} className="shell workspace">{children}</main>
    <footer className="shell site-footer"><span>TestPilot</span><span>Independent quality engineering prototype</span></footer>
  </>;
}
