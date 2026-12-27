import { expect, test } from "@playwright/test";

test.describe("EDXSO School Influencer Discovery E2E", () => {
  test("full K12 B2B Sales demo workflow, exports, history, diagnostics, and mobile responsiveness", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    // 1. Discovery Workspace & Phrase Validation
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Discovery Workspace" })).toBeVisible();
    await expect(page.getByText("SYNTHETIC DEMONSTRATION DATA").first()).toBeVisible();

    const phraseInput = page.getByLabel("Search Phrase");
    await phraseInput.fill("   ");
    await page.getByRole("button", { name: "Start Discovery" }).click();
    await expect(page.getByRole("alert")).toContainText("non-empty search phrase");

    // 2. Demo Mode End-to-End Flow for "K12 B2B Sales"
    await page.getByRole("button", { name: "Use Demo Phrase" }).click();
    await expect(phraseInput).toHaveValue("K12 B2B Sales");
    await page.screenshot({ path: "../docs/screenshots/01_discovery_desktop.png", fullPage: true });

    await page.getByRole("button", { name: "Start Discovery" }).click();
    await expect(page).toHaveURL(/\/runs\/.*\/progress/);

    // Wait for worker to finish M2 stages -> READY_FOR_ANALYSIS
    await expect(page.getByText("READY_FOR_ANALYSIS")).toBeVisible({ timeout: 20_000 });
    await page.screenshot({ path: "../docs/screenshots/02_progress_desktop.png", fullPage: true });

    // 3. View 5 Synthetic Posts
    await page.getByRole("button", { name: /View Posts/ }).click();
    await expect(page).toHaveURL(/\/runs\/.*\/posts/);
    await expect(page.getByText("Discovered Posts (5)")).toBeVisible();
    await expect(page.getByText("DEMO").first()).toBeVisible();

    // Go back & run AI Analysis + Ranking (with isolated E2E test doubles)
    await page.getByRole("button", { name: "Back to Run" }).click();
    await page.getByRole("button", { name: "Run AI Analysis & Ranking" }).click();
    await expect(page).toHaveURL(/\/runs\/.*\/results/);

    // 4. Verify Ranked Influencers Dashboard, Groups & NULL handling
    await expect(page.getByRole("heading", { name: "Sufficiently Supported Matches" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Insufficient Evidence" })).toBeVisible();
    await expect(page.getByText("NULL").first()).toBeVisible();
    await page.screenshot({ path: "../docs/screenshots/03_results_desktop.png", fullPage: true });

    // 5. Open Profile Intelligence Detail Drawer
    await page.getByRole("button", { name: /Inspect Radhika Nair/ }).click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await expect(page.getByText("6-Criterion Relevance Breakdown")).toBeVisible();
    await expect(page.getByText("Source-Linked Evidence Claims")).toBeVisible();
    await page.screenshot({ path: "../docs/screenshots/04_profile_drawer_desktop.png", fullPage: true });
    await page.getByRole("button", { name: "Close profile drawer" }).click();

    // 6. Download CSV & JSON exports
    const [csvDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Export CSV" }).click(),
    ]);
    expect(csvDownload.suggestedFilename()).toMatch(/edxso_run_.*\.csv$/);

    const [jsonDownload] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Export JSON" }).click(),
    ]);
    expect(jsonDownload.suggestedFilename()).toMatch(/edxso_run_.*\.json$/);

    // 7. System Diagnostics truthful states
    await page.getByRole("link", { name: "System Diagnostics" }).click();
    await expect(page.getByText("Runtime & AI Dependency Diagnostics")).toBeVisible();
    await expect(page.getByText("Sentence Transformers")).toBeVisible();
    await expect(page.getByText("MISSING").first()).toBeVisible();
    await page.screenshot({ path: "../docs/screenshots/05_diagnostics_desktop.png", fullPage: true });

    // 8. Search History & Deletion
    await page.getByRole("link", { name: "Search History" }).click();
    await expect(page.getByText("K12 B2B Sales").first()).toBeVisible();
    page.once("dialog", (dialog) => dialog.accept());
    await page.getByRole("button", { name: "Delete" }).first().click();

    // 9. Mobile Responsiveness Check (390x844)
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    await expect(page.getByRole("button", { name: "Open navigation" })).toBeVisible();
    await page.screenshot({ path: "../docs/screenshots/06_discovery_mobile.png", fullPage: true });

    expect(consoleErrors).toEqual([]);
  });

  test("manual import validation error and valid upload flow", async ({ page }) => {
    await page.goto("/imports");
    await expect(page.getByRole("heading", { name: "Upload Authorised CSV / JSON Import" })).toBeVisible();

    // Submit without selecting a file
    await page.getByRole("button", { name: "Validate & Upload Import" }).click();
    await expect(page.getByRole("alert")).toContainText("Please select a .csv or .json file");

    // Upload valid JSON import
    const validImport = JSON.stringify({
      posts: [
        {
          post_url: "https://www.linkedin.com/posts/e2e-manual-01",
          author_name: "Manual Author",
          snippet: "K12 B2B Sales manual import test",
          commenters: [
            {
              profile_url: "https://www.linkedin.com/in/e2e-manual-person",
              full_name: "Manual Consultant",
              current_role: "Education Consultant",
              organisation: "K12 Advisory",
            },
          ],
        },
      ],
    });
    await page.locator('input[type="file"]').setInputFiles({
      name: "manual_e2e.json",
      mimeType: "application/json",
      buffer: Buffer.from(validImport, "utf-8"),
    });
    await page.getByRole("button", { name: "Validate & Upload Import" }).click();
    await expect(page.getByText("Import Validated (USER_ATTESTED)")).toBeVisible();
  });
});
