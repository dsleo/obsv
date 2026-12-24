"""Conservative release-readiness checklist for campaign opinion claims.

This inventory cannot authenticate external evidence or authorize release. The
owner must establish an independent review and a versioned decision contract
before the gate can be opened in code.
"""

REQUIREMENTS = {
    "registered_voter_population": "Document population coverage, panel weights, selection and weight diagnostics against defensible registered-voter margins.",
    "baseline_and_turnout": "Validate a denominator-compatible baseline and turnout/nonresponse assumptions.",
    "event_reach": "Validate event-level exposure or a reach model against independent audience measurements.",
    "response_validation": "Evaluate frozen responses against held-out exposed voters and simple baselines.",
    "held_out_poll_prediction": "Score prospectively frozen compatible poll pairs with an uncertainty and aggregation protocol.",
    "provider_operations": "Audit a bounded credentialed stateful bridge, cache and fallback pilot.",
    "structural_and_uncertainty": "Assess roster transfers, other-share behavior and predictive uncertainty.",
    "independent_release_decision": "Define thresholds and obtain an authenticated decision for the specific intended use and frozen version.",
}


def current_release_gate():
    return {
        "schemaVersion": 1,
        "status": "closed_evidence_and_decision_required",
        "releaseReady": False,
        "claim": "campaign-ready opinion estimate",
        "requirements": [{"id": key, "status": "not_established", "remediation": value}
                         for key, value in REQUIREMENTS.items()],
        "decisionBoundary": "This checklist is not an evidence verifier or release authorization; no submitted flags can open the gate.",
    }
