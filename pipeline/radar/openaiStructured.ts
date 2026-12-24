
import OpenAI from "openai";
import { createHash } from "node:crypto";
import { appendFileSync } from "node:fs";
import { zodResponseFormat } from "openai/helpers/zod";
import type { ZodType } from "zod";
import { logLabRun } from "./logging";
import { normalizeTokenUsage, type TokenUsage } from "./tokenAccounting";

type StructuredCallParams<T> = {
  schema: ZodType<T>;
  schemaName: string;
  system: string;
  user: string;
  stageName: string;
  maxRetries?: number;
  runId?: string;
  traceLabel?: string;
};

export type StructuredCallResult<T> = {
  data: T;
  diagnostics: {
    name: string;
    model: string;
    resolvedModel?: string;
    responseId?: string;
    outputText: string;
    inputTokens: number;
    outputTokens: number;
    totalTokens: number;
    tokenUsageEstimated: boolean;
  };
  tokenUsage: TokenUsage;
};

let cachedClient: OpenAI | null = null;

// A process-wide budget is shared by concurrent batches and all bridge calls.
// This is configured by the parent before launch, not by an individual request.
const rawAttemptLimit = process.env.OBSV_PROVIDER_ATTEMPT_LIMIT;
const auditPath = process.env.OBSV_PROVIDER_AUDIT_PATH;
const attemptLimit = rawAttemptLimit === undefined ? undefined : Number(rawAttemptLimit);
if (rawAttemptLimit !== undefined && (!Number.isSafeInteger(attemptLimit) || attemptLimit! < 1 || !auditPath)) {
  throw new Error("Invalid OBSV provider budget or audit path");
}
let providerAttempts = 0;
let auditFailed = false;
class ProviderAuditError extends Error {}
function auditAttempt(event: Record<string, unknown>) {
  if (attemptLimit !== undefined) {
    if (auditFailed) throw new ProviderAuditError("Provider audit write failed; further requests are blocked");
    try { appendFileSync(auditPath!, JSON.stringify(event) + "\n", { mode: 0o600 }); }
    catch { auditFailed = true; throw new ProviderAuditError("Provider audit write failed; further requests are blocked"); }
  }
}
const digest = (text: string) => createHash("sha256").update(text).digest("hex");


export function responseSchemaName(value: string) {
  const normalized = value
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "_")
    .replace(/^[_-]+|[_-]+$/g, "")
    .slice(0, 64);
  return normalized || "structured_output";
}

function getClient() {
  if (!process.env.OPENAI_API_KEY) {
    throw new Error("OPENAI_API_KEY is missing. Add it to .env.local before running the real lab pipeline.");
  }

  // Disable SDK-level retries: each network attempt must pass through our loop.
  cachedClient ??= new OpenAI({ apiKey: process.env.OPENAI_API_KEY, maxRetries: 0 });
  return cachedClient;
}

// Dated snapshot: the analysis artifacts record it, and check-analyses rejects other models.
export { PINNED_ANALYSIS_MODEL as PINNED_MODEL } from "../../src/lib/radar/analysisPolicy";
import { PINNED_ANALYSIS_MODEL as PINNED_MODEL } from "../../src/lib/radar/analysisPolicy";

/** Snapshots the API actually served (the alias may move): scripts write these into their outputs. */
export const resolvedModels = new Set<string>();

function getModel() {
  return process.env.OPENAI_MODEL || PINNED_MODEL;
}

function extractOutputText(messageContent: unknown) {
  if (typeof messageContent === "string") {
    return messageContent;
  }

  if (Array.isArray(messageContent)) {
    return messageContent
      .map((item) => {
        if (typeof item === "string") {
          return item;
        }
        if (item && typeof item === "object" && "text" in item && typeof item.text === "string") {
          return item.text;
        }
        return "";
      })
      .join("\n")
      .trim();
  }

  return "";
}

export async function callStructuredModel<T>({
  schema,
  schemaName,
  system,
  user,
  stageName,
  maxRetries = 2,
  runId,
  traceLabel,
}: StructuredCallParams<T>): Promise<StructuredCallResult<T>> {
  const client = getClient();
  const model = getModel();
  const responseFormatName = responseSchemaName(schemaName);
  let lastError: unknown;

  for (let attempt = 0; attempt <= maxRetries; attempt += 1) {
    if (attemptLimit !== undefined && providerAttempts >= attemptLimit) {
      auditAttempt({ type: "budget_exhausted", attempted: providerAttempts, limit: attemptLimit, stage: stageName });
      throw new Error("OBSV provider attempt budget exhausted");
    }
    const requestAttempt = ++providerAttempts;
    // Record before dispatch; an audit write failure prevents the network call.
    auditAttempt({ type: "attempt_started", requestAttempt, stage: stageName, model,
      promptSha256: digest(system), requestSha256: digest(JSON.stringify({ system, user })),
      attempt: attempt + 1, startedAt: new Date().toISOString() });
    try {
      logLabRun(runId ?? "model", "llm-request-start", {
        stage: stageName,
        label: traceLabel,
        model,
        attempt: attempt + 1,
        maxAttempts: maxRetries + 1,
      });

      const completion = await client.chat.completions.parse({
        model,
        ...(model.startsWith("gpt-6") ? { reasoning_effort: "none" as const } : {}),
        messages: [
          { role: "system", content: system },
          { role: "user", content: user },
        ],
        response_format: zodResponseFormat(schema, responseFormatName),
      });

      const message = completion.choices[0]?.message;
      if (!message?.parsed) {
        throw new Error(`${stageName} returned no structured payload.`);
      }

      auditAttempt({ type: "attempt_succeeded", requestAttempt, resolvedModel: completion.model,
        responseId: completion.id, usage: completion.usage, finishedAt: new Date().toISOString() });
      if (completion.model) resolvedModels.add(completion.model);
      const tokenUsage = normalizeTokenUsage(completion.usage, system, user, extractOutputText(message.content) || JSON.stringify(message.parsed));

      logLabRun(runId ?? "model", "llm-request-complete", {
        stage: stageName,
        label: traceLabel,
        model,
        responseId: completion.id,
        attempt: attempt + 1,
        inputTokens: tokenUsage.inputTokens,
        outputTokens: tokenUsage.outputTokens,
        totalTokens: tokenUsage.totalTokens,
        tokenUsageEstimated: tokenUsage.estimated,
      });

      return {
        data: message.parsed,
        tokenUsage,
        diagnostics: {
          name: stageName,
          model,
          resolvedModel: completion.model,
          responseId: completion.id,
          outputText: extractOutputText(message.content) || JSON.stringify(message.parsed),
          inputTokens: tokenUsage.inputTokens,
          outputTokens: tokenUsage.outputTokens,
          totalTokens: tokenUsage.totalTokens,
          tokenUsageEstimated: tokenUsage.estimated,
        },
      };
    } catch (error) {
      if (error instanceof ProviderAuditError) throw error;
      auditAttempt({ type: "attempt_failed", requestAttempt, errorType: error instanceof Error ? error.name : "unknown",
        finishedAt: new Date().toISOString() });
      lastError = error;
      logLabRun(runId ?? "model", "llm-request-failed", {
        stage: stageName,
        label: traceLabel,
        model,
        attempt: attempt + 1,
        error: error instanceof Error ? error.message : String(error),
      });
    }
  }

  logLabRun(runId ?? "model", "llm-request-aborted", {
    stage: stageName,
    label: traceLabel,
    model,
    attempts: maxRetries + 1,
  });
  throw lastError instanceof Error ? lastError : new Error(`${stageName} failed after retries.`);
}
