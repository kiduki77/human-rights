"""Redact secrets before the runtime writes committed artifacts (issue 44).

A failing test can print an API key, a Bearer token, a cookie or a database password. `test-results.json`,
`findings.json`, `events.jsonl`, the files under `evidence/` and the logs under `.internal/logs/` would then hold it,
and the first four are committed. Everything the runtime writes from captured output or from an agent's report goes
through this module first. A matched value becomes `[REDACTED:<kind>]` and the match is counted.

The built-in set is conservative on purpose. A false positive hides a line of normal output, so a pattern needs a
recognisable shape (a known key prefix, a header, a URL with credentials, a key block) or a secret-looking name
before the value (`PASSWORD=`, `API_KEY:`). A bare hex string is never redacted: a commit SHA must survive. The
owner adds repository-specific regexes under `verification.redact_patterns` in `config.yaml`.

A hash stored for a log or an evidence file is taken over the redacted bytes, so it matches what is on disk.
Binary evidence (a screenshot, a recording) is not inspected. The locked copies of test files are not redacted:
they must match the real files.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Pattern, Tuple

from runtime.common import HRError

MARK = "[REDACTED:{kind}]"
TAIL = 1500
BINARY_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".tif", ".tiff", ".heic", ".mp4", ".webm", ".mov",
    ".avi", ".mkv", ".m4v", ".mp3", ".wav", ".ogg", ".pdf", ".zip", ".gz", ".tar", ".7z", ".har",
}
SKIP_EVENT_KEYS = {"quote"}
VALUE_MIN = 6
VALUE_WORDS = {"none", "null", "true", "false", "undefined", "string", "empty", "redacted", "masked", "hidden"}

# `token` has no plural here: `max_tokens=4096` is a limit, not a secret.
_KEYWORDS = r"(?:passwords?|passwd|pwd|passphrase|secrets?|token|api[_-]?key|apikey|access[_-]?key|private[_-]?key|credentials?)"

KEY_BLOCK = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----|\Z)",
                       re.S)
URL_CREDS = re.compile(r"(?P<head>\b[A-Za-z][A-Za-z0-9+.-]*://[^/\s:@]+:)(?!\[REDACTED:)(?P<secret>[^/\s@]+)(?=@)")
AUTH_HEADER = re.compile(r"(?P<head>\bauthorization[\"']?\s*[:=]\s*[\"']?(?P<scheme>bearer|basic|token|digest|negotiate|ntlm|apikey)\s+)"
                         r"(?!\[REDACTED:)(?P<secret>[^\s\"',;]{8,})", re.I)
BEARER = re.compile(r"(?P<head>(?<![A-Za-z])Bearer\s+)(?P<secret>(?=[A-Za-z0-9._~+/=-]*\d)[A-Za-z0-9._~+/=-]{16,})")
COOKIE = re.compile(r"(?P<head>\b(?:set-)?cookie\s*:\s*)(?P<secret>[^\r\n\"']*=[^\r\n\"']*)", re.I)
ASSIGN = re.compile(
    r"(?P<head>(?<![A-Za-z0-9])[A-Za-z0-9_.-]*" + _KEYWORDS + r"(?![A-Za-z0-9_])[\"']?\s*[=:]\s*)"
    r"(?:\"(?P<dq>[^\"\r\n]*)\"|'(?P<sq>[^'\r\n]*)'|(?P<bare>[^\s\"'&;]+))", re.I)
DOTTED = re.compile(r"^[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+$")

# A value already replaced by MARK is never matched again, so redacting twice counts once.
# (kind, pattern). The whole match is the secret.
SHAPES: List[Tuple[str, Pattern[str]]] = [
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA|ANPA|ANVA|AIPA)[A-Z0-9]{16}\b")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{22,})\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("api_key", re.compile(
        r"(?<![A-Za-z0-9_-])(?:sk-[A-Za-z0-9_-]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{35}"
        r"|glpat-[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{36}|[sr]k_(?:live|test)_[A-Za-z0-9]{16,})")),
]

Counts = Dict[str, int]


def total(counts: Optional[Counts]) -> int:
    return sum((counts or {}).values())


def merge(into: Counts, other: Optional[Counts]) -> Counts:
    for kind, n in (other or {}).items():
        into[kind] = into.get(kind, 0) + n
    return into


def summary(counts: Counts) -> Dict[str, Any]:
    return {"count": total(counts), "kinds": dict(sorted(counts.items()))}


def _bump(counts: Counts, kind: str) -> str:
    counts[kind] = counts.get(kind, 0) + 1
    return MARK.format(kind=kind)


def _placeholder(value: str) -> bool:
    low = value.lower()
    return len(value) < VALUE_MIN or low in VALUE_WORDS or value[0] in "$<{%*(" or low.startswith("[redacted")


def _reference(value: str) -> bool:
    """An unquoted value that reads as code (`os.environ[...]`, `get_token()`), not as a secret."""
    return "(" in value or "[" in value or bool(DOTTED.match(value))


class Redactor:
    def __init__(self, extra: Optional[List[Pattern[str]]] = None):
        self.extra = extra or []

    def text(self, text: str) -> Tuple[str, Counts]:
        counts: Counts = {}
        if not text:
            return text, counts
        out = KEY_BLOCK.sub(lambda m: _bump(counts, "private_key"), text)
        out = URL_CREDS.sub(lambda m: m["head"] + _bump(counts, "url_credentials"), out)
        out = AUTH_HEADER.sub(
            lambda m: m["head"] + _bump(counts, {"bearer": "bearer_token", "basic": "basic_auth"}.get(
                m["scheme"].lower(), "auth_header")), out)
        out = BEARER.sub(lambda m: m["head"] + _bump(counts, "bearer_token"), out)
        out = COOKIE.sub(lambda m: m["head"] + _bump(counts, "cookie"), out)
        for kind, pattern in SHAPES:
            out = pattern.sub(lambda m, k=kind: _bump(counts, k), out)
        out = ASSIGN.sub(lambda m: self._assigned(m, counts), out)
        for pattern in self.extra:
            out = pattern.sub(lambda m: self._custom(m, counts), out)
        return out, counts

    @staticmethod
    def _assigned(m: "re.Match[str]", counts: Counts) -> str:
        if m["dq"] is not None:
            quote, value = "\"", m["dq"]
        elif m["sq"] is not None:
            quote, value = "'", m["sq"]
        else:
            quote, value = "", m["bare"]
        if _placeholder(value) or (not quote and _reference(value)):
            return m.group(0)
        return m["head"] + quote + _bump(counts, "secret") + quote

    @staticmethod
    def _custom(m: "re.Match[str]", counts: Counts) -> str:
        names = m.re.groupindex
        if "secret" in names and m["secret"] is not None:
            whole, (a, b) = m.group(0), (m.start("secret") - m.start(), m.end("secret") - m.start())
            return whole[:a] + _bump(counts, "custom") + whole[b:]
        return _bump(counts, "custom")

    def data(self, raw: bytes) -> Tuple[bytes, Counts]:
        """Bytes in, bytes out. Output that is not UTF-8 keeps its bytes (they round-trip untouched). With nothing
        to redact the very same bytes come back."""
        text = raw.decode("utf-8", errors="surrogateescape")
        out, counts = self.text(text)
        if not counts:
            return raw, counts
        return out.encode("utf-8", errors="surrogateescape"), counts

    def obj(self, value: Any, skip: frozenset = frozenset()) -> Tuple[Any, Counts]:
        """Every string inside a JSON-like value. Dict keys listed in `skip` are left alone."""
        counts: Counts = {}

        def walk(v: Any) -> Any:
            if isinstance(v, str):
                new, c = self.text(v)
                merge(counts, c)
                return new
            if isinstance(v, (list, tuple)):
                return [walk(x) for x in v]
            if isinstance(v, dict):
                return {k: (x if k in skip else walk(x)) for k, x in v.items()}
            return v

        return walk(value), counts

    def log(self, header: bytes, output: bytes, tail: int = TAIL) -> Tuple[bytes, str, Counts]:
        """What a run writes: the log file, the tail kept in test-results.json, the counts. The tail is cut from the
        redacted output, so a secret split by the cut cannot leak."""
        head, c1 = self.data(header)
        body, c2 = self.data(output)
        return head + body, body.decode("utf-8", errors="replace")[-tail:], merge(c1, c2)


_COMPILED: Dict[Tuple[str, ...], Redactor] = {}


def _extra(cfg: Dict[str, Any]) -> Tuple[str, ...]:
    raw = (cfg.get("verification") or {}).get("redact_patterns")
    if isinstance(raw, str):
        raw = [raw]
    return tuple(str(x) for x in raw or [] if str(x).strip())


def from_config(cfg: Dict[str, Any]) -> Redactor:
    """The built-in set plus `verification.redact_patterns`. An invalid regex is refused, not skipped: skipping it
    would write the secret the owner meant to catch."""
    patterns = _extra(cfg)
    if patterns not in _COMPILED:
        compiled = []
        for p in patterns:
            try:
                compiled.append(re.compile(p))
            except re.error as exc:
                raise HRError(f"verification.redact_patterns: {p!r} is not a valid regular expression ({exc})")
        _COMPILED[patterns] = Redactor(compiled)
    return _COMPILED[patterns]


def for_feature(feature: Any) -> Redactor:
    return from_config(feature.ws.config())


def for_events(feature: Any) -> Redactor:
    """`emit` must not fail on a bad owner pattern: it falls back to the built-in set. The verify and record
    commands refuse the bad pattern before anything is written."""
    try:
        return for_feature(feature)
    except HRError:
        return Redactor()


def looks_binary(path: Path, data: bytes) -> bool:
    if path.suffix.lower() in BINARY_SUFFIXES or b"\0" in data:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


class Audit:
    """What one recording redacted: counts by kind, and the binary evidence files that were not looked at."""

    def __init__(self, redactor: Redactor):
        self.red = redactor
        self.counts: Counts = {}
        self.unscanned: List[str] = []

    def text(self, value: str) -> str:
        new, c = self.red.text(value)
        merge(self.counts, c)
        return new

    def obj(self, value: Any, skip: frozenset = frozenset()) -> Any:
        new, c = self.red.obj(value, skip)
        merge(self.counts, c)
        return new

    def file(self, path: Path, label: str, count: bool = True) -> bytes:
        """Redact a text file in place and return the bytes now on disk, for hashing. A binary file is left as it
        is and listed in `unscanned`. `count=False` for a report whose fields are redacted and counted separately."""
        data = path.read_bytes()
        if looks_binary(path, data):
            if label not in self.unscanned:
                self.unscanned.append(label)
            return data
        new, c = self.red.data(data)
        if count:
            merge(self.counts, c)
        if c:
            path.write_bytes(new)
        return new

    def stamp(self, run: Dict[str, Any]) -> None:
        if self.counts:
            run["redactions"] = summary(self.counts)
        if self.unscanned:
            run["unscanned_evidence"] = list(self.unscanned)


def stamp_counts(run: Dict[str, Any], counts: Counts) -> None:
    if counts:
        run["redactions"] = summary(counts)


def event_fields(run: Dict[str, Any]) -> Dict[str, Any]:
    n = ((run or {}).get("redactions") or {}).get("count")
    return {"redactions": n} if n else {}


def binary_reminder(unscanned: List[str]) -> str:
    return (f"{len(unscanned)} binary evidence file(s) were not scanned for secrets (" + ", ".join(unscanned[:3])
            + (", ..." if len(unscanned) > 3 else "") + "). Check screenshots and recordings by eye before commit.")
