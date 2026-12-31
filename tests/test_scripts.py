"""Integration tests for script entry points.

Tests that the main() functions in each orchestrator script
can be called without error when given minimal valid input.
Uses real computation; ``sys.argv`` is swapped via ``contextlib`` (no unittest.mock).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest


# Scripts directory
SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"


@contextmanager
def _argv(replacement: list[str]):
    """Temporarily replace ``sys.argv`` for CLI-style tests."""
    saved = sys.argv
    sys.argv = list(replacement)
    try:
        yield
    finally:
        sys.argv = saved


def _load_script_module(name: str, script_path: Path):
    """Load a script file as a module (same pattern as prior tests)."""
    spec = importlib.util.spec_from_file_location(name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {script_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestLiteratureSearchScript:
    """Integration tests for 01_literature_search.py entry point."""

    _skip_all = (
        "--skip-arxiv", "--skip-s2", "--skip-openalex", "--skip-crossref", "--skip-pubmed",
        "--skip-sovietrxiv", "--skip-chinarxiv", "--skip-europepmc", "--skip-biorxiv", "--skip-medrxiv",
    )
    _receipts = ("retrieval_report.json", "retrieval_run_manifest.json")

    def test_main_with_all_sources_skipped(self, tmp_output_dir):
        """Each adapter must report an explicit skip, even when external access is blocked."""
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv(["01_literature_search.py", *self._skip_all, "--output-dir", tmp_output_dir]):
            mod.main()

        data = Path(tmp_output_dir) / "data"
        assert (data / "corpus.jsonl").read_bytes() == b""
        expected = {
            "arXiv", "Semantic Scholar", "OpenAlex", "Crossref", "PubMed",
            "SovietRxiv", "ChinaRxiv", "Europe PMC", "bioRxiv", "medRxiv",
        }
        for filename in self._receipts:
            receipt = json.loads((data / filename).read_bytes())
            assert receipt["run_mode"] == "retrieval" and receipt["corpus_records"] == 0
            observations = receipt["engines"]
            assert len(observations) == len(expected)
            assert {row["source"] for row in observations} == expected
            for row in observations:
                assert row["status"] == row["outcome"] == "skipped"
                assert row["attempts"] == row["returned_count"] == row["fetched"] == row["new_records"] == 0

    def test_parse_args_defaults(self):
        """Verify default argument parsing."""
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv(["01_literature_search.py"]):
            args = mod.parse_args()
        assert args.query is None
        assert args.max_results == 1000
        assert args.resume is True

    def test_parse_args_no_resume(self):
        """Verify --no-resume disables loading an existing corpus."""
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv(["01_literature_search.py", "--no-resume"]):
            args = mod.parse_args()
        assert args.resume is False

    def test_parse_args_can_skip_biorxiv_and_medrxiv_independently(self):
        """The shared API has two independently selectable corpus engines."""
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv(["01_literature_search.py", "--skip-medrxiv"]):
            args = mod.parse_args()

        assert args.skip_medrxiv is True
        assert args.skip_biorxiv is False

    @pytest.mark.parametrize("prior_report", [False, True])
    @pytest.mark.parametrize("prior_manifest", [False, True])
    def test_resume_loads_existing_corpus(self, tmp_output_dir, prior_report, prior_manifest):
        """A populated resume preserves row formatting, unknown fields and file identity."""
        data = Path(tmp_output_dir) / "data"
        data.mkdir()
        corpus = data / "corpus.jsonl"
        row = {"title": "Generated resume case", "year": 2020, "_fixture_origin": {"input_kind": "synthetic"}}
        corpus.write_bytes(b"  " + json.dumps(row, separators=(", ", " : ")).encode() + b"\r\n")
        receipts = [data / name for name in self._receipts]
        for path, present in zip(receipts, (prior_report, prior_manifest), strict=True):
            if present:
                path.write_text(json.dumps({"run_mode": "retrieval", "engines": [], "sentinel": path.name}))

        before = {path: (path.stat(), path.read_bytes()) for path in data.iterdir()}
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv(["01_literature_search.py", "--resume", *self._skip_all, "--output-dir", tmp_output_dir]):
            if prior_manifest and not prior_report:
                with pytest.raises(FileExistsError, match=r"retrieval_run_manifest\.json.*restore.*retrieval_report"):
                    mod.main()
            else:
                mod.main()

        expected = set(before) if prior_report or prior_manifest else {corpus, *receipts}
        assert set(data.iterdir()) == expected
        for path, (original, payload) in before.items():
            current = path.stat()
            assert (current.st_dev, current.st_ino) == (original.st_dev, original.st_ino)
            assert current.st_mtime_ns == original.st_mtime_ns
            assert path.read_bytes() == payload
        if not prior_report and not prior_manifest:
            for path in receipts:
                receipt = json.loads(path.read_bytes())
                assert receipt["run_mode"] == "resume_without_prior_retrieval_report"
                assert receipt["wait_mode"] == "not_attempted"
                assert receipt["corpus_records"] == 1 and receipt["engines"] == []

    @pytest.mark.parametrize("occupied", ["report", "manifest", "both"])
    def test_resume_preserves_occupied_scratch(self, tmp_path: Path, occupied: str) -> None:
        """A collision on the second preparation must also release the first scratch file."""
        data = tmp_path / "data"
        data.mkdir()
        corpus = data / "corpus.jsonl"
        corpus.write_bytes(b'  {"title":"Synthetic resume","year":2020,"extra":"preserve"}\r\n')
        for label, name in zip(("report", "manifest"), self._receipts, strict=True):
            if occupied in (label, "both"):
                (data / (name + ".tmp")).write_bytes(f"interrupted {label}\n".encode())
        before = {path: (path.stat(), path.read_bytes()) for path in data.iterdir()}
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv(["01_literature_search.py", "--resume", *self._skip_all, "--output-dir", str(tmp_path)]):
            with pytest.raises(FileExistsError) as refused:
                mod.main()
        blocked = self._receipts[1 if occupied == "manifest" else 0]
        assert Path(refused.value.filename) == data / (blocked + ".tmp")
        assert set(data.iterdir()) == set(before)
        for path, (original, payload) in before.items():
            current = path.stat()
            assert (current.st_dev, current.st_ino) == (original.st_dev, original.st_ino)
            assert current.st_mtime_ns == original.st_mtime_ns and path.read_bytes() == payload

    @staticmethod
    def _snapshot_tree(root: Path) -> dict[str, tuple[int, int, int, int, int, bytes | str]]:
        snapshot = {}
        for path in sorted(root.rglob("*")):
            info = path.lstat()
            if path.is_symlink():
                payload: bytes | str = str(path.readlink())
            elif path.is_file():
                payload = path.read_bytes()
            else:
                payload = b""
            snapshot[str(path.relative_to(root))] = (
                info.st_mode, info.st_dev, info.st_ino, info.st_nlink, info.st_mtime_ns, payload,
            )
        return snapshot

    def _configured_search(self, root: Path, *, resume: bool, clear_corpus: bool) -> Path:
        path = root / "config.yaml"
        path.write_text(
            "project_config:\n"
            "  search:\n"
            "    term: synthetic demonstration\n"
            f"    resume: {'true' if resume else 'false'}\n"
            f"    clear_corpus: {'true' if clear_corpus else 'false'}\n",
            encoding="utf-8",
        )
        return path

    @pytest.mark.parametrize("mode", ["no_resume", "clear", "empty_resume"])
    @pytest.mark.parametrize("occupied", ["report", "manifest", "both"])
    def test_write_paths_refuse_occupied_scratch_before_mutation(
        self, tmp_path: Path, mode: str, occupied: str,
    ) -> None:
        """Preflight both receipt temporary names before clearing, dispatch or saving."""
        data = tmp_path / "data"
        data.mkdir()
        empty = mode == "empty_resume"
        corpus = data / "corpus.jsonl"
        corpus.write_bytes(
            b"" if empty else b'{"title":"Generated ordinary case","year":2020,"extra":"preserve"}\n'
        )
        for name in self._receipts:
            (data / name).write_bytes(f"earlier {name}\n".encode())
        for label, name in zip(("report", "manifest"), self._receipts, strict=True):
            if occupied in (label, "both"):
                (data / (name + ".tmp")).write_bytes(f"occupied {label}\n".encode())
        config = self._configured_search(
            tmp_path, resume=empty, clear_corpus=mode == "clear",
        )
        before = self._snapshot_tree(tmp_path)
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv([
            "01_literature_search.py", "--config", str(config), *self._skip_all,
            "--output-dir", str(tmp_path),
        ]):
            with pytest.raises(FileExistsError) as refused:
                mod.main()
        blocked = self._receipts[1 if occupied == "manifest" else 0]
        assert Path(refused.value.filename) == data / (blocked + ".tmp")
        assert self._snapshot_tree(tmp_path) == before

    def test_dangling_scratch_symlink_blocks_before_corpus_mutation(self, tmp_path: Path) -> None:
        data = tmp_path / "data"
        data.mkdir()
        corpus = data / "corpus.jsonl"
        corpus.write_bytes(b'{"title":"Generated symlink case","year":2020}\n')
        (data / (self._receipts[0] + ".tmp")).symlink_to(tmp_path / "missing-scratch")
        config = self._configured_search(tmp_path, resume=False, clear_corpus=False)
        before = self._snapshot_tree(tmp_path)
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv([
            "01_literature_search.py", "--config", str(config), *self._skip_all,
            "--output-dir", str(tmp_path),
        ]):
            with pytest.raises(FileExistsError) as refused:
                mod.main()
        assert Path(refused.value.filename) == data / (self._receipts[0] + ".tmp")
        assert self._snapshot_tree(tmp_path) == before

    @pytest.mark.parametrize("occupied", ["report", "manifest", "both"])
    def test_populated_resume_with_report_ignores_occupied_scratch(
        self, tmp_path: Path, occupied: str,
    ) -> None:
        """A no-write populated resume keeps its receipts and any occupied scratch names."""
        data = tmp_path / "data"
        data.mkdir()
        corpus = data / "corpus.jsonl"
        corpus.write_bytes(b'{"title":"Generated populated resume","year":2020}\n')
        for name in self._receipts:
            (data / name).write_bytes(f"earlier {name}\n".encode())
        for label, name in zip(("report", "manifest"), self._receipts, strict=True):
            if occupied in (label, "both"):
                (data / (name + ".tmp")).write_bytes(f"occupied {label}\n".encode())
        config = self._configured_search(tmp_path, resume=True, clear_corpus=False)
        before = self._snapshot_tree(tmp_path)
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv([
            "01_literature_search.py", "--config", str(config), *self._skip_all,
            "--output-dir", str(tmp_path),
        ]):
            mod.main()
        assert self._snapshot_tree(tmp_path) == before

    def test_log_level_flag_accepted(self):
        """Verify --log-level flag is accepted by the argument parser."""
        mod = _load_script_module("literature_search", SCRIPTS_DIR / "01_literature_search.py")
        with _argv(["01_literature_search.py", "--log-level", "DEBUG"]):
            args = mod.parse_args()
        assert args.log_level == "DEBUG"


class TestMetaAnalysisPipelineScript:
    """Integration tests for 02_meta_analysis_pipeline.py entry point."""

    def test_main_with_sample_corpus(self, sample_papers, tmp_output_dir):
        """Verify meta-analysis pipeline runs on sample corpus."""
        from template_literature_meta_analysis.literature.corpus import Corpus

        corpus = Corpus()
        for paper in sample_papers:
            corpus.add(paper)
        corpus_path = Path(tmp_output_dir) / "corpus.jsonl"
        corpus.save(corpus_path)

        mod = _load_script_module("meta_analysis_pipeline", SCRIPTS_DIR / "02_meta_analysis_pipeline.py")
        with _argv(
            [
                "02_meta_analysis_pipeline.py",
                "--corpus",
                str(corpus_path),
                "--output-dir",
                tmp_output_dir,
            ]
        ):
            mod.main()

        data_dir = Path(tmp_output_dir) / "data"
        assert (data_dir / "subfield_classification.json").exists()
        assert (data_dir / "temporal_analysis.json").exists()


class TestBuildKnowledgeGraphScript:
    """Integration tests for 03_build_knowledge_graph.py entry point."""

    def test_main_generates_llm_assertions(self, sample_papers, tmp_output_dir, httpserver):
        """Verify KG construction with LLM assertion extraction via local HTTP."""
        from template_literature_meta_analysis.literature.corpus import Corpus

        corpus = Corpus()
        for paper in sample_papers:
            corpus.add(paper)
        corpus_path = Path(tmp_output_dir) / "corpus.jsonl"
        corpus.save(corpus_path)

        ollama_response = json.dumps(
            {
                "response": json.dumps(
                    [
                        {
                            "hypothesis_id": "PRIMARY_EFFICACY",
                            "direction": "supports",
                            "confidence": 0.8,
                            "reasoning": "test evidence",
                        },
                    ]
                ),
                "eval_duration": 500000000,
                "eval_count": 50,
            }
        )
        httpserver.expect_request("/api/generate", method="POST").respond_with_data(
            ollama_response, content_type="application/json"
        )

        mod = _load_script_module("build_knowledge_graph", SCRIPTS_DIR / "03_build_knowledge_graph.py")
        with _argv(
            [
                "03_build_knowledge_graph.py",
                "--corpus",
                str(corpus_path),
                "--output-dir",
                tmp_output_dir,
                "--llm-url",
                httpserver.url_for(""),
                "--clear-assertions",
            ]
        ):
            mod.main()

        data_dir = Path(tmp_output_dir) / "data"
        assert (data_dir / "hypothesis_scores.json").exists()
        scores = json.loads((data_dir / "hypothesis_scores.json").read_text())
        assert isinstance(scores, dict)
        assert len(scores) > 0


def _assert_cli_chart_labels(directory: Path, kind: str, label: str) -> None:
    """Compare the actual 72 DPI warning strip with the expected words."""
    from matplotlib.font_manager import findfont
    from PIL import Image, ImageDraw, ImageFont

    from template_literature_meta_analysis.reporting import file_sha256

    records = json.loads((directory / "figure_registry.json").read_bytes())
    charts = list(directory.glob("*.png"))
    assert charts and set(records) == {f"fig:{path.stem}" for path in charts}
    font = ImageFont.truetype(findfont("DejaVu Sans"), 17)
    for chart in charts:
        entry = records[f"fig:{chart.stem}"]
        assert entry["generated_by"] == "04_generate_figures.py"
        assert entry["metadata"]["input_kind"] == kind
        assert entry["metadata"]["complete"] is False
        assert entry["caption"].startswith(label + ". ")
        assert entry["metadata"]["alt_text"].startswith(label + ". ")
        assert entry["metadata"]["sha256"] == file_sha256(chart)
        with Image.open(chart) as image:
            expected = Image.new("RGB", (image.width, 34), "white")
            ImageDraw.Draw(expected).text((image.width / 2, 17), label, font=font, fill="black", anchor="mm")
            assert image.crop((0, 0, image.width, 34)).convert("RGB").tobytes() == expected.tobytes()


class TestGenerateFiguresScript:
    """Integration tests for 04_generate_figures.py entry point."""

    def test_main_with_minimal_data(self, tmp_output_dir):
        """Verify figure generation runs with minimal JSON data."""
        input_dir = Path(tmp_output_dir) / "input"
        input_dir.mkdir()
        output_dir = Path(tmp_output_dir) / "figures"

        with open(input_dir / "subfield_classification.json", "w") as f:
            json.dump({"General Theory": 5, "Neuroscience": 3, "Robotics": 2}, f)

        with open(input_dir / "temporal_analysis.json", "w") as f:
            json.dump(
                {
                    "year_counts": {"2019": 3, "2020": 4, "2021": 3},
                    "cumulative": {"2019": 3, "2020": 7, "2021": 10},
                    "first_year": 2019,
                    "last_year": 2021,
                    "total_papers": 10,
                    "peak_year": 2020,
                },
                f,
            )

        with open(input_dir / "hypothesis_scores.json", "w") as f:
            json.dump(
                {
                    "PRIMARY_EFFICACY": 0.65,
                    "SCALABILITY": 0.3,
                    "MECHANISTIC_BASIS": -0.2,
                },
                f,
            )

        mod = _load_script_module("generate_figures", SCRIPTS_DIR / "04_generate_figures.py")
        with _argv(["04_generate_figures.py", "--input-dir", str(input_dir), "--output-dir", str(output_dir)]):
            with pytest.raises(ValueError, match="Incomplete stage 02 analysis"):
                mod.main()
        assert not output_dir.exists() or not any(output_dir.iterdir())
        with _argv(
            [
                "04_generate_figures.py",
                "--allow-partial",
                "--dpi",
                "72",
                "--input-dir",
                str(input_dir),
                "--output-dir",
                str(output_dir),
            ]
        ):
            mod.main()

        assert output_dir.exists()
        png_files = list(output_dir.glob("*.png"))
        assert len(png_files) >= 2, f"Expected at least 2 figures, got {len(png_files)}"
        _assert_cli_chart_labels(output_dir, "unverified_diagnostic", "Unverified diagnostic")

    @pytest.mark.parametrize("case", ["subset", "changed_counts", "unlisted", "changed_config", "missing_config"])
    def test_partial_synthetic_export(self, tmp_path: Path, case: str) -> None:
        """Keep the demo marker, corpus and summary fixed while varying stage 04 inputs."""
        from template_literature_meta_analysis.literature.fixture_corpus import DEFAULT_N, DEFAULT_SEED, DEFAULT_TERM
        from template_literature_meta_analysis.offline_demo import write_fixture
        from template_literature_meta_analysis.reporting import analysis_hashes, file_sha256, fixture_origin

        project = tmp_path / "project"
        source = project / "docs/manuscript"
        source.mkdir(parents=True)
        (source / "00_intro.md").write_text("Synthetic test\n")
        config = source / "config.yaml"
        config.write_text("project_config: {}\n")
        demo = tmp_path / "demo"
        data = demo / "data"
        corpus = data / "corpus.jsonl"
        write_fixture(project, corpus, term=DEFAULT_TERM, n=DEFAULT_N, seed=DEFAULT_SEED)
        marker = demo / "synthetic_demo.json"
        origin = fixture_origin(DEFAULT_TERM, DEFAULT_N, DEFAULT_SEED)
        marker.write_text(json.dumps({**origin, "corpus_sha256": file_sha256(corpus)}))
        counts = data / "subfield_classification.json"
        counts.write_text(json.dumps({"unclassified": DEFAULT_N}))
        omitted = data / "topics.json"
        omitted.write_text("[]")
        scope = {
            "input_kind": "synthetic", "corpus_sha256": file_sha256(corpus),
            "synthetic_marker_sha256": file_sha256(marker), "config_sha256": file_sha256(config),
            "artifact_sha256": analysis_hashes(data),
        }
        summary = data / "descriptive_stats.json"
        summary.write_text(json.dumps({"analysis_scope": scope}))
        fixed = {path: path.read_bytes() for path in (marker, corpus, summary)}
        omitted.unlink()
        if case == "changed_counts":
            counts.write_text('{"unclassified": 1}')
        elif case == "unlisted":
            (data / "entities.json").write_text('{"extra": 1}')
        elif case == "changed_config":
            config.write_text("project_config:\n  subfield_keywords:\n    other: [example]\n")
        elif case == "missing_config":
            config.unlink()

        destination = tmp_path / "external" / "figures"
        mod = _load_script_module("generate_figures", SCRIPTS_DIR / "04_generate_figures.py")
        with _argv([
            "04_generate_figures.py", "--allow-partial", "--dpi", "72", "--project-root", str(project),
            "--input-dir", str(data), "--output-dir", str(destination),
        ]):
            if case == "subset":
                mod.main()
                assert {path.name for path in destination.glob("*.png")} == {
                    "field_summary.png", "subfield_distribution.png",
                }
                _assert_cli_chart_labels(destination, "synthetic", "Synthetic demonstration")
            else:
                reason = "configuration" if "config" in case else "inventory"
                with pytest.raises(ValueError, match=reason):
                    mod.main()
                assert not destination.parent.exists()
        assert fixed == {path: path.read_bytes() for path in fixed}


class TestLiteratureEvaluationScript:
    """Integration tests for 07_literature_evaluation.py entry point.

    Regression guard for a real wiring bug: the CLI previously called
    ``validate_fixture_honesty(manuscript_dir, corpus_path)`` positionally
    (the real signature takes a keyword-only ``search_term``), and the error
    branch read ``v.reason``/``v.line`` instead of the real
    ``FixtureHonestyFinding`` fields ``message``/``line_number``. Both bugs
    made ``--fixture-honesty`` raise instead of running. These tests exercise
    both the clean-pass and violation-found branches through the real CLI
    entry point (not just the underlying validator) so a regression on
    either the call signature or the result-object fields fails loudly.
    """

    def test_fixture_honesty_passes_on_clean_manuscript(self, sample_papers, tmp_path):
        """--fixture-honesty runs to completion when the manuscript is clean."""
        from template_literature_meta_analysis.literature.corpus import Corpus

        manuscript_dir = tmp_path / "manuscript"
        manuscript_dir.mkdir()
        (manuscript_dir / "section.md").write_text(
            "The {{SEARCH_TERM}} corpus uses a committed synthetic fixture for offline runs.\n",
            encoding="utf-8",
        )

        corpus = Corpus()
        for paper in sample_papers:
            corpus.add(paper)
        corpus_path = tmp_path / "corpus.jsonl"
        corpus.save(corpus_path)
        output_dir = tmp_path / "output"

        mod = _load_script_module("literature_evaluation_clean", SCRIPTS_DIR / "07_literature_evaluation.py")
        mod.PROJECT_ROOT = tmp_path
        with _argv(
            [
                "07_literature_evaluation.py",
                "--corpus",
                str(corpus_path),
                "--output-dir",
                str(output_dir),
                "--fixture-honesty",
            ]
        ):
            mod.main()  # must not raise TypeError/AttributeError

        assert (output_dir / "literature_evaluation.json").exists()

    def test_fixture_honesty_exits_nonzero_on_violation(self, sample_papers, tmp_path):
        """--fixture-honesty reports violations and exits 1 without raising."""
        from template_literature_meta_analysis.literature.corpus import Corpus

        manuscript_dir = tmp_path / "manuscript"
        manuscript_dir.mkdir()
        (manuscript_dir / "bad.md").write_text("We found strong evidence in the synthetic run.\n", encoding="utf-8")

        corpus = Corpus()
        for paper in sample_papers:
            corpus.add(paper)
        corpus_path = tmp_path / "corpus.jsonl"
        corpus.save(corpus_path)
        output_dir = tmp_path / "output"

        mod = _load_script_module("literature_evaluation_violation", SCRIPTS_DIR / "07_literature_evaluation.py")
        mod.PROJECT_ROOT = tmp_path
        with _argv(
            [
                "07_literature_evaluation.py",
                "--corpus",
                str(corpus_path),
                "--output-dir",
                str(output_dir),
                "--fixture-honesty",
            ]
        ):
            with pytest.raises(SystemExit) as exc_info:
                mod.main()

        assert exc_info.value.code == 1

    def test_fixture_honesty_exits_nonzero_when_manuscript_missing(self, sample_papers, tmp_path):
        """A missing manuscript tree fails closed instead of auditing zero files."""
        from template_literature_meta_analysis.literature.corpus import Corpus

        corpus = Corpus()
        for paper in sample_papers:
            corpus.add(paper)
        corpus_path = tmp_path / "corpus.jsonl"
        corpus.save(corpus_path)
        output_dir = tmp_path / "output"

        mod = _load_script_module("literature_evaluation_missing", SCRIPTS_DIR / "07_literature_evaluation.py")
        mod.PROJECT_ROOT = tmp_path
        with _argv(
            [
                "07_literature_evaluation.py",
                "--corpus",
                str(corpus_path),
                "--output-dir",
                str(output_dir),
                "--fixture-honesty",
            ]
        ):
            with pytest.raises(SystemExit) as exc_info:
                mod.main()

        assert exc_info.value.code == 1

    def test_fixture_honesty_exits_nonzero_when_manuscript_empty(self, sample_papers, tmp_path):
        """An empty manuscript directory provides no files to audit and fails closed."""
        from template_literature_meta_analysis.literature.corpus import Corpus

        (tmp_path / "manuscript").mkdir()
        corpus = Corpus()
        for paper in sample_papers:
            corpus.add(paper)
        corpus_path = tmp_path / "corpus.jsonl"
        corpus.save(corpus_path)
        output_dir = tmp_path / "output"

        mod = _load_script_module("literature_evaluation_empty", SCRIPTS_DIR / "07_literature_evaluation.py")
        mod.PROJECT_ROOT = tmp_path
        with _argv(
            [
                "07_literature_evaluation.py",
                "--corpus",
                str(corpus_path),
                "--output-dir",
                str(output_dir),
                "--fixture-honesty",
            ]
        ):
            with pytest.raises(SystemExit) as exc_info:
                mod.main()

        assert exc_info.value.code == 1


class TestBibliographyExportScript:
    """Integration tests for 09_export_bibliography.py."""

    def test_main_exports_complete_corpus(self, sample_corpus_path, tmp_path):
        output_dir = tmp_path / "bibliography"
        mod = _load_script_module("export_bibliography", SCRIPTS_DIR / "09_export_bibliography.py")

        with _argv(
            [
                "09_export_bibliography.py",
                "--corpus",
                sample_corpus_path,
                "--output-dir",
                str(output_dir),
            ]
        ):
            mod.main()

        bibliography = (output_dir / "bibliography.bib").read_text(encoding="utf-8")
        assert bibliography.count("@article{") == 3


class TestReproducibilityAssessmentScript:
    """Integration tests for 10_reproducibility_assessment.py."""

    def test_main_degrades_without_fulltext_and_writes_valid_outputs(self, sample_corpus_path, tmp_path):
        config_path = tmp_path / "config.yaml"
        config_path.write_text(
            """
project_config:
  fulltext:
    enabled: false
    download_dir: artifacts/fulltext
  sampling:
    fraction: 1.0
    seed: 42
""".strip(),
            encoding="utf-8",
        )
        output_dir = tmp_path / "reproducibility"
        mod = _load_script_module(
            "reproducibility_assessment",
            SCRIPTS_DIR / "10_reproducibility_assessment.py",
        )
        mod.PROJECT_ROOT = tmp_path

        with _argv(
            [
                "10_reproducibility_assessment.py",
                "--corpus",
                sample_corpus_path,
                "--output-dir",
                str(output_dir),
                "--config",
                str(config_path),
            ]
        ):
            mod.main()

        data_dir = output_dir / "data"
        assert (data_dir / "workflow_graphs.jsonl").read_text(encoding="utf-8") == ""
        assert json.loads((data_dir / "reproducibility_scores.json").read_text()) == {}
        summary = json.loads((data_dir / "reproducibility_summary.json").read_text())
        assert summary["fulltext_available"] is False
        assert summary["n_papers_scored"] == 0


class TestFulltextDownloadScript:
    """Integration tests for 11_fulltext_download.py."""

    def test_main_uses_configured_project_relative_download_directory(self, tmp_path):
        config_path = tmp_path / "config.yaml"
        config_path.write_text(
            """
project_config:
  fulltext:
    enabled: false
    unpaywall_email: ""
    download_dir: artifacts/custom-fulltext
""".strip(),
            encoding="utf-8",
        )
        mod = _load_script_module("fulltext_download", SCRIPTS_DIR / "11_fulltext_download.py")
        mod.PROJECT_ROOT = tmp_path

        with _argv(["11_fulltext_download.py", "--config", str(config_path)]):
            mod.main()

        assert (tmp_path / "artifacts" / "custom-fulltext").is_dir()
        assert not (tmp_path / "output" / "fulltext").exists()


@pytest.mark.parametrize("prior", ["data/fulltext_assessment.json", "fulltext/fulltext_inventory.json"])
def test_assessment_refuses_existing_inputs_before_writing_either_file(tmp_path: Path, prior: str) -> None:
    sentinel = tmp_path / prior
    sentinel.parent.mkdir()
    sentinel.write_bytes(b"preserve reviewed file")
    script = _load_script_module("assessment", SCRIPTS_DIR / "06_fulltext_assessment.py")
    with _argv([
        "06_fulltext_assessment.py", "--corpus", str(tmp_path / "missing.jsonl"),
        "--output-dir", str(tmp_path / "data"),
    ]):
        with pytest.raises(ValueError, match="fresh assessment"):
            script.main()
    assert list(tmp_path.rglob("*.json")) == [sentinel]
    assert sentinel.read_bytes() == b"preserve reviewed file"


@pytest.mark.parametrize(("count", "seed"), [(4, 42), (7, 91)])
def test_standalone_fixture_cannot_enter_ordinary_analysis_or_figures(tmp_path: Path, count: int, seed: int) -> None:
    """Run the actual script entry points with generated records and no external data."""
    from template_literature_meta_analysis.reporting import ANALYSIS_FILES, file_sha256

    generator = _load_script_module("fixture", SCRIPTS_DIR / "generate_fixture_corpus.py")
    analysis = _load_script_module("analysis", SCRIPTS_DIR / "02_meta_analysis_pipeline.py")
    figures = _load_script_module("figures", SCRIPTS_DIR / "04_generate_figures.py")
    standalone = tmp_path / "custom.jsonl"
    with _argv(["generate_fixture_corpus.py", "--out", str(standalone), "--n", str(count), "--seed", str(seed)]):
        assert generator.main() == 0
    original = standalone.read_bytes()
    rows = [json.loads(line) for line in original.splitlines()]
    assert len(rows) == count
    for row in rows:
        assert row["_fixture_origin"]["input_kind"] == "synthetic"
        assert row["_fixture_origin"]["records"] == count and row["_fixture_origin"]["seed"] == seed

    for kind in ("copied", "mixed", "legacy"):
        output = tmp_path / kind
        data = output / "data"
        data.mkdir(parents=True)
        corpus = data / "corpus.jsonl"
        if kind == "copied":
            corpus.write_bytes(original)
        elif kind == "mixed":
            corpus.write_bytes(b'{"title":"Another record"}\n' + original)
        else:
            untagged = [{k: v for k, v in row.items() if k != "_fixture_origin"} for row in rows]
            corpus.write_text("".join(json.dumps(row) + "\n" for row in untagged))
        with _argv(["02_meta_analysis_pipeline.py", "--corpus", str(corpus), "--output-dir", str(output)]):
            with pytest.raises(ValueError, match="Synthetic fixture"):
                analysis.main()
        assert set(data.iterdir()) == {corpus}
        # Supply a purported ordinary analysis with a complete inventory. Refuse before drawing.
        for name in ANALYSIS_FILES:
            if name != "descriptive_stats.json":
                (data / name).write_text("{}")
        scope = {
            "input_kind": "analysis",
            "corpus_sha256": file_sha256(corpus),
            "artifact_sha256": {name: file_sha256(data / name) for name in ANALYSIS_FILES if (data / name).exists()},
        }
        (data / "descriptive_stats.json").write_text(json.dumps({"analysis_scope": scope}))
        before = {item.name: item.read_bytes() for item in data.iterdir()}
        charts = output / "figures"
        for extra in ([], ["--allow-partial"]):
            with _argv(["04_generate_figures.py", "--input-dir", str(data), "--output-dir", str(charts), *extra]):
                with pytest.raises(ValueError, match="Synthetic fixture"):
                    figures.main()
            assert not charts.exists()
            assert before == {item.name: item.read_bytes() for item in data.iterdir()}
    assert standalone.read_bytes() == original


def test_stage_02_rejects_a_conflicting_nmf_seed() -> None:
    analysis = _load_script_module("analysis_seed", SCRIPTS_DIR / "02_meta_analysis_pipeline.py")
    with _argv(["02_meta_analysis_pipeline.py", "--seed", "41"]):
        with pytest.raises(SystemExit) as failure:
            analysis.parse_args()
    assert failure.value.code == 2
