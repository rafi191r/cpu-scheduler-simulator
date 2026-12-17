from scheduler import (
    Process,
    simulate_fcfs,
    simulate_mlfq,
    simulate_rr,
    simulate_srtf,
)


def check_invariants(name: str, processes: list[Process], result: dict) -> None:
    assert len(processes) > 0, f"[{name}] Expected non-empty process list"

    total_burst = sum(p.burst for p in processes)
    busy_time = sum(end - start for pid, start, end in result["gantt"] if pid != "IDLE")
    assert busy_time == total_burst, (
        f"[{name}] Busy time ({busy_time}) != total burst ({total_burst})"
    )

    for idx, (pid, start, end) in enumerate(result["gantt"]):
        assert end > start, f"[{name}] Invalid Gantt block {(pid, start, end)}"
        if idx > 0:
            prev_end = result["gantt"][idx - 1][2]
            assert start == prev_end, (
                f"[{name}] Discontinuous Gantt at {start} (prev ended at {prev_end})"
            )

    last_end = result["gantt"][-1][2] if result["gantt"] else 0
    computed_waiting_sum = 0
    computed_turnaround_sum = 0

    for p in processes:
        pid = p.pid
        assert pid in result["first_start"], f"[{name}] Missing first_start for {pid}"
        assert pid in result["completion"], f"[{name}] Missing completion for {pid}"

        start = result["first_start"][pid]
        comp = result["completion"][pid]

        assert start >= p.arrival, f"[{name}] {pid} started ({start}) before arrival ({p.arrival})"
        assert comp >= start + p.burst, (
            f"[{name}] {pid} completed ({comp}) before burst finished ({start + p.burst})"
        )
        assert comp <= last_end, f"[{name}] {pid} completion ({comp}) > Gantt end ({last_end})"

        turnaround = comp - p.arrival
        waiting = turnaround - p.burst
        assert waiting >= 0, f"[{name}] {pid} has negative waiting time ({waiting})"

        computed_turnaround_sum += turnaround
        computed_waiting_sum += waiting

    n = len(processes)
    expected_avg_wait = computed_waiting_sum / n
    expected_avg_tat = computed_turnaround_sum / n

    assert abs(result["avg_waiting"] - expected_avg_wait) < 1e-9, (
        f"[{name}] avg_waiting mismatch: {result['avg_waiting']} vs {expected_avg_wait}"
    )
    assert abs(result["avg_turnaround"] - expected_avg_tat) < 1e-9, (
        f"[{name}] avg_turnaround mismatch: {result['avg_turnaround']} vs {expected_avg_tat}"
    )


def run_suite(label: str, processes: list[Process]) -> None:
    runs = [
        ("FCFS", simulate_fcfs(processes)),
        ("RR(q=1)", simulate_rr(processes, quantum=1)),
        ("RR(q=2)", simulate_rr(processes, quantum=2)),
        ("RR(q=20)", simulate_rr(processes, quantum=20)),
        ("SRTF", simulate_srtf(processes)),
        ("MLFQ(2,4)", simulate_mlfq(processes, quantums=(2, 4))),
        ("MLFQ(2,4,age=5)", simulate_mlfq(processes, quantums=(2, 4), aging_interval=5)),
    ]

    print(f"=== {label} ===")
    for alg_name, res in runs:
        check_invariants(f"{label} | {alg_name}", processes, res)
        print(
            f"  {alg_name:<16} | avg_wait={res['avg_waiting']:5.2f} | "
            f"avg_tat={res['avg_turnaround']:5.2f} | switches={res['switches']:2d} | "
            f"gantt={res['gantt']}"
        )
    print()


def check_system_calls(processes: list[Process]) -> None:
    """Checks the SYSTEM CALL parts: file I/O with open/read/write/close and
    running a schedule on real child processes (fork/pipe/kill/waitpid)."""
    import os
    import tempfile

    import syscalls
    from report_io import load_processes_csv, save_results_csv

    print("=== System Calls ===")
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "procs.csv")
        syscalls.clear_log()
        syscalls.write_file(path, b"PID,Arrival,Burst\nA,0,3\nB,1,2\n")
        loaded = load_processes_csv(path)
        assert [(p.pid, p.arrival, p.burst) for p in loaded] == [("A", 0, 3), ("B", 1, 2)]
        save_results_csv(os.path.join(tmp, "out.csv"), loaded, {"FCFS": simulate_fcfs(loaded)})
        names = {r.name for r in syscalls.SYSCALL_LOG}
        assert {"open()", "read()", "write()", "close()"} <= names, names
        print("  file I/O via open/read/write/close: OK")

    modes = [False, True] if syscalls.IS_POSIX else [True]
    for force_spawn in modes:
        for alg, res in [("FCFS", simulate_fcfs(processes)), ("RR(q=2)", simulate_rr(processes, quantum=2)),
                         ("SRTF", simulate_srtf(processes))]:
            syscalls.clear_log()
            run = syscalls.run_schedule_on_os(res["gantt"], time_unit=0.002, force_spawn=force_spawn)
            for p in processes:
                assert run.units_run[p.pid] == p.burst, f"[{alg}] {p.pid} ran {run.units_run[p.pid]} != {p.burst}"
                assert run.exit_status[p.pid] == 0, f"[{alg}] {p.pid} exit status {run.exit_status[p.pid]}"
                assert run.children[p.pid] != run.parent_pid
                assert run.child_parent[p.pid] == run.parent_pid, f"[{alg}] {p.pid} has wrong parent"
            dispatches = sum(1 for pid, _, _ in res["gantt"] if pid != "IDLE")
            assert sum(run.slices.values()) == dispatches
            print(f"  {alg:<8} on real processes via {run.mode:<16}: OK "
                  f"({len(syscalls.SYSCALL_LOG)} system calls)")
    print()


if __name__ == "__main__":
    sample = [
        Process("P1", arrival=0, burst=5),
        Process("P2", arrival=1, burst=3),
        Process("P3", arrival=2, burst=8),
    ]

    delayed_start = [
        Process("P1", arrival=4, burst=3),
        Process("P2", arrival=6, burst=2),
    ]

    ties = [
        Process("P1", arrival=0, burst=4),
        Process("P2", arrival=0, burst=4),
        Process("P3", arrival=2, burst=2),
        Process("P4", arrival=2, burst=2),
    ]

    run_suite("Sample", sample)
    run_suite("Delayed Start (IDLE test)", delayed_start)
    run_suite("Ties Test", ties)
    check_system_calls(sample)
    print("All assertions passed!")
