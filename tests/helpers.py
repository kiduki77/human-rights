from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Fixtures rewrite a module in the same second at the same size; a cached .pyc of the old version would load.
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

PLUGIN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN))

from runtime import human
from runtime.cli import main

human.at_terminal = lambda: True

EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "FEAT-001-multi-drone"
PY = f'"{sys.executable}"'
PASS_CMD = f'{PY} -c "import sys; sys.exit(0)"'
FAIL_CMD = f'{PY} -c "import sys; print(\'boom\'); sys.exit(1)"'


@contextlib.contextmanager
def no_terminal():
    before = human.at_terminal
    human.at_terminal = lambda: False
    try:
        yield
    finally:
        human.at_terminal = before


def git(root: Path, *args: str) -> str:
    out = subprocess.run(["git", *args], cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
    return out.stdout.decode().strip()


class Repo:
    def __init__(self, use_git: bool = True):
        self.root = Path(tempfile.mkdtemp(prefix="hr-test-"))
        if use_git:
            git(self.root, "init", "-q")
            git(self.root, "config", "user.email", "test@example.com")
            git(self.root, "config", "user.name", "test")
            git(self.root, "config", "commit.gpgsign", "false")
            self.write("src/app.py", "print('hello')\n")
            self.commit("initial")

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def write(self, rel: str, text: str) -> None:
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def floor(self, text: str) -> None:
        from runtime.routing import floor
        from runtime.state.store import Workspace

        self.write(".human-rights/floor.yaml", text)
        ws = Workspace(self.root)
        floor.seal(ws, floor.load(ws), {"by": "owner", "via": "cli"})

    def policy(self, text: str) -> None:
        from runtime.routing import policy
        from runtime.state.store import Workspace

        self.write(".human-rights/policy.yaml", text)
        ws = Workspace(self.root)
        policy.seal(ws, policy.load(ws), {"by": "owner", "via": "cli"})

    def commit(self, msg: str) -> str:
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", msg, "--allow-empty")
        return git(self.root, "rev-parse", "HEAD")

    def hr(self, *argv: str, stdin: str = None):
        out, err = io.StringIO(), io.StringIO()
        old_stdin = sys.stdin
        if stdin is not None:
            sys.stdin = io.StringIO(stdin)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["--root", str(self.root), *argv])
        finally:
            sys.stdin = old_stdin
        return code, out.getvalue() + err.getvalue()

    def say(self, text: str) -> str:
        payload = json.dumps({"prompt": text, "cwd": str(self.root), "session_id": "test"}).encode("utf-8")
        proc = subprocess.run([sys.executable, str(PLUGIN / "hooks" / "prompt_capture.py")], input=payload,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return proc.stdout.decode("utf-8")

    def feature_dir(self, fid: str = "FEAT-001") -> Path:
        num = fid.split("-")[1]
        pattern = re.compile(r"^(FEAT|GRP)-" + num + r"(-|$)")
        found = [p for p in (self.root / ".human-rights").glob(f"**/*-{num}*") if p.is_dir() and pattern.match(p.name)]
        return sorted(found, key=lambda p: len(p.parts))[0]

    def state(self, fid: str = "FEAT-001") -> dict:
        return json.loads((self.feature_dir(fid) / ".internal" / "state.json").read_text(encoding="utf-8"))


L0_AXES = json.dumps({k: {"score": 0, "basis": "probe: LoginCard.css only", "confirmed": True, "confidence": "high"}
                      for k in ("ambiguity", "scope", "architecture", "risk", "verification", "dependency")})

L3_AXES = json.dumps({
    "ambiguity": {"score": 3, "basis": "policies undecided", "confirmed": False, "confidence": "high"},
    "scope": {"score": 3, "basis": "link, command, ui", "confirmed": True, "confidence": "high"},
    "architecture": {"score": 3, "basis": "global connection -> sessions", "confirmed": True, "confidence": "high"},
    "risk": {"score": 3, "basis": "wrong target flies wrong vehicle", "confirmed": True, "confidence": "high"},
    "verification": {"score": 2, "basis": "SITL", "confirmed": False, "confidence": "medium"},
    "dependency": {"score": 2, "basis": "registry -> router -> ui", "confirmed": True, "confidence": "medium"},
})


class SetUpOnce:
    """Mix into a test class whose setUp builds a repository the tests then use.

    setUp runs for the first test only. Before every later test the repositories setUp made (and their worktree
    folders) are put back as setUp left them, at the same paths, and the attributes setUp set are copied onto the
    test. Each test still starts from a fresh copy, so tests may change it. Use it only where setUp starts no
    patch and registers no cleanup that later tests rely on.
    """

    _snapshots: dict = {}

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        if "setUp" in cls.__dict__:
            cls.setUp = _set_up_once(cls.__dict__["setUp"])


def _remove(path: Path) -> None:
    """Remove a folder for real: on Windows git leaves its objects read-only, which a plain rmtree skips."""
    import stat

    def retry(func, p, _):
        os.chmod(p, stat.S_IWRITE)
        func(p)

    if path.exists():
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=retry)
        else:
            shutil.rmtree(path, onerror=retry)


def _set_up_once(original):
    import copy
    import functools

    @functools.wraps(original)
    def setUp(self):
        if getattr(self, "_set_up_once_inside", False):  # a subclass setUp calling super().setUp()
            return original(self)
        kind = type(self)
        snap = SetUpOnce._snapshots.get(kind)
        if snap is None:
            before = set(vars(self))
            self._set_up_once_inside = True
            try:
                original(self)
            finally:
                del self._set_up_once_inside
            attrs = {k: v for k, v in vars(self).items() if k not in before}
            dirs = [p for r in attrs.values() if isinstance(r, Repo)
                    for p in (r.root, r.root.parent / f"{r.root.name}.hr-worktrees") if p.is_dir()]
            store = Path(tempfile.mkdtemp(prefix="hr-snap-"))
            for i, d in enumerate(dirs):
                shutil.copytree(d, store / str(i), symlinks=True)
            SetUpOnce._snapshots[kind] = (attrs, dirs, store)

            def drop():
                SetUpOnce._snapshots.pop(kind, None)
                for d in [store, *dirs]:
                    _remove(d)
            kind.addClassCleanup(drop)
            return
        attrs, dirs, store = snap
        for i, d in enumerate(dirs):
            _remove(d)
            shutil.copytree(store / str(i), d, symlinks=True)
        try:
            vars(self).update(copy.deepcopy(attrs))
        except Exception:
            vars(self).update(attrs)

    return setUp


def install_example_plan(repo: Repo, fail_tests=(), fail_first: bool = False, task_files: bool = False) -> Path:
    """`task_files` adds `src/<task id>.py` to each task's `scope.paths`, for tests that implement every task by
    writing that one file (the runtime refuses a change outside the task's declared paths)."""
    fdir = repo.feature_dir()
    for name in ("requirements.json", "task-graph.json"):
        shutil.copy(EXAMPLE / ".internal" / name, fdir / ".internal" / name)
    if task_files:
        gpath = fdir / ".internal" / "task-graph.json"
        graph = json.loads(gpath.read_text(encoding="utf-8"))
        for t in graph["tasks"]:
            t["scope"]["paths"].append(f"src/{t['id'].lower()}.py")
        gpath.write_text(json.dumps(graph, indent=2), encoding="utf-8")
    plan = json.loads((EXAMPLE / ".internal" / "test-plan.json").read_text(encoding="utf-8"))
    for t in plan["tests"]:
        if t.get("command"):
            t["command"] = FAIL_CMD if t["id"] in fail_tests else PASS_CMD
            if not fail_first and t["type"] not in ("regression", "static"):
                t["fail_first"] = False
                t["fail_first_reason"] = "the fixture command passes whatever the code does"
    (fdir / ".internal" / "test-plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    for name in ("overview.md", "requirements.md", "design.md", "verification.md"):
        shutil.copy(EXAMPLE / name, fdir / name)
    for sub in ("tasks", "details"):
        for p in (EXAMPLE / sub).glob("*.md"):
            shutil.copy(p, fdir / sub / p.name)
    return fdir

def code_review(repo: Repo, findings=(), skip=()):
    code, out = repo.hr("review-brief", "--json")
    assert code == 0, out
    brief = json.loads(out)
    read = [f["path"] for f in brief["files"] if f["status"] != "D" and f["path"] not in skip]
    report = {"by": "hr-code-reviewer", "files_read": read, "findings": list(findings)}
    (repo.root / brief["report"]).write_text(json.dumps(report), encoding="utf-8")
    return repo.hr("record-review")


ONE = ("--size", "single", "--size-reason", "one change, verified as a whole")
