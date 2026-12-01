"""Behavioural verification (docs/architecture.md, sections 5 and 6).

Expected results come only from imported evidence: recorded legacy responses,
the legacy contract, and invariants derived from those two. The adapter never
supplies an expectation, and nothing here can record adapter output as one.
"""

FORMULA_VERSION = "3"
WEIGHTS = {"replay_offline": 0.30, "integration": 0.30, "contract": 0.20, "property": 0.20}
STATEMENT = "Tested behavioural compatibility. Not a guarantee of equivalence."
