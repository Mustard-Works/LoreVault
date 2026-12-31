"""Git operations for the lore-keeper: commit one ingested session, find sessions, roll one back.

``commit_session`` commits only the session's new event files and the quarantine queue, after a
preflight proves that is all there is. ``ingested_sessions`` lists the un-reverted lore-keeper
commits of one vault, newest first. ``rollback_session`` reverts the newest of them with
``git revert`` and never rewrites history. ``dirty_paths`` lists the vault's event and queue paths
that differ from ``HEAD``.

Every Git call goes through one private launch point, ``_run``: transports are disabled
(``protocol.allow=never``), lazy fetch is off, the repository-locating ``GIT_*`` variables are
dropped, the call has a timeout and its input is closed. Only ``rev-parse``, ``status``, ``add``,
``diff``, ``commit``, ``revert``, ``merge-base``, ``cat-file`` and ``log`` are run, and no remote
operation. The user's identity, hooks and signing configuration are honoured, so a hook that rejects
the commit, and a timeout, both raise ``GitError``.

This module imports only ``os``, ``re``, ``shutil``, ``subprocess`` (as a module) and ``pathlib``.
"""

import os
import re
import shutil
import subprocess
from pathlib import Path

_TIMEOUT = 120  # seconds, per Git call; tests shorten it
_REPO_VARS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_NAMESPACE",
    "GIT_PREFIX",
)
_SESSION_PREFIX = "lore-keeper: ingest session "
_SUBJECT = re.compile(r"lore-keeper: ingest session (\d{3,}) \(\d+ canonical, \d+ quarantined\)")
_REVERTS = re.compile(r"^This reverts commit ([0-9a-f]{40}|[0-9a-f]{64})\.$", re.MULTILINE)
_SHA = re.compile(r"[0-9a-f]{4,64}")


class GitError(RuntimeError):
    """A Git call failed, timed out, or an operation was refused before it ran.

    ``argv`` is the command line (empty for a refusal made before any call), ``returncode`` its exit
    status (``None`` for a timeout or a refusal) and ``stderr`` its message or the reason.
    """

    def __init__(self, argv, returncode, stderr):
        self.argv = tuple(argv)
        self.returncode = returncode
        self.stderr = stderr
        shown = " ".join(self.argv[6:]) if self.argv else "(refused)"
        super().__init__(f"git {shown}: {stderr}" + (f" (exit {returncode})" if returncode else ""))


def _refuse(reason):
    return GitError((), None, reason)


def _git():
    path = shutil.which("git")
    if path is None:
        raise _refuse("git is not installed")
    return path


def _env():
    env = {k: v for k, v in os.environ.items() if k not in _REPO_VARS}
    env.update({"GIT_TERMINAL_PROMPT": "0", "GIT_NO_LAZY_FETCH": "1", "LC_ALL": "C"})
    return env


def _run(directory, sub, *args):
    """The one launch point. Return stdout as text; a non-zero exit or a timeout is ``GitError``."""
    argv = [
        _git(),
        "-c",
        "protocol.allow=never",
        "--literal-pathspecs",
        "-C",
        os.fspath(directory),
        sub,
        *args,
    ]
    try:
        done = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=_TIMEOUT,
            env=_env(),
        )
    except subprocess.TimeoutExpired as exc:
        raise GitError(argv, None, f"timed out after {_TIMEOUT} s") from exc
    except OSError as exc:
        raise GitError(argv, None, str(exc)) from exc
    if done.returncode != 0:
        raise GitError(argv, done.returncode, os.fsdecode(done.stderr).strip())
    return os.fsdecode(done.stdout)


def _join(rel, tail):
    return f"{rel}/{tail}" if rel else tail


def _locate(vault_dir):
    """Return ``(top, rel, events, queue)``: the work tree's real top level, the vault's path
    under it ("" at the top) and the two pathspecs, relative to the top (D23)."""
    vault = os.path.realpath(os.fspath(vault_dir))
    top = os.path.realpath(_run(vault, "rev-parse", "--show-toplevel").rstrip("\n"))
    rel = os.path.relpath(vault, top).replace(os.sep, "/")
    if rel == ".":
        rel = ""
    elif rel == ".." or rel.startswith("../"):
        raise _refuse(f"{vault} is not inside the work tree at {top}")
    return top, rel, _join(rel, "events"), _join(rel, "quarantine/queue.md")


def _parse_status(raw):
    """Parse ``status --porcelain=v1 -z`` into ``[(xy, path)]``; a rename's old path is dropped."""
    fields = raw.split("\0")
    entries = []
    index = 0
    while index < len(fields):
        field = fields[index]
        index += 1
        if not field:
            continue
        xy, path = field[:2], field[3:]
        if "R" in xy or "C" in xy:
            index += 1
        entries.append((xy, path))
    return entries


def _status(top, events, queue, *flags):
    raw = _run(
        top, "status", "--porcelain=v1", "-z", "--untracked-files=all", *flags, "--", events, queue
    )
    return _parse_status(raw)


def _is_event_path(path, events):
    parent, _, name = path.rpartition("/")
    return parent == events and name.endswith(".yaml") and name != ".yaml"


def _count(value, name):
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an int, not {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{name} must be >= 0, got {value}")


def commit_session(
    vault_dir: Path, session_num: int, canonical_count: int, quarantined_count: int
) -> str:
    """Commit the session's new event files and the queue, and return the commit's full sha.

    Preflight (nothing is staged until it passes): every entry under the vault's ``events`` and
    ``quarantine/queue.md`` must be an untracked direct ``events/*.yaml``, or an untracked or
    modified (unstaged) ``queue.md``; the number of new event files must equal
    ``canonical_count + quarantined_count``; there must be something to commit. Then the exact
    paths are staged and committed with ``commit --only``, so other staged work is left alone.
    """
    _count(session_num, "session_num")
    _count(canonical_count, "canonical_count")
    _count(quarantined_count, "quarantined_count")
    top, _rel, events, queue = _locate(vault_dir)
    entries = _status(top, events, queue, "--ignored")
    if not entries:
        raise _refuse("nothing to commit: no new event file and no queue change")
    new_events, queue_entry = [], []
    for xy, path in entries:
        if xy == "??" and _is_event_path(path, events):
            new_events.append(path)
        elif path == queue and xy in ("??", " M"):
            queue_entry.append(path)
        else:
            raise _refuse(
                f"refusing to commit {path!r} (status {xy!r}): only new events/*.yaml files and "
                "quarantine/queue.md may be committed"
            )
    expected = canonical_count + quarantined_count
    if len(new_events) != expected:
        raise _refuse(
            f"{len(new_events)} new event file(s) found, but the counts say {expected} "
            f"({canonical_count} canonical + {quarantined_count} quarantined)"
        )
    paths = sorted(new_events) + queue_entry
    message = (
        f"lore-keeper: ingest session {session_num:03d} "
        f"({canonical_count} canonical, {quarantined_count} quarantined)"
    )
    _run(top, "add", "--", *paths)
    _run(top, "commit", "--only", "-m", message, "--", *paths)
    return _run(top, "rev-parse", "--verify", "HEAD").strip()


def _has_head(top):
    try:
        _run(top, "rev-parse", "--verify", "--quiet", "HEAD")
    except GitError as exc:
        if exc.returncode == 1:
            return False
        raise
    return True


def dirty_paths(vault_dir: Path) -> list[str]:
    """Return the vault-relative paths under ``events`` and ``quarantine/queue.md`` that differ
    from ``HEAD`` (untracked, modified, staged, deleted), sorted."""
    top, rel, events, queue = _locate(vault_dir)
    paths = set()
    for _xy, path in _status(top, events, queue):
        paths.add(os.path.relpath(path, rel).replace(os.sep, "/") if rel else path)
    return sorted(paths)


def ingested_sessions(vault_dir: Path) -> list[tuple[int, str]]:
    """Return ``[(session_num, full_sha)]`` for this vault's un-reverted lore-keeper commits,
    newest first; empty on an unborn ``HEAD``.

    A commit whose body says ``This reverts commit <sha>.`` marks ``<sha>`` as reverted. A revert
    of a revert is not recognised: to re-apply a session, ingest it again.
    """
    top, _rel, events, queue = _locate(vault_dir)
    if not _has_head(top):
        return []
    raw = _run(top, "log", "--format=%H%x00%s%x00%b%x1e", "--", events, queue)
    sessions, reverted = [], set()
    for record in raw.split("\x1e"):
        record = record.lstrip("\n")
        if not record:
            continue
        sha, _, rest = record.partition("\0")
        subject, _, body = rest.partition("\0")
        reverted.update(_REVERTS.findall(body))
        match = _SUBJECT.fullmatch(subject)
        if match:
            sessions.append((int(match.group(1)), sha))
    return [(n, sha) for n, sha in sessions if sha not in reverted]


def _abort_revert(top):
    """Abort a revert left in progress, if there is one. Best effort."""
    try:
        _run(top, "rev-parse", "--verify", "--quiet", "REVERT_HEAD")
    except GitError:
        return
    try:
        _run(top, "revert", "--abort")
    except GitError:
        pass


def rollback_session(vault_dir: Path, commit_sha: str) -> None:
    """Revert the newest un-reverted ingest commit of this vault with ``git revert --no-edit``.

    Guards, in order: a 4-64 hex sha resolving to one commit; an ancestor of ``HEAD``; exactly one
    parent; a lore-keeper ingest subject; touching only this vault's ``events/*.yaml`` and
    ``quarantine/queue.md``; the newest entry of ``ingested_sessions``; an index equal to ``HEAD``.
    Any failure raises ``GitError`` and changes nothing; a revert that fails or times out is
    aborted. History is never rewritten. The caller recompiles and re-runs the checks afterwards.
    """
    if not isinstance(commit_sha, str):
        raise TypeError(f"commit_sha must be a str, not {type(commit_sha).__name__}")
    top, _rel, events, queue = _locate(vault_dir)
    if not _SHA.fullmatch(commit_sha.lower()):
        raise _refuse(f"{commit_sha!r} is not a 4-64 character hex sha")
    full = _run(top, "rev-parse", "--verify", "--quiet", f"{commit_sha.lower()}^{{commit}}").strip()
    _run(top, "merge-base", "--is-ancestor", full, "HEAD")
    commit = _run(top, "cat-file", "-p", full)
    header = commit.split("\n\n", 1)[0]
    if sum(1 for line in header.split("\n") if line.startswith("parent ")) != 1:
        raise _refuse(f"{full} does not have exactly one parent")
    subject = _run(top, "log", "-1", "--format=%s", full).rstrip("\n")
    if not subject.startswith(_SESSION_PREFIX):
        raise _refuse(f"{full} is not a lore-keeper ingest commit (subject {subject!r})")
    names = _run(top, "diff", "--name-only", "-z", "--no-renames", f"{full}^", full)
    touched = [p for p in names.split("\0") if p]
    if not touched or any(p != queue and not _is_event_path(p, events) for p in touched):
        raise _refuse(f"{full} touches paths outside this vault's events/*.yaml and queue")
    sessions = ingested_sessions(vault_dir)
    shas = [sha for _n, sha in sessions]
    if full not in shas:
        raise _refuse(f"{full} is not an un-reverted ingest session of this vault")
    if shas[0] != full:
        newer = ", ".join(f"{n:03d}" for n, _sha in sessions[: shas.index(full)])
        raise _refuse(f"newer ingested sessions must be rolled back first: {newer}")
    try:
        _run(top, "diff", "--cached", "--quiet", "HEAD")
    except GitError as exc:
        if exc.returncode == 1:
            raise _refuse("the index differs from HEAD: unstage or commit it first") from exc
        raise
    try:
        _run(top, "revert", "--no-edit", full)
    except GitError:
        _abort_revert(top)
        raise
