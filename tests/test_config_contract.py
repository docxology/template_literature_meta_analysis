"""Cross-file contracts for the live and example manuscript configuration."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
import yaml

from template_literature_meta_analysis.config import resolve_manuscript_dir


PROJECT_ROOT = Path(__file__).resolve().parent.parent
MANUSCRIPT_DIR = resolve_manuscript_dir(PROJECT_ROOT)
CONFIG_PATHS = (
    MANUSCRIPT_DIR / "config.yaml",
    MANUSCRIPT_DIR / "config.yaml.example",
)
DEFAULT_ANALYSIS_SCRIPTS = [
    "02_meta_analysis_pipeline.py",
    "04_generate_figures.py",
    "05_inject_variables.py",
]
ENGINE_KEYS = {
    "arxiv",
    "semantic_scholar",
    "openalex",
    "crossref",
    "pubmed",
    "sovietrxiv",
    "chinarxiv",
    "europepmc",
    "biorxiv",
    "medrxiv",
}


def _load(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _mapping_paths(value: Mapping[str, Any], prefix: tuple[str, ...] = ()) -> set[tuple[str, ...]]:
    paths: set[tuple[str, ...]] = set()
    for key, child in value.items():
        path = (*prefix, str(key))
        paths.add(path)
        if isinstance(child, Mapping):
            paths.update(_mapping_paths(child, path))
    return paths


def test_config_example_covers_every_nested_mapping_key() -> None:
    """The copyable example must not silently omit live nested features."""
    live = _load(CONFIG_PATHS[0])
    example = _load(CONFIG_PATHS[1])
    missing = _mapping_paths(live) - _mapping_paths(example)
    assert not missing, "config.yaml.example lacks nested keys: " + ", ".join(
        ".".join(path) for path in sorted(missing)
    )


def test_standard_overview_stays_out_of_paper_chapters(tmp_path: Path) -> None:
    from infrastructure.rendering.manuscript_discovery import discover_manuscript_files
    from template_literature_meta_analysis.manuscript.variables.hydration import (
        hydrate_resolved_manuscript_tree,
    )

    live, example = map(_load, CONFIG_PATHS)
    assert live["files"] == example["files"] == [
        "standard/standard_overview.md",
        "06_appendix_tooling.md",
        "99_references.md",
    ]
    source = shutil.copytree(MANUSCRIPT_DIR, tmp_path / "docs" / "manuscript")
    assert all((source / name).is_file() for name in live["files"])
    # Exercise file selection and ownership independently of token substitution.
    hydrate_resolved_manuscript_tree(tmp_path, lambda _name, text: text)
    chapters = sorted(path.name for path in source.glob("[0-9][0-9]*.md"))
    assert chapters and chapters[-1] == "99_references.md"
    for directory in (source, tmp_path / "output" / "manuscript"):
        discovered = discover_manuscript_files(directory)
        assert [path.relative_to(directory).as_posix() for path in discovered] == chapters


@pytest.mark.parametrize("config_path", CONFIG_PATHS, ids=("live", "example"))
def test_default_analysis_allowlist_is_offline_and_variable_injection_is_last(
    config_path: Path,
) -> None:
    config = _load(config_path)
    assert config["analysis"]["scripts"] == DEFAULT_ANALYSIS_SCRIPTS


@pytest.mark.parametrize("config_path", CONFIG_PATHS, ids=("live", "example"))
def test_search_config_declares_all_ten_engine_toggles(config_path: Path) -> None:
    config = _load(config_path)
    engines = config["project_config"]["search"]["engines"]
    assert set(engines) == ENGINE_KEYS
    assert all(enabled is True for enabled in engines.values())


@pytest.mark.parametrize("config_path", CONFIG_PATHS, ids=("live", "example"))
def test_declared_stage_order_respects_fulltext_dependencies(config_path: Path) -> None:
    config = _load(config_path)
    stages = config["project_config"]["pipeline_stages"]
    scripts = [stage["script"] for stage in stages]

    assert scripts.index("11_fulltext_download.py") < scripts.index("10_reproducibility_assessment.py")
    assert scripts[-1] == "05_inject_variables.py"

    fulltext = next(stage for stage in stages if stage["script"] == "11_fulltext_download.py")
    reproducibility = next(stage for stage in stages if stage["script"] == "10_reproducibility_assessment.py")
    assert "output/fulltext/" in fulltext["outputs"]
    assert "output/fulltext/" in reproducibility["inputs"]


@pytest.mark.parametrize("config_path", CONFIG_PATHS, ids=("live", "example"))
@pytest.mark.parametrize("layout", ["manuscript", "docs/manuscript"])
def test_platform_discovers_only_the_retained_profile(tmp_path: Path, layout: str, config_path: Path) -> None:
    from infrastructure.core.script_discovery import discover_analysis_scripts

    project = tmp_path.resolve() / "retained"
    source = project / layout
    source.mkdir(parents=True)
    (source / "00_section.md").write_text("A generated section.\n")
    shutil.copyfile(config_path, source / "config.yaml")
    scripts = project / "scripts"
    scripts.mkdir()
    for path in (PROJECT_ROOT / "scripts").glob("*.py"):
        shutil.copyfile(path, scripts / path.name)
    assert (scripts / "06_fulltext_assessment.py").is_file()
    assert discover_analysis_scripts(tmp_path.resolve(), project_dir=project) == [
        scripts / name for name in DEFAULT_ANALYSIS_SCRIPTS
    ]


def test_retained_manifest_binds_live_configuration_and_options() -> None:
    from template_literature_meta_analysis.retained_inputs import RETAINED_FILES, RETAINED_OPTIONS

    manifest = json.loads((MANUSCRIPT_DIR / "retained_inputs.json").read_text(encoding="utf-8"))
    assert manifest["schema"] == "retained-analysis/v2"
    assert manifest["config_sha256"] == hashlib.sha256(CONFIG_PATHS[0].read_bytes()).hexdigest()
    assert manifest["recorded_config_sha256"] != manifest["config_sha256"]
    assert set(manifest["data_sha256"]) == RETAINED_FILES and len(RETAINED_FILES) == 8
    assert manifest["analysis_options"] == RETAINED_OPTIONS == {
        "min_year": 2000, "max_features": 500, "n_topics": 5, "seed": 42,
    }
