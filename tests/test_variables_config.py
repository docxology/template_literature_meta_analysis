"""Tests for src/manuscript/variables.py — compute_variables and inject_variables.

Tests cover:
- _latex_number formatting (thousand separators)
- _count_jsonl_lines counting
- _count_total_references from corpus JSONL
- compute_variables with full / partial / empty pipeline output
- inject_variables placeholder replacement
- Edge cases: missing files, empty JSON, malformed data
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


# Ensure infrastructure is importable
REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

from template_literature_meta_analysis.manuscript.variables import (
    compute_variables,
    inject_variables,
)


# ── _humanize_list ────────────────────────────────────────────────────────

# ── Config-driven domain tokens ──────────────────────────────────────────


class TestConfigDrivenTokens:
    """Domain tokens (term, keywords, engines, subfields, hypotheses) come from template_literature_meta_analysis.config."""

    @staticmethod
    def _project(tmp_path, config_yaml: str):
        """Build a project tree (manuscript/config.yaml + output/data/) and return output dir."""
        (tmp_path / "manuscript").mkdir()
        (tmp_path / "manuscript" / "config.yaml").write_text(config_yaml, encoding="utf-8")
        out = tmp_path / "output"
        (out / "data").mkdir(parents=True)
        return out

    _CONFIG = """
keywords:
  - alpha
  - beta
project_config:
  search:
    term: "widgets"
    relevance_keywords: [w1, w2]
    engines:
      arxiv: true
      openalex: false
      crossref: true
  subfield_keywords:
    first_bucket: [a, b]
    second_bucket: [c]
  hypothesis_definitions:
    H1:
      id: PRIMARY_CLAIM
      name: "Primary Claim"
      scope: "clinical"
    H2:
      id: SECONDARY_CLAIM
      name: "Secondary Claim"
      scope: "applied"
"""

    def test_term_keywords_engines_from_config(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data" / "corpus.jsonl").write_text("")
        v = compute_variables(out)
        assert v["SEARCH_TERM"] == "widgets"
        assert v["SEARCH_TERM_TITLE"] == "Widgets"
        assert v["KEYWORDS_LIST"] == "alpha, beta"
        assert v["KEYWORDS_RELEVANCE"] == "w1, w2"
        # only arxiv + crossref are enabled (openalex: false)
        assert v["N_ENGINES"] == "2"
        assert v["ENGINE_LIST"] == "arXiv and Crossref"

    def test_subfield_table_from_config_and_counts(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data" / "corpus.jsonl").write_text("")
        # classifier counts keyed by the CONFIG subfield names
        (out / "data" / "subfield_classification.json").write_text(json.dumps({"first_bucket": 3, "second_bucket": 1}))
        v = compute_variables(out)
        assert v["N_SUBFIELDS"] == "2"
        assert v["SUBFIELD_LIST"] == "First Bucket and Second Bucket"
        # 3 / (3+1) = 75.0%
        assert "| First Bucket | 3 | 75.0% |" in v["SUBFIELD_TABLE"]
        assert v["TOP_SUBFIELD"] == "First Bucket"
        assert v["TOP_SUBFIELD_PCT"] == "75.0"

    def test_hypothesis_table_pending_without_scores(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data" / "corpus.jsonl").write_text("")
        v = compute_variables(out)
        assert v["N_HYPOTHESES"] == "2"
        assert v["HYPOTHESIS_LIST"] == "H1 Primary Claim; H2 Secondary Claim"
        assert "| H1 | Primary Claim | clinical | pending |" in v["HYPOTHESIS_TABLE"]

    def test_hypothesis_table_withholds_unbound_scores(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data" / "corpus.jsonl").write_text("")
        (out / "data" / "hypothesis_scores.json").write_text(json.dumps({"PRIMARY_CLAIM": 0.42}))
        v = compute_variables(out)
        assert "| H1 | Primary Claim | clinical | withheld |" in v["HYPOTHESIS_TABLE"]
        # H2 has no score -> still pending
        assert "| H2 | Secondary Claim | applied | pending |" in v["HYPOTHESIS_TABLE"]

    def test_hypothesis_scores_use_only_declared_evidence_id(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data" / "corpus.jsonl").write_text("")
        (out / "data" / "hypothesis_scores.json").write_text(
            json.dumps({"H1": 0.99, "Primary Claim": 0.88, "PRIMARY_CLAIM": 0.42})
        )
        variables = compute_variables(out)
        assert "| H1 | Primary Claim | clinical | withheld |" in variables["HYPOTHESIS_TABLE"]
        (out / "data" / "hypothesis_scores.json").write_text(json.dumps({"H1": 0.99, "Primary Claim": 0.88}))
        variables = compute_variables(out)
        assert "| H1 | Primary Claim | clinical | pending |" in variables["HYPOTHESIS_TABLE"]

    def test_unbound_scores_stay_out_of_the_configured_hypothesis_chapter(self, tmp_path):
        source = Path(__file__).resolve().parents[1] / "docs/manuscript"
        out = self._project(tmp_path, (source / "config.yaml").read_text(encoding="utf-8"))
        data = out / "data"
        scores = {"MECHANISTIC_BASIS": 0.62, "PROCESS_MODEL": {"score": 1.0}}
        (data / "hypothesis_scores.json").write_text(json.dumps(scores))
        summary = {"total_assertions": 11, "per_hypothesis": {"MECHANISTIC_BASIS": {"supports": 6}}}
        (data / "assertion_summary.json").write_text(json.dumps(summary))
        variables = compute_variables(out)
        chapter = (source / "03_results_hypothesis.md").read_text(encoding="utf-8")
        rendered = inject_variables(chapter, variables)
        assert "| H3 | Low Abuse Liability | safety | withheld |" in rendered
        assert "| H4 | Dopaminergic Mechanism | pharmacological | withheld |" in rendered
        assert "0.62" not in rendered and "1.00" not in rendered
        assert "MECHANISTIC_BASIS_SCORE" not in variables and "MECHANISTIC_BASIS_SUPPORT" not in variables
        assert variables["TOTAL_ASSERTIONS"] == "11"
        assert json.loads((data / "hypothesis_scores.json").read_text()) == scores
        assert json.loads((data / "assertion_summary.json").read_text()) == summary
        assert rendered.count("| withheld |") == 2 and rendered.count("| pending |") == 4
        for key in (*scores, "H3", "H4"):
            for suffix in ("SCORE", "SUPPORT", "CONTRADICT", "NEUTRAL"):
                assert f"{key}_{suffix}" not in variables
        for path in source.glob("[0-9][0-9]*.md"):
            text = path.read_text(encoding="utf-8")
            assert "hypothesis_dashboard" not in text and "evidence_timeline" not in text
            assert "assertion_summary.png" not in text and "assertion_breakdown.png" not in text
            assert "{{REPRODUCIBILITY_TABLE}}" not in text and "extracted via Ollama" not in text

    def test_zero_cap_does_not_turn_unobserved_hypotheses_into_withheld_scores(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data/hypothesis_scores.json").write_text(json.dumps({"PRIMARY_CLAIM": 0, "SECONDARY_CLAIM": 0}))
        (out / "data/assertion_summary.json").write_text(json.dumps({"total_assertions": 0}))
        values = compute_variables(out)
        assert values["HYPOTHESIS_TABLE"].count("| pending |") == 2
        assert "withheld" not in values["HYPOTHESIS_TABLE"]
        assert values["TOTAL_ASSERTIONS"] == "0"
        assert values["ASSERTION_SUPPORT_PCT"] == values["ASSERTION_CONTRADICT_PCT"] == "pending"

    def test_retained_language_needs_the_pinned_inputs_and_an_observed_retrieval(self, tmp_path):
        import hashlib

        import pytest

        out = self._project(tmp_path, self._CONFIG)
        data = out / "data"
        source = tmp_path / "manuscript"
        manifest_path = source / "retained_inputs.json"
        for name in (
            "fulltext_assessment.json", "assertion_summary.json", "hypothesis_scores.json",
            "hypothesis_trends.json", "reproducibility_summary.json", "reproducibility_scores.json",
        ):
            (data / name).write_text("{}")
        corpus = data / "corpus.jsonl"
        corpus.write_text('{"title": "Catalogue"}\n')
        report = data / "retrieval_report.json"
        report.write_text(json.dumps({
            "run_mode": "retrieval", "corpus_records": 1,
            "engines": [{"source": "arXiv", "status": "ok", "fetched": 1}],
        }))
        bindings = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in data.iterdir()}
        config_hash = hashlib.sha256((source / "config.yaml").read_bytes()).hexdigest()
        options = {"min_year": 2000, "max_features": 500, "n_topics": 5, "seed": 42}
        manifest = {
            "schema": "retained-analysis/v2", "config_sha256": config_hash, "data_sha256": bindings,
            "analysis_options": options,
        }
        scope = {
            **options, "input_kind": "analysis", "corpus_sha256": bindings[corpus.name],
            "config_sha256": config_hash,
            "retained_manifest_sha256": hashlib.sha256(json.dumps(manifest).encode()).hexdigest(),
        }
        summary = data / "descriptive_stats.json"
        summary.write_text(json.dumps({"analysis_scope": scope}))
        token = "{{RETAINED_PROVENANCE}}"
        with pytest.raises(RuntimeError, match="RETAINED_PROVENANCE"):
            inject_variables(token, compute_variables(out))
        manifest_path.write_text("{")
        assert "RETAINED_PROVENANCE" not in compute_variables(out)
        for invalid in ([], {}, {**manifest, "data_sha256": {}}, {**manifest, "config_sha256": "0" * 64}):
            manifest_path.write_text(json.dumps(invalid))
            assert "RETAINED_PROVENANCE" not in compute_variables(out)
        manifest_path.write_text(json.dumps(manifest))
        assert "retained inputs" in inject_variables(token, compute_variables(out))
        for field in (*options, "retained_manifest_sha256"):
            for wrong in (None, True, 3, 42.0):
                summary.write_text(json.dumps({"analysis_scope": {**scope, field: wrong}}))
                assert "RETAINED_PROVENANCE" not in compute_variables(out)
        summary.write_text(json.dumps({"analysis_scope": scope}))
        for value in ("", "pending", "N/A"):
            with pytest.raises(RuntimeError, match="Unavailable retained measurement"):
                inject_variables("{{RATE}}", {"RETAINED_PROVENANCE": "present", "RATE": value})
        with pytest.raises(RuntimeError, match="Unavailable retained measurement"):
            inject_variables("{{ABSTRACT_COUNT}}", compute_variables(out))
        corpus.write_text('{"title": "Same row count, different input"}\n')
        assert "RETAINED_PROVENANCE" not in compute_variables(out)
        corpus.write_text('{"title": "Catalogue"}\n')
        scope["input_kind"] = "synthetic"
        summary.write_text(json.dumps({"analysis_scope": scope}))
        assert "RETAINED_PROVENANCE" not in compute_variables(out)
        scope["input_kind"] = "analysis"
        summary.write_text(json.dumps({"analysis_scope": scope}))
        report.write_text(json.dumps({"run_mode": "resume_without_prior_retrieval_report", "corpus_records": 1}))
        bindings[report.name] = hashlib.sha256(report.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest))
        scope["retained_manifest_sha256"] = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        summary.write_text(json.dumps({"analysis_scope": scope}))
        assert "RETAINED_PROVENANCE" not in compute_variables(out)

    def test_fallbacks_when_config_absent(self, tmp_path):
        # output_dir with no sibling manuscript/config.yaml -> safe fallbacks
        out = tmp_path / "output"
        (out / "data").mkdir(parents=True)
        (out / "data" / "corpus.jsonl").write_text("")
        v = compute_variables(out)
        assert v["SEARCH_TERM"] == "the target topic"
        assert v["N_SUBFIELDS"] == "0"
        assert v["N_HYPOTHESES"] == "0"
        # engine fallback lists all ten independently routed providers
        assert v["N_ENGINES"] == "10"
        assert "bioRxiv" in v["ENGINE_LIST"]
        assert "medRxiv" in v["ENGINE_LIST"]

    def test_tfidf_default(self, tmp_path):
        """NUM_VOCAB_FEATURES defaults to 500 when tfidf_data.json missing."""
        (tmp_path / "corpus.jsonl").write_text("")
        variables = compute_variables(tmp_path)
        assert variables["NUM_VOCAB_FEATURES"] == "pending"

    def test_tfidf_from_data(self, tmp_path):
        """NUM_VOCAB_FEATURES computed from tfidf_data.json feature_names."""
        (tmp_path / "corpus.jsonl").write_text("")
        tfidf = {"feature_names": ["word1", "word2", "word3"]}
        (tmp_path / "tfidf_data.json").write_text(json.dumps(tfidf))
        variables = compute_variables(tmp_path)
        assert variables["NUM_VOCAB_FEATURES"] == "3"
        assert variables["NUM_VOCAB_FEATURES_LATEX"] == "3"

    def test_data_subdir_fallback(self, tmp_path):
        """Variables are loaded from data/ subdirectory when present."""
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        # Put corpus in data/
        (data_dir / "corpus.jsonl").write_text('{"title":"A"}\n{"title":"B"}\n')
        variables = compute_variables(tmp_path)
        assert variables["CORPUS_SIZE"] == "2"

    def test_report_counts_distinct_attempts_and_returns_without_assuming_configuration(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data/corpus.jsonl").write_text('{"title": "Catalogue"}\n')
        report = {
            "run_mode": "retrieval",
            "corpus_records": 1,
            "route": {"source_order": ["arxiv", "crossref", "medrxiv"]},
            "engines": [
                {"source": "arXiv[1]", "status": "ok", "fetched": 0},
                {"source": "arXiv[2]", "status": "ok", "fetched": 1},
                {"source": "arXiv[3]", "status": "ok", "fetched": 0},
                {"source": "Crossref", "status": "skipped", "fetched": 0},
                {"source": "OpenAlex", "status": "partial", "fetched": 1},
                {"source": "Semantic Scholar", "status": "error", "fetched": 0},
                {"source": "bioRxiv", "status": "ok", "fetched": 0},
            ],
        }
        (out / "data/retrieval_report.json").write_text(json.dumps(report))
        variables = compute_variables(out)
        assert variables["ENGINE_LIST"] == "arXiv and Crossref"
        assert variables["RETRIEVAL_SUMMARY"] == (
            "The retrieval report records attempts for 4 engines (arXiv, OpenAlex, Semantic Scholar, and bioRxiv). "
            "Of these, 2 returned records before filtering (arXiv and OpenAlex)."
        )
        source = Path(__file__).resolve().parents[1] / "docs/manuscript/00_abstract.md"
        abstract = inject_variables(source.read_text(encoding="utf-8"), variables, lenient=True)
        assert variables["RETRIEVAL_SUMMARY"] in abstract
        assert "medRxiv" not in abstract and "Crossref" not in abstract

    def test_no_engine_attribution_without_usable_retrieval_observations(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data/corpus.jsonl").write_text('{"title": "Catalogue"}\n')
        path = out / "data/retrieval_report.json"
        unknown = "Engine coverage is unavailable from the retained retrieval evidence."
        assert compute_variables(out)["RETRIEVAL_SUMMARY"] == unknown
        records = [{"source": "arXiv[1]", "status": "ok", "fetched": 1}]
        for report in (
            {"run_mode": "resume_without_prior_retrieval_report", "corpus_records": 1, "engines": []},
            {"run_mode": "retrieval", "corpus_records": 2, "engines": records},
            {"run_mode": "retrieval", "corpus_records": 1, "engines": [{"source": "arXiv"}]},
            {"run_mode": "retrieval", "corpus_records": 1, "engines": [None]},
        ):
            path.write_text(json.dumps(report))
            assert compute_variables(out)["RETRIEVAL_SUMMARY"] == unknown
        path.write_text("{")
        assert compute_variables(out)["RETRIEVAL_SUMMARY"] == unknown

    def test_no_returns_and_no_attempts_are_distinct(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        (out / "data/corpus.jsonl").write_text("")
        row = {"source": "OpenAlex", "status": "ok", "fetched": 0}
        report = {"run_mode": "retrieval", "corpus_records": 0, "engines": [row]}
        path = out / "data/retrieval_report.json"
        path.write_text(json.dumps(report))
        assert compute_variables(out)["RETRIEVAL_SUMMARY"] == (
            "The retrieval report records attempts for 1 engine (OpenAlex). None returned records."
        )
        row["status"] = "skipped"
        path.write_text(json.dumps(report))
        assert compute_variables(out)["RETRIEVAL_SUMMARY"] == "The retrieval report records no engine attempts."

    def test_unclassified_share_is_visible_but_never_a_top_domain(self, tmp_path):
        out = self._project(tmp_path, self._CONFIG)
        path = out / "data/subfield_classification.json"
        counts = {"first_bucket": 0, "second_bucket": 1, "unclassified": 3}
        path.write_text(json.dumps(counts))
        variables = compute_variables(out)
        assert variables["N_SUBFIELDS"] == "2"
        assert "| Unclassified | 3 | 75.0% |" in variables["SUBFIELD_TABLE"]
        assert variables["TOP_SUBFIELD"] == "Second Bucket"
        assert variables["TOP_SUBFIELD_PCT"] == "25.0"
        counts["second_bucket"] = 0
        path.write_text(json.dumps(counts))
        variables = compute_variables(out)
        assert variables["TOP_SUBFIELD"] == variables["TOP_SUBFIELD_PCT"] == "—"
