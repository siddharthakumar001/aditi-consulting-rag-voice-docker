import { test, expect } from '@playwright/test';

test('admin login and show dashboard', async ({ page }) => {
  await page.goto('/admin');
  await page.fill('input[placeholder="Admin username"]', 'ASIPL2485');
  await page.fill('input[placeholder="Password"]', 'JaiMataDi@12');
  await page.click('button:has-text("Login")');
  await expect(page.locator('text=Indexed Documents')).toBeVisible();
});
