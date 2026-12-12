"""Evidence validation. Trusted verifier supplies observations, never an agent claim."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Evidence:
    criterion: str
    candidate: str
    environment: str
    verdict: str
    source: str


def require_evidence(criteria, evidence, candidate, environment):
    if not criteria or len(set(criteria)) != len(criteria):
        raise ValueError('Explicit unique acceptance criteria required')
    rows = list(evidence)
    if len({row.criterion for row in rows}) != len(rows):
        raise ValueError('Duplicate criterion evidence')
    by_id = {row.criterion:row for row in rows}
    for criterion in criteria:
        row = by_id.get(criterion)
        if (row is None or row.candidate != candidate or row.environment != environment
                or row.verdict != 'PASS' or not row.source):
            raise ValueError('Missing, failed, unknown or stale evidence: '+criterion)
    return rows
