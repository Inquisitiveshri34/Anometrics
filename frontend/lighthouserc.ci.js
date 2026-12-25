// Lighthouse CI config for GitHub Actions: the shared config plus the flags a root-in-container Chrome needs.
// The browser is launched by the puppeteerScript, so the flags must go through
// collect.puppeteerLaunchOptions.args (collect.settings.chromeFlags is ignored in that case).
// Local runs keep using lighthouserc.json unchanged.
const base = require('./lighthouserc.json');

module.exports = {
  ci: {
    ...base.ci,
    collect: {
      ...base.ci.collect,
      puppeteerLaunchOptions: {
        args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage', '--headless=new'],
      },
    },
  },
};
