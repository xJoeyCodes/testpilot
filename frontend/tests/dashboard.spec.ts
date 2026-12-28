import { expect, test, type Page } from "@playwright/test";
import type { Analysis, Gate } from "../lib/types";

async function expectResponsive(page: Page, width: number) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
}

test("overview explains the three checks and links to the existing analysis page", async ({ page }) => {
  const scenarios = ["payment-1", "payment-2", "payment-3"].map((id) => ({ id, target: "payment-api", reference: "reference", candidate: id }));
  await page.route("**/api/testpilot/scenarios", (route) => route.fulfill({ json: scenarios }));
  await page.route("**/api/testpilot/health", (route) => route.fulfill({ json: { status: "ok" } }));
  await page.goto("/");
  await expect(page.getByRole("link", { name: "TestPilot on GitHub" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "How an analysis works" })).toBeVisible();
  await expect(page.getByText("One transfer, the original payment ID and no second debit.")).toBeVisible();
  await expect(page.getByText("The payment is rejected and both balances stay unchanged.")).toBeVisible();
  await expect(page.getByText("Reject excess precision (2 decimals for USD, 6 for USDC).")).toBeVisible();
  const targets = ["Payment idempotency", "Insufficient funds", "Currency precision"];
  for (const [index, name] of targets.entries()) {
    await expect(page.getByRole("link", { name: "Analyse " + name })).toHaveAttribute("href", "/analysis?scenario=" + scenarios[index].id);
  }
  for (const width of [768, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 844 });
    await expectResponsive(page, width);
  }
  await page.getByRole("link", { name: "Analyse Currency precision" }).click();
  await expect(page.getByRole("combobox", { name: "Analysis target" })).toHaveValue("payment-3");
  await expectResponsive(page, 320);
  const steps = await page.locator(".workflow-step").evaluateAll((items) => items.map((item) => item.getBoundingClientRect().left));
  expect(new Set(steps).size).toBe(1);
});

test("starts a real analysis once and reads the persisted backend decision", async ({ page }) => {
  let submissions = 0;
  page.on("request", (request) => {
    if (request.method() === "POST" && request.url().endsWith("/api/testpilot/analyses")) submissions++;
  });
  await page.goto("/");
  await expect(page.getByText("Backend connected")).toBeVisible();
  await page.getByRole("link", { name: "Analyse Payment idempotency" }).click();
  await expect(page.getByRole("combobox", { name: "Analysis target" })).toHaveValue("payment-1");
  const start = page.getByRole("button", { name: "Run analysis" });
  await expect(start).toBeEnabled();
  await start.evaluate((button: HTMLButtonElement) => { button.click(); button.click(); });
  await expect(page).toHaveURL(/run=/);
  await expect(page.getByRole("heading", { name: "Quality gate" })).toBeVisible();
  await expect(page.locator(".decision-panel .status")).toHaveText(/^(PASS|BLOCK|REVIEW)$/, { timeout: 120_000 });
  const id = new URL(page.url()).searchParams.get("run");
  expect(id).toBeTruthy();
  expect(submissions).toBe(1);
  const savedGate = await (await page.request.get("/api/testpilot/analyses/" + id + "/quality")).json();
  await expect(page.locator(".decision-panel .status")).toHaveText(savedGate.decision);
  const originalURL = page.url();
  await page.reload();
  await expect(page).toHaveURL(originalURL);
  await expect(page.locator(".decision-panel .status")).toHaveText(savedGate.decision);
});

test("opens recorded deterministic evidence, code and tests across viewports", async ({ page, request }) => {
  const response = await request.get("/api/testpilot/evaluations");
  expect(response.ok()).toBeTruthy();
  const data = await response.json();
  test.skip(!data.some((report: {mode: string}) => report.mode === "replay"), "Run the replay benchmark to verify recorded evidence.");
  await page.goto("/evaluation");
  await expect(page.getByRole("heading", { name: "Defect detection" })).toBeVisible();
  const selector = page.getByLabel("Dataset");
  if (await selector.count()) await selector.selectOption("replay");
  await expect(page.getByText("Deterministic replay", { exact: true })).toBeVisible();
  for (const width of [1440, 768, 390, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await expectResponsive(page, width);
  }
  await page.getByRole("link", { name: "Payment idempotency" }).click();
  await expect(page.locator(".decision-panel .status")).toHaveText("BLOCK");
  await expect(page.getByText("Payment idempotency · Deterministic replay", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Regression detected" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Test outcomes" })).toBeVisible();
  await expect(page.locator(".decision-panel")).toContainText("Retrying the same payment");
  await page.locator(".verified-checks > summary").click();
  await expect(page.locator(".verified-pair").first()).toContainText("Correct version Passed");
  await expect(page.locator(".verified-pair").first()).toContainText("Changed version Failed");
  await expect(page.locator(".workflow-list")).toBeHidden();
  await page.locator(".workflow-toggle").click();
  await expect(page.locator(".workflow-list")).toBeVisible();
  await page.setViewportSize({ width: 1280, height: 900 });
  const tabs = page.getByRole("tablist");
  await tabs.getByRole("tab", { name: "Findings" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(tabs.getByRole("tab", { name: "Test plan" })).toHaveAttribute("aria-selected", "true");
  await tabs.getByRole("tab", { name: "Generated tests" }).click();
  await expect(page.getByRole("button", { name: "Copy code" })).toBeVisible();
  await expect(page.getByLabel("generated/test_generated.py").last()).toContainText("def test_replayed_payment");
  await tabs.getByRole("tab", { name: "Execution" }).click();
  const failedSuite = page.locator(".suite").filter({ has: page.getByRole("heading", { name: "Replay · changed candidate" }) });
  await failedSuite.getByText("View evidence", { exact: true }).first().click();
  await expect(failedSuite.getByText("Observed status", { exact: true }).first()).toBeVisible();
  for (const width of [1440, 1280, 1024, 768, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 900 });
    for (const name of ["Findings", "Test plan", "Generated tests", "Activity", "Execution"]) {
      if (width <= 600) await page.getByLabel("Viewing").selectOption({ label: name });
      else await tabs.getByRole("tab", { name, exact: true }).click();
      await expectResponsive(page, width);
    }
  }
});

test("explains incomplete analysis without reporting a regression", async ({ page }) => {
  const scenario = { id: "payment-1", target: "payment-api", reference: "reference", candidate: "candidate" };
  const run: Analysis = {
    run_id: "00000000-0000-4000-8000-000000000001", scenario, origin: "live", stage: "report", status: "error",
    context: null, plan: null, attempts: [], baseline_candidate: null, baseline_reference: null,
    investigation: null, traces: [
      { stage: "context", status: "completed", duration_ms: 50, errors: [] },
      { stage: "planning", status: "error", duration_ms: 500, errors: ["Model unavailable (503)"] },
    ], calls: [], errors: ["Model unavailable (503)"], report: null,
  };
  const gate: Gate = { run_id: run.run_id, scenario: scenario.id, origin: "live", decision: "REVIEW",
    reasons: ["Model unavailable (503)"], verified_failures: [] };
  await page.route("**/api/testpilot/scenarios", (route) => route.fulfill({ json: [scenario] }));
  await page.route("**/api/testpilot/analyses/" + run.run_id, (route) => route.fulfill({ json: run }));
  await page.route("**/api/testpilot/analyses/" + run.run_id + "/quality", (route) => route.fulfill({ json: gate }));
  await page.setViewportSize({ width: 320, height: 844 });
  await page.goto("/analysis?scenario=payment-1&run=" + run.run_id);
  await expect(page.getByRole("heading", { name: "Review needed" })).toBeVisible();
  await expect(page.getByText("No tests were executed.", { exact: false })).toBeVisible();
  await expect(page.locator(".decision-panel")).toContainText("Model unavailable (503)");
  await expect(page.getByLabel("Viewing")).toHaveValue("activity");
  await expect(page.getByRole("tab", { name: "Execution" })).toHaveCount(0);
  await expectResponsive(page, 320);
});

test("renders unavailable and empty states with a retry", async ({ page }) => {
  await page.route("**/api/testpilot/scenarios", (route) => route.fulfill({ status: 503, body: "{}" }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Scenarios unavailable" })).toBeVisible();
  await page.unroute("**/api/testpilot/scenarios");
  await page.route("**/api/testpilot/scenarios", (route) => route.fulfill({ json: [] }));
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByRole("heading", { name: "No scenarios available" })).toBeVisible();
  await page.route("**/api/testpilot/evaluations", (route) => route.fulfill({ json: [] }));
  await page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Evaluation" }).click();
  await expect(page.getByRole("heading", { name: "No saved benchmark" })).toBeVisible();
});
