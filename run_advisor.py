from advisor import explain_results, generate_workload, suggest_and_verify
from scheduler import simulate_fcfs, simulate_mlfq, simulate_rr, simulate_srtf


def main() -> None:
    processes = generate_workload("convoy")
    print("=== 1. Workload ===")
    for p in processes:
        print(f"  {p.pid}: arrival={p.arrival}, burst={p.burst}")

    results = {
        "FCFS": simulate_fcfs(processes),
        "RR(q=2)": simulate_rr(processes, quantum=2),
        "SRTF": simulate_srtf(processes),
        "MLFQ(2,4)": simulate_mlfq(processes, quantums=(2, 4)),
    }

    print("\n=== 2. Metrics ===")
    for alg, res in results.items():
        print(
            f"  {alg:<10} | avg_wait={res['avg_waiting']:6.2f} | "
            f"avg_tat={res['avg_turnaround']:6.2f} | switches={res['switches']:2d}"
        )

    print("\n=== 3. Explanation ===")
    print(explain_results(processes, results))

    out = suggest_and_verify(processes, baseline_alg="FCFS", results=results)
    print("\n=== 4. Verification ===")
    print("  Suggestion:", out["suggestion"])
    print("  Before:    ", out["before"])
    print("  After:     ", out["after"])
    print(f"  Delta -> avg_wait: {out['wait_delta']:+.2f}, avg_tat: {out['tat_delta']:+.2f}")


if __name__ == "__main__":
    main()