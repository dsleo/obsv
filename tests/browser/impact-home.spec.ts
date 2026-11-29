import { test, expect } from "@playwright/test";
import { require as tsxRequire } from "tsx/cjs/api";

// Use the application's TS/JSON loader for server-side publication data.
const { publishedEvents } = tsxRequire("../../src/lib/radar/publishedEvents.ts", import.meta.url) as typeof import("../../src/lib/radar/publishedEvents");
const { pointSignalsForEvent } = tsxRequire("../../src/lib/radar/pointSignals.ts", import.meta.url) as typeof import("../../src/lib/radar/pointSignals");
const { formatPoints } = tsxRequire("../../src/lib/radar/pointSignalTypes.ts", import.meta.url) as typeof import("../../src/lib/radar/pointSignalTypes");

const prefix = process.env.TEST_BASE_PATH ?? "";
// Same rule as the homepage: every published event, headlined by its largest simulated effect.
const events = publishedEvents
  .map((event) => ({ ...event, lead: pointSignalsForEvent(event.id)[0] }))
  .filter((event) => event.lead)
  .sort((a, b) => a.pollDay - b.pollDay || a.id.localeCompare(b.id));
const lowerFirst = (text: string) => text.charAt(0).toLocaleLowerCase("fr-FR") + text.slice(1);

test("homepage walks through events and shows each one's simulated effect in points", async ({ page }) => {
  test.setTimeout(90_000);
  await page.goto(`${prefix}/`);
  const slider = page.getByRole("slider", { name: "Événement affiché" });
  await expect(slider).toHaveValue(String(events.length - 1));
  // The control belongs directly below the hero.
  await expect(page.locator(".impact-hero-wrap + .impact-event-slider input")).toBeVisible();
  await slider.focus();
  await slider.press("Home");
  for (const [index, event] of events.entries()) {
    if (index) await slider.press("ArrowRight");
    await expect(slider).toHaveValue(String(index));
    const link = page.locator(".impact-hero-event-title > a");
    await expect(link).toHaveAttribute("href", `${prefix}/events/${event.id}`);
    await expect(link).toHaveText(event.title);
    await expect(page.locator(".impact-hero-what")).toContainText(`${event.lead.label} ${event.lead.points > 0 ? "gagne" : "perd"}`);
    await expect(page.locator(".impact-hero-value")).toHaveText(formatPoints(event.lead.points));
    await expect(page.locator(".impact-hero-who")).toHaveText(lowerFirst(event.lead.segmentName));
    // A very long title may end in an ellipsis, but its box must always hold whole lines (never a half-cut one),
    // and the subgroup name must show in full.
    const lines = await page.locator(".impact-hero-event-title > a").evaluate((el) => el.clientHeight / parseFloat(getComputedStyle(el).lineHeight));
    expect(Math.abs(lines - Math.round(lines)), `title of ${event.id} shows a partial line`).toBeLessThan(0.1);
    const whoClipped = await page.locator(".impact-hero-who").evaluate((el) => el.scrollHeight > el.clientHeight + 1);
    expect(whoClipped, `subgroup clipped for ${event.id}`).toBe(false);
  }
  await expect(page.getByRole("link", { name: "Suivre la campagne" })).toBeVisible();
});

test("the event slider supports pointer dragging", async ({ page }) => {
  await page.goto(`${prefix}/`);
  const slider = page.getByRole("slider", { name: "Événement affiché" });
  await slider.scrollIntoViewIfNeeded();
  const box = (await slider.boundingBox())!;
  await page.mouse.move(box.x + box.width - 8, box.y + box.height / 2);
  await page.mouse.down();
  await page.mouse.move(box.x + 8, box.y + box.height / 2, { steps: 20 });
  await page.mouse.up();
  await expect(slider).toHaveValue("0");
  await expect(page.locator(".impact-hero-event-title > a")).toContainText(events[0].title);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});
