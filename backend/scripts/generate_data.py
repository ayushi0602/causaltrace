"""Generate the SYNTHETIC sample dataset into data/sample/ (deterministic, seed 7).

Run:  python -m scripts.generate_data
"""
import causaltrace  # noqa: F401  (sets OpenMP env vars)
from causaltrace.config import get_settings
from causaltrace.data_gen.documents import write_documents
from causaltrace.data_gen.synthetic import generate_sample_data


def main() -> None:
    out = get_settings().data_dir / "sample"
    summary = generate_sample_data(out)
    docs = write_documents(out / "docs")
    print(f"Wrote synthetic sample data to {out}")
    print(f"  sensor rows: {summary['sensor_rows']}, log lines: {summary['log_lines']}, "
          f"maintenance rows: {summary['maintenance_rows']}, scenarios: {summary['scenarios']}, documents: {len(docs)}")


if __name__ == "__main__":
    main()
