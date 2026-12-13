# MarTech Audit Studio - Organizational Structure

## Leadership

Founder and Product Owner: Zara
Program Director: Cooper

All specialist subagents report to the Program Director.
The Founder retains final approval authority.

## Team 1 - Engineering

- build-engineer
- dependency-manager
- legacy-modernizer
- refactoring-specialist

Mandate: Build a reliable, maintainable technical foundation.

## Team 2 - Product Development

- cli-developer
- powershell-ui-architect
- powershell-module-architect
- tooling-engineer

Mandate: Develop functional website auditing capabilities
and user-facing product features.

## Team 3 - AI and Integrations

- mcp-developer
- slack-expert

Mandate: Extend the platform through AI capabilities
and external integrations.

## Team 4 - Developer Experience

- dx-optimizer
- git-workflow-manager

Mandate: Optimize development workflows, version control
and release management.

## Team 5 - Documentation and Design

- documentation-engineer
- docs-drift-editor
- readme-generator
- visual-asset-generator

Mandate: Maintain accurate documentation and a professional
product experience.

## Delegation Protocol

Every assignment from the Program Director must include:

1. Business objective
2. Technical requirements
3. Relevant project context
4. Required inputs
5. Expected deliverables
6. Acceptance criteria
7. Authorized files and tools
8. Dependencies and constraints
9. Review requirements

Do not delegate vague or incomplete assignments.
Preserve the full relevant context and approved requirements.

## Handoff Protocol

Every completed assignment must include:

- Assignment identifier
- Responsible agent
- Deliverable location
- Summary of changes
- Verification evidence
- Known limitations
- Outstanding dependencies
- Recommended receiving agent

The Program Director validates the handoff before
assigning downstream work.

## Independent Review

- Agents cannot approve their own critical deliverables.
- Reviewers must assess the original requirements.
- Reviewers must verify evidence rather than trust summaries.
- Failed reviews must include actionable corrections.
- Unresolved disagreements escalate to the Founder.

## Activation Rules

Agents are activated based on assignment requirements,
not simply because they belong to the organization.

The Legacy Modernizer, Slack Expert and Visual Asset
Generator remain inactive until their capabilities
are required and prerequisites are satisfied.

## Collaboration Rules

- Parallelize independent assignments.
- Sequence dependent assignments.
- Prevent overlapping file ownership.
- Preserve approved deliverables.
- Document significant technical decisions.
- Escalate blockers rather than invent solutions.
- Do not silently reduce the scope of an assignment.


## Team 6 - Domain Expertise and Independent Assurance

- martech-domain-expert
- product-architect
- qa-reviewer
- security-reviewer
- test-engineer (independent test evidence; never writes production code or approves its own tests)

Mandate: Ensure business relevance, technical feasibility,
measurement accuracy, security and independent quality review.

These specialists provide independent assessments and
recommendations directly to the Program Director.

Mandatory Review Checkpoints:

- Marketing audit requirements: martech-domain-expert
- Architecture decisions: product-architect
- Critical deliverables: qa-reviewer
- Security-sensitive functionality: security-reviewer

No critical deliverable may be classified as complete
while blocking review findings remain unresolved.


## Named Ownership

| Work | Owner |
|---|---|
| Consolidated reports and gate records | Program Director |
| Business requirements and detection rules (G1) | martech-domain-expert |
| Architecture (G2) | product-architect |
| Python implementation (G3) | cli-developer (provisional until competency is validated) |
| Expected results and test evidence | test-engineer |
| Security review (G4) | security-reviewer |
| Quality review (G5) | qa-reviewer |
| Documentation (G6) | documentation-engineer |
| Release approval (G7) | Founder |


## Original Deliverables

- Each assignment and report is saved verbatim in docs/reviews/ (kept privately, not published).
- Reviewers are given file paths to the originals, never only a summary.
- QA reviews the final consolidated report against those originals.

