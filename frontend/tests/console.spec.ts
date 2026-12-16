import { expect, test, type Page } from "@playwright/test";

async function signIn(page: Page, role: string) {
  await page.goto("/");
  await page.getByLabel("Demo role").selectOption(role);
  await page.getByRole("button", { name: "Enter sandbox" }).click();
  await expect(
    page.getByRole("heading", { name: "Operations overview" }),
  ).toBeVisible();
}

test("shows role-scoped controls and retrieves policy citations", async ({
  page,
}) => {
  await signIn(page, "operator");
  await page.getByRole("link", { name: "Governance", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Governance layers" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "stop workflows" }),
  ).toHaveCount(0);

  await page.getByRole("link", { name: "Knowledge base", exact: true }).click();
  await page
    .getByRole("textbox", { name: "Search policies" })
    .fill("approval high value thresholds");
  await page.getByRole("button", { name: "Retrieve policy" }).click();
  await expect(
    page.getByRole("button", { name: "Inspect record 1", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Inspect record 1", exact: true })
    .click();
  await expect(
    page.getByText("Record evidence", { exact: true }),
  ).toBeVisible();
});

test("uploads a real PDF, resumes approval, reconciles a payment and exports audit evidence", async ({
  page,
}) => {
  test.skip(
    !process.env.CUSTODIAN_TEST_INVOICE,
    "Requires an original high-value synthetic PDF fixture.",
  );
  await signIn(page, "operator");
  const filename = "e2e-high-" + Date.now() + ".pdf";
  await page
    .getByRole("button", { name: "Upload invoices", exact: true })
    .click();
  const invoice = await import("node:fs/promises").then(({ readFile }) =>
    readFile(process.env.CUSTODIAN_TEST_INVOICE!),
  );
  await page.getByLabel("Invoice files").setInputFiles({
    name: filename,
    mimeType: "application/pdf",
    buffer: invoice,
  });
  await page
    .getByRole("button", { name: "Upload 1 invoice", exact: true })
    .click();
  await expect(page.getByText("Invoice queued for processing.")).toBeVisible();
  await page.getByRole("link", { name: "Invoices", exact: true }).click();
  const invoiceRow = page.getByRole("row").filter({ hasText: filename });
  await expect(invoiceRow.getByText("Awaiting approval")).toBeVisible();
  await invoiceRow
    .getByRole("button", { name: "View " + filename, exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Policy citations" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Record decision" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Close Invoice details" }).click();

  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("button", { name: "Switch session" }).click();
  await page.goto("/");
  await page.getByLabel("Demo role").selectOption("manager");
  await page.getByRole("button", { name: "Enter sandbox" }).click();
  await page.getByRole("link", { name: "Approvals" }).click();
  await page
    .getByRole("button", { name: "View " + filename, exact: true })
    .click();
  await page
    .getByLabel("Reason", { exact: true })
    .fill("Reviewed synthetic purchase order and receipt.");
  await page.getByRole("button", { name: "Record decision" }).click();
  await expect(page.getByText("Review decision recorded.")).toBeVisible();
  await expect(
    page.getByRole("dialog").getByText("Paid", { exact: true }).first(),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Review history" }),
  ).toBeVisible();
  await expect(
    page.getByText("Reviewed synthetic purchase order and receipt.", {
      exact: true,
    }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Close Invoice details" }).click();
  await page.getByRole("link", { name: "Sandbox ledger", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Posted transactions" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Inspect record 1", exact: true })
    .click();
  await expect(page.getByText("Reconciliation", { exact: true })).toBeVisible();
  await expect(page.getByText("Complete", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("button", { name: "Switch session" }).click();
  await page.getByLabel("Demo role").selectOption("auditor");
  await page.getByRole("button", { name: "Enter sandbox" }).click();
  await page.getByRole("link", { name: "Audit trail", exact: true }).click();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export audit report" }).click();
  expect((await download).suggestedFilename()).toBe("custodian-audit.json");
});

test("opens navigation at mobile width and changes theme", async ({ page }) => {
  await page.setViewportSize({ width: 393, height: 852 });
  await signIn(page, "analyst");
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Monitoring", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Operational health" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Toggle colour theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});

test("publishes tenant policy evidence and retrieves the new citation", async ({
  page,
}) => {
  await signIn(page, "compliance");
  await page.getByRole("link", { name: "Knowledge base", exact: true }).click();
  await page.getByRole("button", { name: "New policy version" }).click();
  const suffix = Date.now().toString(36).toUpperCase();
  const title = "Opalbridge evidence " + suffix;
  await page.getByLabel("Policy identifier").fill("TEN-E2E-" + suffix);
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page.getByLabel("Effective date").fill("2020-01-01");
  await page.getByLabel("Clause identifier").fill("E2E-1");
  await page
    .getByLabel("Clause text")
    .fill(
      "Opalbridge " +
        suffix +
        " is evidence for fictional cross-reference review.",
    );
  await page.getByRole("button", { name: "Publish policy version" }).click();
  await expect(page.getByText("Policy version published.")).toBeVisible();
  await page
    .getByRole("textbox", { name: "Search policies" })
    .fill("Opalbridge " + suffix);
  await page.getByRole("button", { name: "Retrieve policy" }).click();
  await expect(
    page.getByRole("cell", { name: title, exact: true }),
  ).toBeVisible();
});
