import type { Metadata } from "next";
import "@fontsource-variable/plus-jakarta-sans";
import "@fontsource-variable/geist-mono";
import "./globals.css";
import { AppShell } from "@/components/shell";

export const metadata: Metadata = {
  title: { default: "TestPilot", template: "%s | TestPilot" },
  description: "An independent quality engineering workspace for payment software.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="en"><body><AppShell>{children}</AppShell></body></html>;
}
