import json

import pytest

from audit_studio import cli


class Result:
    def __init__(self, exit_code, folder):
        self.exit_code = exit_code
        self.folder = folder

    @property
    def report(self):
        return json.loads((self.folder / "report.json").read_text(encoding="utf-8"))

    @property
    def html(self):
        return (self.folder / "report.html").read_text(encoding="utf-8")

    @property
    def evidence(self):
        return json.loads((self.folder / "evidence.json").read_text(encoding="utf-8"))

    def state(self, platform):
        return [row["state"] for row in self.report["inventory"] if row["platform_key"] == platform]

    def findings(self, rule_prefix=""):
        return [f for f in self.report["findings"] if f["rule_id"].startswith(rule_prefix)]


@pytest.fixture
def analyze(tmp_path, monkeypatch):
    """Run the real command line on a synthetic observation, inside a temporary folder."""
    monkeypatch.chdir(tmp_path)
    counter = []

    def run(data):
        counter.append(1)
        name = f"run{len(counter)}"
        input_file = tmp_path / f"{name}-input.json"
        input_file.write_text(json.dumps(data), encoding="utf-8")
        exit_code = cli.main(["analyze", str(input_file), "--run-name", name])
        return Result(exit_code, tmp_path / "audit-results" / name)

    return run
