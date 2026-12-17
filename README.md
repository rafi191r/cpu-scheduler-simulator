<img width="1280" height="900" alt="screenshot png" src="https://github.com/user-attachments/assets/a50d7479-3434-4fda-bbb2-ef10b0d8d326" />
<div align="center">

# 🖥️ CPU Scheduling Simulator & Advisor

**Four scheduling algorithms, one GUI, and every schedule executed on _real_ operating-system processes through system calls.**

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Tkinter](https://img.shields.io/badge/GUI-Tkinter-informational)
![System calls](https://img.shields.io/badge/system%20calls-fork%20%C2%B7%20pipe%20%C2%B7%20kill%20%C2%B7%20waitpid-critical)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)
![Tests](https://img.shields.io/badge/tests-passing-success)

*CSE323 Operating Systems course project*

**[🌐 Project page](https://YOUR-USERNAME.github.io/cpu-scheduler-simulator/) · [🎬 Demo video](#-demo-video) · [⚙️ Technical docs](TECHNICAL.md)**

</div>

---

## 🎬 Demo video

<!-- Replace the line below with your video. On github.com, edit this file, delete the line,
     then drag your .mp4 file into the editor. GitHub uploads it and inserts a link that
     plays as an embedded video. -->
VIDEO_LINK_GOES_HERE

*A 2 to 5 minute walkthrough: loading scenarios, comparing algorithms, reading the Gantt charts, the advisor, and running a schedule on real OS processes with the live system call log.*

## 📌 Introduction

Textbooks show CPU scheduling as Gantt charts drawn on paper. This project makes it run.

You give it a set of processes (PID, arrival time, burst time). It schedules them with **FCFS**, **Round Robin**, **SRTF** and **MLFQ with aging**, compares the average waiting time, turnaround time and context switches side by side, and draws a Gantt chart for each. A built-in **advisor** explains why one algorithm wins, suggests a better policy and re-runs the simulation to prove it.

Then press the red button and the same schedule is carried out by the operating system: one real child process per job, created with `fork()`, pre-empted with `kill(SIGSTOP)`, dispatched with `kill(SIGCONT)` and talked to through `pipe()`. Every system call is highlighted live in the GUI.

![Screenshot of the simulator](<img width="1280" height="900" alt="screenshot png"/>
)

## ✨ Highlights

| | |
|---|---|
| 🧮 **Four algorithms** | FCFS, Round Robin (adjustable quantum), preemptive SRTF, 3-level MLFQ with optional aging |
| 📊 **Side-by-side comparison** | Avg waiting, avg turnaround and context switches, with a clickable Gantt chart per algorithm |
| 🧠 **Self-verifying advisor** | Explains the results, recommends a policy, then re-simulates to confirm the improvement |
| ⚙️ **Real OS execution** | Each Gantt block becomes a real context switch between real child processes |
| 🔦 **Live system call log** | `fork`, `pipe`, `kill`, `waitpid`, `_exit`, `open`, `read`, `write`, `close`, each highlighted as it happens |
| 🪟 **Cross-platform** | Uses `fork()` on Linux/macOS and `CreateProcess()` on Windows |
| 📄 **CSV & PDF** | Import processes from CSV, export results to CSV and a full PDF report, with a PDF writer built from scratch |
| ✅ **Automated tests** | `verify.py` checks invariants on every algorithm and on real-process runs |
| 📦 **Zero dependencies** | Pure Python standard library |

## 🛠️ Skills demonstrated

- **Operating systems**: process creation, pre-emption, context switching, inter-process communication with pipes, file descriptors, and the differences between POSIX and Windows process models.
- **Algorithms**: four scheduling policies with careful, documented tie-breaking and queue-ordering rules; starvation prevention with aging.
- **Software testing**: invariant-based tests (no Gantt gaps, busy time equals total burst, no early starts, correct averages) that caught real bugs.
- **GUI development**: an interactive Tkinter app with tables, a drawn Gantt chart and a colour-highlighted log.
- **File formats from scratch**: a robust CSV parser (headers, comments, Excel BOM, line-numbered errors) and a hand-written PDF generator.
- **Problem solving**: the full story of each challenge, in STAR format, is in the technical report.

## 📈 Sample result: the convoy effect

One long job (burst 18) arrives first, followed by three short ones.

| Algorithm | Avg waiting | Avg turnaround | Context switches |
|---|---:|---:|---:|
| FCFS | 13.75 | 19.75 | 3 |
| RR (q=2) | 4.25 | 10.25 | 6 |
| **SRTF** | **2.00** | **8.00** | 4 |
| MLFQ (2,4) | 4.25 | 10.25 | 6 |

Run on real processes, the four children received exactly 18, 2, 3 and 1 CPU units and all exited with status 0.

## 🚀 Quick start

Requires Python 3.10+ (Tkinter is included in the python.org installer). No packages to install.

```bash
git clone https://github.com/YOUR-USERNAME/cpu-scheduler-simulator.git
cd cpu-scheduler-simulator
python gui.py          # the GUI (on Windows you can also double-click Launch_GUI.bat)
python run_syscalls.py # print every system call in the terminal
python verify.py       # run all tests -> "All assertions passed!"
```

## 📂 Project structure

| File | Purpose |
|---|---|
| `scheduler.py` | Scheduling engine: FCFS, RR, SRTF, MLFQ |
| `syscalls.py` | System call layer and real-process execution of schedules |
| `advisor.py` | Workload validation, explanations and verified recommendations |
| `gui.py` | Tkinter GUI with the SYSTEM CALLS tab |
| `report_io.py` | CSV import/export and PDF report, using `open`/`read`/`write`/`close` |
| `verify.py` | Automated correctness tests |
| `run_syscalls.py`, `run_advisor.py` | Terminal demos |
| `Launch_GUI.bat` | Windows double-click launcher |

Full details of every system call and how a schedule runs on real processes are in **[TECHNICAL.md](TECHNICAL.md)**.

---

<div align="center">Made for CSE323 Operating Systems</div>
