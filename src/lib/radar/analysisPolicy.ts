export const PINNED_ANALYSIS_MODEL = "gpt-6-luna";
// Existing published analyses remain readable while new analyses use the pinned model.
export const SUPPORTED_ANALYSIS_MODELS = [PINNED_ANALYSIS_MODEL, "gpt-4.1-mini-2025-04-14"] as const;
export const PUBLIC_ANALYSIS_METHOD = "radar-probabilistic-v2";
export const isProductionReviewer = (name: string | undefined) =>
  Boolean(name?.trim() && !/debug|bulk.approval|test.fixture|demo|automatic/i.test(name));
