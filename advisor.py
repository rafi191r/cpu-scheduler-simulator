from __future__ import annotations

from typing import Any

from scheduler import (
    Process,
    simulate_fcfs,
    simulate_mlfq,
    simulate_rr,
    simulate_srtf,
)


def validate_processes(raw_items: list[dict[str, Any]]) -> list[Process]:
    """Validates raw process dicts into Process objects for the deterministic engine."""
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("Workload must be a non-empty list of process objects.")

    validated: list[Process] = []
    seen_pids: set[str] = set()

    for idx, item in enumerate(raw_items):
        pid = str(item.get("pid", f"P{idx + 1}")).strip()
        if not pid or pid in seen_pids:
            raise ValueError(f"Invalid or duplicate pid: '{pid}'")
        seen_pids.add(pid)

        arrival = int(item["arrival"])
        burst = int(item["burst"])
        if arrival < 0:
            raise ValueError(f"Process {pid} has negative arrival time: {arrival}")
        if burst <= 0:
            raise ValueError(f"Process {pid} has non-positive burst time: {burst}")

        validated.append(Process(pid=pid, arrival=arrival, burst=burst))

    return validated


def generate_workload(scenario: str = "convoy") -> list[Process]:
    """1. Generates a structured workload for a given scenario."""
    key = scenario.strip().lower()
    if "convoy" in key:
        raw = [
            {"pid": "P1", "arrival": 0, "burst": 18},
            {"pid": "P2", "arrival": 1, "burst": 2},
            {"pid": "P3", "arrival": 2, "burst": 3},
            {"pid": "P4", "arrival": 3, "burst": 1},
        ]
    elif "starvation" in key:
        raw = [
            {"pid": "P_LONG", "arrival": 0, "burst": 20},
            {"pid": "P_S1", "arrival": 1, "burst": 2},
            {"pid": "P_S2", "arrival": 3, "burst": 2},
            {"pid": "P_S3", "arrival": 5, "burst": 2},
            {"pid": "P_S4", "arrival": 7, "burst": 2},
        ]
    else:
        raw = [
            {"pid": "P1", "arrival": 0, "burst": 6},
            {"pid": "P2", "arrival": 2, "burst": 4},
            {"pid": "P3", "arrival": 4, "burst": 8},
            {"pid": "P4", "arrival": 6, "burst": 3},
        ]
    return validate_processes(raw)


def explain_results(processes: list[Process], results: dict[str, dict]) -> str:
    """2. Explains already-computed metrics and Gantt behavior from scheduler output."""
    best_wait_alg = min(results, key=lambda k: results[k]["avg_waiting"])
    best_tat_alg = min(results, key=lambda k: results[k]["avg_turnaround"])
    max_switches_alg = max(results, key=lambda k: results[k]["switches"])

    lines = [
        f"- Lowest avg_waiting: {best_wait_alg} ({results[best_wait_alg]['avg_waiting']:.2f})",
        f"- Lowest avg_turnaround: {best_tat_alg} ({results[best_tat_alg]['avg_turnaround']:.2f})",
        f"- Highest context switches: {max_switches_alg} ({results[max_switches_alg]['switches']} switches)",
    ]

    for alg, res in results.items():
        lines.append(
            f"  * {alg}: avg_wait={res['avg_waiting']:.2f}, "
            f"avg_tat={res['avg_turnaround']:.2f}, switches={res['switches']}"
        )

    bursts = [p.burst for p in processes]
    if max(bursts) >= 3 * min(bursts):
        lines.append(
            "- Workload note: Large burst spread detected (convoy/starvation risk). "
            "Non-preemptive FCFS can trap short jobs behind a long burst, while preemptive/multi-queue policies help short jobs finish earlier."
        )
    return "\n".join(lines)


def _run_policy(processes: list[Process], policy: str, params: dict[str, Any]) -> dict:
    p = policy.upper()
    if p == "FCFS":
        return simulate_fcfs(processes)
    if p == "SRTF":
        return simulate_srtf(processes)
    if p == "RR":
        q = max(1, int(params.get("quantum", 2)))
        return simulate_rr(processes, quantum=q)
    if p == "MLFQ":
        raw_q = params.get("quantums", (2, 4))
        quantums = tuple(max(1, int(x)) for x in raw_q)
        aging = params.get("aging_interval", 10)
        return simulate_mlfq(processes, quantums=quantums, aging_interval=aging)
    return simulate_srtf(processes)


def suggest_and_verify(
    processes: list[Process],
    baseline_alg: str,
    results: dict[str, dict],
) -> dict[str, Any]:
    """3. Suggests a parameter/policy change and re-runs the simulator to check the delta."""
    bursts = sorted(p.burst for p in processes)
    median_burst = bursts[len(bursts) // 2]

    if baseline_alg.upper() == "RR":
        suggestion = {
            "policy": "RR",
            "params": {"quantum": max(2, median_burst)},
            "reason": f"Set quantum near median burst ({median_burst}) to cut context switches.",
        }
    else:
        suggestion = {
            "policy": "MLFQ",
            "params": {"quantums": (2, max(4, median_burst)), "aging_interval": 10},
            "reason": "Use MLFQ with aging so short jobs get fast turns while long jobs still progress.",
        }

    before_res = results[baseline_alg]
    after_res = _run_policy(processes, suggestion["policy"], suggestion["params"])

    return {
        "suggestion": suggestion,
        "before": {
            "policy": baseline_alg,
            "avg_waiting": before_res["avg_waiting"],
            "avg_turnaround": before_res["avg_turnaround"],
            "switches": before_res["switches"],
        },
        "after": {
            "policy": suggestion["policy"],
            "params": suggestion["params"],
            "avg_waiting": after_res["avg_waiting"],
            "avg_turnaround": after_res["avg_turnaround"],
            "switches": after_res["switches"],
        },
        "wait_delta": after_res["avg_waiting"] - before_res["avg_waiting"],
        "tat_delta": after_res["avg_turnaround"] - before_res["avg_turnaround"],
    }