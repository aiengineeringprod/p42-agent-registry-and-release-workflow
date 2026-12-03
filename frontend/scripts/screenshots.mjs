// Captures screenshots of the running UI with Playwright (run with node directly, not npx).
// Keys come from the environment and are never written to this file:
//   P42_OPERATOR_KEY, P42_AUTHOR_KEY, optional P42_BASE_URL and P42_API_URL.
// The script first records one refused transition (a manifest that breaks r08) so the pipeline shows evidence.
import { chromium } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const outDir = resolve(here, "../../docs/screenshots");
const base = process.env.P42_BASE_URL || "http://127.0.0.1:5242";
const apiBase = process.env.P42_API_URL || "http://127.0.0.1:8242";
const operatorKey = process.env.P42_OPERATOR_KEY;
const authorKey = process.env.P42_AUTHOR_KEY;
if (!operatorKey || !authorKey) {
  console.error("Set P42_OPERATOR_KEY and P42_AUTHOR_KEY in the environment.");
  process.exit(2);
}
mkdirSync(outDir, { recursive: true });

async function api(path, key, init = {}) {
  const response = await fetch(`${apiBase}${path}`, {
    ...init,
    headers: { "X-API-Key": key, "Content-Type": "application/json", ...(init.headers ?? {}) },
  });
  return { status: response.status, body: await response.json().catch(() => null) };
}

async function recordRefusal() {
  const fixtures = await api("/api/v1/fixtures/manifests", authorKey);
  const entry = fixtures.body.entries.find((item) => item.id === "breaks-write-escalation");
  // The refused draft belongs to the invoice agent, which has no published baseline, so it breaks r08 alone.
  const manifest = {
    ...entry.manifest, name: "invoice-reconciler", version: "0.2.0", owner: "team-finance-ops",
    description: "Matches supplier invoices to purchase orders and adds write access to finance mail.",
  };
  const { name, version } = manifest;
  const created = await api(`/api/v1/registry/agents/${name}/versions`, authorKey, { method: "POST", body: JSON.stringify(manifest) });
  const submitted = await api(`/api/v1/registry/agents/${name}/versions/${version}/transitions`, authorKey, {
    method: "POST", body: JSON.stringify({ to_state: "review" }),
  });
  console.log(`refusal recorded: draft ${created.status}, submit ${submitted.status} (${submitted.body?.error?.code})`);
}

await recordRefusal();

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 1100 }, reducedMotion: "reduce" });
const page = await context.newPage();
const captured = [];
async function shot(name) {
  await page.waitForTimeout(400);
  await page.screenshot({ path: resolve(outDir, `${name}.png`), fullPage: true });
  captured.push(name);
}
const nav = (label) => page.getByRole("button", { name: label, exact: true });

try {
  await page.goto(base);
  await page.getByText("Connect an API key").waitFor();
  await shot("00-connect-gate");

  await page.locator("#api-key").fill(operatorKey);
  await page.getByRole("button", { name: "Connect" }).click();
  await page.getByRole("table", { name: "Agents" }).waitFor();
  await page.getByText("ticket-triage-agent").first().waitFor();
  await shot("01-registry");

  await nav("Release Pipeline").click();
  await page.locator('select[aria-label="Agent"]').selectOption("ticket-triage-agent");
  await page.locator('select[aria-label="Version"]').selectOption("1.2.0");
  await page.getByText("Gate checks for the next moves").waitFor();
  await shot("02-pipeline-in-review");

  await page.locator('select[aria-label="Version"]').selectOption("1.1.0");
  await page.getByText("Runtime catalog").waitFor();
  await shot("03-pipeline-published");

  await page.locator('select[aria-label="Agent"]').selectOption("invoice-reconciler");
  await page.locator('select[aria-label="Version"]').selectOption("0.2.0");
  await page.getByText("Transition history").waitFor();
  await shot("04-pipeline-refused");

  await nav("Manifest Diff").click();
  await page.locator('select[aria-label="Agent"]').selectOption("ticket-triage-agent");
  await page.locator('select[aria-label="Base version"] option[value="1.1.0"]').waitFor({ state: "attached" });
  await page.locator('select[aria-label="Base version"]').selectOption("1.1.0");
  await page.locator('select[aria-label="Target version"]').selectOption("1.2.0");
  await page.getByRole("button", { name: "Compare" }).click();
  await page.getByRole("table", { name: "Changes" }).waitFor();
  await shot("05-manifest-diff");

  await nav("About this Project").click();
  await page.getByRole("heading", { name: "About this Project" }).waitFor();
  await shot("06-about");

  await nav("Code Explained").click();
  await page.getByRole("button", { name: "gate_publish", exact: true }).click();
  await page.waitForFunction(() => document.querySelector("pre.source-code")?.textContent?.includes("class") || document.querySelector("pre.source-code")?.textContent?.includes("def "));
  await shot("07-code-explained");

  await nav("Tools & Frameworks").click();
  await page.getByRole("heading", { name: "Tools & Frameworks" }).waitFor();
  await shot("08-tools");

  await nav("Term Glossary").click();
  await page.getByRole("heading", { name: "Term Glossary" }).waitFor();
  await shot("09-glossary");

  await nav("API Explorer").click();
  await page.getByRole("table", { name: "API operations" }).waitFor();
  await shot("10-api-explorer");

  await nav("Check My Understanding").click();
  await page.getByRole("heading", { name: "Check My Understanding" }).waitFor();
  await shot("11-check-my-understanding");

  await page.setViewportSize({ width: 390, height: 844 });
  await nav("Release Pipeline").click();
  await page.getByText("Gate checks for the next moves").waitFor();
  await shot("12-mobile-pipeline");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  console.log(`mobile horizontal overflow: ${overflow}px`);
} finally {
  await browser.close();
}
console.log(`captured ${captured.length} screenshots into ${outDir}`);
