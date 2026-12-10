import { readFile } from "node:fs/promises";
import { expect, test, type Page } from "@playwright/test";

test.skip(
  process.env.CUSTODIAN_TEST_PROFILES !== "1",
  "Requires the disposable Compose profiles.",
);
test.use({ trace: "off" });

const tenantPassword = () => process.env.CUSTODIAN_PROFILE_USER_PASSWORD!;
const grafana = "http://127.0.0.1:3001";
const prometheus = "http://127.0.0.1:9090";

async function signIn(page: Page, role: string, tenant: string) {
  await page.goto("/");
  await expect(page.getByLabel("Demo role")).toHaveCount(0);
  await page.getByRole("button", { name: "Sign in with Keycloak" }).click();
  await page.waitForURL(
    "http://localhost:8080/realms/custodian/protocol/openid-connect/auth?**",
  );
  const authParams = new URL(page.url()).searchParams;
  expect(authParams.get("code_challenge_method")).toBe("S256");
  expect(authParams.get("response_type")).toBe("code");
  expect(
    Boolean(authParams.get("state") && authParams.get("code_challenge")),
  ).toBe(true);
  const identity = page.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/auth/session",
  );
  await page.locator("#username").fill("smoke-" + role);
  await page.locator("#password").fill(tenantPassword());
  await page.locator("#kc-login").click();
  const response = await identity;
  expect(response.status()).toBe(200);
  const headers = {
    Authorization: (await response.request().allHeaders()).authorization,
  };
  const session = await page.request.get("/api/auth/session", { headers });
  expect(session.status()).toBe(200);
  expect(await session.json()).toMatchObject({ role, tenant });
  const claims = JSON.parse(
    Buffer.from(headers.Authorization.split(".")[1], "base64url").toString(),
  );
  expect(claims.iss).toBe("http://localhost:8080/realms/custodian");
  expect([claims.aud].flat()).toContain("custodian-api");
  expect(claims.azp).toBe("custodian-web");
  expect(claims.realm_access.roles).toContain(role);
  await expect(
    page.getByRole("heading", { name: "Operations overview" }),
  ).toBeVisible();
  expect(new URL(page.url()).searchParams.has("code")).toBe(false);
  expect(
    await page.evaluate(() =>
      sessionStorage.getItem("custodian-console-session"),
    ),
  ).toBeNull();
  return headers;
}

test("Keycloak signs in three users, enforces tenant and role, and settles a real approval through OPA", async ({
  browser,
  page,
}) => {
  test.setTimeout(150_000);
  const demo = await page.request.post("/api/auth/demo", {
    data: { role: "operator" },
  });
  expect(demo.status()).toBe(404);
  expect((await page.request.get("/api/overview")).status()).toBe(401);
  const operator = await signIn(page, "operator", "smoke-a");
  const filename = "enterprise-high-value.pdf";
  await page
    .getByRole("button", { name: "Upload invoices", exact: true })
    .click();
  await page.getByLabel("Invoice files").setInputFiles({
    name: filename,
    mimeType: "application/pdf",
    buffer: await readFile(process.env.CUSTODIAN_TEST_INVOICE!),
  });
  const ingestion = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/invoices" &&
      response.request().method() === "POST",
  );
  await page
    .getByRole("button", { name: "Upload 1 invoice", exact: true })
    .click();
  const uploaded = await ingestion;
  expect(uploaded.status()).toBe(202);
  await expect(page.getByText("Invoice queued for processing.")).toBeVisible();
  const invoices = await page.request.get("/api/invoices", {
    headers: operator,
    params: { q: filename },
  });
  expect(invoices.status()).toBe(200);
  const { items } = await invoices.json();
  expect(items).toEqual([expect.objectContaining({ filename })]);
  const { id } = items[0];
  await expect
    .poll(async () => {
      const response = await page.request.get("/api/invoices/" + id, {
        headers: operator,
      });
      return (await response.json()).status;
    })
    .toBe("awaiting_approval");
  const decision = {
    action: "approve",
    reason: "Verified synthetic PO and receipt",
  };
  expect(
    (
      await page.request.post(`/api/invoices/${id}/decisions`, {
        headers: operator,
        data: decision,
      })
    ).status(),
  ).toBe(403);

  const managerPage = await browser.newPage({
    baseURL: process.env.CUSTODIAN_TEST_URL,
  });
  const manager = await signIn(managerPage, "manager", "smoke-a");
  await managerPage.getByRole("link", { name: "Approvals" }).click();
  await managerPage
    .getByRole("button", { name: "View " + filename, exact: true })
    .click();
  await managerPage.getByLabel("Reason", { exact: true }).fill(decision.reason);
  await managerPage.getByRole("button", { name: "Record decision" }).click();
  await expect(
    managerPage.getByRole("dialog").getByText("Paid", { exact: true }).first(),
  ).toBeVisible();
  const payments = await managerPage.request.get("/api/payments", {
    headers: manager,
  });
  expect((await payments.json()).items).toEqual([
    expect.objectContaining({ invoice_id: id, reconciled: true }),
  ]);
  await managerPage.close();

  const auditorPage = await browser.newPage({
    baseURL: process.env.CUSTODIAN_TEST_URL,
  });
  const auditor = await signIn(auditorPage, "auditor", "smoke-b");
  expect(
    (
      await auditorPage.request.get("/api/invoices/" + id, { headers: auditor })
    ).status(),
  ).toBe(404);
  expect(
    (
      await (
        await auditorPage.request.get("/api/payments", { headers: auditor })
      ).json()
    ).total,
  ).toBe(0);
  await auditorPage.getByRole("button", { name: "Account menu" }).click();
  await auditorPage.getByRole("button", { name: "Sign out" }).click();
  await expect(
    auditorPage.getByRole("button", { name: "Sign in with Keycloak" }),
  ).toBeVisible();
  await auditorPage
    .getByRole("button", { name: "Sign in with Keycloak" })
    .click();
  await expect(auditorPage.locator("#username")).toBeVisible();
  await auditorPage.close();
  console.log(
    "PKCE, issuer, audience, roles, protected workflow, tenant isolation and logout verified",
  );
});

test("Prometheus scrapes the workflow and Grafana renders all six provisioned panels", async ({
  page,
  request,
}) => {
  test.setTimeout(120_000);
  await expect
    .poll(
      async () => {
        const response = await request.get(prometheus + "/api/v1/targets");
        const active = (await response.json()).data.activeTargets;
        return active.find(
          (target: { labels: { job: string } }) =>
            target.labels.job === "custodian-api",
        )?.health;
      },
      { timeout: 45_000 },
    )
    .toBe("up");

  async function metric(query: string) {
    const response = await request.get(prometheus + "/api/v1/query", {
      params: { query },
    });
    expect(response.status()).toBe(200);
    return Number((await response.json()).data.result[0]?.value[1]);
  }
  await expect
    .poll(() => metric('custodian_invoices{status="paid"}'), {
      timeout: 45_000,
    })
    .toBe(1);
  expect(
    await metric('custodian_http_requests_total{status="403"}'),
  ).toBeGreaterThanOrEqual(1);
  expect(await metric("custodian_audit_events")).toBeGreaterThan(0);
  expect(
    await metric("custodian_http_request_duration_seconds_count"),
  ).toBeGreaterThan(0);
  await expect
    .poll(
      () =>
        metric(
          'count_over_time(custodian_http_requests_total{status="200"}[2m])',
        ),
      { timeout: 45_000 },
    )
    .toBeGreaterThanOrEqual(2);

  await page.goto(grafana + "/login");
  await page.locator('input[name="user"]').fill("custodian-admin");
  await page
    .locator('input[name="password"]')
    .fill(process.env.GRAFANA_ADMIN_PASSWORD!);
  const login = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/login" &&
      response.request().method() === "POST",
  );
  await page.getByRole("button", { name: "Log in", exact: true }).click();
  expect((await login).status()).toBe(200);
  const dashboard = await page.request.get(
    grafana + "/api/dashboards/uid/custodian-operations",
  );
  expect(dashboard.status()).toBe(200);
  const { dashboard: model, meta } = await dashboard.json();
  expect(meta.provisioned).toBe(true);
  expect(model.panels).toHaveLength(6);
  const datasource = await page.request.get(
    grafana + "/api/datasources/uid/custodian-prom",
  );
  expect(datasource.status()).toBe(200);
  expect(await datasource.json()).toMatchObject({
    type: "prometheus",
    url: "http://prometheus:9090",
  });
  const queries = model.panels.map(
    (panel: { id: number; targets: { expr: string }[] }) => ({
      expr: panel.targets[0].expr,
      refId: String(panel.id),
      instant: true,
      range: false,
      format: "time_series",
      intervalMs: 15_000,
      maxDataPoints: 300,
      datasource: { type: "prometheus", uid: "custodian-prom" },
    }),
  );
  await expect
    .poll(
      async () => {
        const now = Date.now();
        const result = await page.request.post(grafana + "/api/ds/query", {
          data: { from: String(now - 300_000), to: String(now), queries },
        });
        expect(result.status()).toBe(200);
        const { results } = await result.json();
        return queries
          .filter(({ refId }: { refId: string }) => {
            const { status, frames } = results[refId];
            expect(status, "Grafana panel " + refId).toBe(200);
            return !frames.some((frame: { data: { values: number[][] } }) =>
              frame.data.values.some((values) => values.length > 0),
            );
          })
          .map(({ refId }: { refId: string }) => refId);
      },
      { timeout: 45_000, message: "Grafana panel IDs missing data" },
    )
    .toEqual([]);
  await page.setViewportSize({ width: 1440, height: 1300 });
  await page.goto(grafana + "/d/custodian-operations/custodian-ai-operations");
  for (const panel of model.panels) {
    await expect(
      page.getByText(panel.title, { exact: true }).first(),
    ).toBeVisible();
  }
  console.log(
    "Prometheus scraped the paid workflow and Grafana returned data from all six rendered panels",
  );
});
