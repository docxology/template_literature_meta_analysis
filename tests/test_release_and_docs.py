"""Standalone packaging, release metadata and documentation regressions."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_intended_release_metadata_agrees() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = project["project"]["version"]
    config = yaml.safe_load((ROOT / "docs/manuscript/config.yaml").read_text(encoding="utf-8"))
    assert config["paper"]["version"] == config["publication"]["intended_version"] == version
    assert yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))["version"] == version
    for filename in ("codemeta.json", ".zenodo.json"):
        assert json.loads((ROOT / filename).read_text(encoding="utf-8"))["version"] == version, filename


def test_optional_embeddings_lock_avoids_the_vulnerable_transformers_range() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    versions = [package["version"] for package in lock["package"] if package["name"] == "transformers"]
    assert versions, "uv.lock must resolve the optional embeddings extra"
    for version in versions:
        parts = tuple(int(part) for part in version.split(".")[:3])
        assert parts >= (5, 25, 0), f"transformers {version} is below the GHSA-p9cj-vqc4-6qf6 fix 5.25.0"


def test_standalone_install_supplies_the_declared_platform_wheel() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    platform = project["tool"]["template"]["platform_version"]
    assert f"research-project-template=={platform}" in project["project"]["dependencies"]
    source = (ROOT / "requirements-platform.txt").read_text(encoding="utf-8").strip()
    assert re.fullmatch(
        r"research-project-template @ git\+https://github\.com/docxology/template\.git@[0-9a-f]{40}", source
    )
    for filename in (".github/workflows/ci.yml", "STANDALONE.md"):
        instructions = (ROOT / filename).read_text(encoding="utf-8")
        assert instructions.index("pip wheel --no-deps -r requirements-platform.txt") < instructions.index(
            f"research_project_template-{platform}-py3-none-any.whl"
        )


def test_public_guides_use_the_local_checks() -> None:
    guide = (ROOT / "docs/verification.md").read_text(encoding="utf-8")
    commands = {line.strip() for line in guide.splitlines()}
    assert "STANDALONE.md#validation-commands" in guide
    gate = "python -IB -m pytest tests/ --cov=src --cov-fail-under=90"
    assert gate in (ROOT / "STANDALONE.md").read_text(encoding="utf-8")
    workflows = ROOT / ".github/workflows"
    ci = yaml.safe_load((workflows / "ci.yml").read_text(encoding="utf-8"))
    steps = ci["jobs"]["test"]["steps"]
    defined = {line.strip() for step in steps for line in step.get("run", "").splitlines()}
    assert {gate, "python scripts/check_docs_links.py", "python -m pip check"} <= (defined & commands)

    workflow = yaml.safe_load((workflows / "manuscript-validation.yml").read_text(encoding="utf-8"))
    render = workflow["jobs"]["manuscript"]["steps"]
    for flag in ("--formats md", "--check"):
        command = f'python .github/checks/render_manuscript.py --root . --output-dir "$render_dir" {flag}'
        assert command in commands
        hosted = command.replace("$render_dir", "$RUNNER_TEMP/manuscript-render")
        assert any(hosted in step.get("run", "").splitlines() for step in render)

    for filename in (
        "README.md",
        "CONTRIBUTING.md",
        "docs/api/README.md",
        "docs/guides/getting-started.md",
        "docs/guides/setup.md",
        "docs/guides/testing.md",
        "docs/guides/verification.md",
        "docs/standalone.md",
        "docs/testing/README.md",
    ):
        page = (ROOT / filename).read_text(encoding="utf-8")
        assert "STANDALONE.md#validation-commands" in page and "verification.md)" in page, filename
        assert "python -m pytest -q" not in page, filename
        assert "CI in `.github/workflows/` invokes" not in page, filename

    for filename in ("docs/standalone.md", "docs/fixtures.md", "data/fixtures/README.md"):
        page = (ROOT / filename).read_text(encoding="utf-8")
        assert "verification.md)" in page, filename
        assert "CI and a fresh clone exercise" not in page, filename


def test_temporary_markdown_check_rejects_modified_output(tmp_path: Path) -> None:
    command = [
        sys.executable, "-IB", ".github/checks/render_manuscript.py", "--root", ".", "--output-dir", str(tmp_path)
    ]
    subprocess.run([*command, "--formats", "md"], cwd=ROOT, check=True, timeout=30)
    subprocess.run([*command, "--check"], cwd=ROOT, check=True, timeout=30)
    manifest = json.loads((tmp_path / "render_manifest.json").read_text(encoding="utf-8"))
    sources = {"standard/standard_overview.md", "06_appendix_tooling.md", "99_references.md"}
    assert set(manifest["sources"]) == sources
    guide = (ROOT / "docs/verification.md").read_text(encoding="utf-8")
    assert all(name in guide for name in sources)
    (tmp_path / "_combined_manuscript.md").write_text("Changed output", encoding="utf-8")
    check = subprocess.run([*command, "--check"], cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert check.returncode == 1
    assert "[FAIL] manuscript.render.outputs" in check.stdout


def test_docs_links_use_original_lines_in_a_standalone_export(tmp_path: Path) -> None:
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    checker = shutil.copy(ROOT / "scripts/check_docs_links.py", scripts)
    quickstart = (ROOT / "docs/quickstart.md").read_text(encoding="utf-8")
    assert "https://github.com/docxology/template/blob/main/README.md#run-surface" in quickstart
    (tmp_path / "page.md").write_text(
        "[before](first.md)\n"
        "```md\n[example](ignored.md)\n```\n"
        "`[inline](ignored.md)` [after](second.md#section)\n"
        "```\n\n```\n[final](third.md)\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, "-IB", checker],
        cwd=tmp_path,
        env={**os.environ, "GIT_CEILING_DIRECTORIES": str(tmp_path.parent)},
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert result.returncode == 1
    assert "3 broken relative link(s)" in result.stderr
    assert "page.md:1 -> first.md" in result.stderr
    assert "page.md:5 -> second.md#section" in result.stderr
    assert "page.md:9 -> third.md" in result.stderr
    assert "ignored.md" not in result.stderr
