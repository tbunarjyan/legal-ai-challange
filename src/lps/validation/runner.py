"""Running a template's invariants against a rendered document."""

from __future__ import annotations

from lps.schemas import CaseFacts, CheckResult, RenderedDoc, Template, ValidationReport
from lps.validation.registry import CHECKS, CheckContext


def run_checks(template: Template, facts: CaseFacts, rendered: RenderedDoc) -> ValidationReport:
    ctx = CheckContext(template=template, facts=facts, rendered=rendered)
    results: list[CheckResult] = []

    for invariant in template.invariants:
        check = CHECKS.get(invariant.check)
        if check is None:
            # An invariant naming a check that does not exist is a template bug,
            # and silently skipping it would hide the fact that nothing verified
            # this property.
            results.append(
                CheckResult(
                    check=invariant.check,
                    invariant_id=invariant.id,
                    passed=False,
                    severity="blocker",
                    message=f"Unknown check '{invariant.check}' referenced by invariant '{invariant.id}'.",
                )
            )
            continue
        passed, message, *attributed = check(ctx, invariant.params)
        results.append(
            CheckResult(
                check=invariant.check,
                invariant_id=invariant.id,
                passed=passed,
                severity=invariant.severity,
                message=message,
                elements=attributed[0] if attributed else [],
            )
        )

    return ValidationReport(results=results)
