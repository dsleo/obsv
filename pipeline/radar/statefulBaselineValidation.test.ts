import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";
import { pollCandidates } from "../../src/data/chartData";
import type { RadarPersona } from "../../src/lib/radar/ontology";
import { applySimplexTransfer, evaluateDiagnosticSimplexEvent, evaluateCurrentStateEvent, stateForObsv, validateRawNoEventBaseline } from "./probabilisticResponse";

const mocks = vi.hoisted(() => ({ call: vi.fn(), load: vi.fn(), hydrate: vi.fn() }));
vi.mock("./openaiStructured", () => ({ callStructuredModel: mocks.call }));
vi.mock("./personaIndex", () => ({ loadPersonas: mocks.load, hydrate: mocks.hydrate }));

const candidates = pollCandidates.map(({ id }) => id);
const choices = [...candidates, "abstention", "other"];
const current = Object.fromEntries(choices.map((key) => [key, key === candidates[0] ? .4 : key === "abstention" ? .4 : key === "other" ? .2 : 0]));
const conditional = stateForObsv(current);
const event = { title: "Fixture event", description: "Fixture event description", occurredAt: "2026-12-17" };
const persona = { id: "persona-a" } as RadarPersona;

const temporaryDirs: string[] = [];
afterEach(() => { vi.unstubAllEnvs(); for (const dir of temporaryDirs.splice(0)) rmSync(dir, { recursive: true, force: true }); });
beforeEach(() => {
  vi.clearAllMocks();
  mocks.load.mockResolvedValue({ personas: [persona], priorMass: [] });
  mocks.hydrate.mockResolvedValue([persona]);
});

function providerResponse(baseline: unknown) {
  mocks.call.mockImplementation(async ({ schema }) => ({
    data: schema.parse({ responses: [{ personaId: persona.id, ifNoEvent: baseline, ifEvent: conditional }] }),
    diagnostics: { model: "fixture", outputText: "{}" },
  }));
}

async function run(baseline: unknown) {
  providerResponse(baseline);
  return evaluateCurrentStateEvent(event, { [persona.id]: current }, { personaIndex: "fixture" });
}

describe("raw no-event provider baseline validation", () => {
  it("accepts the exact represented state and returns the original full baseline including other", async () => {
    const result = await run(conditional);
    expect(result.baselines[persona.id]).toEqual(current);
    expect(result.responses[persona.id].other).toBe(.2);
  });

  it("uses the exploratory matched prompt only when explicitly selected, with the same inputs and baseline check", async () => {
    providerResponse(conditional);
    await evaluateCurrentStateEvent(event, { [persona.id]: current }, { personaIndex: "fixture" });
    const compact = mocks.call.mock.calls[0][0];
    await evaluateCurrentStateEvent(event, { [persona.id]: current }, { personaIndex: "fixture", diagnosticMatchedPrompt: true });
    const matched = mocks.call.mock.calls[1][0];
    expect(compact.system).toContain("Par défaut, laissez les deux distributions identiques");
    expect(matched.system).not.toContain("Par défaut, laissez les deux distributions identiques");
    expect(matched.user).toEqual(compact.user);
    providerResponse({ ...conditional, [candidates[0]]: .4, abstention: .6 });
    await expect(evaluateCurrentStateEvent(event, { [persona.id]: current }, { personaIndex: "fixture", diagnosticMatchedPrompt: true })).rejects.toThrow("raw no-event baseline differs");
  });

  it("counterbalances arm order without changing supplied state and retains a rejected raw baseline privately", async () => {
    const dir = mkdtempSync(join(tmpdir(), "obsv-raw-")); temporaryDirs.push(dir);
    const capture = join(dir, "raw.jsonl"); vi.stubEnv("OBSV_DIAGNOSTIC_CAPTURE_PATH", capture);
    const changed = { ...conditional, [candidates[0]]: .4, abstention: .6 };
    providerResponse(changed);
    await expect(evaluateCurrentStateEvent(event, { [persona.id]: current }, {
      personaIndex: "fixture", diagnosticMatchedPrompt: true, diagnosticArmOrder: "event_first",
    })).rejects.toThrow("raw no-event baseline differs");
    const input = mocks.call.mock.calls[0][0];
    expect(input.system.indexOf("ifEvent décrit")).toBeLessThan(input.system.indexOf("ifNoEvent décrit"));
    const captured = JSON.parse(readFileSync(capture, "utf8").trim());
    expect(captured.armOrder).toBe("event_first");
    expect(captured.rawResponses[0].ifNoEvent).toEqual(changed);
  });

  it("rejects a valid simplex baseline shifted between choices instead of substituting it", async () => {
    const changed = { ...conditional, [candidates[0]]: conditional[candidates[0]] - .05, abstention: conditional.abstention + .05 };
    await expect(run(changed)).rejects.toThrow("raw no-event baseline differs from the current");
  });

  it("rejects the whole batch when one persona's raw baseline is changed", async () => {
    const second = { id: "persona-b" } as RadarPersona;
    mocks.load.mockResolvedValue({ personas: [persona, second], priorMass: [] });
    mocks.hydrate.mockResolvedValue([persona, second]);
    const changed = { ...conditional, [candidates[0]]: conditional[candidates[0]] - .05, abstention: conditional.abstention + .05 };
    mocks.call.mockImplementation(async ({ schema }) => ({
      data: schema.parse({ responses: [
        { personaId: persona.id, ifNoEvent: conditional, ifEvent: conditional },
        { personaId: second.id, ifNoEvent: changed, ifEvent: conditional },
      ] }), diagnostics: { model: "fixture", outputText: "{}" },
    }));
    await expect(evaluateCurrentStateEvent(event, { [persona.id]: current, [second.id]: current }, { personaIndex: "fixture" })).rejects.toThrow("raw no-event baseline differs");
  });

  it("rejects a non-simplex baseline and invalid shares without normalization", async () => {
    await expect(run({ ...conditional, abstention: .4 })).rejects.toThrow("raw no-event baseline must sum to 1");
    await expect(run({ ...conditional, abstention: -1 })).rejects.toThrow("raw no-event baseline contains an invalid share");
    await expect(run({ ...conditional, abstention: Number.NaN })).rejects.toThrow();
  });

  it("rejects missing and extra choices through the provider response schema", async () => {
    const missing = { ...conditional }; delete missing.abstention;
    await expect(run(missing)).rejects.toThrow();
    await expect(run({ ...conditional, unexpected: 0 })).rejects.toThrow();
  });

  it("allows only tiny per-choice numerical noise and rejects a different conditional vector", () => {
    const noise = { ...conditional, [candidates[0]]: conditional[candidates[0]] + 1e-10, abstention: conditional.abstention - 1e-10 };
    expect(() => validateRawNoEventBaseline(current, noise)).not.toThrow();
    expect(() => validateRawNoEventBaseline(current, { ...conditional, [candidates[0]]: conditional[candidates[0]] + 2e-8, abstention: conditional.abstention - 2e-8 })).toThrow("differs");
    expect(() => validateRawNoEventBaseline(current, null)).toThrow("exactly the represented");
  });
});


describe("diagnostic simplex transfer", () => {
  it("omits explicitly inactive choices even when another active choice has zero panel mass", async () => {
    vi.stubEnv("OBSV_DROP_PANEL_ZERO_CHOICES", "0");
    mocks.call.mockImplementation(async ({ schema, user }) => {
      const request = JSON.parse(user);
      expect(request.definitions_des_candidats).not.toHaveProperty(candidates[1]);
      expect(request.definitions_des_candidats).toHaveProperty(candidates[2]);
      expect(() => schema.parse({ responses: [{ personaId: persona.id, sourceChoice: candidates[0], destinationChoice: candidates[1], transferFraction: .2 }] })).toThrow();
      return { data: schema.parse({ responses: [{ personaId: persona.id, sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: .2 }] }), diagnostics: { model: "fixture", outputText: "{}" } };
    });
    const result = await evaluateDiagnosticSimplexEvent(event, { [persona.id]: current }, { personaIndex: "fixture", inactiveChoices: [candidates[1]] });
    expect(result.responses[persona.id][candidates[1]]).toBe(0);
    await expect(evaluateDiagnosticSimplexEvent(event, { [persona.id]: current }, { personaIndex: "fixture", inactiveChoices: [candidates[0]] })).rejects.toThrow("nonzero inactive mass");
  });
  it("splits a batch after two invalid persona responses and keeps all personas", async () => {
    const second = { id: "persona-b" } as RadarPersona;
    mocks.load.mockResolvedValue({ personas: [persona, second], priorMass: [] });
    mocks.hydrate.mockResolvedValue([persona, second]);
    mocks.call.mockImplementation(async ({ schema, user }) => {
      const people = JSON.parse(user).personnes;
      const ids = people.length > 1 ? ["unknown"] : people.map((p: { id: string }) => p.id);
      return { data: schema.parse({ responses: ids.map((personaId: string) => ({ personaId, sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: .25 })) }), diagnostics: { model: "fixture", outputText: "{}" } };
    });
    const result = await evaluateDiagnosticSimplexEvent(event, { [persona.id]: current, [second.id]: current }, { personaIndex: "fixture", batch: 2 });
    expect(mocks.call).toHaveBeenCalledTimes(4);
    expect(Object.keys(result.responses).sort()).toEqual([persona.id, second.id]);
    expect(result.diagnostics).toHaveLength(2);
  });

  it("preserves every choice, other mass and total under zero, full and partial transfers", () => {
    for (const fraction of [0, .001, .5, 1]) {
      for (const source of [...candidates, "abstention"]) for (const destination of [...candidates, "abstention"]) {
        const result = applySimplexTransfer(current, { sourceChoice: source, destinationChoice: destination, transferFraction: fraction });
        expect(result.other).toBe(current.other);
        expect(Object.values(result).every((v) => Number.isFinite(v) && v >= 0)).toBe(true);
        expect(Object.values(result).reduce((a, b) => a + b, 0)).toBeCloseTo(1, 12);
        if (fraction === 0 || source === destination || current[source] === 0) expect(result).toEqual(current);
      }
    }
    const result = applySimplexTransfer(current, { sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: .25 });
    expect(result[candidates[0]]).toBeCloseTo(.3);
    expect(result.abstention).toBeCloseTo(.5);
  });

  it("rejects out-of-range fractions, unmodeled choices and invalid input states", () => {
    for (const fraction of [-.01, 1.01, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(() => applySimplexTransfer(current, { sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: fraction })).toThrow();
    }
    expect(() => applySimplexTransfer(current, { sourceChoice: "other", destinationChoice: "abstention", transferFraction: .5 })).toThrow();
    expect(() => applySimplexTransfer(current, { sourceChoice: candidates[0], destinationChoice: "unknown", transferFraction: .5 })).toThrow();
    expect(() => applySimplexTransfer({ ...current, other: 1 }, { sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: .5 })).toThrow();
  });

  it("uses the same persona/event payload as matched stateful mode and constructs the no-event baseline", async () => {
    providerResponse(conditional);
    await evaluateCurrentStateEvent(event, { [persona.id]: current }, { personaIndex: "fixture", diagnosticMatchedPrompt: true });
    const matchedUser = mocks.call.mock.calls[0][0].user;
    mocks.call.mockImplementation(async ({ schema }) => ({ data: schema.parse({ responses: [
      { personaId: persona.id, sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: .25 },
    ] }), diagnostics: { model: "fixture", outputText: "{}" } }));
    const result = await evaluateDiagnosticSimplexEvent(event, { [persona.id]: current }, { personaIndex: "fixture" });
    expect(mocks.call.mock.calls[1][0].user).toBe(matchedUser);
    expect(result.baselines[persona.id]).toEqual(current);
    expect(result.responses[persona.id].abstention).toBeCloseTo(.5);
    expect(result.diagnosticPromptVariant).toBe("simplex_transfer_exploratory");
  });

  it("rejects malformed or duplicate provider transfers without returning a partial batch", async () => {
    for (const rows of [
      [{ personaId: persona.id, sourceChoice: "other", destinationChoice: "abstention", transferFraction: .5 }],
      [{ personaId: persona.id, sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: 1.1 }],
      [{ personaId: "unknown", sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: .1 }],
      [1, 2].map(() => ({ personaId: persona.id, sourceChoice: candidates[0], destinationChoice: "abstention", transferFraction: .1 })),
      [],
    ]) {
      mocks.call.mockImplementation(async ({ schema }) => ({ data: schema.parse({ responses: rows }), diagnostics: { model: "fixture", outputText: "{}" } }));
      await expect(evaluateDiagnosticSimplexEvent(event, { [persona.id]: current }, { personaIndex: "fixture" })).rejects.toThrow();
    }
  });
});
