"""Read only the name and model tier of each project agent. Nothing else is published."""

import re
from pathlib import Path

AGENTS = Path(__file__).resolve().parent.parent / ".claude" / "agents"

USED_SO_FAR = {
    "martech-domain-expert", "product-architect", "security-reviewer", "qa-reviewer",
    "cli-developer", "documentation-engineer",
}


def header_value(header, key):
    match = re.search(rf"^{key}:[ \t]*([a-z0-9\-]+)[ \t]*$", header, flags=re.MULTILINE)
    return match.group(1) if match else None


def read_team(folder=AGENTS):
    team = []
    for path in sorted(folder.glob("*.md")):
        parts = path.read_text(encoding="utf-8-sig").split("---", 2)
        header = parts[1] if len(parts) == 3 else ""
        name, model = header_value(header, "name"), header_value(header, "model")
        if not name or not model:
            raise ValueError(f"An agent definition lacks a name or model: {path.name}")
        team.append({"name": name, "model": model.capitalize(), "used": name in USED_SO_FAR})
    if not team:
        raise ValueError("No agent definitions were found.")
    # Used agents first, then alphabetical.
    return sorted(team, key=lambda agent: (not agent["used"], agent["name"]))
