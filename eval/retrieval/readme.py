"""Update only the delimited retrieval summary from the recorded JSON."""
import json
from pathlib import Path

from eval.retrieval.report import render_report

ROOT = Path(__file__).resolve().parents[2]
START = "<!-- RETRIEVAL:START -->"
END = "<!-- RETRIEVAL:END -->"


def update_readme(readme: Path, results: Path, legacy_results: Path | None = None) -> None:
    text = readme.read_text(encoding="utf-8")
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError("README must contain exactly one pair of retrieval markers")
    before, remainder = text.split(START)
    _, after = remainder.split(END)
    data = json.loads(results.read_text(encoding="utf-8"))
    if isinstance(data, list):
        from eval.retrieval.report_v2 import render
        report = render(data)
        if legacy_results is not None:
            earlier = render_report(json.loads(legacy_results.read_text(encoding="utf-8")))
            report = "Earlier prose gold snapshot, retained separately (not pooled with R2a):\n\n" + earlier + "\nR2a exploratory measurements by track and label source:\n\n" + report
    else:
        report = render_report(data)
    readme.write_text(before + START + "\n\n" + report + "\n" + END + after, encoding="utf-8")


if __name__ == "__main__":
    latest = ROOT / "eval/results/retrieval-v2.json"
    update_readme(ROOT / "README.md", latest if latest.exists() else ROOT / "eval/results/retrieval.json",
                  legacy_results=ROOT / "eval/results/retrieval.json" if latest.exists() else None)
