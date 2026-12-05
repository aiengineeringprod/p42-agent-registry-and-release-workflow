import { expect, test } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { join } from "node:path";

const operatorKey = process.env.P42_OPERATOR_KEY ?? "";

test("a refused key is not accepted and the workspace stays locked", async ({ page }) => {
  await page.goto("/");
  await page.locator("#api-key").fill("this-key-does-not-exist-0000000000");
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByRole("alert")).toContainText("not accepted");
});

test("the knowledge base menu lists its items in order and the quiz sits at the bottom", async ({ page }) => {
  await page.goto("/");
  const labels = await page.locator("nav[aria-label='Main navigation'] .nav-item").allTextContents();
  const trimmed = labels.map((label) => label.trim());
  const knowledge = trimmed.indexOf("About this Project");
  expect(trimmed.slice(knowledge, knowledge + 6)).toEqual([
    "About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer",
  ]);
  await expect(page.locator(".sidebar-bottom .nav-item")).toHaveText("Check My Understanding");
});

test("connected operator sees agents and the animated release pipeline", async ({ page, request }) => {
  test.skip(!operatorKey, "P42_OPERATOR_KEY is not set; this check needs a running stack");
  expect((await request.post("/api/v1/fixtures/seed", { headers: { "X-API-Key": operatorKey } })).status()).toBe(200);
  await page.goto("/");
  await page.locator("#api-key").fill(operatorKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await expect(page.getByRole("table", { name: "Agents" })).toContainText("ticket-triage-agent");
  await page.getByRole("button", { name: "Release Pipeline", exact: true }).click();
  await expect(page.getByText("Gate checks for the next moves")).toBeVisible();
});

test("operator rolls back the active selection without rewriting published versions", async ({ page, request }) => {
  const author = process.env.P42_AUTHOR_KEY;
  const reviewer = process.env.P42_REVIEWER_KEY;
  if (!author || !reviewer || !operatorKey) throw new Error("Author, reviewer and operator credentials are required");
  const name = `rollback-${Date.now().toString(36)}`;
  const root = `/api/v1/registry/agents/${name}`;
  for (const version of ["1.0.0", "1.1.0"]) {
    const manifest = {
      schema_version: "1", name, version, owner: "team-knowledge", description: "Summarise an internal document.",
      capabilities: ["summarise_document"], tool_scopes: [{ tool: "fetch_document", scope: "docs.read" }],
      risk_tier: "low", human_approval_required: false, budget: { max_tool_calls: 3, timeout_seconds: 20 },
    };
    expect((await request.post(root + "/versions", {
      headers: { "X-API-Key": author }, data: manifest,
    })).status()).toBe(201);
    for (const [to_state, key] of [["review", author], ["approved", reviewer], ["published", operatorKey]]) {
      expect((await request.post(`${root}/versions/${version}/transitions`, {
        headers: { "X-API-Key": key }, data: { to_state },
      })).status()).toBe(200);
    }
  }
  await page.goto("/");
  await page.locator("#api-key").fill(operatorKey);
  await page.getByRole("button", { name: "Connect", exact: true }).click();
  await page.getByRole("button", { name: "Release Pipeline", exact: true }).click();
  await page.getByLabel("Agent", { exact: true }).selectOption(name);
  await expect(page.getByText("Active version: 1.1.0 / revision 2", { exact: true })).toBeVisible();
  await page.getByLabel("Rollback target").selectOption("1.0.0");
  await page.getByLabel("Rollback reason").fill("Contain the fixture release regression");
  await page.getByRole("button", { name: "Rollback active release", exact: true }).click();
  await expect(page.getByText("Active version: 1.0.0 / revision 3", { exact: true })).toBeVisible();
  await expect(page.getByText("rollback / applied", { exact: true })).toBeVisible();
  const result = await request.get(root + "/versions/1.1.0", { headers: { "X-API-Key": operatorKey } });
  expect((await result.json()).state).toBe("published");
  const folder = process.env.P42_SCREENSHOT_DIR || "docs/screenshots";
  mkdirSync(folder, { recursive: true });
  await page.screenshot({ path: join(folder, "active-release-rollback.png"), fullPage: true });
});

test("the quiz grades a track once every question is answered", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Check My Understanding" }).click();
  const grade = page.getByRole("button", { name: "Check all 7 answers" });
  await expect(grade).toBeDisabled();
  const questions = page.locator("article.question");
  for (let index = 0; index < 7; index += 1) {
    await questions.nth(index).getByRole("button").first().click();
  }
  await expect(grade).toBeEnabled();
  await grade.click();
  await expect(page.getByRole("status")).toContainText("correct");
});
