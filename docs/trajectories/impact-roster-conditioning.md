# Impact conditioning after roster changes

**Historical experiment, not the current runtime.** The v3 projection below was removed from the current v4 runner because it changed precomputed effects and contradicted the strict aggregate-impact contract. The function remains available for isolated research tests but the coupled runner rejects projection callbacks. Prior v3 path results remain historical, not evidence that v4 has complete impact coverage.

The former 2027 v3 policy conditioned the paired synthetic control and event distributions on the currently active represented choices. It then subtracted the conditioned control from the conditioned event.

The unmodeled `other` share stays fixed. The downstream represented-population scaling is applied once. If the proposed update exceeds a current share's available mass or its upper bound, the entire delta is reduced by a common factor. This preserves total share and the direction of the conditioned delta. An update with no represented mass in either arm is rejected.

The projection is a scenario assumption for a changed roster. It does not estimate how voters actually redistribute after a withdrawal. Structural transfers remain handled separately.

Each applied impact records the source delta, projected delta and the projection metadata, including excluded choices, retained arm mass and feasibility scale. Raw and constrained source libraries remain unchanged.

The raw and monotonic v2 libraries passed 20 posterior paths each, using seeds 2027 through 2046. Each run selected 645 impacts, handled 47 structural events and reported zero unavailable impacts. No selected impact required feasibility scaling in these runs. All 238 trajectory tests passed. Analytical release readiness remains false.
