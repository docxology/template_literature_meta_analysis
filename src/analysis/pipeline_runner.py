"""Meta-analysis pipeline: bibliometrics, text, citation network."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import time
from collections import Counter
from pathlib import Path
from statistics import median

import networkx as nx

from template_literature_meta_analysis.analysis.citation_network import (
    build_citation_graph,
    build_reference_index,
    compute_network_metrics,
    detect_communities,
    resolve_citations,
)
from template_literature_meta_analysis.analysis.descriptive_stats import build_meta_report, save_meta_report
from template_literature_meta_analysis.analysis.entities import corpus_entities, extract_keyphrases
from template_literature_meta_analysis.analysis.subfield_classifier import classify_corpus
from template_literature_meta_analysis.analysis.temporal_analysis import (
    compute_subfield_timeline,
    compute_temporal_metrics,
    estimate_growth_rate,
)
from template_literature_meta_analysis.analysis.text_processing import build_tfidf_matrix, tokenize_documents
from template_literature_meta_analysis.analysis.topic_modeling import fit_nmf_topics
from template_literature_meta_analysis.literature.corpus import Corpus
from template_literature_meta_analysis.config import DEFAULT_SEED, resolve_manuscript_dir
from template_literature_meta_analysis.reporting import (
    ANALYSIS_FILES,
    analysis_hashes,
    check_corpus_origin,
    file_sha256,
    graph_sha256,
)
from template_literature_meta_analysis.retained_inputs import recheck_inputs, reviewed_inputs


def run_meta_analysis_pipeline(
    args: argparse.Namespace,
    *,
    project_root: Path,
    config_source_bytes: bytes | None = None,
    synthetic: bool = False,
) -> None:
    """Run bibliometric analysis and write JSON artifacts under output/data/."""
    logger = logging.getLogger("meta_analysis")
    output_dir = Path(args.output_dir)
    data_dir = output_dir / "data"
    figures = output_dir / "figures"
    if output_dir.is_symlink() or data_dir.is_symlink() or figures.is_symlink():
        raise ValueError("Use a fresh output directory without linked paths")
    if any((data_dir / name).exists() or (data_dir / name).is_symlink() for name in ANALYSIS_FILES) or (
        figures.exists() and any(figures.iterdir())
    ):
        raise ValueError("Existing analysis or figures. Use a fresh output directory.")
    reviewed = reviewed_inputs(project_root, output_dir)
    pipeline_start = time.monotonic()

    corpus_path = Path(args.corpus)
    if reviewed and corpus_path.resolve() != (data_dir / "corpus.jsonl").resolve():
        raise ValueError("The retained project requires its own reviewed corpus")
    corpus_digest = file_sha256(corpus_path)
    marker_path = output_dir / "synthetic_demo.json"
    marker_digest = check_corpus_origin(corpus_path, marker_path, synthetic=synthetic, digest=corpus_digest)
    config_path = resolve_manuscript_dir(project_root) / "config.yaml"
    if config_source_bytes is None and config_path.is_file():
        config_source_bytes = config_path.read_bytes()
    seed = getattr(args, "seed", DEFAULT_SEED)
    identity = {
        "input_kind": "synthetic" if synthetic else "analysis",
        "corpus_sha256": corpus_digest,
        "config_sha256": hashlib.sha256(config_source_bytes).hexdigest() if config_source_bytes is not None else None,
        "synthetic_marker_sha256": marker_digest,
        "retained_manifest_sha256": reviewed.manifest_sha256 if reviewed else None,
        "min_year": args.min_year,
        "max_features": args.max_features,
        "n_topics": args.n_topics,
        "seed": seed,
    }
    if reviewed:
        reviewed.check_scope(identity)
    if type(seed) is not int or seed != DEFAULT_SEED:
        raise ValueError(f"Stage 02 uses the fixed NMF seed {DEFAULT_SEED}")
    corpus = Corpus.load(corpus_path)
    papers = [p for p in corpus.papers if p.year is None or p.year >= args.min_year]
    logger.info("Loaded %d papers (filtered >= %d)", len(papers), args.min_year)
    data_dir.mkdir(parents=True, exist_ok=True)
    classified = classify_corpus(papers, config_path=config_path, config_source_bytes=config_source_bytes)
    subfield_counts = {sf: len(plist) for sf, plist in classified.items()}
    subfield_path = data_dir / "subfield_classification.json"
    with open(subfield_path, "w", encoding="utf-8") as handle:
        json.dump(subfield_counts, handle, indent=2)
    print(str(subfield_path))

    timeline = compute_subfield_timeline(classified)
    timeline_path = data_dir / "subfield_timeline.json"
    with open(timeline_path, "w", encoding="utf-8") as handle:
        json.dump(timeline, handle, indent=2)
    print(str(timeline_path))

    try:
        temporal = compute_temporal_metrics(papers)
        # Counts are defined for one observed year; inter-year growth is not.
        # Keep the strict estimator's two-year precondition and report absence
        # explicitly instead of fabricating zero growth or discarding counts.
        growth = (
            estimate_growth_rate(temporal["year_counts"])
            if len(temporal["year_counts"]) >= 2
            else {"mean_growth_rate": None, "doubling_time": None, "cagr": None}
        )
        temporal_results = {
            "year_counts": {str(k): v for k, v in temporal["year_counts"].items()},
            "smoothed_annual": {str(k): v for k, v in temporal.get("smoothed_annual", {}).items()},
            "cumulative": {str(k): v for k, v in temporal["cumulative"].items()},
            "first_year": temporal["first_year"],
            "last_year": temporal["last_year"],
            "total_papers": temporal["total_papers"],
            "peak_year": temporal["peak_year"],
            "mean_growth_rate": growth["mean_growth_rate"],
            "doubling_time": growth["doubling_time"],
            "cagr": growth["cagr"],
        }
        if len(temporal["year_counts"]) == 1:
            temporal_results["growth_status"] = "insufficient_years"
    except ValueError as exc:
        logger.warning("Temporal analysis skipped: %s", exc)
        temporal_results = {"error": str(exc)}

    temporal_path = data_dir / "temporal_analysis.json"
    with open(temporal_path, "w", encoding="utf-8") as handle:
        json.dump(temporal_results, handle, indent=2)
    print(str(temporal_path))

    paper_subfield = {paper.canonical_id: sf for sf, plist in classified.items() for paper in plist}
    papers_with_abs = [p for p in papers if p.abstract and p.abstract.strip()]
    documents = [p.abstract for p in papers_with_abs]
    doc_labels = [paper_subfield[p.canonical_id] for p in papers_with_abs]

    tfidf_matrix = None
    feature_names: list[str] = []
    if documents:
        tfidf_matrix, feature_names = build_tfidf_matrix(documents, max_features=args.max_features)
        tfidf_data = {
            "matrix": tfidf_matrix.tolist(),
            "feature_names": list(feature_names),
            "labels": doc_labels,
            "doc_tokens": tokenize_documents(documents),
        }
        tfidf_path = data_dir / "tfidf_data.json"
        with open(tfidf_path, "w", encoding="utf-8") as handle:
            json.dump(tfidf_data, handle)
        logger.info("TF-IDF data saved: %s", tfidf_path)

    if tfidf_matrix is not None and tfidf_matrix.size > 0:
        topics = fit_nmf_topics(tfidf_matrix, feature_names, n_topics=args.n_topics, seed=DEFAULT_SEED)
        topics_path = data_dir / "topics.json"
        with open(topics_path, "w", encoding="utf-8") as handle:
            json.dump(topics, handle, indent=2)
        print(str(topics_path))

    ref_index = build_reference_index(papers)
    citations = resolve_citations(papers, ref_index, logger)
    graph = build_citation_graph(papers, citations)
    metrics = compute_network_metrics(graph)
    communities = detect_communities(graph)
    for node_id, comm_id in communities.items():
        if graph.has_node(node_id):
            graph.nodes[node_id]["community"] = comm_id

    gml_path = data_dir / "citation_graph.gml"
    nx.write_gml(graph, str(gml_path))

    community_sizes = Counter(communities.values())
    in_degrees = [degree for _, degree in graph.in_degree()]
    network_results = {
        "graph_sha256": graph_sha256(graph),
        "num_nodes": metrics["num_nodes"],
        "num_edges": metrics["num_edges"],
        "density": metrics["density"],
        "avg_in_degree": metrics["avg_in_degree"],
        "zero_in_degree_nodes": in_degrees.count(0),
        "median_in_degree": median(in_degrees) if in_degrees else None,
        "avg_out_degree": metrics["avg_out_degree"],
        "max_in_degree": metrics["max_in_degree"],
        "max_out_degree": metrics["max_out_degree"],
        "connected_components": metrics["connected_components"],
        "num_communities": len(community_sizes),
        "singleton_communities": sum(size == 1 for size in community_sizes.values()),
        "records_with_references": sum(bool(p.references) for p in papers),
        "matched_references": len(citations),
        "total_references": sum(len(p.references) for p in papers),
        "metric_status": metrics["metric_status"],
        **{
            f"top_{name}": dict(list(metrics[name].items())[:5])
            for name in ("pagerank", "hubs", "authorities", "betweenness", "closeness")
        },
        "degree_assortativity": metrics["degree_assortativity"],
        "avg_clustering": metrics["avg_clustering"],
    }
    network_path = data_dir / "citation_network.json"
    with open(network_path, "w", encoding="utf-8") as handle:
        json.dump(network_results, handle, indent=2, allow_nan=False)
    print(str(network_path))

    # Entity and keyphrase extraction over abstracts.
    # Serializes top entities and keyphrases for the corpus.
    if papers_with_abs:
        try:
            entity_results = corpus_entities(papers_with_abs, field="abstract")
            # Keep top 30 entities
            top_entities = dict(sorted(entity_results.items(), key=lambda x: -x[1])[:30])
            entity_path = data_dir / "entities.json"
            with open(entity_path, "w", encoding="utf-8") as handle:
                json.dump(top_entities, handle, indent=2)
            print(str(entity_path))

            # Top keyphrases across the corpus
            all_keyphrases: dict[str, float] = {}
            for paper in papers_with_abs:
                for phrase, score in extract_keyphrases(paper.abstract, top_k=10):
                    all_keyphrases[phrase] = max(all_keyphrases.get(phrase, 0), score)
            top_kp = sorted(all_keyphrases.items(), key=lambda x: -x[1])[:50]
            keyphrase_data = {"top_keyphrases": [{"phrase": p, "score": s} for p, s in top_kp]}
            keyphrase_path = data_dir / "keyphrases.json"
            with open(keyphrase_path, "w", encoding="utf-8") as handle:
                json.dump(keyphrase_data, handle, indent=2)
            print(str(keyphrase_path))
        except (OSError, ValueError) as exc:
            logger.warning("Entity/keyphrase extraction skipped: %s", exc)

    # Embedding similarity: compute and serialize top similar pairs + cluster labels
    if tfidf_matrix is not None and tfidf_matrix.shape[0] >= 2:
        try:
            from template_literature_meta_analysis.analysis.embeddings import (
                cluster_embeddings,
                embed_corpus,
                most_similar,
            )

            doc_ids, embeddings = embed_corpus(
                papers_with_abs,
                field="abstract",
                n_components=50,
                max_features=args.max_features,
                seed=42,
            )

            # Top 20 most similar pairs (excluding self-similarity)
            similar_pairs: list[dict] = []
            for i in range(min(len(doc_ids), 200)):  # Cap for performance
                neighbors = most_similar(embeddings, doc_ids, i, top_k=3)
                for neighbor_id, score in neighbors:
                    similar_pairs.append(
                        {
                            "paper_a": doc_ids[i],
                            "paper_b": neighbor_id,
                            "similarity": float(score),
                        }
                    )
            similar_pairs.sort(key=lambda x: -x["similarity"])
            similar_pairs = similar_pairs[:20]

            # Cluster labels (k=5 or fewer for small corpora)
            n_clusters = min(5, len(papers_with_abs))
            cluster_labels = cluster_embeddings(embeddings, n_clusters=n_clusters, seed=42)
            cluster_data = {
                "num_clusters": n_clusters,
                "cluster_assignments": {
                    doc_ids[i]: int(cluster_labels[i]) for i in range(min(len(doc_ids), len(cluster_labels)))
                },
                "top_similar_pairs": similar_pairs,
            }
            embedding_path = data_dir / "embedding_analysis.json"
            with open(embedding_path, "w", encoding="utf-8") as handle:
                json.dump(cluster_data, handle, indent=2)
            print(str(embedding_path))
        except (ImportError, OSError, ValueError, ArithmeticError) as exc:
            logger.warning("Embedding similarity analysis skipped: %s", exc)

    # Descriptive statistics: venue distribution, author productivity, citation
    # distribution with Gini coefficient, and metadata coverage rates.
    # Record the selection used here. Retrieval settings can differ from these CLI arguments.
    if file_sha256(corpus_path) != corpus_digest:
        raise ValueError("The corpus changed during analysis")
    if check_corpus_origin(corpus_path, marker_path, synthetic=synthetic, digest=corpus_digest) != marker_digest:
        raise ValueError("The synthetic marker changed during analysis")
    recheck_inputs(project_root, output_dir, reviewed)
    # Write the inventory last so a partial run cannot qualify as a complete report.
    scope = {
        **identity,
        "artifact_sha256": analysis_hashes(data_dir),
        "nonempty_abstracts": len(papers_with_abs),
        "no_abstract_markers": documents.count("[No abstract available]"),
        "pmid_keys": sum(p.canonical_id.startswith("pmid:") for p in papers),
        "title_keys": sum(p.canonical_id.startswith("title:") for p in papers),
    }
    meta_report = build_meta_report(papers, extras={"analysis_scope": scope})
    meta_report_path = data_dir / "descriptive_stats.json"
    save_meta_report(meta_report, meta_report_path)
    recheck_inputs(project_root, output_dir, reviewed, analysis=True)
    print(str(meta_report_path))

    logger.info(
        "Pipeline complete in %.1fs (%d papers, %d citation edges)",
        time.monotonic() - pipeline_start,
        len(papers),
        metrics["num_edges"],
    )
