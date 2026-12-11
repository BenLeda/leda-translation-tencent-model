from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from app.glossary_builder import load_rows, write_outputs  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and audit the wig glossary")
    parser.add_argument(
        "--source-dir",
        type=Path,
        default=PROJECT_ROOT / "resources" / "raw_skill" / "resources",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "resources" / "cleaned",
    )
    parser.add_argument(
        "--report-dir", type=Path, default=PROJECT_ROOT / "reports"
    )
    args = parser.parse_args()

    paths = list(args.source_dir.glob("*.md"))
    if not paths:
        raise SystemExit(f"No Markdown resources found in {args.source_dir}")
    rows = load_rows(paths)
    audit = write_outputs(rows, args.output_dir, args.report_dir)
    print(json.dumps(audit["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

