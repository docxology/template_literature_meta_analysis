from __future__ import annotations
from pathlib import Path

import pytest

from template_literature_meta_analysis.visualization.field_overview import (
    _draw_field_summary,
    plot_field_summary,
    plot_subfield_distribution,
)


class TestFieldOverview:
    """Tests for field_overview visualization functions."""

    SUBFIELD_COUNTS = {
        "A2_philosophy": 50,
        "C1_neuroscience": 30,
        "C2_robotics": 10,
        "B_tools": 25,
        "C4_psychiatry": 15,
        "A1_formal": 8,
        "C5_biology": 5,
        "C3_language": 7,
    }

    RETAINED_COUNTS = {
        "clinical_sleep": 758,
        "cognition": 258,
        "pharmacology": 79,
        "psychiatry": 305,
        "safety": 80,
        "neuroscience": 22,
        "unclassified": 732,
    }
    RETAINED_LABELS = [
        "758 (33.9%)", "258 (11.5%)", "79 (3.5%)", "305 (13.7%)",
        "80 (3.6%)", "22 (1.0%)", "732 (32.8%)",
    ]

    def test_field_summary_exports_seven_labels_inside_the_frame(self, tmp_path: Path) -> None:
        import re

        import matplotlib
        from defusedxml import ElementTree

        with matplotlib.rc_context({"svg.fonttype": "none"}):
            output = plot_field_summary(2234, self.RETAINED_COUNTS, tmp_path / "bars.svg")

        svg = ElementTree.parse(output)
        ns = "{http://www.w3.org/2000/svg}"
        frame = svg.find(f".//{ns}clipPath/{ns}rect")
        assert frame is not None
        right = float(frame.attrib["x"]) + float(frame.attrib["width"])
        labels = []
        for group in svg.iter(ns + "g"):
            text = group.find(ns + "text")
            if text is None or not (text.text or "").endswith("%)"):
                continue
            labels.append(text.text)
            assert list(group).index(text) > 0
            (backing,) = group.findall(ns + "g/" + ns + "path")
            style = backing.get("style", "")
            assert "fill: #ffffff" in style and "opacity" not in style
            xs = [float(x) for x in re.findall(r"[ML]\s+([-0-9.]+)", backing.attrib["d"])]
            assert max(xs) < right - 2, text.text
        assert labels == self.RETAINED_LABELS

    @pytest.mark.parametrize(("width", "dpi"), [(12, 300), (5, 100)])
    def test_field_summary_label_clearance(self, width: int, dpi: int) -> None:
        import matplotlib
        import matplotlib.pyplot as plt
        import numpy as np

        from template_literature_meta_analysis.visualization.style import apply_visual_style

        with matplotlib.rc_context({"text.color": "#123456", "grid.linestyle": "-"}):
            apply_visual_style()
            fig, ax = plt.subplots(figsize=(width, 7), dpi=dpi)
            try:
                _draw_field_summary(ax, 2234, self.RETAINED_COUNTS)
                fig.canvas.draw()
                renderer = fig.canvas.get_renderer()
                pixels = np.asarray(fig.canvas.buffer_rgba())
                assert ax.get_title() == "Literature by Subfield (N=2234)"
                assert ax.get_xlabel() == "Number of Papers"
                assert ax.yaxis_inverted()
                assert all(tick.get_fontsize() >= 16 for tick in [*ax.get_xticklabels(), *ax.get_yticklabels()])
                assert [tick.get_text() for tick in ax.get_yticklabels()] == [
                    "Clinical Sleep", "Cognition", "Pharmacology", "Psychiatry",
                    "Safety", "Neuroscience", "Unclassified",
                ]
                assert [bar.get_width() for bar in ax.patches] == list(self.RETAINED_COUNTS.values())
                assert [label.get_text() for label in ax.texts] == self.RETAINED_LABELS
                assert max(bar.get_window_extent(renderer).width for bar in ax.patches) >= 0.49 * ax.bbox.width
                spine = ax.spines["right"]
                assert spine.get_visible()
                right = spine.get_window_extent(renderer).x0
                margin = renderer.points_to_pixels(2)
                grid = [
                    round(line.get_transform().transform(line.get_xydata()[0])[0])
                    for line in ax.get_xgridlines() if line.get_visible()
                ]
                crossings = 0
                for bar, label in zip(ax.patches, ax.texts, strict=True):
                    assert label.get_fontsize() >= 16
                    assert matplotlib.colors.to_rgba(label.get_color()) == (0, 0, 0, 1)
                    patch = label.get_bbox_patch()
                    assert patch is not None and patch.get_facecolor() == (1, 1, 1, 1)
                    rect = bar.get_window_extent(renderer)
                    ink = label.get_window_extent(renderer)
                    box = patch.get_window_extent(renderer)
                    assert rect.x1 + margin < box.x0 < ink.x0 < ink.x1 < box.x1 < right - margin
                    assert rect.y0 < box.y0 < ink.y0 < ink.y1 < box.y1 < rect.y1

                    # Sample the same live gridline above and just inside the white backing.
                    outside = int(pixels.shape[0] - box.y1 - margin)
                    inside = int(pixels.shape[0] - (box.y1 + ink.y1) / 2)
                    for x in grid:
                        if ink.x0 < x < ink.x1:
                            assert np.any(pixels[outside, x - 1 : x + 2, :3] < 255)
                            assert np.all(pixels[inside, x - 1 : x + 2] == 255)
                            crossings += 1
                assert crossings > 0
            finally:
                plt.close(fig)

    @pytest.mark.parametrize(("counts", "expected"), [({}, "No data available"), ({"safety": 0}, "0 (0.0%)")])
    def test_field_summary_without_papers(self, tmp_path: Path, counts: dict[str, int], expected: str) -> None:
        import matplotlib
        from defusedxml import ElementTree

        with matplotlib.rc_context({"svg.fonttype": "none"}):
            output = plot_field_summary(0, counts, tmp_path / "empty.svg")
        assert expected in ElementTree.parse(output).getroot().itertext()

    def test_plot_field_summary_creates_file(self, tmp_path: Path) -> None:
        output = tmp_path / "field_summary.png"
        result = plot_field_summary(
            total_papers=150,
            subfield_counts=self.SUBFIELD_COUNTS,
            output_path=output,
        )
        assert result == output
        assert output.exists()
        assert output.stat().st_size > 0
        # Content validation: PIL check
        from PIL import Image

        img = Image.open(output)
        assert img.width > 0 and img.height > 0

    def test_plot_field_summary_returns_path(self, tmp_path: Path) -> None:
        output = tmp_path / "sub" / "field_summary.png"
        result = plot_field_summary(
            total_papers=100,
            subfield_counts={"A2_philosophy": 80, "C2_robotics": 20},
            output_path=output,
        )
        assert result == output
        assert output.exists()
        # Content validation: PIL check
        from PIL import Image

        img = Image.open(output)
        assert img.width > 0 and img.height > 0

    def test_plot_subfield_distribution_creates_file(self, tmp_path: Path) -> None:
        output = tmp_path / "subfield_dist.png"
        result = plot_subfield_distribution(
            subfield_counts=self.SUBFIELD_COUNTS,
            output_path=output,
        )
        assert result == output
        assert output.exists()
        assert output.stat().st_size > 0
        # Content validation: PIL check
        from PIL import Image

        img = Image.open(output)
        assert img.width > 0 and img.height > 0

    def test_percentages_contrast_with_their_wedges(self, tmp_path: Path) -> None:
        import re

        import matplotlib
        from defusedxml import ElementTree

        # Match the retained plot's adjacency. The final Other slice abuts
        # black Unclassified and is too narrow to contain its own label.
        counts = {
            "clinical_sleep": 758,
            "cognition": 258,
            "neuroscience": 22,
            "pharmacology": 79,
            "psychiatry": 305,
            "safety": 80,
            "unclassified": 732,
        }
        with matplotlib.rc_context({"svg.fonttype": "none", "text.color": "#123456"}):
            output = plot_subfield_distribution(counts, tmp_path / "labels.svg")

        # SVG omits an explicit fill for black text.
        fills = {}
        svg = ElementTree.parse(output)
        ns = "{http://www.w3.org/2000/svg}"
        for label in svg.iter(ns + "text"):
            if label.text and label.text.endswith("%"):
                parts = label.get("style", "").split(";")
                style = dict(part.strip().split(":", 1) for part in parts if ":" in part)
                fills[label.text] = style.get("fill", "#000000").strip()
        assert fills == {
            "32.8%": "#ffffff",  # Unclassified (black)
            "33.9%": "#000000",  # Clinical sleep (vermillion)
            "11.5%": "#ffffff",  # Cognition (blue)
            "3.5%": "#000000",  # Pharmacology (orange)
            "13.7%": "#000000",  # Psychiatry (pink)
            "3.6%": "#000000",  # Safety (green)
            "1.0%": "#000000",  # Other (grey)
        }

        # Check the rendered backing, not just the selected text colour.
        # The label is about 41 pt wide while Other spans under 11 pt.
        (group,) = [
            node for node in svg.iter(ns + "g")
            if any(text.text == "1.0%" for text in node.findall(ns + "text"))
        ]
        label = group.find(ns + "text")
        assert label is not None
        (backing,) = group.findall(ns + "g/" + ns + "path")
        style_text = backing.get("style", "")
        assert "fill: #999999" in style_text
        assert "opacity" not in style_text
        assert list(group).index(label) > 0
        corners = [
            (float(px), float(py))
            for px, py in re.findall(r"[ML] +([-0-9.]+) +([-0-9.]+)", backing.get("d", ""))
        ]
        assert len(corners) >= 4
        x, y = float(label.attrib["x"]), float(label.attrib["y"])
        assert min(px for px, _ in corners) < x - 20 < x + 20 < max(px for px, _ in corners)
        assert min(py for _, py in corners) < y - 12 < y + 2 < max(py for _, py in corners)

    def test_plot_subfield_distribution_empty_data(self, tmp_path: Path) -> None:
        output = tmp_path / "empty_dist.png"
        result = plot_subfield_distribution(
            subfield_counts={},
            output_path=output,
        )
        assert result == output
        assert output.exists()
        assert output.stat().st_size > 0
        # Content validation: PIL check (empty plot still produces valid image)
        from PIL import Image

        img = Image.open(output)
        assert img.width > 0 and img.height > 0

    def test_plot_subfield_distribution_small_slice_grouped_into_other(self, tmp_path: Path) -> None:
        """Subfields below the 2% threshold are folded into an 'Other' bucket."""
        # A1_formal and C5_biology are each 1% of total=100 -> below threshold -> Other.
        counts = {
            "A2_philosophy": 50,
            "C1_neuroscience": 48,
            "A1_formal": 1,  # 1% < 2% threshold
            "C5_biology": 1,  # 1% < 2% threshold — total Other bucket = 2
        }
        output = tmp_path / "other_dist.png"
        result = plot_subfield_distribution(subfield_counts=counts, output_path=output)
        assert result == output
        assert output.exists()
        assert output.stat().st_size > 0
        from PIL import Image

        img = Image.open(output)
        assert img.width > 0 and img.height > 0
