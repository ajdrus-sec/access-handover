"""Review proposed membership changes against one approved access matrix."""
import argparse
from collections import deque
import json
from pathlib import Path
import re
import sys


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"Duplicate key: {key}")
        result[key] = value
    return result


def names(items):
    return all(isinstance(s, str) and re.fullmatch(r"[a-zA-Z0-9._-]{1,60}", s) for s in items)


def validate(case):
    fields = {"ticket", "users", "groups", "grants", "approved", "proposals"}
    require(isinstance(case, dict) and set(case) == fields, "Unexpected case schema")
    require(names([case["ticket"]]), "Invalid ticket")
    for field in fields - {"ticket"}:
        require(isinstance(case[field], dict) and names(case[field]), f"Invalid {field}")
    users, groups = set(case["users"]), set(case["groups"])
    require(users and not users & groups, "Missing users or ambiguous identity")
    require(set(case["approved"]) == users, "Every account needs an approved access list")
    require(set(case["grants"]) <= groups, "Grant references an unknown group")
    for field in ("users", "groups", "grants", "approved"):
        for key, entries in case[field].items():
            require(isinstance(entries, list) and names(entries), f"Invalid list for {key}")
            require(len(set(entries)) == len(entries), f"Duplicate value for {key}")
            if field in ("users", "groups"):
                require(set(entries) <= groups, f"Unknown parent of {key}")
    require(case["proposals"], "Supply at least one proposal")


def simulate(case, plan):
    edges = {k: set(v) for k, v in (case["users"] | case["groups"]).items()}
    require(isinstance(plan, dict) and set(plan) == {"remove", "add"}, "Invalid plan")
    touched = set()
    for action in ("remove", "add"):
        require(isinstance(plan[action], list), f"Invalid {action} list")
        for pair in plan[action]:
            require(isinstance(pair, list) and len(pair) == 2 and names(pair), "Invalid edge")
            src, dst = pair
            require(src in edges and dst in case["groups"], f"Unknown endpoint: {pair}")
            require((src, dst) not in touched, f"Conflicting edit: {pair}")
            touched.add((src, dst))
            exists = dst in edges[src]
            require(exists == (action == "remove"), f"Stale {action} request: {pair}")
            if exists:
                edges[src].remove(dst)
            else:
                edges[src].add(dst)
    return edges


def trace(user, edges, grants):
    # Keep one shortest explanation per direct membership and permission.
    # A single global visited set would hide a second route through a shared group.
    result = {}
    for first in sorted(edges[user]):
        todo = deque([(first, [user, first])])
        seen = {first}
        explained = set()
        while todo:
            group, path = todo.popleft()
            for right in sorted(grants.get(group, [])):
                if right not in explained:
                    result.setdefault(right, []).append(path)
                    explained.add(right)
            for parent in sorted(edges[group] - seen):
                seen.add(parent)
                todo.append((parent, path + [parent]))
    return result


def evaluate(case, plan):
    edges = simulate(case, plan)
    findings, access = [], {}
    for user in sorted(case["users"]):
        rights = trace(user, edges, case["grants"])
        access[user] = rights
        approved = set(case["approved"][user])
        for right in sorted(approved ^ set(rights)):
            findings.append(dict(user=user, right=right,
                                 type="extra" if right in rights else "missing"))
    return {"access": access, "findings": findings}


def review(case):
    validate(case)
    before = evaluate(case, {"add": [], "remove": []})
    plans = {}
    for name, plan in case["proposals"].items():
        after = evaluate(case, plan)
        changes = []
        for user, rights in before["access"].items():
            current = after["access"][user]
            for right in sorted(set(rights) ^ set(current)):
                changes.append({"user": user, "right": right,
                                "change": "gained" if right in current else "lost"})
        plans[name] = dict(after, edits=plan, changes=changes, matches=not after["findings"])
    return {"ticket": case["ticket"], "before": before, "proposals": plans}


def markdown(result):
    lines = ["# " + result["ticket"] + " · Access review", "", "## Before the change", ""]
    before = result["before"]
    for item in before["findings"]:
        user, right = item["user"], item["right"]
        lines.append(f"- **{user}** · {item['type']} `{right}`")
        for path in before["access"][user].get(right, []):
            lines.append("  - " + " → ".join(path))
    if not before["findings"]:
        lines.append("All listed accounts match their approved rights.")
    lines += ["", "## Proposed changes", "", "| Proposal | Result | Rights changed | Remaining differences |",
              "| --- | --- | --- | --- |"]
    for name, plan in result["proposals"].items():
        changes = [f"{c['user']} {c['change']} {c['right']}" for c in plan["changes"]]
        issues = [f"{f['user']} {f['type']} {f['right']}" for f in plan["findings"]]
        verdict = "Match" if plan["matches"] else "Review"
        lines.append(f"| {name} | {verdict} | {', '.join(changes) or 'None'} | {', '.join(issues) or 'None'} |")
    lines += ["", "A match covers the supplied accounts and grants only. No directory changes were made."]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", help="Exit 1 if this proposal leaves an access difference")
    args = parser.parse_args()
    try:
        case = json.loads(args.case.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
        result = review(case)
        if args.check is not None:
            require(args.check in result["proposals"], "Unknown proposal")
    except (OSError, ValueError) as err:
        parser.error(str(err))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(result, indent=2) if args.json else markdown(result))
    return int(args.check is not None and not result["proposals"][args.check]["matches"])


if __name__ == "__main__":
    sys.exit(main())
