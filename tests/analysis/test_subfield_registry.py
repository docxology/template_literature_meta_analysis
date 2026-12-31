"""Tests for analysis.subfield_registry."""

from __future__ import annotations

from pathlib import Path

import pytest

import template_literature_meta_analysis.analysis.subfield_registry as registry
from template_literature_meta_analysis.analysis.subfield_classifier import classify_corpus
from template_literature_meta_analysis.analysis.subfield_defaults import DEFAULT_SUBFIELDS
from template_literature_meta_analysis.analysis.subfield_registry import (
    configure_subfields,
    get_pattern_cache,
    load_subfields_from_config,
)
from template_literature_meta_analysis.literature.models import Paper


def test_load_subfields_from_config_uses_defaults_when_missing(tmp_path: Path) -> None:
    loaded = load_subfields_from_config(tmp_path / "missing.yaml")
    assert loaded.keys() == DEFAULT_SUBFIELDS.keys()


def test_load_subfields_from_config_reads_project_config(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
project_config:
  subfield_keywords:
    C1_neuroscience:
      - "neural active inference"
    B_tools:
      - "pymdp"
""".strip(),
        encoding="utf-8",
    )
    loaded = load_subfields_from_config(config_path)
    assert set(loaded) == {"C1_neuroscience", "B_tools"}
    assert loaded["C1_neuroscience"]["priority"] == 1
    assert loaded["B_tools"]["priority"] == 2


def test_load_subfields_from_config_skips_non_list_entries(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
subfield_keywords:
  A1_formal:
    keywords: ["variational"]
  bad_entry: "not-a-list"
""".strip(),
        encoding="utf-8",
    )
    loaded = load_subfields_from_config(config_path)
    assert loaded.keys() == DEFAULT_SUBFIELDS.keys()


def test_configure_subfields_rebuilds_pattern_cache(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
subfield_keywords:
  C2_robotics:
    - "robotics active inference"
""".strip(),
        encoding="utf-8",
    )
    before = len(get_pattern_cache())
    fields = configure_subfields(config_path)
    after = get_pattern_cache()
    assert len(fields) == 1
    assert "C2_robotics" in after
    assert set(after) == {"C2_robotics"}
    assert len(after) != before
    configure_subfields(None)
    assert len(registry.SUBFIELDS) == len(DEFAULT_SUBFIELDS)


def test_admitted_priority_beats_count_and_unmatched_records_are_separate(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("subfield_keywords: {wrong: [catalogue]}\n", encoding="utf-8")
    admitted = b"""
project_config:
  subfield_keywords:
    archives: [archive, catalogue]
    maps: [atlas]
    guides: [map, guide]
  subfield_priorities: {archives: 2, maps: 1, guides: 2}
"""
    overlap = Paper(title="Archive catalogue and atlas")
    equal_rank = Paper(title="Archive map guide")
    other = Paper(title="General bibliography")
    groups = classify_corpus([overlap, equal_rank, other], config_path=config, config_source_bytes=admitted)
    assert groups == {"archives": [], "maps": [overlap], "guides": [equal_rank], "unclassified": [other]}


def test_bundled_taxonomy_never_defaults_to_a_named_domain() -> None:
    config = Path(__file__).resolve().parents[2] / "docs/manuscript/config.yaml"
    fields = load_subfields_from_config(config)
    assert len({field["priority"] for field in fields.values()}) > 1
    paper = Paper(title="Museum catalogue and library schedules")
    groups = classify_corpus([paper], config_path=config)
    assert groups["unclassified"] == [paper]
    assert all(groups[name] == [] for name in fields)


def test_unranked_config_uses_declaration_order_without_an_implicit_default(tmp_path: Path) -> None:
    config = tmp_path / "config.yaml"
    config.write_text("subfield_keywords: {maps: [atlas], archives: [atlas, index]}\n", encoding="utf-8")
    paper = Paper(title="Atlas index")
    groups = classify_corpus([paper], config_path=config)
    assert groups == {"maps": [paper], "archives": [], "unclassified": []}


@pytest.mark.parametrize("priorities", ["[archives]", "{unknown: 1}", "{archives: true}", "{archives: 0}"])
def test_invalid_subfield_priority_is_rejected(tmp_path: Path, priorities: str) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(
        f"subfield_keywords: {{archives: [index]}}\nsubfield_priorities: {priorities}\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="subfield_priorities"):
        load_subfields_from_config(config)
