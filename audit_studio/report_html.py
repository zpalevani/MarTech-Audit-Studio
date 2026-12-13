"""Draw the report as one self-contained HTML page. Auto-escaping is always on."""

from jinja2 import Environment

TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MarTech audit report{% if report.synthetic %} (synthetic data){% else %}: {{ report.run.requested_url }}{% endif %}</title>
<style>
  /* The website adds #theme-light or #theme-dark to the link; no script is needed here. */
  :root { color-scheme: light dark; }
  :root:has(#theme-light:target) { color-scheme: light; }
  :root:has(#theme-dark:target) { color-scheme: dark; }
  body { font-family: Segoe UI, Arial, sans-serif; line-height: 1.45; margin: 1rem auto; width: 95%;
    background: light-dark(#ffffff, #101113); color: light-dark(#17181a, #e8e9ec); }
  h1 { font-size: 1.5rem; margin: 0.5rem 0; }
  h2 { font-size: 1.2rem; margin: 1.2rem 0 0.4rem; }
  h3 { font-size: 1rem; }
  table { border-collapse: collapse; width: 100%; }
  th, td { border: 1px solid light-dark(#bbbbbb, #34363d); padding: 0.25rem 0.5rem; text-align: left; vertical-align: top; overflow-wrap: break-word; }
  /* A wide table scrolls on a phone instead of splitting words letter by letter. */
  @media screen and (max-width: 64rem) { table { display: block; overflow-x: auto; } }
  @media print { :root:root { color-scheme: light; } body { font-size: 10pt; width: auto; margin: 0; } }
  .notice { background: light-dark(#fff3cd, #33290e); border: 2px solid #b38600; padding: 0.5rem 0.8rem; font-weight: bold; }
  article { border: 1px solid light-dark(#bbbbbb, #34363d); margin: 0.6rem 0; padding: 0 1rem 0.8rem; }
  dt { font-weight: bold; margin-top: 0.5rem; }
  summary { cursor: pointer; margin: 0.5rem 0; }
  @media print { details::details-content { content-visibility: visible; display: block; } }
  /* Printed pages after the first need the label too. */
  @page { margin: 14mm; @top-center { content: "{% if report.synthetic %}SYNTHETIC DATA - not about any real website{% else %}One-visit observation - verify before acting{% endif %}"; } }
</style>
</head>
<body>
<span id="theme-light"></span><span id="theme-dark"></span>
<h1>MarTech audit report</h1>
<p class="notice">{{ report.data_notice }}</p>

<h2>Coverage and limitations</h2>
<p>Scan status: <strong>{{ report.coverage.scan_status | capitalize }}</strong>
{% if report.coverage.reason_descriptions %}because {{ report.coverage.reason_descriptions | join("; ") }}{% endif %}</p>
<p>Page requested: {{ report.run.requested_url }}<br>
Page reached: {{ report.run.final_url }}<br>
Hosts the user declared they may scan: {{ report.run.user_declared_hosts | join(", ") }}<br>
Scan time: {{ report.run.scan_time_text }}. Nothing on the page was clicked.</p>
<ul>
{% for limit in report.coverage.key_limitations %}<li>{{ limit }}</li>
{% endfor %}</ul>
<details>
<summary>All limitations, including each assumed detection pattern</summary>
<ul>
{% for limit in report.coverage.limitations %}<li>{{ limit }}</li>
{% endfor %}</ul>
</details>
{% if report.coverage.blocked_requests is none %}<p>Blocked requests: not checked. The page could not be audited, so its requests were not analyzed.</p>
{% elif report.coverage.blocked_requests %}<details>
<summary>Blocked requests ({{ report.coverage.blocked_requests | length }})</summary>
<table>
<tr><th>Request</th><th>Method</th><th>Host</th><th>Path</th><th>Type</th></tr>
{% for item in report.coverage.blocked_requests %}<tr><td>{{ item.reference[1:] }}</td><td>{{ item.method }}</td><td>{{ item.host }}</td><td>{{ item.path }}</td><td>{{ item.resource_type }}</td></tr>
{% endfor %}</table>
</details>
{% else %}<p>No blocked requests were recorded.</p>{% endif %}

<h2>Results at a glance</h2>
<p><strong>{{ report.summary.headline }}</strong></p>
{% if report.summary.issues %}<ul>
{% for issue in report.summary.issues %}<li>{{ issue }}</li>
{% endfor %}</ul>{% endif %}
{% for line in report.summary.platforms %}<div>{{ line }}</div>
{% endfor %}

{% if advisory %}<h2>Recommended actions, in order</h2>
{% if advisory.actions.statement %}<p>{{ advisory.actions.statement }}</p>{% endif %}
<ol>
{% for action in advisory.actions["items"] %}<li><strong>{{ action.priority }}: {{ action.title }}</strong><br>{{ action.step }}{% if action.then %}<br>{{ action.then }}{% endif %}</li>
{% endfor %}</ol>{% endif %}

<h2>Inventory</h2>
<table>
<tr><th>Platform</th><th>Public ID</th><th>State</th><th>Events</th><th>Evidence</th><th>What this means</th></tr>
{% for row in report.inventory %}<tr><td>{{ row.platform }}</td><td>{{ row.public_id or "not visible" }}</td><td>{{ row.state }}</td><td>{{ row.events | join(", ") }}</td><td>{% for ref in row.evidence %}{{ report.evidence_labels.get(ref, ref) }}{% if not loop.last %}; {% endif %}{% endfor %}</td><td>{{ row.coverage }}</td></tr>
{% endfor %}</table>

{% if report.third_party_hosts is defined %}<h2>Other hosts the page tried to reach</h2>
{% if report.third_party_hosts %}<table>
<tr><th>Host</th><th>Loaded</th><th>Blocked</th><th>Failed</th></tr>
{% for item in report.third_party_hosts %}<tr><td>{{ item.host }}</td><td>{{ item.loaded }}</td><td>{{ item.blocked }}</td><td>{{ item.failed }}</td></tr>
{% endfor %}</table>{% else %}<p>None were recorded.</p>{% endif %}{% endif %}

<h2>Consent signals</h2>
<p>A record of what was seen. It says nothing about legal compliance.</p>
<ul>
{% if report.consent.gtag_commands is none %}<li>Google consent commands: Not checked</li>
{% elif not report.consent.gtag_commands %}<li>Google consent commands: none seen</li>
{% else %}{% for item in report.consent.gtag_commands %}<li>Google consent command "{{ item.command }}": {% for name, value in item["values"].items() %}{{ name }} {{ value }}{% if not loop.last %}, {% endif %}{% endfor %}</li>
{% endfor %}{% endif %}
{% for name in ["gcs", "gcd"] %}<li>Google consent code {{ name }}, as sent: {% if report.consent[name] is none %}Not checked{% elif name in report.consent.not_recorded %}{% if report.consent[name] %}{{ report.consent[name] | join(", ") }}; also {% endif %}seen, not recorded{% else %}{{ report.consent[name] | join(", ") or "none seen" }}{% endif %}</li>
{% endfor %}
{% set tcf = report.consent.tcf %}
{% if tcf is none %}<li>IAB TCF consent interface (an industry standard for consent banners): Not checked</li>
{% else %}<li>IAB TCF consent interface: {{ "Yes" if tcf.present else "No" }} (an industry standard for consent banners)</li>
{% if tcf.present %}<li>Interface says GDPR applies: {% if tcf.gdpr_applies is none %}Not stated{% else %}{{ "Yes" if tcf.gdpr_applies else "No" }}{% endif %}</li>
<li>Banner status: {{ banner_status.get(tcf.event_status, "Not stated") }}</li>{% endif %}
{% endif %}
</ul>

<h2>Findings</h2>
<p>Sorted by severity, then confidence. A potential issue is a lead to check, not a proven defect.</p>
<p><strong>Severity: how much it could matter.</strong> High, Medium, Low, or Informational (for the record only).<br>
<strong>Confidence: how directly the tool saw it.</strong> High: a blocked tracking request was seen. Medium: the library loaded or the page reported it. Low: only mentioned in code. Unable to verify: not checked. Confidence is not the chance that something is wrong.</p>
{% if not report.findings %}<p>No findings.</p>{% endif %}
{% for finding in report.findings %}
<article data-finding="{{ finding.identifier }}">
<h3>{{ finding.title }}</h3>
<p><strong>{{ finding.status }}</strong> | Severity: {{ finding.severity }} | Confidence: {{ finding.confidence }} | {{ finding.category }}</p>
{% if finding.observed %}<p>{{ finding.observed }}</p>{% endif %}
{% if finding.status != "Potential issue" %}<details><summary>Details</summary>{% endif %}
<dl>
<dt>Business impact</dt><dd>{{ finding.business_impact }}</dd>
<dt>How to check</dt><dd>{{ finding.validation_requirements }}</dd>
<dt>Recommendation</dt><dd>{{ finding.remediation }}</dd>
<dt>How it was detected</dt><dd>{{ finding.detection_method }}</dd>
<dt>Limitations</dt><dd>{{ finding.limitations }}</dd>
<dt>Evidence</dt><dd>{% for ref in finding.evidence %}{{ report.evidence_labels.get(ref, ref) }}{% if not loop.last %}; {% endif %}{% endfor %}</dd>
<dt>Reference code</dt><dd>{{ finding.identifier }} (rule {{ finding.rule_id }}, version {{ finding.rule_version }})</dd>
</dl>
{% if finding.status != "Potential issue" %}</details>{% endif %}
</article>
{% endfor %}
</body>
</html>
"""

BANNER_STATUS = {
    "cmpuishown": "Consent banner shown",
    "tcloaded": "Stored consent choice loaded",
    "useractioncomplete": "Visitor made a choice",
}


def render(report, advisory=None):
    environment = Environment(autoescape=True)
    return environment.from_string(TEMPLATE).render(report=report, advisory=advisory, banner_status=BANNER_STATUS)
