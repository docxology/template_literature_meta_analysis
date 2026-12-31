# Visualization Tests Architecture

## Overview

Tests within this directory target the matplotlib figure generation pipelines housed traversing `src/visualization/`. Verification focuses on ensuring clean termination without segmentation faults, correct execution under headless display backends, and data coherence across the `numpy` arrays and JSON-derived `dict`/`list` inputs the plotting functions actually consume (no `pandas` DataFrame is constructed anywhere in `src/visualization/` or this test directory).

## Key Validation Targets

- **Headless Forcing**: The internal operations utilize `matplotlib.use('Agg')` as defined in `tests/conftest.py`. This verifies figures can be produced successfully in headless CI runners without crashing to X11 display expectations.
- **`test_hypothesis_charts.py`**: Dashboard, timeline, assertion breakdown/summary plots including empty inputs and `HYPOTHESIS_NAMES` label lookup.
- **`test_figure_runner.py`** checks the fresh registry, directed graph identity, failures during paired draws, missing calendar years and diagnostic subsets. The declared platform SDK provides the registry manager.
- **`../test_offline_demo.py`** exercises the documented command, sentinel preservation, visible synthetic labels and changed chart or analysis digests.
- **`test_advanced_plots.py`**: Word cloud, PCA, heatmap, dendrogram, topic bars (empty-word panels, padded multi-topic grid), co-occurrence (empty, single-term, disjoint terms).
- **`test_advanced_plots.py`**: Uses synthetically bounded dummy matrices to generate multi-axis subplots (PCA, Heatmap) and ensures the final files are saved cleanly.
- **`test_style.py`**: Confirms that aesthetic variable mappings map string labels securely to HEX constants defined natively inside `VIZ_CONFIG` to protect against missing key exceptions.

All generated PNG files are emitted cleanly to temporary directories managed automatically by the `tmp_path` fixture initialized in `conftest.py`. No files should be written to standard repositories during tests.

See the directory `README.md` for execution instructions.
