const { test, expect } = require('@playwright/test');

test('390px mobile layout keeps calculator and source quality usable', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Валютные маршруты' })).toBeVisible();
  await expect(page.locator('#amount')).toBeVisible();
  await expect(page.locator('.nav')).toBeVisible();

  const layout = await page.evaluate(() => ({
    viewport: innerWidth,
    document: document.documentElement.scrollWidth,
    shellDisplay: getComputedStyle(document.querySelector('.shell')).display,
  }));
  expect(layout.viewport).toBe(390);
  expect(layout.document).toBeLessThanOrEqual(390);
  expect(layout.shellDisplay).toBe('block');

  await page.locator('[data-tab="sources"]').click();
  await expect(page.locator('#quoteCoverage')).toBeVisible();
  await expect(page.locator('#quoteCoverage')).toContainText('A');
  await expect(page.locator('#quoteCoverage')).toContainText('B');
  await expect(page.locator('#quoteCoverage')).toContainText('C');
});
