const scenarioDetails: Record<string, { name: string; description: string; context: string }> = {
  "payment-1": { name: "Payment idempotency", description: "Check that retrying the same payment preserves the original result and wallet balances.", context: "Retry semantics" },
  "payment-2": { name: "Insufficient funds", description: "Check that a payment exceeding the available balance is declined without changing either wallet.", context: "Balance validation" },
  "payment-3": { name: "Currency precision", description: "Check that amounts beyond the allowed currency precision are rejected before transfer.", context: "Amount validation" },
};

export function scenarioInfo(id: string) {
  return scenarioDetails[id] ?? { name: id, description: "Compare the payment reference and candidate.", context: "Payment API" };
}
export function label(value: string) {
  const words = value.replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
export function seconds(value: number | null | undefined) {
  return typeof value === "number" ? (value < 1 ? Math.round(value * 1000) + " ms" : value.toFixed(value < 10 ? 2 : 1) + " s") : "—";
}
export function percent(value: number | null | undefined) {
  return typeof value === "number" ? new Intl.NumberFormat("en", { maximumFractionDigits: 1 }).format(value) + "%" : "—";
}
export const shortRevision = (value: string | null | undefined) =>
  value ? (/^[0-9a-f]{40,64}$/i.test(value) ? value.slice(0, 8) : value.replace("refs/testpilot/", "")) : "—";
