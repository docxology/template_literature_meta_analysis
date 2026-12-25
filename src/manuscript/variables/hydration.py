"""Project-local hydration for a manuscript tree resolved outside ``manuscript/``.

The shared renderer hydrates only the conventional ``<project>/manuscript``
directory. Standalone checkouts keep the manuscript source in
``docs/manuscript/``, so this module provides the equivalent admission, strict
substitution, and destination layout for that resolved source directory.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path

from template_literature_meta_analysis.config import resolve_manuscript_dir

EXCLUDED_DOC_FILENAMES: frozenset[str] = frozenset(
    {"AGENTS.md", "MANUSCRIPT_STATUS.md", "README.md", "SYNTAX.md"}
)
_AUXILIARY_NAMES: frozenset[str] = frozenset({"config.yaml", "preamble.md", "references.bib"})
_HYDRATION_SCHEMA = "template-hydrated-manuscript/v1"
_TOKEN_RE = re.compile(r"\{\{([A-Z][A-Z0-9_]*)\}\}")


def _is_admitted(name: str) -> bool:
    return (
        name in _AUXILIARY_NAMES
        or name.endswith(".bib")
        or re.fullmatch(r"[0-9]{2}[a-z]?_.+\.md", name) is not None
    )


def _sanitize(text: str) -> str:
    try:
        from infrastructure.core.files.portability import sanitize_machine_local_text
    except ImportError:  # pragma: no cover - standalone fallback without the platform SDK
        return text
    return sanitize_machine_local_text(text)


def _stale_hydration_members(destination: Path, current: set[str]) -> list[tuple[Path, str]]:
    """Return prior-owned hydrated files that the current source no longer produces.

    Only files bound by the previous ``hydration_manifest.json`` are eligible
    for removal; unrelated files in ``output/manuscript/`` are never touched.
    """
    manifest_path = destination / "hydration_manifest.json"
    if not manifest_path.exists():
        return []
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"invalid hydration ownership manifest: {manifest_path}") from exc
    if (
        not isinstance(manifest, dict)
        or set(manifest) != {"schema_version", "files"}
        or manifest.get("schema_version") != _HYDRATION_SCHEMA
        or not isinstance(manifest.get("files"), dict)
    ):
        raise ValueError("hydration ownership manifest is invalid")
    stale: list[tuple[Path, str]] = []
    for name, digest in manifest["files"].items():
        if (
            not isinstance(name, str)
            or Path(name).name != name
            or not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
        ):
            raise ValueError("hydration ownership manifest contains an invalid file binding")
        if name in current:
            continue
        path = destination / name
        if not path.exists():
            continue
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"stale hydrated member is not a regular file: {name}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"stale hydrated member was edited since the prior run: {name}")
        stale.append((path, digest))
    return stale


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
    source = resolve_manuscript_dir(root)
    if not source.is_dir() or source.is_symlink():
        raise ValueError(f"hydration requires a regular manuscript source directory: {source}")
    entries = sorted(source.iterdir())
    if len(entries) > 512 or any(path.is_symlink() for path in entries):
        raise ValueError("hydration refuses linked or unbounded manuscript source entries")
    output = root / "output"
    destination = output / "manuscript"
    for directory in (output, destination):
        if directory.is_symlink() or directory.exists() and not directory.is_dir():
            raise ValueError("hydration refuses linked or non-directory output paths")

    changed = 0
    injected = 0
    prepared: dict[str, bytes] = {}
    for path in entries:
        if not path.is_file() or path.name in EXCLUDED_DOC_FILENAMES or not _is_admitted(path.name):
            continue
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".md":
            result = render(path.name, text)
            if not isinstance(result, str):
                raise ValueError("manuscript renderer must return text")
            result = _sanitize(result)
            changed += result != text
            injected += len(_TOKEN_RE.findall(text)) - len(_TOKEN_RE.findall(result))
            prepared[path.name] = result.encode("utf-8")
        else:
            prepared[path.name] = _sanitize(text).encode("utf-8")

    if dry_run:
        _stale_hydration_members(destination, set(prepared))
        return changed, injected

    stale = _stale_hydration_members(destination, set(prepared))
    destination.mkdir(parents=True, exist_ok=True)
    for name, content in prepared.items():
        (destination / name).write_bytes(content)
    for path, digest in stale:
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"stale hydrated member changed before removal: {path.name}")
        path.unlink()
    manifest = {
        "schema_version": _HYDRATION_SCHEMA,
        "files": {name: hashlib.sha256(content).hexdigest() for name, content in sorted(prepared.items())},
    }
    (destination / "hydration_manifest.json").write_text(json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8")
    if variables is not None:
        variable_bytes = (
            json.dumps(variables, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
        ).encode("utf-8")
        data_dir = output / "data"
        if data_dir.is_symlink() or data_dir.exists() and not data_dir.is_dir():
            raise ValueError("manuscript variables require a data directory")
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "manuscript_variables.json").write_bytes(variable_bytes)
    return changed, injected