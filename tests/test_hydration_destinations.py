"""Exercise real hydration paths using temporary files in both project layouts."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path

import pytest

from infrastructure.rendering.manuscript_discovery import discover_manuscript_files

from template_literature_meta_analysis.manuscript.variables.hydration import (
    hydrate_resolved_manuscript_tree,
    require_render_roster,
)

_LAYOUTS = ["manuscript", "docs/manuscript"]
_VARIABLES = {"TOPIC": "original"}


def _tree(root: Path) -> dict[str, tuple[int, int, int, bytes | str]]:
    snapshot = {}
    for path in root.rglob("*"):
        info = path.lstat()
        payload: bytes | str = ""
        if stat.S_ISREG(info.st_mode):
            payload = path.read_bytes()
        elif stat.S_ISLNK(info.st_mode):
            payload = os.readlink(path)
        snapshot[str(path.relative_to(root))] = info.st_mode, info.st_ino, info.st_nlink, payload
    return snapshot


def _project(tmp_path: Path, layout: str, *, hydrated: bool = True) -> Path:
    project = tmp_path.resolve() / "report"
    source = project / layout
    source.mkdir(parents=True)
    (source / "00_early.md").write_text("First {{TOPIC}}\n")
    (source / "99_late.md").write_text("Last {{TOPIC}}\n")
    (source / "config.yaml").write_text("project_config: {}\n")
    (source / "references.bib").write_text("% Generated for this test\n")
    (source / "preamble.md").write_text("Preamble\n")
    if not hydrated:
        return project
    _hydrate(project, "original")
    destination = project / "output/manuscript"
    (destination / "unrelated.txt").write_bytes(b"preserve me")
    return project


def _hydrate(project: Path, topic: str, *, dry_run: bool = False) -> tuple[int, int]:
    return hydrate_resolved_manuscript_tree(
        project, lambda _name, text: text.replace("{{TOPIC}}", topic),
        variables={"TOPIC": topic}, dry_run=dry_run,
    )


def _must_preserve(tmp_path: Path, project: Path, *, match: str | None = None) -> None:
    before = _tree(tmp_path)
    for dry_run in (True, False):
        # Keep the requested map constant so its preflight cannot mask another failure.
        with pytest.raises(ValueError, match=match):
            _hydrate(project, "original", dry_run=dry_run)
        assert _tree(tmp_path) == before


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("target", [
    "manuscript/99_late.md", "manuscript/references.bib", "manuscript/config.yaml",
    "manuscript/preamble.md", "manuscript/hydration_manifest.json", "data/manuscript_variables.json",
])
@pytest.mark.parametrize("obstacle", ["symlink", "dangling", "hardlink", "directory", "fifo"])
def test_invalid_target_never_changes_an_earlier_member(
    tmp_path: Path, layout: str, target: str, obstacle: str,
) -> None:
    if obstacle == "fifo" and not hasattr(os, "mkfifo"):
        pytest.skip("Requires a filesystem with named pipes")
    project = _project(tmp_path, layout)
    path = project / "output" / target
    saved = tmp_path / "saved"
    path.rename(saved)
    if obstacle == "symlink":
        path.symlink_to(saved)
    elif obstacle == "dangling":
        path.symlink_to(tmp_path / "missing")
    elif obstacle == "hardlink":
        path.hardlink_to(saved)
    elif obstacle == "directory":
        path.mkdir()
    else:
        os.mkfifo(path)
    _must_preserve(tmp_path, project)


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("target", ["output", "output/data", "output/manuscript"])
@pytest.mark.parametrize("obstacle", ["linked", "occupied"])
def test_output_components_checked_before_any_write(tmp_path: Path, layout: str, target: str, obstacle: str) -> None:
    project = _project(tmp_path, layout)
    path = project / target
    saved = tmp_path / "original"
    path.rename(saved)
    if obstacle == "linked":
        path.symlink_to(saved, target_is_directory=True)
    else:
        path.write_bytes(b"preserve occupied directory")
    _must_preserve(tmp_path, project)


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("defect", ["edited", "linked", "unowned", "bad_digest"])
def test_invalid_prior_ownership_is_rejected_before_replacement(tmp_path: Path, layout: str, defect: str) -> None:
    project = _project(tmp_path, layout)
    destination = project / "output/manuscript"
    late = destination / "99_late.md"
    (project / layout / late.name).rename(tmp_path / "retired.md")
    manifest = destination / "hydration_manifest.json"
    previous = json.loads(manifest.read_bytes())
    if defect == "edited":
        late.write_text("Preserve user edit\n")
    elif defect == "linked":
        late.rename(tmp_path / "saved.md")
        late.symlink_to(tmp_path / "saved.md")
    else:
        if defect == "unowned":
            unrelated = destination / "unrelated.txt"
            previous["files"]["unrelated.txt"] = hashlib.sha256(unrelated.read_bytes()).hexdigest()
        else:
            previous["files"][late.name] = "invalid"
        manifest.write_text(json.dumps(previous))
    _must_preserve(tmp_path, project)


@pytest.mark.parametrize("layout", _LAYOUTS)
def test_replay_map_is_prepared_before_any_writes_and_private_on_success(tmp_path: Path, layout: str) -> None:
    project = _project(tmp_path, layout)
    before = _tree(tmp_path)
    for dry_run in (True, False):
        with pytest.raises(ValueError, match="string keys"):
            hydrate_resolved_manuscript_tree(
                project, lambda _name, text: text.upper(), dry_run=dry_run, variables={"invalid": 42},
            )
        assert _tree(tmp_path) == before
        with pytest.raises(ValueError, match="existing replay map"):
            _hydrate(project, "revised", dry_run=dry_run)
        assert _tree(tmp_path) == before

    replay = project / "output/data/manuscript_variables.json"
    identity = replay.stat()
    assert _hydrate(project, "original", dry_run=True) == (2, 2)
    assert _tree(tmp_path) == before
    assert _hydrate(project, "original") == (2, 2)
    assert os.path.samestat(identity, replay.stat())
    assert json.loads(replay.read_bytes()) == {"TOPIC": "original"}
    assert stat.S_IMODE(replay.stat().st_mode) == 0o600 and replay.stat().st_nlink == 1
    assert (project / "output/manuscript/00_early.md").read_text() == "First original\n"
    assert (project / "output/manuscript/unrelated.txt").read_bytes() == b"preserve me"


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("hydrated", [False, True], ids=["first", "prior"])
@pytest.mark.parametrize("defect", ["edit", "unrelated", "format", "permissions"])
def test_existing_regular_replay_map_is_preserved(
    tmp_path: Path, layout: str, hydrated: bool, defect: str,
) -> None:
    project = _project(tmp_path, layout, hydrated=hydrated)
    replay = project / "output/data/manuscript_variables.json"
    replay.parent.mkdir(parents=True, exist_ok=True)
    contents = {
        "edit": b'{"TOPIC": "user edit"}\n',
        "unrelated": b"preserve my own file\n",
        "format": b'{"TOPIC":"original"}\n',
        "permissions": b'{"TOPIC": "original"}\n',
    }
    replay.write_bytes(contents[defect])
    replay.chmod(0o644 if defect == "permissions" else 0o600)
    _must_preserve(tmp_path, project, match="existing replay map")


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("hydrated", [False, True], ids=["first", "prior"])
@pytest.mark.parametrize("name", ["09_old.md", "7_legacy.MD", "00_00_transmission_begin.md"])
def test_unowned_numbered_section_blocks_hydration(
    tmp_path: Path, layout: str, hydrated: bool, name: str,
) -> None:
    project = _project(tmp_path, layout, hydrated=hydrated)
    destination = project / "output/manuscript"
    destination.mkdir(parents=True, exist_ok=True)
    (destination / name).write_text("Preserve this unowned chapter\n")
    _must_preserve(tmp_path, project, match="unowned rendered manuscript section")


@pytest.mark.parametrize("layout", _LAYOUTS)
def test_enabled_bookends_and_notes_remain_outside_hydration(tmp_path: Path, layout: str) -> None:
    project = _project(tmp_path, layout)
    (project / layout / "config.yaml").write_text("publication:\n  transmission_bookends:\n    enabled: true\n")
    destination = project / "output/manuscript"
    names = ("00_00_transmission_begin.md", "99_zz_transmission_end.md", "notes.md")
    for name in names:
        (destination / name).write_text("Renderer or user content\n")
    manifest = destination / "hydration_manifest.json"
    previous = json.loads(manifest.read_bytes())
    # A prior receipt cannot confer ownership of an enabled renderer bookend.
    previous["files"][names[0]] = "0" * 64
    manifest.write_text(json.dumps(previous))
    before = _tree(tmp_path)
    assert _hydrate(project, "original", dry_run=True) == (2, 2)
    assert _tree(tmp_path) == before
    assert _hydrate(project, "original") == (2, 2)
    after = _tree(tmp_path)
    for name in names:
        key = str((destination / name).relative_to(tmp_path.resolve()))
        assert after[key] == before[key]
    assert set(names).isdisjoint(json.loads(manifest.read_bytes())["files"])
    with pytest.raises(ValueError, match="SDK render inputs"):
        require_render_roster(project, _VARIABLES)
    assert _tree(tmp_path) == after
    (destination / "notes.md").rename(tmp_path / "notes.md")
    clean = _tree(tmp_path)
    require_render_roster(project, _VARIABLES, before_hydration=True)
    require_render_roster(project, _VARIABLES)
    assert [path.name for path in discover_manuscript_files(destination)] == [
        names[0], "00_early.md", "99_late.md", names[1],
    ]
    assert _tree(tmp_path) == clean


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("hydrated", [False, True], ids=["first", "prior"])
@pytest.mark.parametrize("name", ["notes.md", "S01_extra.md", "extra.tex"])
def test_render_gate_preserves_unowned_sdk_inputs(
    tmp_path: Path, layout: str, hydrated: bool, name: str,
) -> None:
    project = _project(tmp_path, layout, hydrated=hydrated)
    destination = project / "output/manuscript"
    destination.mkdir(parents=True, exist_ok=True)
    sentinel = destination / name
    sentinel.write_bytes(b"Unreviewed material\n")
    identity = sentinel.stat()
    assert sentinel in discover_manuscript_files(destination)
    before = _tree(tmp_path)
    with pytest.raises(ValueError, match="SDK render inputs"):
        require_render_roster(project, _VARIABLES, before_hydration=True)
    assert _tree(tmp_path) == before
    # Low-level hydration preserves unrelated files. It cannot authorize a render.
    assert _hydrate(project, "original") == (2, 2)
    assert sentinel.read_bytes() == b"Unreviewed material\n"
    assert os.path.samestat(identity, sentinel.stat()) and identity.st_mtime_ns == sentinel.stat().st_mtime_ns
    before = _tree(tmp_path)
    with pytest.raises(ValueError, match="SDK render inputs"):
        require_render_roster(project, _VARIABLES)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("hydrated", [False, True], ids=["first", "prior"])
@pytest.mark.parametrize("name", ["extra.bib", "duplicate.bib", "preamble.md"])
def test_render_gate_preserves_unowned_auxiliaries(
    tmp_path: Path, layout: str, hydrated: bool, name: str,
) -> None:
    project = _project(tmp_path, layout, hydrated=False)
    source = project / layout
    (source / "references.bib").write_bytes(b"@misc{shared, title={Approved}}\n")
    if name == "preamble.md":
        (source / name).rename(tmp_path / name)
    if hydrated:
        _hydrate(project, "original")
        require_render_roster(project, _VARIABLES)
    destination = project / "output/manuscript"
    destination.mkdir(parents=True, exist_ok=True)
    sentinel = destination / name
    payload = {
        "extra.bib": b"@misc{extra, title={Unreviewed}}\n",
        "duplicate.bib": b"@misc{SHARED, title={Conflicting}}\n",
        "preamble.md": b"Unreviewed preamble\n",
    }[name]
    sentinel.write_bytes(payload)
    identity = sentinel.stat()
    assert sentinel not in discover_manuscript_files(destination)
    for preflight in (True, False):
        if not preflight:
            # Low-level hydration may preserve unrelated files without approving them.
            _hydrate(project, "original")
        before = _tree(tmp_path)
        with pytest.raises(ValueError, match="SDK render input"):
            require_render_roster(project, _VARIABLES, before_hydration=preflight)
        assert _tree(tmp_path) == before
        assert sentinel.read_bytes() == payload and os.path.samestat(identity, sentinel.stat())
        assert sentinel.stat().st_mtime_ns == identity.st_mtime_ns


@pytest.mark.parametrize("layout", _LAYOUTS)
def test_second_source_bibliography_requires_writer_ownership(tmp_path: Path, layout: str) -> None:
    project = _project(tmp_path, layout, hydrated=False)
    extra = project / layout / "second.bib"
    extra.write_bytes(b"@misc{second, title={Second source}}\r\n")
    before = _tree(tmp_path)
    if layout == "manuscript":
        with pytest.raises(ValueError, match="Native hydration"):
            require_render_roster(project, _VARIABLES, before_hydration=True)
        assert _tree(tmp_path) == before
        _hydrate(project, "original")
        assert not (project / "output/manuscript" / extra.name).exists()
        with pytest.raises(ValueError, match="Native hydration"):
            require_render_roster(project, _VARIABLES)
        return

    require_render_roster(project, _VARIABLES, before_hydration=True)
    assert _tree(tmp_path) == before
    _hydrate(project, "original")
    copied = project / "output/manuscript" / extra.name
    assert copied.read_bytes() == extra.read_bytes()
    manifest = json.loads((copied.parent / "hydration_manifest.json").read_bytes())
    assert manifest["files"][extra.name] == hashlib.sha256(extra.read_bytes()).hexdigest()
    require_render_roster(project, _VARIABLES, before_hydration=True)
    require_render_roster(project, _VARIABLES)


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("name", ["references.bib", "preamble.md"])
def test_auxiliary_retirement_requires_unchanged_receipt(tmp_path: Path, layout: str, name: str) -> None:
    project = _project(tmp_path, layout)
    (project / layout / name).rename(tmp_path / name)
    pending = project / "output/manuscript" / name
    before = _tree(tmp_path)
    require_render_roster(project, _VARIABLES, before_hydration=True)
    with pytest.raises(ValueError, match="differ from the source"):
        require_render_roster(project, _VARIABLES)
    assert _tree(tmp_path) == before
    saved = pending.read_bytes()
    pending.write_bytes(b"preserve this edit")
    edited = _tree(tmp_path)
    with pytest.raises(ValueError, match="edited since the prior run"):
        require_render_roster(project, _VARIABLES, before_hydration=True)
    assert _tree(tmp_path) == edited
    pending.write_bytes(saved)
    _hydrate(project, "original")
    assert not pending.exists()
    require_render_roster(project, _VARIABLES)


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("name", ["00_early.md", "config.yaml", "preamble.md", "references.bib"])
def test_render_gate_replays_normalized_current_source(tmp_path: Path, layout: str, name: str) -> None:
    project = _project(tmp_path, layout, hydrated=False)
    chapter = project / layout / "00_early.md"
    chapter.write_bytes(b"First {{TOPIC}} /home/synthetic/report\r\n")
    _hydrate(project, "original")
    assert (project / "output/manuscript" / chapter.name).read_bytes() == b"First original <home>/report\r\n"
    require_render_roster(project, _VARIABLES)
    path = project / layout / name
    path.write_bytes(path.read_bytes() + (b"% Revised source\n" if name.endswith(".bib") else b"# Revised source\n"))
    before = _tree(tmp_path)
    with pytest.raises(ValueError, match="Stale hydrated render input"):
        require_render_roster(project, _VARIABLES)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("layout, name, content", [
    ("manuscript", "preamble.md", b"Preamble {{TOPIC}}\n"),
    ("docs/manuscript", "preamble.md", b"Preamble {{TOPIC}}\n"),
    ("docs/manuscript", "references.bib", b"% /home/synthetic/report\n"),
])
def test_sdk_refresh_must_preserve_hydrated_bytes(
    tmp_path: Path, layout: str, name: str, content: bytes,
) -> None:
    project = _project(tmp_path, layout, hydrated=False)
    (project / layout / name).write_bytes(content)
    for preflight in (True, False):
        if not preflight:
            _hydrate(project, "original")
        before = _tree(tmp_path)
        with pytest.raises(ValueError, match="SDK refresh"):
            require_render_roster(project, _VARIABLES, before_hydration=preflight)
        assert _tree(tmp_path) == before


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("defect", [
    "missing", "edited", "unbound", "new_source", "disabled_bookend", "source_only_bookend",
])
def test_render_gate_requires_exact_current_roster(tmp_path: Path, layout: str, defect: str) -> None:
    project = _project(tmp_path, layout)
    destination = project / "output/manuscript"
    require_render_roster(project, _VARIABLES)
    chapter = destination / "99_late.md"
    if defect == "missing":
        chapter.rename(tmp_path / chapter.name)
    elif defect == "edited":
        chapter.write_text("Edited after hydration\n")
    elif defect == "unbound":
        manifest = destination / "hydration_manifest.json"
        receipt = json.loads(manifest.read_bytes())
        del receipt["files"][chapter.name]
        manifest.write_text(json.dumps(receipt))
    elif defect == "new_source":
        (project / layout / "03_more.md").write_text("New source\n")
    else:
        (destination / "99_zz_transmission_end.md").write_text("Disabled\n")
        if defect == "source_only_bookend":
            (project / layout / "config.yaml").write_text("publication:\n  transmission_bookends:\n    enabled: true\n")
    before = _tree(tmp_path)
    with pytest.raises(ValueError, match="(?i)render input"):
        require_render_roster(project, _VARIABLES)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("defect", ["edited", "no_receipt", "unowned"])
def test_reuse_preserves_edited_or_unowned_current_targets(tmp_path: Path, layout: str, defect: str) -> None:
    project = _project(tmp_path, layout)
    destination = project / "output/manuscript"
    chapter = destination / "99_late.md"
    manifest = destination / "hydration_manifest.json"
    if defect == "edited":
        chapter.write_bytes(b"retain these user edits")
    elif defect == "no_receipt":
        manifest.rename(tmp_path / "saved_manifest.json")
    else:
        previous = json.loads(manifest.read_bytes())
        del previous["files"][chapter.name]
        manifest.write_text(json.dumps(previous))
    _must_preserve(tmp_path, project)


_ALIASES = [
    ("config.yaml", "Config.yaml"),
    ("preamble.md", "Preamble.md"),
    ("references.bib", "References.bib"),
]


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("canonical, alias", _ALIASES)
@pytest.mark.parametrize("hydrated", [False, True], ids=["first", "prior"])
def test_render_gate_rejects_source_case_aliases(
    tmp_path: Path, layout: str, canonical: str, alias: str, hydrated: bool,
) -> None:
    project = _project(tmp_path, layout, hydrated=hydrated)
    source = project / layout
    (source / canonical).rename(source / alias)
    before = _tree(tmp_path)
    _must_preserve(tmp_path, project, match="case alias")
    for preflight in (True, False):
        with pytest.raises(ValueError, match="case alias"):
            require_render_roster(project, _VARIABLES, before_hydration=preflight)
        assert _tree(tmp_path) == before


@pytest.mark.parametrize("layout", _LAYOUTS)
@pytest.mark.parametrize("canonical, alias", _ALIASES)
@pytest.mark.parametrize("hydrated", [False, True], ids=["first", "prior"])
def test_render_gate_rejects_destination_case_aliases(
    tmp_path: Path, layout: str, canonical: str, alias: str, hydrated: bool,
) -> None:
    project = _project(tmp_path, layout, hydrated=hydrated)
    source = project / layout
    destination = project / "output/manuscript"
    (source / canonical).unlink()
    if hydrated:
        (destination / canonical).rename(destination / alias)
    else:
        destination.mkdir(parents=True, exist_ok=True)
        (destination / alias).write_text("Unowned alias content\n")
    before = _tree(tmp_path)
    for preflight in (True, False):
        with pytest.raises(ValueError, match="case alias"):
            require_render_roster(project, _VARIABLES, before_hydration=preflight)
        assert _tree(tmp_path) == before


def test_mixed_case_bibliography_name_remains_supported(tmp_path: Path) -> None:
    project = _project(tmp_path, "docs/manuscript", hydrated=False)
    extra = project / "docs/manuscript" / "ExtraRefs.bib"
    extra.write_bytes(b"@misc{mixed, title={Supported mixed case}}\n")
    before = _tree(tmp_path)
    require_render_roster(project, _VARIABLES, before_hydration=True)
    assert _tree(tmp_path) == before
    _hydrate(project, "original")
    copied = project / "output/manuscript" / extra.name
    assert copied.read_bytes() == extra.read_bytes()
    require_render_roster(project, _VARIABLES)
