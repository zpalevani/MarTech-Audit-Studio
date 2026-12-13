# MarTech Audit Studio - Product Requirements

## Product Vision

Transform traditional marketing technology consulting
audits into standardized, scalable advisory products.

## Scope correction for V2 (2026-12-12, Founder)

This section takes precedence over the text below where they differ.

- The product is a public-facing marketing technology intelligence and measurement
  assessment tool. It reads only what an ordinary visit to a public page shows.
- It is not a penetration testing tool, a vulnerability scanner or a full review of
  an analytics implementation.
- It respects robots.txt and stops when access is refused or restricted. It does not
  bypass logins, CAPTCHAs, paywalls or bot protection.
- It no longer asks the user to declare ownership or permission. It does not claim
  that analyzing a given website is permitted.
- Live analysis runs only on the user's own computer, at no infrastructure cost.

## Target Customers

- Enterprise marketing operations teams
- Digital marketing consultancies
- Digital analytics teams
- Marketing technology service providers

## Core User Journey

1. User provides an authorized website URL.
2. Application validates the URL and scanning permissions.
3. Application inspects observable marketing technologies.
4. Application collects supporting evidence.
5. Application classifies observations and potential issues.
6. Application generates a prioritized audit report.
7. User reviews recommended remediation actions.

## V1 - Minimum Viable Product

### Functional Requirements

FR-01: Accept and validate a website URL.
FR-02: Detect observable GA4 implementations.
FR-03: Detect observable Google Tag Manager implementations.
FR-04: Detect common advertising pixels.
FR-05: Identify observable consent management signals.
FR-06: Identify potential duplicate tag indicators.
FR-07: Generate a marketing technology inventory.
FR-08: Generate evidence-based audit findings.
FR-09: Classify findings by severity and confidence.
FR-10: Provide actionable remediation recommendations.
FR-11: Export a human-readable HTML report.
FR-12: Export structured JSON audit results.
FR-13: Provide a command-line interface.
FR-14: Handle invalid URLs and scanning failures gracefully.

## Audit Finding Structure

Every finding must contain:

- Unique finding identifier
- Audit category
- Finding title
- Observed evidence
- Detection method
- Severity
- Confidence
- Potential business impact
- Recommended remediation
- Validation requirements
- Known limitations

## Severity Classification

- Critical
- High
- Medium
- Low
- Informational

## Confidence Classification

- High
- Medium
- Low
- Unable to verify

Severity and confidence must be evaluated separately.

## Non-Functional Requirements

- Run locally on Windows.
- Use no additional paid APIs or services.
- Produce reproducible results on controlled test fixtures.
- Maintain clear separation between detection and reporting.
- Protect credentials and sensitive information.
- Prevent unauthorized network access.
- Validate redirect destinations.
- Restrict access to private and internal network addresses.
- Include documented installation and usage instructions.
- Use synthetic test websites before authorized external scans.

## Explicitly Out of Scope for V1

- Legal compliance certification
- GA4 account-level configuration validation
- GTM account-level configuration validation
- Confirming missing business conversion events
- Authenticated website auditing
- Automated remediation
- External deployment
- Paid integrations
- Slack integration
- MCP integration
- Multi-client management
- Graphical desktop interface

## V2 - Professional

- Graphical user interface
- Multi-page website auditing
- Marketing script performance analysis
- Slack notifications
- MCP-powered audit interaction
- Enhanced visual reporting

## V3 - Enterprise

- Authorized GA4 and GTM account integrations
- Historical audit comparisons
- Multi-client management
- Scheduled monitoring
- White-label reporting
- Enterprise access controls
- Productized advisory service delivery

## MVP Acceptance Criteria

- All approved functional requirements are implemented.
- Detection logic passes controlled fixture tests.
- Security safeguards pass applicable tests.
- Audit reports contain traceable supporting evidence.
- Potential issues are not presented as confirmed defects.
- Failed scans are reported transparently.
- Installation instructions are reproducible.
- No blocking QA or security findings remain.
- Founder approves the release.

## Development Constraints

The Program Director must obtain independent domain,
architecture, security and quality reviews.

Technology selection must be justified rather than assumed.

The team must not begin implementation before the
Founder approves the reviewed product requirements.

