"""Analysis artifact variables."""

from __future__ import annotations

import math

from template_literature_meta_analysis.manuscript.variables._logging import logger
from template_literature_meta_analysis.manuscript.variables.context import ExtractContext
from template_literature_meta_analysis.manuscript.variables.formatters import latex_number


_ASSESSMENT_KEYS = (
    "ABSTRACT_COVERAGE_PCT", "ABSTRACT_COUNT", "NO_ABSTRACT_COUNT",
    "OA_COUNT", "OA_UNKNOWN_COUNT", "OA_PCT", "PDF_AVAIL_COUNT", "PDF_AVAIL_PCT",
    "DOI_URL_COUNT", "DOI_COUNT", "ARXIV_ID_COUNT", "OPENALEX_ID_COUNT",
    "PUBLISHER_PDF_COUNT", "NO_FULLTEXT_COUNT",
)


def _counts(section: object, keys: tuple[str, ...], total: int) -> bool:
    """Require a complete, nonnegative partition of the measured population."""
    return (
        isinstance(section, dict)
        and all(type(section.get(key)) is int and 0 <= section[key] <= total for key in keys)
        and sum(section[key] for key in keys) == total
    )


def _coverage(section: dict, keys: tuple[str, ...], percentage: str, total: int) -> bool:
    """Check the separately stored percentage at the producer's one-decimal precision."""
    return (
        _counts(section, keys, total)
        and type(section.get(percentage)) in (float, int)
        and section[percentage] == round(100.0 * section[keys[0]] / total, 1)
    )


def _count(value: object) -> str:
    return str(value) if type(value) is int and value >= 0 else "pending"


def _measurement(value: object, precision: int) -> str:
    if type(value) in (int, float) and math.isfinite(value):
        return f"{value:.{precision}f}"
    return "pending"


def _assessment_variables(ctx: ExtractContext) -> dict[str, str]:
    result = dict.fromkeys(_ASSESSMENT_KEYS, "pending")
    result["DOI_URL_SUMMARY"] = "A separate count for the doi.org domain is unavailable."
    assessment = ctx.load_json("fulltext_assessment.json")
    total = assessment.get("total_papers")
    if type(total) is not int or total <= 0 or total != ctx.corpus_size:
        logger.warning("Missing or incompatible retained assessment denominator")
        return result

    abstracts = assessment.get("abstract_coverage")
    if _coverage(abstracts, ("has_abstract", "no_abstract"), "percent_with_abstract", total):
        result["ABSTRACT_COUNT"] = str(abstracts["has_abstract"])
        result["NO_ABSTRACT_COUNT"] = str(abstracts["no_abstract"])
        result["ABSTRACT_COVERAGE_PCT"] = f"{abstracts['percent_with_abstract']:.1f}"

    oa = assessment.get("open_access")
    if _coverage(oa, ("is_oa", "not_oa", "unknown"), "percent_oa", total):
        result["OA_COUNT"] = str(oa["is_oa"])
        result["OA_UNKNOWN_COUNT"] = str(oa["unknown"])
        result["OA_PCT"] = f"{oa['percent_oa']:.1f}"

    urls = assessment.get("pdf_availability")
    if _coverage(urls, ("has_pdf_url", "no_pdf_url"), "percent_with_pdf", total):
        result["PDF_AVAIL_COUNT"] = str(urls["has_pdf_url"])
        result["PDF_AVAIL_PCT"] = f"{urls['percent_with_pdf']:.1f}"
        domains = assessment.get("pdf_domain_breakdown")
        # The producer saves only the top domains. Omission does not establish a zero.
        if (
            isinstance(domains, dict) and "doi.org" in domains
            and all(type(n) is int and n >= 0 for n in domains.values())
            and sum(domains.values()) <= urls["has_pdf_url"]
        ):
            result["DOI_URL_COUNT"] = str(domains["doi.org"])
            result["DOI_URL_SUMMARY"] = f"The recorded count for the doi.org domain is {domains['doi.org']}."

    identifiers = assessment.get("identifier_coverage")
    if isinstance(identifiers, dict):
        for field, token in (
            ("doi", "DOI_COUNT"), ("arxiv_id", "ARXIV_ID_COUNT"), ("openalex_id", "OPENALEX_ID_COUNT"),
        ):
            value = identifiers.get(field)
            if type(value) is int and 0 <= value <= total:
                result[token] = str(value)
    formats = assessment.get("fulltext_format")
    if _counts(formats, ("latex_source_and_pdf", "publisher_pdf_only", "no_fulltext_available"), total):
        result["PUBLISHER_PDF_COUNT"] = str(formats["publisher_pdf_only"])
        result["NO_FULLTEXT_COUNT"] = str(formats["no_fulltext_available"])
    return result


def extract_analysis(ctx: ExtractContext) -> dict[str, str]:
    """Process extract analysis."""
    variables: dict[str, str] = {
        "ANALYZED_CORPUS_SIZE": "pending",
        "ANALYSIS_MIN_YEAR": "pending",
        "TEXT_FEATURE_LIMIT": "pending",
        "ANALYZED_ABSTRACT_COUNT": "pending",
        "ANALYZED_ABSTRACT_PCT": "pending",
        "NO_ABSTRACT_MARKERS": "pending",
        "UNCLASSIFIED_ABSTRACTS": "pending",
        "H4_TOKEN_COUNT": "pending",
        "H4_FIELD_COUNT": "pending",
        "METADATA_ZERO_CITATIONS": "pending",
        "PMID_KEYS": "pending",
        "TITLE_KEYS": "pending",
    }
    figures_dir = ctx.output_dir / "figures"
    variables["NUM_FIGURES"] = str(len(list(figures_dir.glob("*.png")))) if figures_dir.exists() else "pending"
    if not figures_dir.exists():
        logger.warning("Figures directory not found at %s; NUM_FIGURES=pending", figures_dir)

    topics_raw = ctx.load_json_raw("topics.json")
    if isinstance(topics_raw, list) and topics_raw:
        variables["NUM_TOPICS"] = str(len(topics_raw))
        topic_rows = ["| Topic | Top terms |", "| --- | --- |"]
        for topic in topics_raw:
            if isinstance(topic, dict):
                words = topic.get("top_words", [])
                topic_rows.append(f"| {topic.get('topic_id', '')} | {', '.join(str(w) for w in words[:8])} |")
        variables["TOPIC_TABLE"] = "\n".join(topic_rows)
    else:
        variables["TOPIC_TABLE"] = "| Topic | Top terms |\n| --- | --- |"

    tfidf = ctx.load_json("tfidf_data.json")
    if isinstance(tfidf.get("feature_names"), list):
        feature_names = tfidf["feature_names"]
        variables["NUM_VOCAB_FEATURES"] = str(len(feature_names))
        variables["NUM_VOCAB_FEATURES_LATEX"] = latex_number(len(feature_names))
        variables["TOP_VOCAB_TERMS"] = ", ".join(str(t) for t in feature_names[:20])
    else:
        variables["NUM_VOCAB_FEATURES"] = "pending"
        variables["NUM_VOCAB_FEATURES_LATEX"] = "pending"
        variables["TOP_VOCAB_TERMS"] = ""

    variables.update(_assessment_variables(ctx))

    desc = ctx.load_json("descriptive_stats.json")
    if desc:
        ds = desc.get("descriptive_stats", {})
        if isinstance(ds, dict):
            total = ds.get("total")
            variables["ANALYZED_CORPUS_SIZE"] = _count(total)
            scope = desc.get("analysis_scope", {})
            if not isinstance(scope, dict):
                scope = {}
            variables["ANALYSIS_MIN_YEAR"] = _count(scope.get("min_year"))
            variables["TEXT_FEATURE_LIMIT"] = _count(scope.get("max_features"))
            variables["PMID_KEYS"] = _count(scope.get("pmid_keys"))
            variables["TITLE_KEYS"] = _count(scope.get("title_keys"))
            fields = scope.get("nonempty_abstracts")
            if type(total) is int and total > 0 and type(fields) is int and 0 <= fields <= total:
                # Never substitute retrieval coverage or the dated subset for the text population.
                matrix = tfidf.get("matrix")
                labels = tfidf.get("labels")
                if (
                    isinstance(matrix, list)
                    and isinstance(labels, list)
                    and fields == len(matrix) == len(labels)
                    and all(isinstance(row, list) for row in matrix)
                    and all(isinstance(label, str) and label.strip() for label in labels)
                ):
                    variables["ANALYZED_ABSTRACT_COUNT"] = str(fields)
                    variables["ANALYZED_ABSTRACT_PCT"] = f"{fields / total * 100:.1f}"
                    variables["UNCLASSIFIED_ABSTRACTS"] = str(labels.count("unclassified"))
                    markers = scope.get("no_abstract_markers")
                    if type(markers) is int and 0 <= markers <= fields:
                        variables["NO_ABSTRACT_MARKERS"] = str(markers)
                    tokens = tfidf.get("doc_tokens")
                    if (
                        isinstance(tokens, list)
                        and len(tokens) == fields
                        and all(isinstance(row, list) for row in tokens)
                    ):
                        counts = [row.count("h4") for row in tokens]
                        variables["H4_TOKEN_COUNT"] = str(sum(counts))
                        variables["H4_FIELD_COUNT"] = str(sum(n > 0 for n in counts))
            variables["UNIQUE_AUTHORS"] = _count(ds.get("unique_authors"))
            variables["CITATION_MEAN"] = _measurement(ds.get("citation_count_mean"), 1)
            variables["CITATION_MEDIAN"] = _measurement(ds.get("citation_count_median"), 1)
            variables["CITATION_MAX"] = _count(ds.get("citation_count_max"))
            citations = ds.get("citation_count_total")
            variables["CITATION_TOTAL"] = (
                latex_number(citations) if type(citations) is int and citations >= 0 else "pending"
            )
            variables["PAPERS_PER_AUTHOR_MEAN"] = _measurement(ds.get("papers_per_author_mean"), 2)
            variables["PCT_WITH_DOI"] = _measurement(ds.get("pct_with_doi"), 1)
            venues = ds.get("counts_by_venue", {})
            if isinstance(venues, dict) and venues:
                rows = ["| Venue label | Records |", "| --- | --- |"]
                named = [(v, count) for v, count in venues.items() if v.strip() not in ("", "&NA;")]
                for venue, count in sorted(named, key=lambda item: -item[1])[:10]:
                    rows.append(f"| {venue[:50]} | {count} |")
                variables["TOP_VENUES_TABLE"] = "\n".join(rows)
            else:
                variables["TOP_VENUES_TABLE"] = "| Venue label | Records |\n| --- | --- |"
        cd = desc.get("citation_distribution", {})
        if isinstance(cd, dict):
            variables["GINI_COEFFICIENT"] = _measurement(cd.get("gini"), 3)
            variables["CITATION_DIST_N"] = _count(cd.get("n"))
            hist = cd.get("histogram", {})
            if isinstance(hist, dict) and hist:
                rows = ["| Citations | Papers |", "| --- | --- |"]
                if (
                    isinstance(ds, dict)
                    and type(ds.get("total")) is int
                    and type(cd.get("n")) is int and cd["n"] == ds["total"]
                    and "0" in hist
                    and all(type(count) is int and count >= 0 for count in hist.values())
                    and sum(hist.values()) == ds["total"]
                ):
                    variables["METADATA_ZERO_CITATIONS"] = str(hist["0"])
                for label, count in hist.items():
                    rows.append(f"| {label} | {count} |")
                variables["CITATION_DIST_TABLE"] = "\n".join(rows)
            else:
                variables["CITATION_DIST_TABLE"] = "| Citations | Papers |\n| --- | --- |"
        authors = desc.get("author_productivity", [])
        if isinstance(authors, list) and authors:
            rows = ["| Rank | Name string | Records |", "| --- | --- | --- |"]
            names = [
                entry for entry in authors
                if isinstance(entry, list) and len(entry) >= 2 and isinstance(entry[0], str)
                and entry[0].strip() not in ("", "&NA;")
            ]
            for rank, entry in enumerate(names[:10], 1):
                rows.append(f"| {rank} | {entry[0][:40]} | {entry[1]} |")
            variables["TOP_AUTHORS_TABLE"] = "\n".join(rows)
        else:
            variables["TOP_AUTHORS_TABLE"] = "| Rank | Name string | Records |\n| --- | --- | --- |"

    entities = ctx.load_json_raw("entities.json")
    if isinstance(entities, dict) and entities:
        rows = ["| Candidate string | Mentions |", "| --- | --- |"]
        for name, count in sorted(entities.items(), key=lambda x: -x[1])[:15]:
            rows.append(f"| {name[:40]} | {count} |")
        variables["TOP_ENTITIES_TABLE"] = "\n".join(rows)
        variables["NUM_ENTITIES"] = str(len(entities))
    else:
        variables["TOP_ENTITIES_TABLE"] = "| Candidate string | Mentions |\n| --- | --- |"
        variables["NUM_ENTITIES"] = "0" if entities == {} else "pending"

    keyphrases = ctx.load_json("keyphrases.json")
    kp_list = keyphrases.get("top_keyphrases", []) if isinstance(keyphrases, dict) else []
    if kp_list:
        rows = ["| Candidate phrase | Maximum within-field frequency |", "| --- | --- |"]
        for entry in kp_list[:15]:
            if isinstance(entry, dict):
                rows.append(f"| {entry.get('phrase', '')[:40]} | {_measurement(entry.get('score'), 4)} |")
        variables["TOP_KEYPHRASES_TABLE"] = "\n".join(rows)
        variables["NUM_KEYPHRASES"] = str(len(kp_list))
    else:
        variables["TOP_KEYPHRASES_TABLE"] = "| Candidate phrase | Maximum within-field frequency |\n| --- | --- |"
        variables["NUM_KEYPHRASES"] = "0" if keyphrases.get("top_keyphrases") == [] else "pending"

    emb = ctx.load_json("embedding_analysis.json")
    if emb:
        variables["NUM_EMBEDDING_CLUSTERS"] = _count(emb.get("num_clusters"))
        pairs = emb.get("top_similar_pairs", [])
        if isinstance(pairs, list) and pairs:
            rows = ["| Query ID | Neighbor ID | Cosine similarity |", "| --- | --- | --- |"]
            for pair in pairs[:10]:
                if isinstance(pair, dict):
                    rows.append(
                        f"| `{pair.get('paper_a', '')}` | `{pair.get('paper_b', '')}` | "
                        f"{_measurement(pair.get('similarity'), 4)} |"
                    )
            variables["TOP_SIMILAR_PAIRS_TABLE"] = "\n".join(rows)
        else:
            variables["TOP_SIMILAR_PAIRS_TABLE"] = "| Query ID | Neighbor ID | Cosine similarity |\n| --- | --- | --- |"
    else:
        variables["NUM_EMBEDDING_CLUSTERS"] = "pending"
        variables["TOP_SIMILAR_PAIRS_TABLE"] = "| Query ID | Neighbor ID | Cosine similarity |\n| --- | --- | --- |"
    return variables
