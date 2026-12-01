import { fetchText, fetchJson } from "./lib/http.mjs";
import { mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { loadKnownCandidates, validateFeed } from "./lib/validate.mjs";
import {
  apiEventDecisions,
  apiToEvents,
  enrichEvent,
  fetchApiEvents,
} from "./lib/events-api.mjs";
import { SONDAX_CSV_URL, sondaxToPolls } from "./lib/sondax.mjs";

// Polls default to the daily Sondax CSV (full history = backfill). POLLS_FEED_URL overrides it with a JSON feed.
const eventsUrl = process.env.EVENTS_FEED_URL;
const destination = path.resolve("data/incoming");
const knownCandidates = loadKnownCandidates();
await mkdir(destination, { recursive: true });

async function write(name, payload) {
  // Write to a temp file then rename, so a failure never leaves a half-written last-good file.
  const target = path.join(destination, `${name}.json`);
  await writeFile(`${target}.tmp`, `${JSON.stringify(payload, null, 2)}\n`, { mode: 0o600 });
  await rename(`${target}.tmp`, target);
}

function check(name, payload) {
  const { issues } = validateFeed(name, payload, { knownCandidates });
  if (!payload[name]?.length) issues.push(`${name}: unexpected empty feed`);
  if (issues.length) {
    throw new Error(
      `${name} feed rejected; previous ${name}.json (if any) kept:\n${issues.map((i) => `- ${i}`).join("\n")}`,
    );
  }
}

// Polls
const pollsUrl = process.env.POLLS_FEED_URL;
if (pollsUrl) {
  const payload = await fetchJson(pollsUrl);
  check("polls", payload);
  await write("polls", payload);
  console.log(`polls: collected ${payload.polls.length} records from POLLS_FEED_URL`);
} else {
  const csv = await fetchText(SONDAX_CSV_URL, { timeout: 60_000, maxBytes: 20_000_000 });
  await writeFile(path.join(destination, "sondax.csv"), csv); // full file (all configurations, second-round duels): outcome for scripts/backtest-pairs.ts
  const { polls } = sondaxToPolls(csv, { knownCandidates });
  const payload = { schemaVersion: 1, polls };
  check("polls", payload);
  await write("polls", payload);
  console.log(
    `polls: collected ${polls.length} first-round polls from Sondax`,
  );
}

// Events: EVENTS_FEED_URL (contract JSON) overrides the default election-tracker API.
if (!eventsUrl) {
  // data/events-curation.json = { "pin": ["google-123"], "hide": ["google-456"] }: the daily manual review, if any.
  let curation = {};
  try {
    curation = JSON.parse(await readFile("data/events-curation.json", "utf8"));
  } catch (error) {
    if (error?.code !== "ENOENT") throw error;
  }
  const all = await fetchApiEvents();
  const decisions = apiEventDecisions(all, curation);
  let ledger = { schemaVersion: 1, through: null, events: [] };
  try {
    ledger = JSON.parse(await readFile("data/event-decisions.json", "utf8"));
  } catch (error) {
    if (error?.code !== "ENOENT") throw error;
  }
  let cutoff = ledger.through;
  if (cutoff?.length === 10) cutoff = `${cutoff}T23:59:59.999Z`;
  if (!cutoff) {
    try {
      const previous = JSON.parse(await readFile(path.join(destination, "events.json"), "utf8"));
      cutoff = previous.events.reduce(
        (latest, event) => event.occurredAt > latest ? event.occurredAt : latest,
        "",
      ) || null;
    } catch (error) {
      if (error?.code !== "ENOENT") throw error;
    }
  }
  const saved = new Map((ledger.events ?? []).map((event) => [event.sourceId, event]));
  const events = apiToEvents(all, curation);
  // Resolve Google News links + thumbnails, 6 events at a time (polite to Google and the publishers).
  // This network-heavy optional step can be skipped when refreshing the decision ledger.
  if (process.env.EVENTS_SKIP_ENRICHMENT !== "true") {
    for (let i = 0; i < events.length; i += 6)
      await Promise.all(events.slice(i, i + 6).map((event) => enrichEvent(event)));
  }
  const payload = { schemaVersion: 1, events };
  check("events", payload);
  await write("events", payload);
  for (const decision of decisions) {
    // On the first run, start after the previous incoming feed's newest event.
    // Later runs advance from the ledger's precise API occurrence watermark.
    if (!cutoff || decision.occurredAt > cutoff || saved.has(decision.sourceId)) {
      const previous = saved.get(decision.sourceId);
      saved.set(decision.sourceId, {
        ...previous,
        ...decision,
        decisionStage: "ingestion",
        publicationDecision: previous?.publicationDecision ?? (decision.decision === "kept" ? "pending" : "not_evaluated"),
        publicationReason: previous?.publicationReason ?? (decision.decision === "kept" ? "awaiting v3 point-shift evaluation" : "excluded at ingestion"),
      });
    }
  }
  const through = decisions.reduce(
    (latest, event) => event.occurredAt > latest ? event.occurredAt : latest,
    ledger.through ?? cutoff ?? "",
  ) || null;
  const auditFile = "data/event-decisions.json";
  await writeFile(
    `${auditFile}.tmp`,
    `${JSON.stringify({
      schemaVersion: 1,
      updatedAt: new Date().toISOString(),
      since: ledger.since ?? cutoff,
      through,
      events: [...saved.values()].sort((a, b) =>
        a.occurredAt.localeCompare(b.occurredAt) || a.sourceId.localeCompare(b.sourceId),
      ),
    }, null, 2)}\n`,
  );
  await rename(`${auditFile}.tmp`, auditFile);
  console.log(
    `events: ${events.filter((e) => e.image).length} thumbnails; kept ${events.length} of ${all.length} API events (${events.filter((e) => e.importance === "major").length} major)`,
  );
} else {
  const payload = await fetchJson(eventsUrl);
  check("events", payload);
  await write("events", payload);
  console.log(`events: collected ${payload.events.length} records`);
}
