"""Run and export native HPC benchmarks, independently of the API."""

import csv
import json
import statistics
import subprocess
from datetime import datetime, timezone

CASES = (("grid", 10000), ("grid", 100000), ("grid", 1000000), ("rmat", 262144))
NAMES = {"naive": "Naive", "frontier": "Frontier", "delta": "Delta-Stepping"}
TABLE_FIELDS = ["Loại đồ thị / n", "CPU (ms)", "GPU (ms)", "Speedup", "Nguồn xác minh"]


def benchmark(engine, directory, family, size, seed, repeats, delta, environment):
    directory.mkdir(parents=True, exist_ok=True)
    prefix = family + "-" + str(size) + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    log_path = directory / (prefix + ".log")
    samples_path = directory / (prefix + ".jsonl")
    command = [str(engine), "bench", family, str(size), str(seed), str(repeats), str(delta)]
    with log_path.open("w", encoding="utf-8") as log, samples_path.open("w", encoding="utf-8") as samples_file:
        log.write(json.dumps({"command": command, **environment}, ensure_ascii=False) + "\n")
        log.flush()
        subprocess.run(command, stdout=samples_file, stderr=log, check=True)
    samples = [json.loads(line) for line in samples_path.read_text(encoding="utf-8").splitlines()]
    expected = {(name, i) for name in NAMES for i in range(1, repeats + 1)}
    if len(samples) != len(expected) or {(s["algorithm"], s["repeat"]) for s in samples} != expected:
        raise ValueError(f"Incomplete benchmark. See {log_path}")
    if any(s["n"] != size or s["checks"] < size or s["cpu_ms"] <= 0 or s["gpu_ms"] <= 0 for s in samples):
        raise ValueError(f"Unexpected sample. See {log_path}")

    rows = []
    for name in NAMES:
        group = [sample for sample in samples if sample["algorithm"] == name]
        cpu = statistics.median(sample["cpu_ms"] for sample in group)
        gpu = statistics.median(sample["gpu_ms"] for sample in group)
        rows.append({
            "family": family, "algorithm": NAMES[name], "n": size, "m": group[0]["m"],
            "source": group[0]["source"], "seed": seed, "repeats": repeats,
            "delta_requested": delta, "delta_used": group[0]["delta"],
            "cpu_ms": cpu, "gpu_ms": gpu, "speedup": cpu / gpu, "verification": "PASS",
            "upload_ms": group[0]["upload_ms"], "device_bytes": group[0]["device_bytes"],
            "log": log_path.name, "samples": samples_path.name,
        })
    result = {"environment": environment, "details": rows, "samples": samples}
    destination = directory / f"{family}-{size}.json"
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(destination)
    print(f"PASS {family}/{size}: {log_path.name}")
    return export(directory)


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def export(directory):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    results = []
    for family, size in CASES:
        path = directory / f"{family}-{size}.json"
        if path.exists():
            results.append(json.loads(path.read_text(encoding="utf-8")))
    if not results:
        raise ValueError("Run at least one benchmark before exporting.")
    details = [row for result in results for row in result["details"]]
    table = []
    labels = []
    for result in results:
        best = min(result["details"], key=lambda row: row["gpu_ms"])
        label = ("Grid" if best["family"] == "grid" else "R-MAT") + f' / {best["n"]:,}'
        labels.append(label)
        table.append(dict(zip(TABLE_FIELDS, [
            label, best["cpu_ms"], best["gpu_ms"], best["speedup"],
            f'{best["algorithm"]} PASS — {best["log"]}; {best["samples"]}',
        ])))
    write_csv(directory / "bang_3_4.csv", TABLE_FIELDS, table)
    write_csv(directory / "benchmark_details.csv", list(details[0]), details)
    (directory / "benchmark.json").write_text(
        json.dumps({"table_3_4": table, "runs": results}, ensure_ascii=False, indent=2), encoding="utf-8")

    fig, (time_plot, speed_plot) = plt.subplots(2, 1, figsize=(10, 8), layout="constrained")
    positions = list(range(len(results)))
    for index, name in enumerate(["CPU Dijkstra", *NAMES.values()]):
        times = [r["details"][0]["cpu_ms"] if index == 0 else r["details"][index - 1]["gpu_ms"]
                 for r in results]
        time_plot.bar([x + (index - 1.5) * .2 for x in positions], times, .2, label=name)
        if index:
            speed_plot.bar([x + (index - 2) * .23 for x in positions],
                           [r["details"][index - 1]["speedup"] for r in results], .23, label=name)
    time_plot.set(yscale="log", ylabel="Thời gian trung vị (ms)")
    speed_plot.set_ylabel("Speedup (CPU/GPU)")
    speed_plot.axhline(1, color="gray", linewidth=1)
    for axes in (time_plot, speed_plot):
        axes.set_xticks(positions, labels)
        axes.legend()
    fig.savefig(directory / "benchmark.png", dpi=180)
    plt.close(fig)
    print(f"Xuất {len(table)}/{len(CASES)} bộ dữ liệu tại {directory}")
    return table
