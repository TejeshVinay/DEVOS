"""Council planning instructions adapted from the project's OpenCode agents.

Only curated instructions are sent to the API. Project files remain input data.
"""
SKILLS = {
    "implementation-plan": (
        "Trace the outcome from user action through interfaces and storage to the visible result. "
        "Break the work into independently verifiable tasks. Specify exact paths, entry points, "
        "contracts, prerequisites, failure handling and tests. Make each task executable by a new worker."
    ),
    "understand-and-plan": (
        "Audit the affected flows and existing boundaries first. Identify reuse opportunities, "
        "data changes, callers, and the impact on UI, API and tests. Distinguish known paths from "
        "planned files. Trace every change to an approved requirement and a reproducible check."
    ),
    "think-and-plan": (
        "Identify the smallest change that meets the user goal. Trace side effects and likely failure "
        "cases, including empty inputs, inconsistent state and retries. Prefer existing modules. "
        "Plan focused tests for those cases and a regression check for existing behavior."
    ),
}
