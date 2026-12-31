"""Benchmark JSONL validator; model inference/scoring is a separate implementation step."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", required=True)
    args = parser.parse_args()
    path = Path(args.questions)
    if not path.is_file():
        raise FileNotFoundError(path)
    count = 0
    with path.open(encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, 1):
            if not line.strip():
                continue
            item = json.loads(line)
            missing = {"id", "task", "question", "rubric"} - item.keys()
            if missing:
                raise ValueError(f"Line {line_no}: missing {sorted(missing)}")
            count += 1
    print(f"Validated {count} benchmark cases; inference/scoring is not yet wired.")


if __name__ == "__main__":
    main()
