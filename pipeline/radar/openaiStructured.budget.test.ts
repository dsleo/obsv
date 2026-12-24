import { afterEach, describe, expect, it, vi } from "vitest";
import { mkdirSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { z } from "zod";

const mocks = vi.hoisted(() => ({ parse: vi.fn(), options: vi.fn() }));
vi.mock("openai", () => ({ default: class {
  chat = { completions: { parse: mocks.parse } };
  constructor(options: unknown) { mocks.options(options); }
} }));
vi.mock("openai/helpers/zod", () => ({ zodResponseFormat: () => ({}) }));
vi.mock("./logging", () => ({ logLabRun: () => {} }));

const dirs: string[] = [];
afterEach(() => {
  for (const dir of dirs.splice(0)) rmSync(dir, { recursive: true, force: true });
  vi.unstubAllEnvs(); vi.resetModules(); mocks.parse.mockReset(); mocks.options.mockReset();
});

describe("provider attempt budget", () => {
  it("counts every retry and stops before dispatch when the shared budget is exhausted", async () => {
    const dir = mkdtempSync(join(tmpdir(), "obsv-budget-")); dirs.push(dir);
    const log = join(dir, "attempts.jsonl");
    vi.stubEnv("OPENAI_API_KEY", "fixture");
    vi.stubEnv("OBSV_PROVIDER_ATTEMPT_LIMIT", "2");
    vi.stubEnv("OBSV_PROVIDER_AUDIT_PATH", log);
    mocks.parse.mockRejectedValue(new Error("fixture failure"));
    const { callStructuredModel } = await import("./openaiStructured");
    await expect(callStructuredModel({ schema: z.object({}), schemaName: "fixture", system: "system", user: "user", stageName: "fixture" })).rejects.toThrow("budget exhausted");
    expect(mocks.parse).toHaveBeenCalledTimes(2);
    expect(mocks.options).toHaveBeenCalledWith(expect.objectContaining({ maxRetries: 0 }));
    const events = readFileSync(log, "utf8").trim().split("\n").map((line) => JSON.parse(line));
    expect(events.map((event) => event.type)).toEqual(["attempt_started", "attempt_failed", "attempt_started", "attempt_failed", "budget_exhausted"]);
    expect(events.filter((event) => event.type === "attempt_started").map((event) => event.requestAttempt)).toEqual([1, 2]);
    await expect(callStructuredModel({ schema: z.object({}), schemaName: "fixture", system: "system", user: "user", stageName: "fixture" })).rejects.toThrow("budget exhausted");
    expect(mocks.parse).toHaveBeenCalledTimes(2);
  });

  it("shares the attempt limit across concurrent calls", async () => {
    const dir = mkdtempSync(join(tmpdir(), "obsv-budget-")); dirs.push(dir);
    const log = join(dir, "attempts.jsonl");
    vi.stubEnv("OPENAI_API_KEY", "fixture"); vi.stubEnv("OBSV_PROVIDER_ATTEMPT_LIMIT", "1");
    vi.stubEnv("OBSV_PROVIDER_AUDIT_PATH", log);
    mocks.parse.mockResolvedValue({ id: "response", model: "snapshot", choices: [{ message: { parsed: {}, content: "{}" } }], usage: { prompt_tokens: 1, completion_tokens: 1, total_tokens: 2 } });
    const { callStructuredModel } = await import("./openaiStructured");
    const input = { schema: z.object({}), schemaName: "fixture", system: "system", user: "user", stageName: "fixture" };
    const results = await Promise.allSettled([callStructuredModel(input), callStructuredModel(input)]);
    expect(results.map((result) => result.status).sort()).toEqual(["fulfilled", "rejected"]);
    expect(mocks.parse).toHaveBeenCalledTimes(1);
    const events = readFileSync(log, "utf8").trim().split("\n").map((line) => JSON.parse(line));
    expect(events.filter((event) => event.type === "attempt_started")).toHaveLength(1);
    expect(events.find((event) => event.type === "attempt_succeeded").resolvedModel).toBe("snapshot");
    expect(events.find((event) => event.type === "attempt_started").requestSha256).toHaveLength(64);
  });

  it("fails closed before dispatch if the audit cannot be written", async () => {
    const dir = mkdtempSync(join(tmpdir(), "obsv-budget-")); dirs.push(dir);
    vi.stubEnv("OPENAI_API_KEY", "fixture"); vi.stubEnv("OBSV_PROVIDER_ATTEMPT_LIMIT", "1");
    vi.stubEnv("OBSV_PROVIDER_AUDIT_PATH", join(dir, "missing", "log"));
    const { callStructuredModel } = await import("./openaiStructured");
    await expect(callStructuredModel({ schema: z.object({}), schemaName: "fixture", system: "system", user: "user", stageName: "fixture" })).rejects.toThrow("audit write failed");
    expect(mocks.parse).not.toHaveBeenCalled();
    mkdirSync(join(dir, "missing"));
    await expect(callStructuredModel({ schema: z.object({}), schemaName: "fixture", system: "system", user: "user", stageName: "fixture" })).rejects.toThrow("audit write failed");
    expect(mocks.parse).not.toHaveBeenCalled();
  });
});
