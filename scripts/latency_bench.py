"""Latency benchmark script over >=200 synthetic tickets (Phase 14)."""

import json
import os
from pathlib import Path
import platform
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from solution.config import DATA_DIR
from solution.evaluate import run_predict_file


def main() -> None:
    past = json.loads((DATA_DIR / "tickets" / "past_tickets.json").read_text(encoding="utf-8"))
    practice = json.loads((DATA_DIR / "tickets" / "practice_tickets.json").read_text(encoding="utf-8"))

    # Build 240 synthetic query tickets by cycling past + practice inputs
    base_inputs: list[dict] = [x["input"] for x in practice] + [
        {
            "ticket_id": t["ticket_id"],
            "created_at": t["created_at"],
            "client_id": t["client_id"],
            "priority": t.get("priority", "P3"),
            "module": t.get("module"),
            "subject": t["subject"],
            "description": t["description"],
            "attachments_text": t.get("attachments_text"),
        }
        for t in past
    ]

    synthetic: list[dict] = []
    for i in range(240):
        src = dict(base_inputs[i % len(base_inputs)])
        src["ticket_id"] = f"T-{70001 + i}"
        synthetic.append(src)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        in_path = tmp_dir / "bench_in.jsonl"
        out_path = tmp_dir / "bench_out.jsonl"
        in_path.write_text("\n".join(json.dumps(x) for x in synthetic) + "\n", encoding="utf-8")

        t0 = time.perf_counter()
        n = run_predict_file(in_path, out_path)
        wall_s = time.perf_counter() - t0

        latencies_ms = sorted(
            json.loads(line)["telemetry"]["latency_ms"]
            for line in out_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        )

    p50 = latencies_ms[len(latencies_ms) // 2]
    p95 = latencies_ms[int(len(latencies_ms) * 0.95)]
    p_max = latencies_ms[-1]

    print(f"Machine: {platform.machine()} / {platform.platform()}")
    print(f"Python: {sys.version.split()[0]}")
    print(f"Model: deterministic-no-llm | Network used: no | Synthetic n={n}")
    print(f"Total wall time: {wall_s:.4f}s")
    print(f"Per-ticket latency_ms -> p50={p50:.2f}ms, p95={p95:.2f}ms ({p95/1000:.6f}s), max={p_max:.2f}ms")


if __name__ == "__main__":
    main()
