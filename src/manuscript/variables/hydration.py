"""Preflight both source layouts, then hydrate through confined project writes.

The conventional layout uses the shared renderer. The standalone adapter
handles docs/manuscript with the same private replay-map policy.
"""

from __future__ import annotations

import hashlib
import json
import re
import stat
from collections.abc import Callable
from pathlib import Path

from infrastructure.core.files.portability import sanitize_machine_local_text as _sanitize
from infrastructure.core.files.secure_write import atomic_write_bytes_confined, read_bytes_confined, unlink_confined
from infrastructure.rendering.manuscript_injection import hydrate_manuscript_tree, validate_hydration_paths
from template_literature_meta_analysis.config import resolve_manuscript_dir
from template_literature_meta_analysis.manuscript.variables.inject import inject_variables
from template_literature_meta_analysis.reporting import unique_fields

EXCLUDED_DOC_FILENAMES: frozenset[str] = frozenset(
    {"AGENTS.md", "MANUSCRIPT_STATUS.md", "README.md", "SYNTAX.md"}
)
_AUXILIARY_NAMES: frozenset[str] = frozenset({"config.yaml", "preamble.md", "references.bib"})
_HYDRATION_SCHEMA = "template-hydrated-manuscript/v1"
_MANIFEST = "hydration_manifest.json"
_VARIABLES = "manuscript_variables.json"
_FILE_LIMIT = 8 * 1024 * 1024
_TOTAL_LIMIT = 64 * 1024 * 1024
_MANIFEST_LIMIT = 512 * 1024
_TOKEN_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")


def _is_auxiliary(name: str) -> bool:
    return name in _AUXILIARY_NAMES or name.endswith(".bib")


def _is_admitted(name: str) -> bool:
    return _is_auxiliary(name) or re.fullmatch(r"[0-9]{2}[a-z]?_.+\.md", name) is not None


def _reject_case_aliases(entries: list[Path], where: str) -> None:
    """Refuse names a case-insensitive filesystem resolves to a literal auxiliary."""
    reserved = {name.casefold(): name for name in _AUXILIARY_NAMES}
    for path in entries:
        canonical = reserved.get(path.name.casefold())
        if canonical is not None and path.name != canonical:
            raise ValueError(
                f"{where} contains a case alias of reserved render input {canonical!r}: {path.name}"
            )


def _directory(path: Path) -> bool:
    """Inspect one lexical component after its parent has passed."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISDIR(info.st_mode):
        if path.name == "data":
            raise ValueError("manuscript variables require a data directory without linked output paths")
        raise ValueError(f"hydration refuses linked output or non-directory paths: {path.name}")
    return True


def _target(path: Path) -> bool:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError(f"hydration refuses linked output or non-regular files: {path.name}")
    return True


def _check_replay_map(root: Path, expected: bytes | None) -> bool:
    """The SDK manifest owns chapters only. Never replace a different private map."""
    path = root / "output/data" / _VARIABLES
    if not _target(path):
        return False
    if expected is not None and (
        stat.S_IMODE(path.lstat().st_mode) != 0o600
        or read_bytes_confined(root, path, max_bytes=_FILE_LIMIT) != expected
    ):
        raise ValueError("existing replay map differs or lacks mode 0600. Use a fresh project root")
    return True


def validate_resolved_hydration_paths(project_root: Path, *, expected_variables: bytes | None = None) -> Path:
    """Check path types and, once computed, compare the exact private replay bytes."""
    root = project_root.absolute()
    if root.resolve(strict=True) != root or not _directory(root):
        raise ValueError("hydration requires a regular project root")
    _directory(root / "manuscript")
    if _directory(root / "docs"):
        _directory(root / "docs/manuscript")
    source = resolve_manuscript_dir(root)
    if not _directory(source):
        raise ValueError("hydration requires a regular manuscript source directory")
    entries = list(source.iterdir())
    if len(entries) > 512 or any(path.is_symlink() for path in entries):
        raise ValueError("hydration refuses linked or unbounded manuscript source entries")
    _reject_case_aliases(entries, "manuscript source")
    output = root / "output"
    destination = output / "manuscript"
    if _directory(output):
        if _directory(output / "data"):
            _check_replay_map(root, expected_variables)
        if _directory(destination):
            # Inspect each prospective name directly as well as prior and stale entries.
            _target(destination / _MANIFEST)
            for entry in entries:
                if _is_admitted(entry.name):
                    _target(destination / entry.name)
            observed = list(destination.iterdir())
            _reject_case_aliases(observed, "hydration destination")
            if len(observed) > 1024:
                raise ValueError("hydration destination exceeds its file-count budget")
            for path in observed:
                if path.is_symlink() or path.name == _MANIFEST or _is_admitted(path.name):
                    _target(path)
    if source == root / "manuscript":
        validate_hydration_paths(root, retain_variables=True)
    return source


def _variable_bytes(variables: dict[str, str] | None) -> bytes | None:
    if variables is None:
        return None
    if any(not isinstance(key, str) or not isinstance(value, str) for key, value in variables.items()):
        raise ValueError("manuscript variables require exact string keys and values")
    payload = (json.dumps(variables, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    if len(payload) > _FILE_LIMIT:
        raise ValueError("manuscript variables exceed the native reader's 8 MiB limit")
    return payload


def _prior_members(root: Path, destination: Path) -> dict[str, str]:
    """Validate every prior binding, including those for missing files."""
    manifest_path = destination / _MANIFEST
    if not _target(manifest_path):
        return {}
    try:
        raw = read_bytes_confined(root, manifest_path, max_bytes=_MANIFEST_LIMIT)
        manifest = json.loads(raw, object_pairs_hook=unique_fields)
    except (OSError, ValueError) as exc:
        raise ValueError(f"invalid hydration ownership manifest: {manifest_path}") from exc
    if (
        not isinstance(manifest, dict)
        or set(manifest) != {"schema_version", "files"}
        or manifest.get("schema_version") != _HYDRATION_SCHEMA
        or not isinstance(manifest.get("files"), dict)
        or len(manifest["files"]) > 512
    ):
        raise ValueError("hydration ownership manifest is invalid")
    for name, digest in manifest["files"].items():
        if (
            not isinstance(name, str)
            or Path(name).name != name
            or not _is_admitted(name)
            or not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
        ):
            raise ValueError("hydration ownership manifest contains an invalid file binding")
    return manifest["files"]


def _stale_hydration_members(
    root: Path, source: Path, destination: Path, current: set[str],
) -> list[tuple[Path, str]]:
    """Refuse unowned render inputs and retire only unchanged, prior-owned members."""
    previous = _prior_members(root, destination)
    if any(_target(destination / name) for name in current - previous.keys()):
        raise ValueError("unowned hydration target outside the prior manifest")
    if not _directory(destination):
        return []
    stale: list[tuple[Path, str]] = []
    for path in destination.iterdir():
        name = path.name
        if name not in current and path.suffix.lower() == ".md" and path.stem[:1].isdigit() and path.is_file():
            # Match the SDK writer and leave enabled bookends under renderer control.
            from infrastructure.transmission.transmission_bookends import (
                is_transmission_bookend,
                transmission_bookends_enabled,
            )

            if is_transmission_bookend(path) and transmission_bookends_enabled(source / "config.yaml"):
                continue
            if name not in previous:
                raise ValueError(f"unowned rendered manuscript section: {name}")
        if name not in previous or not _target(path):
            continue
        digest = previous[name]
        if hashlib.sha256(read_bytes_confined(root, path, max_bytes=_FILE_LIMIT)).hexdigest() != digest:
            raise ValueError(f"hydrated member was edited since the prior run: {name}")
        if name not in current:
            stale.append((path, digest))
    return stale


def _expected_render_bytes(root: Path, path: Path, variables: dict[str, str]) -> bytes:
    """Replay strict stage 05 substitution and check what the SDK will refresh."""
    original = read_bytes_confined(root, path, max_bytes=_FILE_LIMIT)
    if path.name.endswith(".bib"):
        # The SDK copies raw bibliographies. Only the docs adapter normalizes them.
        if path.parent != root / "manuscript" and _sanitize(original.decode("utf-8")).encode("utf-8") != original:
            raise ValueError(f"SDK refresh would change hydrated bibliography: {path.name}")
        return original
    text = original.decode("utf-8")
    if path.name == "config.yaml":
        from infrastructure.validation.content.manuscript_config import unresolved_config_text_tokens

        if unresolved_config_text_tokens(text):
            raise ValueError("Unresolved config tokens in render input")
        return _sanitize(text).encode("utf-8")
    result = _sanitize(inject_variables(text, variables, filename=path.name))
    if path.name == "preamble.md" and result != _sanitize(text):
        raise ValueError("SDK refresh would replace the hydrated preamble")
    return result.encode("utf-8")


def require_render_roster(
    project_root: Path, variables: dict[str, str], *, before_hydration: bool = False,
) -> None:
    """Verify current render bytes, allowing planned changes only during preflight."""
    from infrastructure.rendering.manuscript_discovery import discover_manuscript_files
    from infrastructure.transmission.transmission_bookends import (
        TRANSMISSION_BOOKEND_FILENAMES,
        transmission_bookends_enabled,
    )

    root = project_root.absolute()
    source = validate_resolved_hydration_paths(root)
    destination = root / "output/manuscript"
    if not before_hydration:
        variable_bytes = _variable_bytes(variables)
        if variable_bytes is None or not _check_replay_map(root, variable_bytes):
            raise ValueError("Missing private replay map for hydrated render inputs")

    # The SDK refreshes all top-level bibliographies, even those its native
    # hydration writer cannot own. Discovery omits these files and the preamble.
    entries = list(source.iterdir())
    members = {path.name for path in entries if path.is_file() and _is_admitted(path.name)}
    auxiliaries = {path.name for path in entries if _is_auxiliary(path.name)}
    if not auxiliaries <= members:
        raise ValueError("SDK render auxiliaries must be regular source files")
    present = (
        {path.name for path in destination.iterdir() if _is_auxiliary(path.name)} if _directory(destination) else set()
    )
    if source == root / "manuscript" and (auxiliaries | present) - _AUXILIARY_NAMES:
        raise ValueError("Native hydration cannot own additional SDK render input bibliographies")
    chapters = members - auxiliaries
    if not chapters or chapters & TRANSMISSION_BOOKEND_FILENAMES:
        raise ValueError("Render inputs require source chapters separate from transmission bookends")

    expected = {destination / name for name in chapters}
    retiring: set[Path] = set()
    if before_hydration:
        # Refuse conflicting SDK refreshes before any write. Missing current
        # inputs may appear and verified prior members may retire.
        for name in auxiliaries:
            _expected_render_bytes(root, source / name, variables)
        retiring = {path for path, _ in _stale_hydration_members(root, source, destination, members)}
        if not _directory(destination):
            return
        expected.update(retiring)
    else:
        owned = _prior_members(root, destination)
        if set(owned) != members:
            raise ValueError("Render inputs differ from the source and hydration manifest")
        for name, digest in owned.items():
            path = destination / name
            if not _target(path):
                raise ValueError(f"Missing hydrated render input: {name}")
            content = read_bytes_confined(root, path, max_bytes=_FILE_LIMIT)
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError(f"Changed hydrated render input: {name}")
            if content != _expected_render_bytes(root, source / name, variables):
                raise ValueError(f"Stale hydrated render input: {name}")

    if present - auxiliaries - {path.name for path in retiring}:
        raise ValueError("Unowned SDK render input auxiliary file")
    config = destination / "config.yaml"
    bookends = {destination / name for name in TRANSMISSION_BOOKEND_FILENAMES if _target(destination / name)}
    if (
        bookends
        and transmission_bookends_enabled(source / "config.yaml")
        and (before_hydration or transmission_bookends_enabled(config))
    ):
        expected.update(bookends)
    discovered = discover_manuscript_files(destination)
    actual = set(discovered)
    if len(discovered) != len(actual) or actual - expected or (not before_hydration and expected - actual):
        raise ValueError("SDK render inputs differ from the reviewed chapters and enabled bookends")


def hydrate_resolved_manuscript_tree(
    project_root: Path,
    render: Callable[[str, str], str],
    *,
    dry_run: bool = False,
    variables: dict[str, str] | None = None,
) -> tuple[int, int]:
    """Hydrate the resolved manuscript source into ``output/manuscript/``.

    Returns ``(files_changed, tokens_injected)``. A dry run validates the
    source and renders every file without writing to ``output/``.
    """
    root = Path(project_root).absolute()
    variable_bytes = _variable_bytes(variables)
    source = validate_resolved_hydration_paths(root, expected_variables=variable_bytes)
    if source == root / "manuscript":
        current = {path.name for path in source.iterdir() if _is_admitted(path.name)}
        _stale_hydration_members(root, source, root / "output/manuscript", current)
        # The SDK handles source ownership and bookends. Keep the private map
        # out of its general-purpose writer so both layouts write it as 0600.
        def checked_render(name: str, text: str) -> str:
            result = render(name, text)
            if validate_resolved_hydration_paths(root, expected_variables=variable_bytes) != source:
                raise ValueError("manuscript source changed during hydration")
            return result

        counts = hydrate_manuscript_tree(root, checked_render, dry_run=dry_run)
    else:
        counts = _hydrate_docs(root, source, render, dry_run=dry_run, variable_bytes=variable_bytes)
    if variable_bytes is not None and not dry_run and not _check_replay_map(root, variable_bytes):
        atomic_write_bytes_confined(root, root / "output/data" / _VARIABLES, variable_bytes, mode=0o600)
    return counts


def _hydrate_docs(
    root: Path, source: Path, render: Callable[[str, str], str], *, dry_run: bool, variable_bytes: bytes | None,
) -> tuple[int, int]:
    destination = root / "output/manuscript"
    changed = injected = total = 0
    prepared: dict[str, bytes] = {}
    originals: dict[str, bytes] = {}
    for path in sorted(source.iterdir()):
        if path.name in EXCLUDED_DOC_FILENAMES or not _is_admitted(path.name):
            continue
        original = read_bytes_confined(root, path, max_bytes=_FILE_LIMIT)
        originals[path.name] = original
        text = original.decode("utf-8")
        if path.suffix == ".md":
            result = render(path.name, text)
            if not isinstance(result, str):
                raise ValueError("manuscript renderer must return text")
            result = _sanitize(result)
            changed += result != text
            injected += len(_TOKEN_RE.findall(text)) - len(_TOKEN_RE.findall(result))
        else:
            result = _sanitize(text)
        payload = result.encode("utf-8")
        total += max(len(original), len(payload))
        if len(payload) > _FILE_LIMIT or total > _TOTAL_LIMIT:
            raise ValueError("hydration exceeds its byte budget")
        prepared[path.name] = payload

    if validate_resolved_hydration_paths(root, expected_variables=variable_bytes) != source:
        raise ValueError("manuscript source changed during hydration")
    for name, content in originals.items():
        if read_bytes_confined(root, source / name) != content:
            raise ValueError(f"hydration source changed: {name}")
    stale = _stale_hydration_members(root, source, destination, set(prepared))
    manifest = {
        "schema_version": _HYDRATION_SCHEMA,
        "files": {name: hashlib.sha256(content).hexdigest() for name, content in sorted(prepared.items())},
    }
    manifest_bytes = (json.dumps(manifest, sort_keys=True) + "\n").encode("utf-8")
    if len(manifest_bytes) > _MANIFEST_LIMIT:
        raise ValueError("hydration ownership manifest exceeds its byte budget")
    if dry_run:
        return changed, injected

    for name, content in prepared.items():
        atomic_write_bytes_confined(root, destination / name, content)
    for path, digest in stale:
        if not _target(path) or hashlib.sha256(read_bytes_confined(root, path)).hexdigest() != digest:
            raise ValueError(f"stale hydrated member changed before removal: {path.name}")
        unlink_confined(root, path)
    atomic_write_bytes_confined(root, destination / _MANIFEST, manifest_bytes)
    return changed, injected
