# Quality Gates

All major deliverables must pass applicable quality gates.

| Gate | Owner | Requirement |
|---|---|---|
| G1 | martech-domain-expert | Validated business requirements |
| G2 | product-architect | Approved architecture |
| G3 | Assigned developer | Implementation and test evidence |
| G4 | security-reviewer | No unresolved blocking security findings |
| G5 | qa-reviewer | Verified acceptance criteria |
| G6 | documentation-engineer | Accurate documentation |
| G7 | Founder | Release approval |

## Gate Status

- NOT STARTED
- IN PROGRESS
- PASS
- CONDITIONAL PASS
- FAIL
- NOT APPLICABLE

## Rules

- Conditional passes do not authorize release.
- Failed gates block dependent activities.
- Every pass requires supporting evidence.
- Skipped gates require documented justification.
- Critical findings must be resolved before release.
- Reviewers must remain independent.
- Only the Founder authorizes publication or deployment.
- Untested functionality must be labeled as unverified.
- G1 and G2 require a full PASS before any product implementation. A Conditional Pass does not unblock it.
- Current status, owner, version, evidence and revision count are recorded in docs/quality-gate-status.md (kept privately, not published).
- test-engineer supplies raw execution evidence for G4 and G5 once its command execution is approved; until then G4 and G5 cannot pass. Reviewers do not accept summaries of test results.
- After two revision cycles without a PASS, escalate to the Founder.

