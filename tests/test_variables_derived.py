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

import pytest


# Ensure infrastructure is importable
REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(REPO_ROOT))

from template_literature_meta_analysis.manuscript.variables import (
    compute_variables,
)


# ── _humanize_list ────────────────────────────────────────────────────────

# ── Fulltext assessment variables ────────────────────────────────────────


class TestFulltextAssessmentVariables:
    """compute_variables populates fulltext coverage tokens from fulltext_assessment.json."""

    def test_fulltext_variables_computed(self, tmp_path):
        from template_literature_meta_analysis.literature.corpus import Corpus
        from template_literature_meta_analysis.literature.fulltext_assessment import assess_corpus
        from template_literature_meta_analysis.literature.models import Paper

        records = [
            Paper(
                title=f"Catalogue {i}",
                abstract="Sample" if i else "    ",
                doi=f"10.5555/catalogue.{i}" if i < 6 else None,
                arxiv_id=f"2401.0000{i}" if i < 2 else None,
                openalex_id=f"W{1000 + i}" if i < 5 else None,
                pdf_url=("https://doi.org/test" if i == 0 else "https://example.org/file" if i < 3 else None),
                is_open_access=(i < 4 if i < 6 else None),
            )
            for i in range(8)
        ]
        corpus = Corpus(records)
        corpus.save(tmp_path / "corpus.jsonl")
        fulltext = assess_corpus(corpus)
        (tmp_path / "fulltext_assessment.json").write_text(json.dumps(fulltext))
        v = compute_variables(tmp_path)
        assert v["OA_UNKNOWN_COUNT"] == "2" and v["DOI_URL_COUNT"] == "1"
        assert v["ANALYZED_ABSTRACT_COUNT"] == v["ANALYZED_ABSTRACT_PCT"] == "pending"
        assert v["ABSTRACT_COVERAGE_PCT"] == "87.5"
        assert v["ABSTRACT_COUNT"] == "7"
        assert v["NO_ABSTRACT_COUNT"] == "1"
        assert v["OA_COUNT"] == "4"
        assert v["OA_PCT"] == "50.0"
        assert v["PDF_AVAIL_COUNT"] == "3"
        assert v["PDF_AVAIL_PCT"] == "37.5"
        assert v["DOI_COUNT"] == "6"
        assert v["ARXIV_ID_COUNT"] == "2"
        assert v["OPENALEX_ID_COUNT"] == "5"
        assert v["PUBLISHER_PDF_COUNT"] == "1"
        assert v["NO_FULLTEXT_COUNT"] == "5"

    @pytest.mark.parametrize("total", [None, True, False, "1", 1.0, 0, -1, 2])
    def test_denominator_must_be_explicit_positive_integer_and_match(self, tmp_path, total):
        (tmp_path / "corpus.jsonl").write_text('{"title":"One"}\n')
        assessment = {
            "total_papers": total,
            "abstract_coverage": {"has_abstract": 1, "no_abstract": 0, "percent_with_abstract": 100.0},
            "identifier_coverage": {"doi": 1},
        }
        (tmp_path / "fulltext_assessment.json").write_text(json.dumps(assessment))
        values = compute_variables(tmp_path)
        assert values["ABSTRACT_COUNT"] == values["NO_ABSTRACT_COUNT"] == values["DOI_COUNT"] == "pending"
        assert values["ABSTRACT_COVERAGE_PCT"] == "pending"

    def test_unavailable_measurements_are_distinct_from_recorded_zeros(self, tmp_path):
        (tmp_path / "corpus.jsonl").write_text('{"title":"One"}\n')
        missing = compute_variables(tmp_path)
        assert missing["ABSTRACT_COVERAGE_PCT"] == missing["OA_PCT"] == "pending"
        path = tmp_path / "fulltext_assessment.json"
        assessment = {
            "total_papers": 1,
            "abstract_coverage": {"has_abstract": 0, "no_abstract": 1, "percent_with_abstract": 0.0},
            "open_access": {"is_oa": 0, "not_oa": 0, "unknown": 1, "percent_oa": 0},
            "pdf_availability": {"has_pdf_url": 1, "no_pdf_url": 0, "percent_with_pdf": 100},
            "pdf_domain_breakdown": {"example.org": 1},
            "identifier_coverage": {"doi": 0, "arxiv_id": False, "openalex_id": 2},
        }
        path.write_text(json.dumps(assessment))
        values = compute_variables(tmp_path)
        assert values["ABSTRACT_COUNT"] == values["OA_COUNT"] == values["DOI_COUNT"] == "0"
        assert values["ABSTRACT_COVERAGE_PCT"] == values["OA_PCT"] == "0.0"
        assert values["ARXIV_ID_COUNT"] == values["OPENALEX_ID_COUNT"] == "pending"
        assert values["DOI_URL_COUNT"] == "pending" and "unavailable" in values["DOI_URL_SUMMARY"]
        assert values["NO_FULLTEXT_COUNT"] == "pending"
        assessment["open_access"]["unknown"] = 0
        assessment["pdf_availability"]["percent_with_pdf"] = 99
        path.write_text(json.dumps(assessment))
        values = compute_variables(tmp_path)
        assert values["OA_COUNT"] == values["OA_UNKNOWN_COUNT"] == values["PDF_AVAIL_COUNT"] == "pending"
        assert values["ABSTRACT_COUNT"] == "0"

    @pytest.mark.parametrize(
        "coverage",
        [
            {"has_abstract": 1},
            {"has_abstract": -1, "no_abstract": 2, "percent_with_abstract": -100},
            {"has_abstract": True, "no_abstract": 0, "percent_with_abstract": 100.0},
            {"has_abstract": 1, "no_abstract": 0.0, "percent_with_abstract": 100.0},
            {"has_abstract": 1, "no_abstract": 1, "percent_with_abstract": 100.0},
            {"has_abstract": 1, "no_abstract": 0, "percent_with_abstract": 99.9},
            {"has_abstract": 0, "no_abstract": 1, "percent_with_abstract": False},
            {"has_abstract": 1, "no_abstract": 0, "percent_with_abstract": "100"},
            None,
        ],
    )
    def test_incomplete_or_inconsistent_measurements(self, tmp_path, coverage):
        (tmp_path / "corpus.jsonl").write_text('{"title":"One"}\n')
        assessment = {"total_papers": 1, "abstract_coverage": coverage}
        (tmp_path / "fulltext_assessment.json").write_text(json.dumps(assessment))
        values = compute_variables(tmp_path)
        assert values["ABSTRACT_COUNT"] == values["NO_ABSTRACT_COUNT"] == values["ABSTRACT_COVERAGE_PCT"] == "pending"


# ── Descriptive statistics variables ─────────────────────────────────────


class TestDescriptiveStatsVariables:
    """compute_variables populates descriptive-stats tokens from descriptive_stats.json."""

    def _write_desc(self, tmp_path, desc: dict) -> None:
        (tmp_path / "corpus.jsonl").write_text("")
        (tmp_path / "descriptive_stats.json").write_text(json.dumps(desc))

    def test_basic_descriptive_stats(self, tmp_path):
        desc = {
            "descriptive_stats": {
                "unique_authors": 12,
                "citation_count_mean": 14.3,
                "citation_count_median": 8.0,
                "citation_count_max": 150,
                "citation_count_total": 858,
                "papers_per_author_mean": 1.5,
                "pct_with_doi": 92.3,
                "counts_by_venue": {"&NA;": 8, "Nature": 5, "NATURE": 3},
            },
            "citation_distribution": {
                "histogram": {"0": 2, "1-9": 5, "10+": 3},
                "gini": 0.421,
                "n": 10,
                "total_citations": 858,
            },
            "author_productivity": [["&NA;", 9], [" ", 8], ["Alice Smith", 3], ["Bob Jones", 2]],
        }
        self._write_desc(tmp_path, desc)
        v = compute_variables(tmp_path)
        assert v["UNIQUE_AUTHORS"] == "12"
        assert v["CITATION_MEAN"] == "14.3"
        assert v["CITATION_MEDIAN"] == "8.0"
        assert v["CITATION_MAX"] == "150"
        assert v["CITATION_TOTAL"] == "858"
        assert v["PAPERS_PER_AUTHOR_MEAN"] == "1.50"
        assert v["PCT_WITH_DOI"] == "92.3"
        assert "| Nature | 5 |" in v["TOP_VENUES_TABLE"]
        assert v["GINI_COEFFICIENT"] == "0.421"
        assert v["CITATION_DIST_N"] == "10"
        assert "| 0 | 2 |" in v["CITATION_DIST_TABLE"]
        assert "| 1 | Alice Smith | 3 |" in v["TOP_AUTHORS_TABLE"]
        assert "| NATURE | 3 |" in v["TOP_VENUES_TABLE"]
        assert "&NA;" not in v["TOP_AUTHORS_TABLE"] + v["TOP_VENUES_TABLE"]

    def test_empty_venues_table(self, tmp_path):
        """Empty venues dict produces empty table marker."""
        desc = {
            "descriptive_stats": {
                "unique_authors": 1,
                "citation_count_mean": 0.0,
                "citation_count_median": 0.0,
                "citation_count_max": 0,
                "citation_count_total": 0,
                "papers_per_author_mean": 1.0,
                "pct_with_doi": 0.0,
                "counts_by_venue": {},
            },
            "citation_distribution": {"histogram": {}, "gini": 0.0, "n": 0},
            "author_productivity": [],
        }
        self._write_desc(tmp_path, desc)
        v = compute_variables(tmp_path)
        assert v["TOP_VENUES_TABLE"] == "| Venue label | Records |\n| --- | --- |"
        assert v["CITATION_DIST_TABLE"] == "| Citations | Papers |\n| --- | --- |"
        assert v["TOP_AUTHORS_TABLE"] == "| Rank | Name string | Records |\n| --- | --- | --- |"

    def test_descriptive_stats_absent_when_missing(self, tmp_path):
        (tmp_path / "corpus.jsonl").write_text("")
        v = compute_variables(tmp_path)
        assert "UNIQUE_AUTHORS" not in v
        assert "GINI_COEFFICIENT" not in v


# ── Entity and keyphrase variables ────────────────────────────────────────


class TestEntityVariables:
    """compute_variables populates entity and keyphrase tokens."""

    def test_entities_computed(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "corpus.jsonl").write_text("")
        entities = {"modafinil": 42, "wakefulness": 31, "dopamine": 18}
        (data_dir / "entities.json").write_text(json.dumps(entities))
        v = compute_variables(tmp_path)
        assert "| modafinil | 42 |" in v["TOP_ENTITIES_TABLE"]
        assert v["NUM_ENTITIES"] == "3"
        assert "| Candidate string | Mentions |" in v["TOP_ENTITIES_TABLE"]

    def test_entities_fallback_when_missing(self, tmp_path):
        (tmp_path / "corpus.jsonl").write_text("")
        v = compute_variables(tmp_path)
        assert v["NUM_ENTITIES"] == "pending"
        (tmp_path / "entities.json").write_text("{}")
        assert compute_variables(tmp_path)["NUM_ENTITIES"] == "0"
        assert "| Candidate string | Mentions |" in v["TOP_ENTITIES_TABLE"]

    def test_keyphrases_computed(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "corpus.jsonl").write_text("")
        kp = {"top_keyphrases": [{"phrase": "sleep deprivation", "score": 0.842}]}
        (data_dir / "keyphrases.json").write_text(json.dumps(kp))
        v = compute_variables(tmp_path)
        assert "| sleep deprivation | 0.8420 |" in v["TOP_KEYPHRASES_TABLE"]
        assert v["NUM_KEYPHRASES"] == "1"
        assert "Maximum within-field frequency" in v["TOP_KEYPHRASES_TABLE"]

    def test_keyphrases_empty_list(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "corpus.jsonl").write_text("")
        kp = {"top_keyphrases": []}
        (data_dir / "keyphrases.json").write_text(json.dumps(kp))
        v = compute_variables(tmp_path)
        assert v["NUM_KEYPHRASES"] == "0"

    def test_keyphrases_fallback_when_missing(self, tmp_path):
        (tmp_path / "corpus.jsonl").write_text("")
        v = compute_variables(tmp_path)
        assert v["NUM_KEYPHRASES"] == "pending"


# ── Embedding analysis variables ──────────────────────────────────────────


class TestEmbeddingAnalysisVariables:
    """compute_variables populates embedding cluster/similarity tokens."""

    def test_embedding_clusters_and_pairs(self, tmp_path):
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "corpus.jsonl").write_text("")
        emb = {
            "num_clusters": 3,
            "top_similar_pairs": [
                {"paper_a": "doi:10.1/a", "paper_b": "doi:10.1/b", "similarity": 0.91},
            ],
        }
        (data_dir / "embedding_analysis.json").write_text(json.dumps(emb))
        v = compute_variables(tmp_path)
        assert v["NUM_EMBEDDING_CLUSTERS"] == "3"
        assert "| Query ID | Neighbor ID | Cosine similarity |" in v["TOP_SIMILAR_PAIRS_TABLE"]
        assert "| `doi:10.1/a` | `doi:10.1/b` | 0.9100 |" in v["TOP_SIMILAR_PAIRS_TABLE"]
        assert v["ANALYZED_CORPUS_SIZE"] == "pending"

        # These complete IDs share a long prefix; truncation must not erase their distinct suffixes.
        first = "doi:10.5555/exoplanet-atmospheres.fixture-distinct-a"
        second = "doi:10.5555/exoplanet-atmospheres.fixture-distinct-b"
        emb["top_similar_pairs"] = [{"paper_a": first, "paper_b": second, "similarity": 0.875}]
        (data_dir / "embedding_analysis.json").write_text(json.dumps(emb))
        (data_dir / "descriptive_stats.json").write_text(json.dumps({"descriptive_stats": {"total": 3}}))
        measured = compute_variables(tmp_path)
        assert measured["ANALYZED_CORPUS_SIZE"] == "3"
        assert measured["CORPUS_SIZE"] == "0"  # Never substitute the retrieved denominator.
        assert f"| `{first}` | `{second}` | 0.8750 |" in measured["TOP_SIMILAR_PAIRS_TABLE"]

    def test_embedding_empty_pairs(self, tmp_path):
        """Empty pairs list yields the header-only table."""
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        (data_dir / "corpus.jsonl").write_text("")
        emb = {"num_clusters": 2, "top_similar_pairs": []}
        (data_dir / "embedding_analysis.json").write_text(json.dumps(emb))
        v = compute_variables(tmp_path)
        assert v["TOP_SIMILAR_PAIRS_TABLE"] == "| Query ID | Neighbor ID | Cosine similarity |\n| --- | --- | --- |"

    def test_embedding_fallback_when_missing(self, tmp_path):
        (tmp_path / "corpus.jsonl").write_text("")
        v = compute_variables(tmp_path)
        assert v["NUM_EMBEDDING_CLUSTERS"] == "pending"


# ── Advanced citation network metric variables ────────────────────────────


class TestAdvancedCitationVariables:
    """compute_variables populates betweenness/assortativity/clustering tokens."""

    def test_advanced_metrics_with_top_betweenness(self, tmp_path):
        (tmp_path / "corpus.jsonl").write_text("")
        citation = {
            "num_nodes": 5,
            "num_edges": 4,
            "density": 0.2,
            "avg_in_degree": 0.8,
            "connected_components": 2,
            "total_references": 4,
            "metric_status": {
                "avg_clustering": "computed", "degree_assortativity": "computed", "betweenness": "computed",
            },
            "degree_assortativity": -0.25,
            "avg_clustering": 0.0333,
            "top_betweenness": {"doi:10.1/a": 0.6, "doi:10.1/b": 0.4},
        }
        (tmp_path / "citation_network.json").write_text(json.dumps(citation))
        v = compute_variables(tmp_path)
        assert v["DEGREE_ASSORTATIVITY"] == "-0.2500"
        assert v["AVG_CLUSTERING"] == "0.0333"
        assert "| 1 | 10.1/a |" in v["TOP_BETWEENNESS_TABLE"]

    def test_advanced_metrics_no_betweenness(self, tmp_path):
        """Empty betweenness results must remain unavailable."""
        (tmp_path / "corpus.jsonl").write_text("")
        citation = {
            "num_nodes": 2,
            "num_edges": 1,
            "density": 0.5,
            "avg_in_degree": 0.5,
            "connected_components": 1,
            "total_references": 1,
            "top_betweenness": {},
        }
        (tmp_path / "citation_network.json").write_text(json.dumps(citation))
        v = compute_variables(tmp_path)
        assert v["TOP_BETWEENNESS_TABLE"] == "N/A"

    def test_advanced_metrics_fallback_when_citation_missing(self, tmp_path):
        """Missing graph metrics cannot establish zero assortativity or clustering."""
        (tmp_path / "corpus.jsonl").write_text("")
        v = compute_variables(tmp_path)
        assert v["DEGREE_ASSORTATIVITY"] == "N/A"
        assert v["AVG_CLUSTERING"] == "N/A"


# ── Reproducibility-assessment variables ──────────────────────────────────


class TestReproducibilityVariables:
    """compute_variables populates reproducibility-assessment tokens."""

    def test_reproducibility_variables_computed(self, tmp_path):
        (tmp_path / "corpus.jsonl").write_text("")
        summary = {
            "mean_composite_score": 0.6234,
            "n_papers_scored": 4,
            "n_low_score": 2,
            "low_score_threshold": 0.5,
            "n_skipped_no_fulltext": 1,
            "n_skipped_unparseable_pdf": 0,
            "fulltext_available": True,
        }
        (tmp_path / "reproducibility_summary.json").write_text(json.dumps(summary))
        scores = {
            "paper_a": {
                "content_score": 0.2,
                "structural_score": 0.1,
                "composite_score": 0.1414,
                "n_nodes": 3,
                "n_edges": 1,
                "n_dangling_references": 2,
                "quote_verification_rate": 0.5,
            },
            "paper_b": {
                "content_score": 0.3,
                "structural_score": 0.25,
                "composite_score": 0.2739,
                "n_nodes": 5,
                "n_edges": 3,
                "n_dangling_references": 1,
                "quote_verification_rate": 0.8,
            },
            "paper_c": {
                "content_score": 0.9,
                "structural_score": 0.95,
                "composite_score": 0.9247,
                "n_nodes": 8,
                "n_edges": 7,
                "n_dangling_references": 0,
                "quote_verification_rate": 1.0,
            },
        }
        (tmp_path / "reproducibility_scores.json").write_text(json.dumps(scores))
        v = compute_variables(tmp_path)
        assert v["REPRODUCIBILITY_MEAN_SCORE"] == "0.623"
        assert v["REPRODUCIBILITY_N_PAPERS_SCORED"] == "4"
        assert v["REPRODUCIBILITY_LOW_SCORE_COUNT"] == "2"
        # Only paper_a and paper_b fall below the 0.5 threshold; sorted ascending.
        table = v["REPRODUCIBILITY_TABLE"]
        assert "| Paper | Composite | Content | Structural |" in table
        assert "paper_c" not in table
        a_idx = table.index("paper_a")
        b_idx = table.index("paper_b")
        assert a_idx < b_idx
        assert "| paper_a | 0.141 | 0.200 | 0.100 |" in table

    def test_reproducibility_variables_pending_when_missing(self, tmp_path):
        """Reproducibility variables degrade gracefully when neither artifact exists."""
        (tmp_path / "corpus.jsonl").write_text("")
        v = compute_variables(tmp_path)
        assert v["REPRODUCIBILITY_MEAN_SCORE"] == "pending"
        assert v["REPRODUCIBILITY_N_PAPERS_SCORED"] == "pending"
        assert v["REPRODUCIBILITY_LOW_SCORE_COUNT"] == "pending"
        assert v["REPRODUCIBILITY_TABLE"] == "| Paper | Composite | Content | Structural |\n| --- | --- | --- | --- |"

    def test_reproducibility_table_empty_when_no_low_scoring_papers(self, tmp_path):
        """REPRODUCIBILITY_TABLE is header-only when every paper scores above threshold."""
        (tmp_path / "corpus.jsonl").write_text("")
        summary = {
            "mean_composite_score": 0.9,
            "n_papers_scored": 1,
            "n_low_score": 0,
            "low_score_threshold": 0.5,
            "n_skipped_no_fulltext": 0,
            "n_skipped_unparseable_pdf": 0,
            "fulltext_available": True,
        }
        (tmp_path / "reproducibility_summary.json").write_text(json.dumps(summary))
        scores = {"paper_a": {"content_score": 0.9, "structural_score": 0.9, "composite_score": 0.9}}
        (tmp_path / "reproducibility_scores.json").write_text(json.dumps(scores))
        v = compute_variables(tmp_path)
        assert v["REPRODUCIBILITY_TABLE"] == "| Paper | Composite | Content | Structural |\n| --- | --- | --- | --- |"

    def test_reproducibility_scores_present_without_summary(self, tmp_path):
        """Scores file present but summary missing still falls back to the default threshold."""
        (tmp_path / "corpus.jsonl").write_text("")
        scores = {"paper_a": {"content_score": 0.1, "structural_score": 0.1, "composite_score": 0.1}}
        (tmp_path / "reproducibility_scores.json").write_text(json.dumps(scores))
        v = compute_variables(tmp_path)
        assert v["REPRODUCIBILITY_MEAN_SCORE"] == "pending"
        assert "| paper_a | 0.100 | 0.100 | 0.100 |" in v["REPRODUCIBILITY_TABLE"]


def test_mismatched_text_rows_never_fall_back_to_retrieved_or_dated_counts(tmp_path):
    (tmp_path / "descriptive_stats.json").write_text(
        json.dumps({"descriptive_stats": {"total": 4}, "analysis_scope": {"nonempty_abstracts": 2}})
    )
    (tmp_path / "fulltext_assessment.json").write_text(json.dumps({"abstract_coverage": {"has_abstract": 3}}))
    (tmp_path / "tfidf_data.json").write_text(json.dumps({"matrix": [[1], [2]], "labels": ["maps"]}))
    v = compute_variables(tmp_path)
    assert v["ABSTRACT_COUNT"] == v["ABSTRACT_COVERAGE_PCT"] == v["NO_ABSTRACT_COUNT"] == "pending"
    (tmp_path / "fulltext_assessment.json").write_text(
        json.dumps({"total_papers": 20, "abstract_coverage": {"has_abstract": 10}})
    )
    assert compute_variables(tmp_path)["ABSTRACT_COUNT"] == "pending"
    assert v["ANALYZED_ABSTRACT_COUNT"] == v["ANALYZED_ABSTRACT_PCT"] == "pending"


def test_missing_reference_coverage_is_not_a_measured_zero(tmp_path):
    path = tmp_path / "citation_network.json"
    graph = {"num_nodes": 4, "num_edges": 0}
    path.write_text(json.dumps(graph))
    assert compute_variables(tmp_path)["REFERENCE_COVERAGE"] == "Reference coverage is unavailable."
    graph.update(total_references=0, records_with_references=0, matched_references=0)
    path.write_text(json.dumps(graph))
    assert "undefined" in compute_variables(tmp_path)["REFERENCE_COVERAGE"]
    graph.update(total_references=2, records_with_references=1)
    path.write_text(json.dumps(graph))
    assert r"0.0\%" in compute_variables(tmp_path)["REFERENCE_COVERAGE"]


def test_historical_workflow_checks_separate_missing_from_zero(tmp_path):
    scores = {
        "empty": {"n_nodes": 0, "quote_verification_rate": None, "composite_score": 0},
        "unverified": {"n_nodes": 3, "quote_verification_rate": 0, "composite_score": 0.93},
        "other": {"n_nodes": 1, "quote_verification_rate": 1, "composite_score": 0.5},
    }
    assert "No usable workflow" in compute_variables(tmp_path)["WORKFLOW_COVERAGE"]
    (tmp_path / "reproducibility_scores.json").write_text(json.dumps(scores))
    coverage = compute_variables(tmp_path)["WORKFLOW_COVERAGE"]
    assert "3 workflow score records" in coverage and "1 with no nodes" in coverage
    assert "rates were recorded for 2, including 1 at zero" in coverage
    assert "missing or invalid for 1" in coverage and "0.93" not in coverage


def test_abstract_counts_are_bound_to_the_labels_and_token_rows(tmp_path):
    summary = {"descriptive_stats": {"total": 5}, "analysis_scope": {"nonempty_abstracts": 2}}
    (tmp_path / "descriptive_stats.json").write_text(json.dumps(summary))
    tfidf = {"matrix": [[1], [0]], "labels": ["unclassified", "maps"], "doc_tokens": [["h4", "h4"], ["word"]]}
    data = tmp_path / "tfidf_data.json"
    data.write_text(json.dumps(tfidf))
    values = compute_variables(tmp_path)
    assert values["ANALYZED_ABSTRACT_PCT"] == "40.0"
    assert values["UNCLASSIFIED_ABSTRACTS"] == values["H4_FIELD_COUNT"] == "1"
    assert values["H4_TOKEN_COUNT"] == "2"
    tfidf["doc_tokens"] = [["h4"]]
    data.write_text(json.dumps(tfidf))
    values = compute_variables(tmp_path)
    assert values["H4_FIELD_COUNT"] == values["H4_TOKEN_COUNT"] == "pending"
    tfidf["labels"] = []
    data.write_text(json.dumps(tfidf))
    assert compute_variables(tmp_path)["UNCLASSIFIED_ABSTRACTS"] == "pending"


def test_other_uses_only_nonempty_groups_strictly_below_two_percent(tmp_path):
    data = tmp_path / "subfield_classification.json"
    data.write_text(json.dumps({"maps": 97, "neuroscience": 1, "unclassified": 2, "empty": 0}))
    assert compute_variables(tmp_path)["OTHER_SLICE_DETAIL"] == "Other contains only Neuroscience (1)."
    data.write_text(json.dumps({"maps": 98, "neuroscience": 2}))
    assert compute_variables(tmp_path)["OTHER_SLICE_DETAIL"] == "No group contributes to Other."
    data.write_text(json.dumps({"maps": 98, "neuroscience": 1, "unclassified": 1}))
    detail = compute_variables(tmp_path)["OTHER_SLICE_DETAIL"]
    assert detail == "Other contains only Neuroscience (1) and Unclassified (1)."


def test_graph_zero_is_separate_from_metadata_zero_and_unavailable(tmp_path):
    graph = {"num_nodes": 3, "num_edges": 2, "zero_in_degree_nodes": 2, "median_in_degree": 0}
    citations = tmp_path / "citation_network.json"
    citations.write_text(json.dumps(graph))
    stats = {
        "descriptive_stats": {"total": 3},
        "citation_distribution": {"n": 3, "histogram": {"0": 1, "1-9": 2}},
    }
    metadata = tmp_path / "descriptive_stats.json"
    metadata.write_text(json.dumps(stats))
    variables = compute_variables(tmp_path)
    assert variables["METADATA_ZERO_CITATIONS"] == "1"
    assert "2 have no incoming links and 1 has at least one" in variables["IN_DEGREE_SUMMARY"]
    assert "mean in-degree is 0.67 and the median is 0" in variables["IN_DEGREE_SUMMARY"]
    graph.pop("median_in_degree")
    citations.write_text(json.dumps(graph))
    stats["citation_distribution"]["n"] = 4
    metadata.write_text(json.dumps(stats))
    variables = compute_variables(tmp_path)
    assert variables["METADATA_ZERO_CITATIONS"] == "pending"
    assert "unavailable" in variables["IN_DEGREE_SUMMARY"]


def test_citation_table_keeps_full_identifiers_and_a_complete_graph_has_full_density(tmp_path):
    key = "openalex:" + "long" * 11 + "A"
    graph = {
        "num_nodes": 2, "num_edges": 2, "density": 1.0, "top_betweenness": {key: 0.0},
        "metric_status": {"betweenness": "computed"},
    }
    (tmp_path / "citation_network.json").write_text(json.dumps(graph))
    variables = compute_variables(tmp_path)
    assert key in variables["TOP_BETWEENNESS_TABLE"]
    assert variables["CITATION_DENSITY_PCT"] == "100.00"


def test_temporal_error_never_substitutes_retained_totals_or_zero_rates(tmp_path):
    (tmp_path / "corpus.jsonl").write_text('{"title":"Undated"}\n')
    (tmp_path / "temporal_analysis.json").write_text(json.dumps({"error": "No dated records"}))
    variables = compute_variables(tmp_path)
    assert variables["TEMPORAL_TOTAL_PAPERS"] == variables["YEAR_SPAN"] == "pending"
    assert variables["CAGR_PCT"] == variables["MEAN_YOY_GROWTH_PCT"] == "N/A"


def test_missing_descriptive_measurements_do_not_become_numbers(tmp_path):
    (tmp_path / "descriptive_stats.json").write_text(json.dumps({
        "descriptive_stats": {"total": 1, "unique_authors": 0, "citation_count_total": False},
        "citation_distribution": {"n": 1},
    }))
    (tmp_path / "tfidf_data.json").write_text(json.dumps({"matrix": []}))
    values = compute_variables(tmp_path)
    assert values["UNIQUE_AUTHORS"] == "0"
    assert values["CITATION_MEAN"] == values["CITATION_MEDIAN"] == values["CITATION_TOTAL"] == "pending"
    assert values["NUM_VOCAB_FEATURES"] == values["GINI_COEFFICIENT"] == "pending"

def test_partial_workflow_scores_do_not_impute_zero(tmp_path):
    (tmp_path / "reproducibility_summary.json").write_text('{"n_papers_scored": 0, "n_low_score": 0}')
    (tmp_path / "reproducibility_scores.json").write_text('{"record": {"composite_score": 0, "content_score": 0}}')
    values = compute_variables(tmp_path)
    assert values["REPRODUCIBILITY_MEAN_SCORE"] == "pending"
    assert values["REPRODUCIBILITY_N_PAPERS_SCORED"] == values["REPRODUCIBILITY_LOW_SCORE_COUNT"] == "0"
    assert "| record | 0.000 | 0.000 | pending |" in values["REPRODUCIBILITY_TABLE"]
