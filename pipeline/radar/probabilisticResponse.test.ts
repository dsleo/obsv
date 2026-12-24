import { describe, expect, it } from "vitest";
import { pollCandidates } from "../../src/data/chartData";
import type { RadarPersona } from "../../src/lib/radar/ontology";
import { restoreOtherMass, stateForObsv, validateCurrentStates, type CurrentStateMap } from "./probabilisticResponse";

const roster = ["persona-a", "persona-b"].map((id) => ({ id }) as RadarPersona);
const candidateKeys = [...pollCandidates.map(({ id }) => id), "abstention", "other"];
const state = (winner: string): Record<string, number> => Object.fromEntries(candidateKeys.map((key) => [key, key === winner ? 1 : 0]));

describe("OBSV current-state paired baselines", () => {
  it("accepts one exact simplex state per selected persona and returns it unchanged", () => {
    const supplied: CurrentStateMap = { "persona-a": state(candidateKeys[0]), "persona-b": state("abstention") };
    expect(validateCurrentStates(supplied, roster)).toBe(supplied);
  });

  it("rejects missing, extra, or duplicate persona IDs", () => {
    expect(() => validateCurrentStates({ "persona-a": state(candidateKeys[0]) }, roster)).toThrow("exactly one entry");
    expect(() => validateCurrentStates({ "persona-a": state(candidateKeys[0]), "persona-b": state(candidateKeys[0]), other: state(candidateKeys[0]) }, roster)).toThrow("exactly one entry");
    expect(() => validateCurrentStates({ "persona-a": state(candidateKeys[0]), "persona-b": state(candidateKeys[0]) }, [roster[0], roster[0]])).toThrow("duplicate IDs");
  });

  it("rejects candidate-roster mismatches and invalid or non-simplex shares", () => {
    const missingChoice = { ...state(candidateKeys[0]) };
    delete missingChoice[candidateKeys[0]];
    const extraChoice = { ...state(candidateKeys[0]), phantom: 0 };
    expect(() => validateCurrentStates({ "persona-a": missingChoice, "persona-b": state(candidateKeys[0]) }, roster)).toThrow("exactly the candidate roster");
    expect(() => validateCurrentStates({ "persona-a": extraChoice, "persona-b": state(candidateKeys[0]) }, roster)).toThrow("exactly the candidate roster");
    expect(() => validateCurrentStates({ "persona-a": { ...state(candidateKeys[0]), [candidateKeys[0]]: -0.1 }, "persona-b": state(candidateKeys[0]) }, roster)).toThrow("invalid share");
    expect(() => validateCurrentStates({ "persona-a": { ...state(candidateKeys[0]), [candidateKeys[0]]: Number.NaN }, "persona-b": state(candidateKeys[0]) }, roster)).toThrow("invalid share");
    expect(() => validateCurrentStates({ "persona-a": { ...state(candidateKeys[0]), [candidateKeys[0]]: 0.9 }, "persona-b": state(candidateKeys[0]) }, roster)).toThrow("must sum to 1");
  });

  it("keeps unmodeled other mass fixed around the OBSV represented-choice response", () => {
    const current = Object.fromEntries(candidateKeys.map((key) => [key, key === candidateKeys[0] ? .4 : key === "other" ? .2 : key === "abstention" ? .4 : 0]));
    const conditionalEvent = Object.fromEntries(candidateKeys.filter((key) => key !== "other").map((key) => [key, key === candidateKeys[1] ? 1 : 0]));
    expect(stateForObsv(current)[candidateKeys[0]]).toBe(.5);
    const restored = restoreOtherMass(current, conditionalEvent);
    expect(restored[candidateKeys[1]]).toBe(.8);
    expect(restored.other).toBe(.2);
    expect(Object.values(restored).reduce((sum, value) => sum + value, 0)).toBeCloseTo(1);
    expect(() => stateForObsv({ ...current, other: 1 })).toThrow("represented candidate and abstention mass above zero");
    expect(() => restoreOtherMass(current, { ...conditionalEvent, [candidateKeys[0]]: .5 })).toThrow("must sum to 1");
  });
});
