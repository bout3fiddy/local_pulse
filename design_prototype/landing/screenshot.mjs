import puppeteer from 'puppeteer';

const browser = await puppeteer.launch({
  headless: 'new',
  args: ['--no-sandbox', '--disable-setuid-sandbox']
});
const page = await browser.newPage();
await page.setViewport({ width: 1920, height: 1080 });
await page.goto('http://localhost:6001', { waitUntil: 'networkidle0', timeout: 30000 });
await page.screenshot({
  path: '.aesthetic-loop/snapshots/snapshot-9.png',
  fullPage: true
});
await browser.close();
console.log('Screenshot saved');
