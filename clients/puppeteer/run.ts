// Open the lab page with Puppeteer and wait until its JavaScript posts the signals.
// Usage: npx tsx run.ts <url> [headless|headed]
import puppeteer from "puppeteer";

async function main(): Promise<void> {
  const [url, mode = "headless"] = process.argv.slice(2);
  if (!url) {
    throw new Error("usage: tsx run.ts <url> [headless|headed]");
  }
  const browser = await puppeteer.launch({
    headless: mode !== "headed",
    acceptInsecureCerts: true, // the lab uses a self-signed certificate
  });
  try {
    const page = await browser.newPage();
    await page.goto(url, { waitUntil: "load" });
    await page.waitForFunction(() => document.title === "done", { timeout: 30_000 });
  } finally {
    await browser.close();
  }
}

main().catch((err: unknown) => {
  console.error(err);
  process.exit(1);
});
