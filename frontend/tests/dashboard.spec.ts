import { expect, test } from "@playwright/test";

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
  await page.getByRole("link", { name: "Payment idempotency" }).click();
  await expect(page.locator(".decision-panel .status")).toHaveText("BLOCK");
  await expect(page.getByText("Payment idempotency · Deterministic replay", { exact: true })).toBeVisible();
  const tabs = page.getByRole("tablist");
  await tabs.getByRole("tab", { name: "Findings" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(tabs.getByRole("tab", { name: "Test plan" })).toHaveAttribute("aria-selected", "true");
  await tabs.getByRole("tab", { name: "Generated tests" }).click();
  await expect(page.getByRole("button", { name: "Copy code" })).toBeVisible();
  await expect(page.getByLabel("generated/test_generated.py").last()).toContainText("def test_replayed_payment");
  await tabs.getByRole("tab", { name: "Execution" }).click();
  await page.getByText("View evidence", { exact: true }).first().click();
  await expect(page.getByText("Observed status", { exact: true }).first()).toBeVisible();
  for (const width of [1440, 1280, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    await expect(page.getByRole("navigation", { name: "Primary" })).toBeVisible();
  }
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
