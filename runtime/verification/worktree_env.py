"""The local environment of a fresh worktree (issue 42).

A new worktree holds only tracked files. Untracked directories the repository needs to run its tests (`.venv`,
`node_modules`, a C++ `build/` folder) are missing, and a test then fails because the tool is missing and not
because the test caught the change. Two keys in `config.yaml` say how to get them:

* `worktree.shared_paths`: paths of the main checkout that appear in the worktree. A symlink where the OS allows
  it. On Windows without the right to make symlinks, a directory junction for a directory. A file, or a
  directory where a junction cannot be made, is copied.
* `worktree.setup_command`: a shell command that runs in the worktree after the paths are in place.

Both the temporary worktree of a `fail_first` base run (`fidelity.ensure_base`) and a task worktree
(`scheduler.worktrees.create`) call `prepare`, and call `release` before the worktree is removed, so git never
walks into a link that leads back to the main checkout.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from runtime.common import EXCLUDED_DIRS, run_shell

TAIL = 1500
LINKS = ("symlink", "junction")


def settings(cfg: Optional[Dict[str, Any]]) -> Tuple[str, List[str]]:
    cfg = cfg if isinstance(cfg, dict) else {}
    setup = str(cfg.get("setup_command") or "").strip()
    raw = cfg.get("shared_paths")
    raw = [raw] if isinstance(raw, str) else raw
    return setup, [str(p) for p in raw if str(p).strip()] if isinstance(raw, list) else []


def configured(cfg: Optional[Dict[str, Any]]) -> bool:
    setup, shared = settings(cfg)
    return bool(setup or shared)


def _clean(raw: str) -> Optional[str]:
    text = raw.strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    text = text.rstrip("/")
    parts = text.split("/")
    if (not text or text.startswith("/") or ":" in parts[0] or ".." in parts or ".git" in parts
            or parts[0] in EXCLUDED_DIRS):
        return None
    return "/".join(parts)


def _junction(src: Path, dst: Path) -> bool:
    try:
        import _winapi  # type: ignore

        _winapi.CreateJunction(str(src), str(dst))
        return True
    except (ImportError, AttributeError, OSError):
        pass
    proc = subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    return proc.returncode == 0 and dst.exists()


def _share(src: Path, dst: Path) -> str:
    """Make `dst` show what `src` holds, and say how: symlink, junction or copy."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    is_dir = src.is_dir()
    try:
        os.symlink(src, dst, target_is_directory=is_dir)
        return "symlink"
    except (OSError, NotImplementedError):
        pass
    if is_dir and os.name == "nt" and _junction(src, dst):
        return "junction"
    if is_dir:
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)
    return "copy"


def _unshare(path: Path, method: str) -> None:
    """Remove what `_share` made. A link is removed itself, never the directory it leads to."""
    if method in LINKS:
        try:
            os.unlink(path)
        except OSError:
            try:
                os.rmdir(path)
            except OSError:
                pass
        return
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    elif path.exists() or path.is_symlink():
        try:
            path.unlink()
        except OSError:
            pass


def _hide(tree: Path, rels: List[str]) -> List[str]:
    """`.venv/` in a .gitignore does not match a link, so git would list it as an untracked change and a task
    worktree would count as dirty. List the ones git does not already ignore in the repository's local exclude
    file (`.git/info/exclude`, never committed)."""
    proc = subprocess.run(["git", "rev-parse", "--git-path", "info/exclude"], cwd=str(tree), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
    if proc.returncode != 0:
        return []
    exclude = Path(proc.stdout.decode("utf-8", errors="replace").strip())
    exclude = exclude if exclude.is_absolute() else tree / exclude
    try:
        known = exclude.read_text(encoding="utf-8").splitlines() if exclude.exists() else []
    except OSError:
        return []
    added = []
    for rel in rels:
        ignored = subprocess.run(["git", "check-ignore", "-q", "--", rel], cwd=str(tree), stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE).returncode == 0
        if not ignored and f"/{rel}" not in known:
            added.append(f"/{rel}")
    if added:
        try:
            exclude.parent.mkdir(parents=True, exist_ok=True)
            with exclude.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(("\n" if known and known[-1] else "") + "\n".join(added) + "\n")
        except OSError:
            return []
    return added


def prepare(main_root: Path, tree: Path, cfg: Optional[Dict[str, Any]], timeout: int,
            hide: bool = False) -> Dict[str, Any]:
    """Put the configured environment into `tree`. Returns what was done:
    `shared` (path and method of each link or copy), `skipped` (path and why), `setup` (the command, its exit
    code and the tail of its output; None when none is set) and `ok` (False only when the setup command failed)."""
    setup, wanted = settings(cfg)
    out: Dict[str, Any] = {"configured": bool(setup or wanted), "shared": [], "skipped": [], "setup": None,
                           "ok": True}
    for raw in wanted:
        rel = _clean(raw)
        if rel is None:
            out["skipped"].append({"path": raw, "why": "not a path inside the repository"})
            continue
        src, dst = main_root / rel, tree / rel
        if not (src.exists() or src.is_symlink()):
            out["skipped"].append({"path": rel, "why": "it does not exist in the main checkout"})
        elif dst.exists() or dst.is_symlink():
            out["skipped"].append({"path": rel, "why": "the worktree already has it (tracked in git)"})
        else:
            try:
                out["shared"].append({"path": rel, "method": _share(src, dst)})
            except (OSError, shutil.Error) as exc:
                _unshare(dst, "copy")
                out["skipped"].append({"path": rel, "why": f"could not link or copy it: {exc}"})
    if hide and out["shared"]:
        out["excluded"] = _hide(tree, [s["path"] for s in out["shared"]])
    if setup:
        try:
            rc, output, dur = run_shell(setup, tree, timeout)
        except OSError as exc:
            rc, output, dur = None, str(exc).encode("utf-8"), 0.0
        out["setup"] = {"command": setup, "exit_code": rc, "duration_s": round(dur, 2),
                        "output_tail": output.decode("utf-8", errors="replace")[-TAIL:]}
        out["ok"] = rc == 0
    return out


def release(tree: Path, prepared: Optional[Dict[str, Any]]) -> None:
    """Remove the links and copies `prepare` made. Call it before the worktree is removed."""
    for item in reversed((prepared or {}).get("shared") or []):
        _unshare(tree / item["path"], item.get("method") or "copy")


def describe(prepared: Optional[Dict[str, Any]]) -> str:
    """One line for a log or a message: what was shared, what was skipped, how the setup ended."""
    prepared = prepared or {}
    bits = []
    if prepared.get("shared"):
        bits.append("shared " + ", ".join(f"{s['path']} ({s['method']})" for s in prepared["shared"]))
    if prepared.get("skipped"):
        bits.append("skipped " + ", ".join(f"{s['path']} ({s['why']})" for s in prepared["skipped"]))
    setup = prepared.get("setup")
    if setup:
        bits.append(f"setup `{setup['command']}` exit={setup['exit_code']}")
    return "; ".join(bits)


def record(prepared: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """What is kept in state and test results: all of it, with the output tail only on a failed setup."""
    if not prepared or not prepared.get("configured"):
        return None
    out = {k: v for k, v in prepared.items() if k != "configured"}
    setup = out.get("setup")
    if setup and prepared.get("ok"):
        out["setup"] = {k: v for k, v in setup.items() if k != "output_tail"}
    return out
