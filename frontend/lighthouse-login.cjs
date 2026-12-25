// Lighthouse CI puppeteer script: signs in as the demo user so /overview and /alerts are audited, not /login.
module.exports = async (browser, context) => {
  const page = await browser.newPage();
  await page.goto(context.url.replace(/\/(overview|alerts).*$/, '/login'));
  await page.waitForSelector('[data-testid="login-email"]');
  await page.type('[data-testid="login-email"]', process.env.LHCI_EMAIL || 'sana@example.com');
  await page.type('[data-testid="login-password"]', process.env.LHCI_PASSWORD || process.env.DEMO_PASSWORD || 'demo-password-123');
  await Promise.all([page.waitForNavigation({ waitUntil: 'networkidle0' }), page.click('[data-testid="login-submit"]')]);
  await page.close();
};
