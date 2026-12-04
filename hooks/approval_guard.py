#!/usr/bin/env python3
import json
import re
import sys

# One entry per line, so that features adding a command or a file do not edit the same line.
HUMAN_ONLY_COMMANDS = [
    r"approve",
    r"record-manual",
    r"unblock",
    r"flag",
    r"review-submit",
    r"base-pass",
    r"substitute\s+accept",
    r"test-change\s+accept",
    r"finding\s+(?:accept|dismiss)",
    r"floor\s+(?:add|remove|accept)",
    r"sample\s+answer",
    r"redpill\s+(?:on|off|reveal)",
    r"hotfix\s+(?:start|review)",
    r"policy\s+(?:set|unset|add|remove|override|accept)",
    r"intent\s+(?:promote|remove|accept)",
    r"clarify\s+(?:(?:--ui|-f\s+\S+|--feature\s+\S+)\s+)*skip",
    r"autonomy\s+set\s+[\"']?(?:risk-autonomous|intent-driven)",
]
INTERNAL_FILES = [
    r"state\.json",
    r"test-results\.json",
    r"failures\.json",
    r"findings\.json",
    r"prototypes\.json",
    r"choices\.json",
    r"events\.jsonl",
    r"review-rounds\.json",
    r"redpill(?:-pool)?\.json",
    r"oracle\.json",
    r"grading-sample\.json",
    r"logs[/\\]",
]
HUMAN_ONLY = re.compile(
    r"(?:\bhr(?:\.py|\.cmd)?|runtime[/\\]+hr\.py)[\"']?\s+(?:[^|;&\n]*\s)?(" + "|".join(HUMAN_ONLY_COMMANDS) + r")\b"
)
PROTECTED = re.compile(
    r"\.(?:human-rights|workflow)[/\\]+(?:(?:features|groups)[/\\]+(?:[^/\\\s\"']+[/\\]+)+?\.internal[/\\]+"
    r"(?:" + "|".join(INTERNAL_FILES) + r")"
    r"|\.local[/\\]+prompts\.jsonl|redpill-log\.jsonl)"
)
FLOOR = re.compile(r"\.(?:human-rights|workflow)[/\\]+floor\.(?:yaml|seal)")
POLICY = re.compile(r"\.(?:human-rights|workflow)[/\\]+policy\.(?:yaml|seal)")
INTENT = re.compile(
    r"\.(?:human-rights|workflow)[/\\]+intent[/\\]+(?:(?:invariants|decisions|preferences|delegation)\.yaml|intent\.seal)"
)
AUTONOMY = re.compile(r"\.(?:human-rights|workflow)[/\\]+autonomy(?:\.seal|-log\.jsonl)")
SECRET = re.compile(r"redpill(?:-pool)?\.json")
SAMPLE = re.compile(r"grading-sample\.json")
QUOTE = re.compile(r"\s--quote(?:\s|=)")
WRITE_HINT = re.compile(
    r"(>|\btee\b|\bsed\s+-i|\bperl\s+-[a-z]*i|\bcp\b|\bmv\b|\brm\b|\bdd\b|Set-Content|Add-Content|Out-File|"
    r"Copy-Item|Move-Item|Remove-Item|New-Item|\bopen\(|write_text|WriteAllText|\btruncate\b)",
    re.I,
)


SAMPLE_MESSAGE = (
    "human-rights: the file that holds the random pick of ungated decisions is read and written only by the hr "
    "runtime. Reading it before you score would tell you which change is checked. Use `hr sample` for the "
    "decisions that are finished and waiting for the human."
)
FLOOR_MESSAGE = (
    "human-rights: floor.yaml and floor.seal belong to the owner. They hold the paths that always need a minimum "
    "level and the record of the owner's last decision, and the agent cannot change them. The owner changes the "
    "floor in chat through `hr floor add|remove|accept ... --quote \"<their words>\"`."
)
POLICY_MESSAGE = (
    "human-rights: policy.yaml and policy.seal belong to the owner. They hold the change boundary (limits on "
    "files, lines, deleted tests and new dependencies, forbidden paths, boundary triggers) and the record of the "
    "owner's last decision, and the agent cannot change them. The owner changes the policy in chat through "
    "`hr policy set|unset|add|remove|accept ... --quote \"<their words>\"`."
)
INTENT_MESSAGE = (
    "human-rights: the files under .human-rights/intent/ and intent.seal belong to the owner. They hold the "
    "invariants, decisions, preferences and delegations that outlive a feature, and the agent cannot change them. "
    "Read them with `hr intent relevant`. The owner changes them in chat through "
    "`hr intent promote|remove|accept ... --quote \"<their words>\"`."
)
AUTONOMY_MESSAGE = (
    "human-rights: autonomy.seal and autonomy-log.jsonl belong to the owner. They hold the autonomy profile the owner "
    "chose and the log of its changes, and the agent cannot change them. Editing `autonomy.profile` in config.yaml "
    "cannot loosen it either. The owner moves to a more permissive profile in chat through "
    "`hr autonomy set risk-autonomous|intent-driven --quote \"<their words>\"`."
)


def deny(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }, ensure_ascii=False))
    sys.exit(0)


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}

    if tool in ("Bash", "PowerShell"):
        cmd = inp.get("command", "") or ""
        m = HUMAN_ONLY.search(cmd)
        if m and not QUOTE.search(cmd):
            deny(
                f"human-rights: `{m.group(1)}` is a human decision. Run it only on the human's chat message, "
                f"with their exact words: `.human-rights/hr {m.group(1)} ... --quote \"<their words>\"`. "
                "The runtime checks the quote against the message the human actually sent. "
                "Without one, ask the human to decide in chat."
            )
        if SECRET.search(cmd):
            deny(
                "human-rights: red pill files are read and written only by the hr runtime. Reading them would "
                "spoil a drill. Use `hr redpill status`."
            )
        if SAMPLE.search(cmd):
            deny(SAMPLE_MESSAGE)
        if PROTECTED.search(cmd) and WRITE_HINT.search(cmd):
            deny(
                "human-rights: state.json / test-results.json / failures.json / findings.json / events.jsonl / redpill-log.jsonl / logs are written only "
                "by the hr runtime. Use `hr transition` for state changes and `hr verify` for test results."
            )
        if FLOOR.search(cmd) and WRITE_HINT.search(cmd):
            deny(FLOOR_MESSAGE)
        if POLICY.search(cmd) and WRITE_HINT.search(cmd):
            deny(POLICY_MESSAGE)
        if INTENT.search(cmd) and WRITE_HINT.search(cmd):
            deny(INTENT_MESSAGE)
        if AUTONOMY.search(cmd) and WRITE_HINT.search(cmd):
            deny(AUTONOMY_MESSAGE)
        sys.exit(0)

    if tool in ("Read", "Grep") and SECRET.search(str(inp.get("file_path") or inp.get("path") or "")):
        deny(
            "human-rights: red pill files are read only by the hr runtime. Reading them would spoil a drill. "
            "Use `hr redpill status`."
        )
    if tool in ("Read", "Grep") and SAMPLE.search(str(inp.get("file_path") or inp.get("path") or "")):
        deny(SAMPLE_MESSAGE)
    if tool in ("Write", "Edit", "MultiEdit", "NotebookEdit"):
        path = inp.get("file_path") or inp.get("notebook_path") or ""
        if SAMPLE.search(path):
            deny(SAMPLE_MESSAGE)
        if FLOOR.search(path.replace("\\", "/")):
            deny(FLOOR_MESSAGE)
        if POLICY.search(path.replace("\\", "/")):
            deny(POLICY_MESSAGE)
        if INTENT.search(path.replace("\\", "/")):
            deny(INTENT_MESSAGE)
        if AUTONOMY.search(path.replace("\\", "/")):
            deny(AUTONOMY_MESSAGE)
        if PROTECTED.search(path.replace("\\", "/")):
            deny(
                "human-rights: this file is written only by the hr runtime (single state writer). "
                "Edit only requirements.json / task-graph.json / test-plan.json and the human-facing Markdown."
            )
    sys.exit(0)


if __name__ == "__main__":
    main()
