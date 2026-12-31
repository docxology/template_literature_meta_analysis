"""Figure generation from template_literature_meta_analysis.analysis JSON artifacts."""

from __future__ import annotations

import argparse
import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import matplotlib
import networkx as nx
import numpy as np

os.environ.setdefault("MPLBACKEND", "Agg")

from template_literature_meta_analysis.config import resolve_manuscript_dir
from template_literature_meta_analysis.reporting import figure_inputs, file_sha256, graph_sha256
from template_literature_meta_analysis.retained_inputs import recheck_inputs, reviewed_inputs
from template_literature_meta_analysis.visualization.advanced.embeddings import (
    plot_dendrogram,
    plot_pca_embeddings,
    plot_term_heatmap,
)
from template_literature_meta_analysis.visualization.advanced.topics import (
    plot_cooccurrence_matrix,
    plot_topic_term_bars,
)
from template_literature_meta_analysis.visualization.advanced.word_cloud import plot_word_cloud
from template_literature_meta_analysis.visualization.citation_plots import (
    plot_citation_network,
    plot_degree_distribution,
)
from template_literature_meta_analysis.visualization.descriptive_plots import (
    plot_author_productivity,
    plot_citation_distribution,
    plot_entity_bar_chart,
    plot_similarity_heatmap,
    plot_top_venues,
)
from template_literature_meta_analysis.visualization.field_overview import (
    plot_field_summary,
    plot_subfield_distribution,
)
from template_literature_meta_analysis.visualization.style import (
    VIZ_CONFIG,
    apply_visual_style,
    load_viz_labels_from_config,
)
from template_literature_meta_analysis.visualization.temporal_plots import (
    plot_growth_curve,
    plot_subfield_timeline,
    timeline_counts,
)


_ORIGIN_LABELS = {
    "synthetic": "Synthetic demonstration",
    "unverified_diagnostic": "Unverified diagnostic",
}


FIGURE_SPECS: tuple[str, ...] = (
    "subfield_classification.json",
    "temporal_analysis.json",
    "subfield_timeline.json",
    "citation_network.json",
    "citation_graph.gml",
    "topics.json",
    "tfidf_data.json",
    "descriptive_stats.json",
    "entities.json",
    "embedding_analysis.json",
)

FIGURE_CAPTIONS = {
    "field_summary.png": "Analyzed records by keyword assignment, including unmatched records.",
    "subfield_distribution.png": (
        "Shares of analyzed records by keyword assignment. Groups below two percent form Other."
    ),
    "growth_curve.png": "Annual and cumulative publication counts in the dated analysis subset.",
    "subfield_timeline.png": "Annual counts of dated records by keyword assignment.",
    "citation_network.png": (
        "Up to 100 records with the highest full-graph in-degrees and the directed links among them. Node area "
        "and rank use in-degree within this subset."
    ),
    "degree_distribution.png": (
        "Incoming links in the full directed graph. Title statistics include records with zero incoming links."
    ),
    "word_cloud.png": "Term cloud weighted by the largest saved NMF weight for each term.",
    "topic_term_bars.png": "Leading terms per NMF topic on a shared weight scale.",
    "pca_embeddings.png": "Principal components of the abstract TF-IDF matrix used for topic modeling.",
    "term_heatmap.png": "Mean abstract TF-IDF weights for terms with high variance across assignment groups.",
    "dendrogram.png": "Ward clustering of mean TF-IDF vectors for groups represented among analyzed abstracts.",
    "cooccurrence_matrix.png": (
        "Joint abstract counts for frequent terms, divided by the largest joint count when positive."
    ),
    "citation_distribution.png": (
        "Citation counts recorded in analyzed metadata, separate from links in the citation graph."
    ),
    "top_venues.png": "Analyzed records per recorded venue string, with missing labels omitted.",
    "author_productivity.png": "Analyzed records per recorded author string, with missing labels omitted.",
    "similarity_heatmap.png": "Ranked bars for directed cosine matches from up to 200 abstract queries.",
    "entity_bar_chart.png": "Candidate strings ranked by mentions in analyzed abstract fields.",
}

# Describe the encodings separately from the print captions.
FIGURE_ALT_TEXT = {
    "field_summary.png": (
        "Horizontal bars give counts and shares of all analyzed records. Unclassified denotes records with no "
        "keyword match. The title gives the denominator."
    ),
    "subfield_distribution.png": (
        "Donut slices show shares of all analyzed records, with the total in the centre. Other combines groups "
        "below two percent. The assignment table lists the individual counts."
    ),
    "growth_curve.png": (
        "Bars use the left scale. The black cumulative line uses the right scale. A dashed line shows "
        "smoothing when available. The title gives the peak and total. The legend identifies the median year."
    ),
    "subfield_timeline.png": (
        "Stacked bands show annual counts by assignment, including unmatched records when present. Their "
        "combined height gives the annual total. Empty calendar years have zero height. The title reports "
        "the number of dated records."
    ),
    "citation_network.png": (
        "Arrows show links among up to 100 records selected by full-graph in-degree. The title distinguishes "
        "the full and displayed graphs. Larger nodes receive more displayed links. Numbers key up to five "
        "leading internal in-degrees to full IDs. Colours distinguish supplied communities only when a "
        "complete key fits."
    ),
    "degree_distribution.png": (
        "The title gives zero and positive counts, mean and median across all nodes. If maximum in-degree "
        "exceeds 20, only positive degrees enter log-spaced bins and both axes are logarithmic. Otherwise "
        "linear bins include zero."
    ),
    "word_cloud.png": (
        "Blue text on white shows selected terms from the topic lists. Type size reflects each term's maximum "
        "saved topic weight. Position and colour do not indicate frequency or topic."
    ),
    "topic_term_bars.png": (
        "One panel per topic shows up to ten terms in descending weight order. Panels use the same horizontal "
        "scale and occupy at most two columns. Markup can appear as a term."
    ),
    "pca_embeddings.png": (
        "Each dot projects one abstract field onto the first two principal components. Colours show keyword "
        "assignments, including Unclassified when present. Outside labels point to selected scaled term "
        "loadings. Axes give explained variance."
    ),
    "term_heatmap.png": (
        "Rows identify observed keyword groups, including Unclassified when present. Vertical labels identify "
        "up to twenty terms selected by variance across group means. Darker red cells indicate higher mean "
        "TF-IDF."
    ),
    "dendrogram.png": (
        "Leaves represent assignment groups present in the abstract subset, including Unclassified when "
        "present. Height gives Ward distance between clusters. An inset reports the cophenetic correlation."
    ),
    "cooccurrence_matrix.png": (
        "Numbered columns correspond to the numbered term rows. Up to thirty terms are ranked by the number of "
        "abstract fields containing them. Darker blue indicates more shared fields relative to the maximum "
        "pair count. The diagonal is zero."
    ),
    "citation_distribution.png": (
        "Bars group analyzed records into citation-count buckets. Labels give nonzero bucket sizes. The title "
        "reports the record count, total recorded citations and Gini coefficient."
    ),
    "top_venues.png": (
        "Horizontal bars count records for venue strings drawn from the ten saved names. Blank and missing "
        "labels are excluded. Spelling and case variants remain separate. Long labels may be shortened."
    ),
    "author_productivity.png": (
        "Horizontal bars show records per name string from the twenty saved entries. Each string counts once "
        "per record. Blank and missing labels are excluded. Variants remain separate, and a string can refer "
        "to several people."
    ),
    "similarity_heatmap.png": (
        "Bars show up to fifteen directed matches. The first two hundred abstract rows at most each supply up "
        "to three neighbours. Arrows run from query to neighbour. A numbered key lists full IDs. Reciprocal "
        "pairs can appear twice."
    ),
    "entity_bar_chart.png": (
        "Horizontal bars count mentions for up to twenty regular-expression candidates. Repeated mentions in a "
        "field count separately. Section headings can match, so the strings need not identify entities."
    ),
}


def _load_json(path: Path, logger: logging.Logger) -> Any:
    if not path.exists():
        logger.warning("%s not found, skipping", path)
        return {}
    with open(path, encoding="utf-8") as handle:
        loaded = json.load(handle)
    return loaded


def _require_fresh(directory: Path) -> None:
    if directory.is_symlink() or directory.exists() and (not directory.is_dir() or any(directory.iterdir())):
        raise ValueError("Existing figure products. Use a fresh output directory.")


@contextmanager
def _figure_workspace(destination: Path) -> Iterator[Path]:
    """A failed draw or registry write leaves the destination untouched."""
    _require_fresh(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".figures-", dir=destination.parent) as temporary:
        build = Path(temporary)
        yield build
        _require_fresh(destination)
        build.replace(destination)


def generate_all_figures(args: argparse.Namespace, *, generated_by: str = "04_generate_figures.py") -> list[str]:
    """Verify the set before publishing. The demo wrapper supplies its own producer name."""
    logger = logging.getLogger("generate_figures")
    project_root = Path(getattr(args, "project_root", None) or Path(__file__).resolve().parents[2])
    config = resolve_manuscript_dir(project_root) / "config.yaml"
    input_dir = Path(args.input_dir)
    destination = Path(args.output_dir)
    _require_fresh(destination)
    complete = getattr(args, "require_complete", False)
    reviewed = reviewed_inputs(project_root, input_dir.parent, analysis=True)
    if reviewed and (input_dir.name != "data" or input_dir.is_symlink()):
        raise ValueError("Expected the reviewed project data directory")
    if destination.resolve() == (project_root / "output/figures").resolve():
        if reviewed_inputs(project_root, project_root / "output", analysis=True) != reviewed:
            raise ValueError("Cannot import external charts into the retained project")
        if reviewed and not complete:
            raise ValueError("Use a separate destination for diagnostic charts")
    mode, digest = figure_inputs(input_dir, config, complete=complete)
    load_viz_labels_from_config(project_root)
    matplotlib.rcParams["savefig.dpi"] = args.dpi
    VIZ_CONFIG["dpi"] = args.dpi
    apply_visual_style()

    with _figure_workspace(destination) as build:
        paths = [Path(name) for name in _draw_figures(input_dir, build, logger)]
        names = {path.name for path in paths}
        if (
            len(names) != len(paths)
            or set(paths) != set(build.iterdir())
            or not names <= FIGURE_CAPTIONS.keys()
            or complete and names != FIGURE_CAPTIONS.keys()
        ):
            raise ValueError("Generated figure paths differ from the required set")
        if label := _ORIGIN_LABELS.get(mode):
            for path in paths:
                _label_origin(path, args.dpi, label)
        if paths:
            _register_figures(paths, build, mode, digest, complete, generated_by)
        if figure_inputs(input_dir, config, complete=complete) != (mode, digest):
            raise ValueError("Figure inputs changed while drawing")
        _verify_figures(build, names, mode, digest, complete, generated_by)
        recheck_inputs(project_root, input_dir.parent, reviewed, analysis=True)

    recheck_inputs(project_root, input_dir.parent, reviewed, analysis=True)

    generated = [str(destination / path.name) for path in paths]
    for name in generated:
        print(name)
    logger.info("Generated %d figures", len(generated))
    return generated


def _year_counts(raw: dict[str, int]) -> dict[int, int]:
    if not isinstance(raw, dict) or any(
        not year.isascii() or not year.isdecimal() or str(int(year)) != year or not 1 <= int(year) <= 9999
        or type(count) is not int or count < 0
        for year, count in raw.items()
    ):
        raise ValueError("Expected integer annual counts and calendar years")
    return {int(year): count for year, count in raw.items()}


def _draw_figures(input_dir: Path, output_dir: Path, logger: logging.Logger) -> list[str]:
    generated_paths: list[str] = []

    subfield_data = _load_json(input_dir / "subfield_classification.json", logger)
    if subfield_data:
        total_papers = sum(subfield_data.values())
        generated_paths.append(str(plot_field_summary(total_papers, subfield_data, output_dir / "field_summary.png")))
        generated_paths.append(str(plot_subfield_distribution(subfield_data, output_dir / "subfield_distribution.png")))

    temporal_path = input_dir / "temporal_analysis.json"
    # Only an omitted companion permits standalone timeline validation.
    if temporal_path.exists(follow_symlinks=False):
        temporal_data = _load_json(temporal_path, logger)
        year_counts = _year_counts(temporal_data.get("year_counts", {}))
    else:
        logger.warning("%s not found, skipping the growth curve", temporal_path)
        year_counts = None
    if year_counts:
        cumulative = _year_counts(temporal_data["cumulative"])
        running = 0
        for year, count in sorted(year_counts.items()):
            running += count
            if cumulative.get(year) != running:
                raise ValueError("Cumulative counts differ from annual counts")
        if set(cumulative) != set(year_counts) or temporal_data.get("total_papers", running) != running:
            raise ValueError("Inconsistent temporal totals")
        smoothed = {int(k): v for k, v in temporal_data.get("smoothed_annual", {}).items()}
        generated_paths.append(
            str(
                plot_growth_curve(
                    year_counts,
                    cumulative,
                    output_dir / "growth_curve.png",
                    smoothed_annual=smoothed,
                )
            )
        )

    timeline_data = _load_json(input_dir / "subfield_timeline.json", logger)
    if timeline_data:
        converted = {sf: _year_counts(yrs) for sf, yrs in timeline_data.items()}
        timeline_counts(converted, year_counts)
        generated_paths.append(str(plot_subfield_timeline(converted, output_dir / "subfield_timeline.png")))

    network_data = _load_json(input_dir / "citation_network.json", logger)
    if network_data and network_data.get("num_nodes", 0) > 0:
        try:
            graph = nx.read_gml(input_dir / "citation_graph.gml")
        except (OSError, nx.NetworkXError, ValueError) as exc:
            logger.error("Cannot read citation graph: %s", exc)
        else:
            if (
                graph.is_directed()
                and not graph.is_multigraph()
                and type(network_data.get("num_nodes")) is int
                and type(network_data.get("num_edges")) is int
                and graph.number_of_nodes() == network_data["num_nodes"]
                and graph.number_of_edges() == network_data["num_edges"]
                and graph_sha256(graph) == network_data.get("graph_sha256")
            ):
                # Let either drawing failure abort the private build, including the first plot.
                network = plot_citation_network(graph, output_dir / "citation_network.png")
                distribution = plot_degree_distribution(graph, output_dir / "degree_distribution.png")
                generated_paths.extend((str(network), str(distribution)))
            else:
                logger.error("Citation graph differs from the directed analysis graph")

    # Retained scores, trends and counts lack definition and extraction provenance.
    # Omit all four hypothesis and assertion charts from this report.
    topics_data = _load_json(input_dir / "topics.json", logger)
    if isinstance(topics_data, list) and topics_data:
        word_weights: dict[str, float] = {}
        for topic in topics_data:
            for word, weight in zip(topic.get("top_words", []), topic.get("weights", [])):
                word_weights[word] = max(word_weights.get(word, 0), weight)
        if word_weights:
            generated_paths.append(str(plot_word_cloud(word_weights, output_dir / "word_cloud.png")))
        generated_paths.append(str(plot_topic_term_bars(topics_data, output_dir / "topic_term_bars.png")))

    tfidf_data = _load_json(input_dir / "tfidf_data.json", logger)
    if tfidf_data and "matrix" in tfidf_data:
        tfidf_matrix = np.array(tfidf_data["matrix"], dtype=np.float64)
        feature_names = tfidf_data.get("feature_names", [])
        doc_labels = tfidf_data.get("labels", [])
        doc_tokens = tfidf_data.get("doc_tokens", [])
        if tfidf_matrix.shape[0] >= 2 and doc_labels:
            generated_paths.extend(
                [
                    str(
                        plot_pca_embeddings(
                            tfidf_matrix,
                            doc_labels,
                            feature_names,
                            output_dir / "pca_embeddings.png",
                        )
                    ),
                    str(
                        plot_term_heatmap(
                            tfidf_matrix,
                            feature_names,
                            doc_labels,
                            output_dir / "term_heatmap.png",
                        )
                    ),
                    str(plot_dendrogram(tfidf_matrix, doc_labels, output_dir / "dendrogram.png")),
                ]
            )
        if doc_tokens:
            generated_paths.append(str(plot_cooccurrence_matrix(doc_tokens, output_dir / "cooccurrence_matrix.png")))

    # Descriptive statistics figures: citation distribution, top venues, author productivity
    descriptive_data = _load_json(input_dir / "descriptive_stats.json", logger)
    if descriptive_data:
        cit_dist = descriptive_data.get("citation_distribution", {})
        if cit_dist:
            generated_paths.append(str(plot_citation_distribution(cit_dist, output_dir / "citation_distribution.png")))
        stats = descriptive_data.get("descriptive_stats", {})
        if stats:
            generated_paths.append(str(plot_top_venues(stats, output_dir / "top_venues.png")))
        author_data = descriptive_data.get("author_productivity", [])
        if author_data:
            generated_paths.append(str(plot_author_productivity(author_data, output_dir / "author_productivity.png")))

    # Entity bar chart
    entity_data = _load_json(input_dir / "entities.json", logger)
    if entity_data:
        generated_paths.append(str(plot_entity_bar_chart(entity_data, output_dir / "entity_bar_chart.png")))

    # Directed similarity bars retain the historical filename.
    embedding_data = _load_json(input_dir / "embedding_analysis.json", logger)
    if embedding_data:
        similar_pairs = embedding_data.get("top_similar_pairs", [])
        if similar_pairs:
            generated_paths.append(str(plot_similarity_heatmap(similar_pairs, output_dir / "similarity_heatmap.png")))

    return generated_paths


def _label_origin(path: Path, dpi: int, text: str) -> None:
    """Add a visible strip outside the plotted area, even when a PNG travels alone."""
    from matplotlib.font_manager import findfont
    from PIL import Image, ImageDraw, ImageFont

    size = max(16, round(17 * dpi / 72))
    font = ImageFont.truetype(findfont("DejaVu Sans"), size)
    with Image.open(path) as image:
        width = max(image.width, round(font.getlength(text)) + 2 * size)
        labeled = Image.new("RGB", (width, image.height + 2 * size), "white")
        labeled.paste(image, ((width - image.width) // 2, 2 * size))
        ImageDraw.Draw(labeled).text((width / 2, size), text, fill="black", font=font, anchor="mm")
    labeled.save(path, dpi=(dpi, dpi))


def _entry(path: Path, mode: str, digest: str, complete: bool, generated_by: str) -> dict[str, Any]:
    prefix = f"{_ORIGIN_LABELS[mode]}. " if mode in _ORIGIN_LABELS else ""
    return {
        "filename": path.name,
        "caption": prefix + FIGURE_CAPTIONS[path.name],
        "label": f"fig:{path.stem}",
        "generated_by": generated_by,
        "metadata": {
            "alt_text": prefix + FIGURE_ALT_TEXT[path.name],
            "sha256": file_sha256(path),
            "input_sha256": digest,
            "input_kind": mode,
            "complete": complete,
        },
    }


def _register_figures(
    paths: list[Path], build: Path, mode: str, digest: str, complete: bool, generated_by: str,
) -> None:
    # Missing registry support must fail the run before any figure becomes visible.
    from infrastructure.documentation.figure_manager import FigureManager

    manager = FigureManager(str(build / "figure_registry.json"))
    for path in paths:
        manager.register_figure(**_entry(path, mode, digest, complete, generated_by))


def _unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Duplicate registry field")
    return fields


def _verify_figures(
    directory: Path, names: set[str], mode: str, digest: str, complete: bool, generated_by: str,
) -> None:
    from PIL import Image

    if not names <= FIGURE_CAPTIONS.keys() or complete and names != FIGURE_CAPTIONS.keys():
        raise ValueError("Unexpected or incomplete figure set")
    registry = directory / "figure_registry.json"
    expected = names | ({registry.name} if names else set())
    if directory.is_symlink() or {path.name for path in directory.iterdir()} != expected:
        raise ValueError("Unexpected or missing figure files")
    if not names:
        return
    if registry.is_symlink() or not registry.is_file():
        raise ValueError("Missing regular figure registry")
    records = json.loads(registry.read_text(encoding="utf-8"), object_pairs_hook=_unique_fields)
    if not isinstance(records, dict) or set(records) != {f"fig:{Path(name).stem}" for name in names}:
        raise ValueError("Unexpected or missing figure labels")
    for name in names:
        path = directory / name
        wanted = _entry(path, mode, digest, complete, generated_by)
        record = records[wanted["label"]]
        if (
            not isinstance(record, dict)
            or any(record.get(key) != value for key, value in wanted.items())
            or record["metadata"]["complete"] is not complete
        ):
            raise ValueError(f"Figure registry mismatch for {name}")
        with Image.open(path) as image:
            if image.format != "PNG":
                raise ValueError(f"Expected a PNG for {name}")
            image.verify()


def require_report_figures(output_dir: Path, config: Path) -> None:
    """Check the complete, current registry and each chart again before retained hydration."""
    mode, digest = figure_inputs(output_dir / "data", config, complete=True)
    if mode != "analysis":
        raise ValueError("Synthetic figures cannot accompany retained chapters")
    _verify_figures(output_dir / "figures", set(FIGURE_CAPTIONS), mode, digest, True, "04_generate_figures.py")
