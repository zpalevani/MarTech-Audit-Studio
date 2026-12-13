"""Read a site's robots.txt and say whether this tool may open an address (RFC 9309).

Python's urllib.robotparser is not used because it ignores the * and $ wildcards,
so it would open pages a site has closed.
"""

import re
from urllib.parse import quote

PRODUCT_TOKEN = "martech-audit-studio-scanner"
MAX_BYTES = 500 * 1024  # the least a reader must handle under the standard
MAX_RULES = 2000
ALLOW_ALL = ()
DENY_ALL = ((False, "/"),)
UNRESERVED = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~"


def _one_spelling(match):
    character = chr(int(match[0][1:], 16))
    return character if character in UNRESERVED else match[0].upper()


def canonical(text):
    """Give a rule and an address the same percent-encoding, so they can be compared."""
    encoded = quote(text, safe="!#$%&'()*+,/:;=?@[]-._~")
    return re.sub("%[0-9a-fA-F]{2}", _one_spelling, encoded)


def _without_dot_segments(path):
    """/open/../private/ is /private/ to a server, so it must be to the rules too."""
    segments = path.split("/")[1:]
    kept = []
    for segment in segments:
        if segment == "..":
            del kept[-1:]
        elif segment != ".":
            kept.append(segment)
    if segments and segments[-1] in (".", ".."):
        kept.append("")
    return "/" + "/".join(kept)


def parse(text, token=PRODUCT_TOKEN):
    """Return the (allowed, path pattern) rules that apply to this tool.

    A group naming the tool replaces the "*" group, as the standard says. A file too
    long to read in full closes the site, so that no rule is silently dropped.
    """
    if len(text) > MAX_BYTES:
        return DENY_ALL
    groups = {}
    too_long = set()
    # Only this tool's name and "*" are kept, once each: copying every rule to every
    # listed name would let a crafted file use gigabytes of memory.
    agents, reading_rules, in_group = set(), False, False
    for line in text.lstrip("﻿").splitlines():
        name, separator, value = line.split("#", 1)[0].partition(":")
        name, value = name.strip().lower(), value.strip()
        if not separator:
            continue
        if name == "user-agent":
            if reading_rules:
                agents, reading_rules = set(), False
            in_group = True
            if value.lower() in (token, "*"):
                agents.add(value.lower())
                groups.setdefault(value.lower(), [])
        elif name in ("allow", "disallow") and in_group:
            reading_rules = True
            if value:
                for agent in agents:
                    if len(groups[agent]) < MAX_RULES:
                        groups[agent].append((name == "allow", canonical(value)))
                    else:
                        too_long.add(agent)
    chosen = token if token in groups else "*"
    return DENY_ALL if chosen in too_long else tuple(groups.get(chosen, []))


def _matches(pattern, path):
    """* is any run of characters and a final $ is the end. No regular expression is
    used, so a hostile robots.txt cannot make matching take forever.
    """
    anchored = pattern.endswith("$")
    first, *rest = pattern.removesuffix("$").split("*")
    if not path.startswith(first):
        return False
    position = len(first)
    if not rest:
        return not anchored or position == len(path)
    for part in rest[:-1]:
        found = path.find(part, position)
        if found < 0:
            return False
        position = found + len(part)
    if anchored:
        return path.endswith(rest[-1]) and len(path) - len(rest[-1]) >= position
    return path.find(rest[-1], position) >= 0


def is_allowed(rules, path):
    """path includes the query. The longest matching rule wins, and Allow wins a tie."""
    address, question_mark, query = canonical(path).partition("?")
    path = _without_dot_segments(address) + question_mark + query
    best_length, best_allowed = -1, True
    for allowed, pattern in rules:
        if (len(pattern), allowed) > (best_length, best_allowed) and _matches(pattern, path):
            best_length, best_allowed = len(pattern), allowed
    return best_allowed
