"""Terminal demo of the SYSTEM CALLS used by the project (no GUI).

1. Loads processes.csv with open() / read() / close().
2. Runs every scheduling algorithm on REAL child processes:
   fork(), pipe(), write(), read(), kill(SIGSTOP / SIGCONT), waitpid(), _exit().
3. Saves the results with open() / write() / close().

Every system call is printed as it happens, starting with [SYSCALL #...].
"""
import os
import sys

import syscalls
from report_io import load_processes_csv, save_results_csv
from scheduler import simulate_fcfs, simulate_mlfq, simulate_rr, simulate_srtf

BAR = "=" * 78


def main() -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    syscalls.ECHO = True  # print (highlight) every system call as it happens

    print(BAR)
    print("  SYSTEM CALLS USED BY THIS PROJECT")
    print(BAR)
    print(f"  {'Python call':<24}{'Linux syscall':<16}{'Windows equivalent':<26}")
    for py, posix, win, _ in syscalls.SYSCALL_TABLE:
        print(f"  {py:<24}{posix:<16}{win:<26}")
    print(BAR)

    print("\n>>> STEP 1: read processes.csv using open() / read() / close()")
    processes = load_processes_csv(os.path.join(here, "processes.csv"))
    for p in processes:
        print(f"    {p.pid}: arrival={p.arrival}, burst={p.burst}")

    results = {
        "FCFS": simulate_fcfs(processes),
        "RR(q=2)": simulate_rr(processes, quantum=2),
        "SRTF": simulate_srtf(processes),
        "MLFQ(2,4)": simulate_mlfq(processes, quantums=(2, 4)),
    }

    summaries = []
    for alg, res in results.items():
        print(f"\n>>> STEP 2: run the {alg} schedule on real OS processes")
        print(f"    Gantt chart: {res['gantt']}")
        syscalls.clear_log()
        run = syscalls.run_schedule_on_os(res["gantt"], time_unit=0.01)
        text = syscalls.format_os_run(run, processes)
        summaries.append((alg, text))
        print()
        print("\n".join("    " + line for line in text.splitlines()))
        assert all(run.units_run[p.pid] == p.burst for p in processes), "CPU units do not match bursts"
        assert all(code == 0 for code in run.exit_status.values()), "a child did not exit cleanly"

    out = os.path.join(here, "results_syscalls.csv")
    print(f"\n>>> STEP 3: save results to {os.path.basename(out)} using open() / write() / close()")
    syscalls.clear_log()
    save_results_csv(out, processes, results)

    print("\n" + BAR)
    print("  Every process got exactly its burst time on a real OS process, for every algorithm.")
    print(BAR)


if __name__ == "__main__":
    sys.exit(main())
