# CPU Scheduling Simulator & Advisor

CSE323 Operating Systems course project.

## What it does

A CPU scheduling simulator written in Python with a Tkinter GUI that also **executes each schedule on real operating-system processes using system calls** (see [System Calls](#️-system-calls-project-requirement)). It runs the same set of processes through four scheduling algorithms and compares them side by side:

- First-Come, First-Served (FCFS)
- Round Robin (RR), with an adjustable time quantum
- Shortest Remaining Time First (SRTF)
- Multilevel Feedback Queue (MLFQ), with optional aging

For each algorithm it shows the average waiting time, average turnaround time, number of context switches and a Gantt chart. You can load a ready-made scenario (convoy, starvation, balanced) or add your own processes. An advisor explains the results and suggests a better policy, then re-runs the simulation to verify the improvement.

## ⚠️ SYSTEM CALLS (project requirement)

**This project uses real operating-system system calls.** All of them are in `syscalls.py`, and every place in the code that makes one is marked with a banner comment:

```python
# >>>>>>>>>> SYSTEM CALL: fork() <<<<<<<<<<
pid = os.fork()
```

| System call | Python function | Windows equivalent | What the project uses it for |
|---|---|---|---|
| **`getpid()`** | `os.getpid()` | `GetCurrentProcessId()` | Scheduler and children print their own process ID |
| **`getppid()`** | `os.getppid()` | (parent process ID) | Each child reports its parent, proving the scheduler created it |
| **`fork()`** | `os.fork()` | `CreateProcess()` | Create one real child process for every simulated process |
| **`pipe()`** | `os.pipe()` | `CreatePipe()` | Two pipes per child: dispatcher → child and child → dispatcher |
| **`kill(SIGSTOP)`** | `os.kill()` | (child blocks on `read()`) | Pre-empt a process at the end of its Gantt block |
| **`kill(SIGCONT)`** | `os.kill()` | (child unblocked by `write()`) | Dispatch (resume) the next process |
| **`waitpid()`** | `os.waitpid()` | `WaitForSingleObject()` | Confirm a child has stopped; collect its exit status |
| **`_exit()`** | `os._exit()` | `ExitProcess()` | Child terminates when its burst is finished |
| **`open()`** | `os.open()` | `CreateFile()` | Open files for Import CSV, Export CSV and Export PDF |
| **`read()`** | `os.read()` | `ReadFile()` | Read the CSV file; read replies from children's pipes |
| **`write()`** | `os.write()` | `WriteFile()` | Write CSV/PDF files; send time slices to children |
| **`close()`** | `os.close()` | `CloseHandle()` | Release file and pipe descriptors |

### How the schedule runs on real processes

Press **Run on Real OS Processes (System Calls)** (the red button) in the GUI. It takes the Gantt chart of the selected algorithm and executes it for real:

1. The first time a process appears in the Gantt chart, the dispatcher calls `pipe()` twice and `fork()` once to create its child, then stops it with `kill(SIGSTOP)` + `waitpid()` (the ready state).
2. For each Gantt block it resumes the child with `kill(SIGCONT)`, sends the slice length with `write()`, waits on `read()` while the child burns that much real CPU time, then stops it again with `kill(SIGSTOP)` + `waitpid()`. This is a real context switch.
3. At the end each child is told to finish, leaves with `_exit()`, and its exit status is collected with `waitpid()`.
4. The program checks that every child got exactly its burst time and that its parent (`getppid()`) is the scheduler.

Every system call appears, colour-highlighted, in the **SYSTEM CALLS** tab as it happens. The exported PDF report has a "System Calls Used" section with the table, the run results and the log.

On Windows there is no `fork()`, so each child is created with `CreateProcess()` (through `subprocess.Popen`) and, instead of `SIGSTOP`/`SIGCONT`, the child blocks on `read()` of its pipe until it receives its next time slice. The log shows which method was used.

To see all the system calls in a terminal:

```
python run_syscalls.py
```

### Import and export

- **Import CSV**: load a list of processes from a CSV file (see the format below).
- **Export Results CSV**: save the algorithm comparison table and the per-process details (start, completion, waiting and turnaround time for every algorithm). Opens in Excel.
- **Export PDF Report**: save a PDF report for your write-up with the process list, comparison table, a Gantt chart for each algorithm, per-process details and the advisor's analysis.

### CSV format for importing processes

One process per line as `PID,Arrival,Burst`. The header row is optional, and blank lines or lines starting with `#` are ignored. Arrival must be 0 or more and Burst must be greater than 0. Example (see `processes.csv`):

```
PID,Arrival,Burst
P1,0,8
P2,1,4
P3,2,9
```

## Requirements

- Windows
- Python 3.10 or newer, with Tkinter (included in the standard Python installer from python.org)

No outside packages are needed.

## How to run

Double-click `Launch_GUI.bat`. It looks for Python in this order: the `pyw` launcher (installed by the python.org installer), then `pythonw` on PATH, then the default python.org install folder. If none is found, it shows a message explaining how to install Python.

Or open a terminal in this folder and run:

```
python gui.py
```

(If `python` is not recognised, use `py gui.py` instead.)

## How to run the tests

```
python verify.py
```

This runs every algorithm on several test workloads, checks correctness rules (Gantt chart is continuous, busy time equals total burst time, no process starts before it arrives, averages are correct), checks the system call parts (file I/O with `open`/`read`/`write`/`close`, and running schedules on real child processes where every child gets exactly its burst time and exits with status 0) and prints `All assertions passed!` at the end.

`python run_advisor.py` runs the advisor once in the terminal, without the GUI.

## Files

| File | Description |
|------|-------------|
| **`syscalls.py`** | **System call layer: every `fork`, `pipe`, `kill`, `waitpid`, `open`, `read`, `write`, `close` call, the system call log, and running a schedule on real processes.** |
| **`run_syscalls.py`** | **Terminal demo that prints every system call while running all four algorithms on real processes.** |
| `scheduler.py` | Scheduling engine: the `Process` class and the FCFS, RR, SRTF and MLFQ simulations. |
| `advisor.py` | Builds and validates workloads, explains results and suggests and verifies a better policy. |
| `gui.py` | Tkinter GUI with the process table, algorithm comparison, Gantt chart, advisor panel, import/export buttons, the Run on Real OS Processes button and the SYSTEM CALLS tab. |
| `report_io.py` | Loads processes from CSV and saves results to CSV or a PDF report, using the `open`/`read`/`write`/`close` system calls (standard library only). |
| `processes.csv` | Sample process list you can load with Import CSV. |
| `verify.py` | Test script that checks every algorithm against correctness rules. |
| `run_advisor.py` | Command-line demo of the advisor (no GUI). |
| `Launch_GUI.bat` | Windows launcher that finds Python and starts the GUI without a console window. |
| `README.md` | This file. |
| `.gitignore` | Tells Git to ignore `.venv/`, `__pycache__/` and `results_syscalls.csv`. |
