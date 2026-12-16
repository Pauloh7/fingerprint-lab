// Open the lab page with Puppeteer and wait until its JavaScript posts the signals.
// Usage: npx tsx run.ts <url> [headless|headed|fixed <probe-url>]
//
// "fixed" applies the same fixes as clients/fixes.py: the installed Chrome
// instead of Puppeteer's own build, the webdriver flag off, and the User-Agent
// and Client Hints overridden with the values the browser itself reports.
import puppeteer, { type Page } from "puppeteer";

interface BrandVersion {
  brand: string;
  version: string;
}

interface BrowserInfo {
  userAgent: string;
  platform: string;
  uad: {
    brands: BrandVersion[];
    fullVersionList: BrandVersion[];
    mobile: boolean;
    platform: string;
    platformVersion: string;
    architecture: string;
    model: string;
    bitness: string;
    wow64?: boolean;
  };
}

const unheadless = (brands: BrandVersion[]): BrandVersion[] =>
  brands.map((b) => ({ ...b, brand: b.brand === "HeadlessChrome" ? "Google Chrome" : b.brand }));

async function fixUserAgent(page: Page, probeUrl: string): Promise<void> {
  // userAgentData needs a secure context; about:blank did not have it. The probe
  // page is a second lab server on another port, so the measured connection is fresh.
  await page.goto(probeUrl, { waitUntil: "load" });
  const info = await page.evaluate(async (): Promise<BrowserInfo> => {
    // userAgentData is not in every TypeScript DOM lib yet.
    const d = (navigator as unknown as { userAgentData: any }).userAgentData;
    const high = await d.getHighEntropyValues([
      "architecture", "bitness", "fullVersionList", "model", "platformVersion", "wow64",
    ]);
    return {
      userAgent: navigator.userAgent,
      platform: navigator.platform,
      uad: { ...high, brands: d.brands, mobile: d.mobile, platform: d.platform },
    };
  });
  const uad = info.uad;
  await page.setUserAgent({
    userAgent: info.userAgent.replace("HeadlessChrome/", "Chrome/"),
    platform: info.platform,
    userAgentMetadata: {
      brands: unheadless(uad.brands),
      fullVersionList: unheadless(uad.fullVersionList),
      platform: uad.platform,
      platformVersion: uad.platformVersion,
      architecture: uad.architecture,
      model: uad.model,
      mobile: uad.mobile,
      bitness: uad.bitness,
      wow64: uad.wow64 ?? false,
    },
  });
}

async function main(): Promise<void> {
  const [url, mode = "headless", probeUrl] = process.argv.slice(2);
  if (!url || !["headless", "headed", "fixed"].includes(mode) || (mode === "fixed" && !probeUrl)) {
    throw new Error("usage: tsx run.ts <url> [headless|headed|fixed <probe-url>]");
  }
  const fixed = mode === "fixed";
  const browser = await puppeteer.launch({
    headless: mode !== "headed",
    acceptInsecureCerts: true, // the lab uses a self-signed certificate
    ...(fixed && {
      channel: "chrome" as const,
      // Same values as AUTOMATION_ARGS and SCREEN_ARGS in clients/fixes.py.
      args: [
        "--disable-blink-features=AutomationControlled",
        "--screen-info={0,0 1920x1080 workAreaBottom=40}",
        "--window-size=1920,1040",
      ],
      ignoreDefaultArgs: ["--enable-automation"],
      defaultViewport: null, // stop emulating Puppeteer's 800x600 viewport
    }),
  });
  try {
    const page = await browser.newPage();
    if (fixed) {
      await fixUserAgent(page, probeUrl);
    }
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
