import { test, expect } from '@playwright/test';

// The app must stay usable when the desktop side refuses everything (permissions, locked database).
test('every desktop call refused: the app still opens', async ({ page }) => {
  await page.addInitScript(() => {
    (window as any).__TAURI_INTERNALS__ = {
      invoke: async (cmd: string) => { throw new Error(`forbidden: ${cmd}`); },
      transformCallback: () => 0,
      metadata: { currentWindow: { label: 'main' }, currentWebview: { label: 'main' } },
    };
  });
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('/');
  await expect(page.getByRole('button', { name: /New Project/i }).first()).toBeVisible();
  await page.getByRole('button', { name: /New Project/i }).first().click();
  await page.waitForTimeout(2000);
  await page.screenshot({ path: 'test-results/audit-refused.png' });
  // Only logged: one unhandled event-listener rejection is expected from this mock.
  console.log('UNCAUGHT:', JSON.stringify([...new Set(errors)]));
});
