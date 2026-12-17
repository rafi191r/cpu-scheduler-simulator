import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from advisor import explain_results, generate_workload, suggest_and_verify, validate_processes
from report_io import load_processes_csv, save_report_pdf, save_results_csv
from scheduler import Process, simulate_fcfs, simulate_mlfq, simulate_rr, simulate_srtf
import syscalls
from syscalls import SYSCALL_TABLE, format_os_run, run_schedule_on_os, sys_getpid

# Colours used to HIGHLIGHT system calls in the "System Calls" tab
SYSCALL_COLORS = {"process": "#b91c1c", "signal": "#7c3aed", "ipc": "#1d4ed8", "file": "#047857"}


class SchedulerGUI:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("CPU Scheduling Simulator & Advisor")
        self.root.geometry("1180x820")

        self.processes: list[Process] = generate_workload("convoy")
        self.results: dict[str, dict] = {}
        self.analysis_summary = ""
        self.os_run_text = ""

        self._build_top_controls()
        self._build_middle_panes()
        self._build_bottom_advisor()

        self._refresh_process_tree()
        syscalls.add_listener(self._on_syscall)
        self._write_syscall_header()
        # >>>>>>>>>> SYSTEM CALL: getpid() <<<<<<<<<<
        self.root.title(f"CPU Scheduling Simulator & Advisor  (scheduler pid {sys_getpid()})")
        self.run_simulation()

    def _build_top_controls(self) -> None:
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill=tk.X)

        ttk.Label(top, text="Scenario:").pack(side=tk.LEFT)
        self.scenario_var = tk.StringVar(value="convoy")
        scenario_box = ttk.Combobox(
            top,
            textvariable=self.scenario_var,
            values=["convoy", "starvation", "balanced"],
            width=12,
            state="readonly",
        )
        scenario_box.pack(side=tk.LEFT, padx=(4, 10))
        ttk.Button(top, text="Load Scenario", command=self.load_scenario).pack(side=tk.LEFT, padx=(0, 14))

        ttk.Label(top, text="RR Quantum:").pack(side=tk.LEFT)
        self.quantum_var = tk.StringVar(value="2")
        ttk.Entry(top, textvariable=self.quantum_var, width=5).pack(side=tk.LEFT, padx=(4, 14))

        ttk.Button(top, text="Run Simulation", command=self.run_simulation).pack(side=tk.LEFT)
        tk.Button(
            top, text="Run on Real OS Processes (System Calls)", command=self.run_on_os,
            bg="#b91c1c", fg="white", activebackground="#991b1b", activeforeground="white",
            font=("Segoe UI", 9, "bold"), relief=tk.RAISED, padx=8,
        ).pack(side=tk.LEFT, padx=(10, 0))

        add_bar = ttk.Frame(self.root, padding=(10, 0, 10, 8))
        add_bar.pack(fill=tk.X)

        ttk.Label(add_bar, text="Add Process — PID:").pack(side=tk.LEFT)
        self.pid_var = tk.StringVar(value="P5")
        ttk.Entry(add_bar, textvariable=self.pid_var, width=7).pack(side=tk.LEFT, padx=(3, 8))

        ttk.Label(add_bar, text="Arrival:").pack(side=tk.LEFT)
        self.arr_var = tk.StringVar(value="0")
        ttk.Entry(add_bar, textvariable=self.arr_var, width=6).pack(side=tk.LEFT, padx=(3, 8))

        ttk.Label(add_bar, text="Burst:").pack(side=tk.LEFT)
        self.burst_var = tk.StringVar(value="4")
        ttk.Entry(add_bar, textvariable=self.burst_var, width=6).pack(side=tk.LEFT, padx=(3, 8))

        ttk.Button(add_bar, text="Add", command=self.add_process).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(add_bar, text="Clear Processes", command=self.clear_processes).pack(side=tk.LEFT)

        file_bar = ttk.Frame(self.root, padding=(10, 0, 10, 8))
        file_bar.pack(fill=tk.X)

        ttk.Label(file_bar, text="Files:").pack(side=tk.LEFT)
        ttk.Button(file_bar, text="Import CSV", command=self.import_csv).pack(side=tk.LEFT, padx=(4, 6))
        ttk.Button(file_bar, text="Export Results CSV", command=self.export_csv).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(file_bar, text="Export PDF Report", command=self.export_pdf).pack(side=tk.LEFT)

    def _build_middle_panes(self) -> None:
        mid = ttk.Frame(self.root, padding=(10, 0, 10, 8))
        mid.pack(fill=tk.BOTH, expand=True)

        left = ttk.LabelFrame(mid, text="Processes", padding=6)
        left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 8))

        self.proc_tree = ttk.Treeview(left, columns=("pid", "arrival", "burst"), show="headings", height=8)
        for col, title, w in [("pid", "PID", 65), ("arrival", "Arrival", 70), ("burst", "Burst", 70)]:
            self.proc_tree.heading(col, text=title)
            self.proc_tree.column(col, width=w, anchor=tk.CENTER)
        self.proc_tree.pack(fill=tk.BOTH, expand=True)

        right = ttk.Frame(mid)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        metrics_frame = ttk.LabelFrame(right, text="Algorithm Comparison", padding=6)
        metrics_frame.pack(fill=tk.X, pady=(0, 8))

        self.metrics_tree = ttk.Treeview(
            metrics_frame,
            columns=("alg", "wait", "tat", "switches"),
            show="headings",
            height=4,
        )
        for col, title, w in [
            ("alg", "Algorithm", 140),
            ("wait", "Avg Waiting", 110),
            ("tat", "Avg Turnaround", 120),
            ("switches", "Switches", 90),
        ]:
            self.metrics_tree.heading(col, text=title)
            self.metrics_tree.column(col, width=w, anchor=tk.CENTER)
        self.metrics_tree.pack(fill=tk.X)
        self.metrics_tree.bind("<<TreeviewSelect>>", self.on_algorithm_select)

        gantt_frame = ttk.LabelFrame(right, text="Gantt Chart (Click an algorithm row above to inspect)", padding=6)
        gantt_frame.pack(fill=tk.BOTH, expand=True)

        self.gantt_canvas = tk.Canvas(gantt_frame, height=130, bg="white", highlightthickness=1, highlightbackground="#cccccc")
        self.gantt_canvas.pack(fill=tk.BOTH, expand=True)

    def _build_bottom_advisor(self) -> None:
        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

        bottom = ttk.Frame(notebook, padding=8)
        notebook.add(bottom, text="Analysis & Policy Verification")
        self.advisor_text = tk.Text(bottom, height=10, wrap=tk.WORD, font=("Consolas", 10))
        self.advisor_text.pack(fill=tk.BOTH, expand=True)

        sys_tab = ttk.Frame(notebook, padding=8)
        notebook.add(sys_tab, text="  SYSTEM CALLS  ")
        self.notebook = notebook
        self.sys_tab = sys_tab
        scroll = ttk.Scrollbar(sys_tab, orient=tk.VERTICAL)
        self.syscall_text = tk.Text(sys_tab, height=10, wrap=tk.NONE, font=("Consolas", 10),
                                    yscrollcommand=scroll.set, bg="#fffbeb")
        scroll.config(command=self.syscall_text.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.syscall_text.pack(fill=tk.BOTH, expand=True)
        self.syscall_text.tag_configure("title", font=("Consolas", 11, "bold"), foreground="#b91c1c")
        self.syscall_text.tag_configure("muted", foreground="#555555")
        for cat, color in SYSCALL_COLORS.items():
            self.syscall_text.tag_configure(cat, foreground=color, font=("Consolas", 10, "bold"),
                                            background="#fde68a")

    def _write_syscall_header(self) -> None:
        t = self.syscall_text
        t.insert(tk.END, "SYSTEM CALLS USED BY THIS PROJECT (highlighted below as they happen)\n", "title")
        t.insert(tk.END, f"{'Python call':<24}{'Linux syscall':<16}{'Windows equivalent':<28}Purpose\n", "muted")
        for py, posix, win, purpose in SYSCALL_TABLE:
            t.insert(tk.END, f"{py:<24}{posix:<16}{win:<28}{purpose}\n", "muted")
        t.insert(tk.END, "-" * 100 + "\n", "muted")

    def _on_syscall(self, rec: "syscalls.SyscallRecord") -> None:
        t = self.syscall_text
        t.insert(tk.END, f"[SYSCALL #{rec.seq:03d}] ", "muted")
        t.insert(tk.END, f" {rec.name} ", rec.category)
        t.insert(tk.END, " " * max(1, 22 - len(rec.name)) + f"{rec.detail}  ->  {rec.result}\n")
        t.see(tk.END)

    def _selected_algorithm(self) -> str:
        selected = self.metrics_tree.selection()
        if selected:
            name = str(self.metrics_tree.item(selected[0], "values")[0])
            if name in self.results:
                return name
        return next(iter(self.results))

    def run_on_os(self) -> None:
        """Runs the selected algorithm's schedule on real child processes using system calls."""
        if not self.results:
            messagebox.showwarning("Nothing to Run", "Add or import processes and run the simulation first.")
            return
        alg = self._selected_algorithm()
        self.notebook.select(self.sys_tab)
        self.syscall_text.insert(tk.END, f"\n=== Running {alg} schedule on real OS processes ===\n", "title")
        self.root.config(cursor="watch")
        self.root.update()
        try:
            result = run_schedule_on_os(self.results[alg]["gantt"], time_unit=0.02)
        except Exception as exc:
            messagebox.showerror("OS Run Failed", str(exc))
            return
        finally:
            self.root.config(cursor="")
        self.os_run_text = f"Algorithm: {alg}\n" + format_os_run(result, self.processes)
        self.syscall_text.insert(tk.END, "\n" + self.os_run_text + "\n", "title")
        self.syscall_text.see(tk.END)
        ok = all(result.units_run.get(p.pid) == p.burst for p in self.processes)
        messagebox.showinfo(
            "Run on Real OS Processes",
            f"{alg} schedule executed on {len(result.children)} real child processes using {result.mode}.\n"
            f"Every process received exactly its burst time: {'YES' if ok else 'NO'}\n\n"
            "See the SYSTEM CALLS tab for every system call that was made.",
        )

    def _refresh_process_tree(self) -> None:
        for row in self.proc_tree.get_children():
            self.proc_tree.delete(row)
        for p in self.processes:
            self.proc_tree.insert("", tk.END, values=(p.pid, p.arrival, p.burst))

    def load_scenario(self) -> None:
        self.processes = generate_workload(self.scenario_var.get())
        self._refresh_process_tree()
        self.run_simulation()

    def add_process(self) -> None:
        try:
            pid = self.pid_var.get().strip()
            arrival = int(self.arr_var.get())
            burst = int(self.burst_var.get())
            candidate = [{"pid": p.pid, "arrival": p.arrival, "burst": p.burst} for p in self.processes]
            candidate.append({"pid": pid, "arrival": arrival, "burst": burst})
            self.processes = validate_processes(candidate)
            self.pid_var.set(f"P{len(self.processes) + 1}")
            self._refresh_process_tree()
            self.run_simulation()
        except Exception as exc:
            messagebox.showerror("Invalid Process Input", str(exc))

    def clear_processes(self) -> None:
        self.processes = []
        self.results = {}
        self.analysis_summary = ""
        self._refresh_process_tree()
        for row in self.metrics_tree.get_children():
            self.metrics_tree.delete(row)
        self.gantt_canvas.delete("all")
        self.advisor_text.delete("1.0", tk.END)

    def run_simulation(self) -> None:
        if not self.processes:
            return
        try:
            quantum = int(self.quantum_var.get())
            if quantum <= 0:
                raise ValueError("Quantum must be greater than 0.")
        except Exception as exc:
            messagebox.showerror("Invalid Quantum", str(exc))
            return

        self.os_run_text = ""
        rr_label = f"RR(q={quantum})"
        self.results = {
            "FCFS": simulate_fcfs(self.processes),
            rr_label: simulate_rr(self.processes, quantum=quantum),
            "SRTF": simulate_srtf(self.processes),
            "MLFQ(2,4)": simulate_mlfq(self.processes, quantums=(2, 4)),
        }

        for row in self.metrics_tree.get_children():
            self.metrics_tree.delete(row)

        first_item = None
        for alg, res in self.results.items():
            item_id = self.metrics_tree.insert(
                "", tk.END,
                values=(alg, f"{res['avg_waiting']:.2f}", f"{res['avg_turnaround']:.2f}", res["switches"]),
            )
            if first_item is None:
                first_item = item_id

        if first_item:
            self.metrics_tree.selection_set(first_item)
            self._draw_gantt(list(self.results.keys())[0])

        explanation = explain_results(self.processes, self.results)
        verification = suggest_and_verify(self.processes, baseline_alg="FCFS", results=self.results)

        summary = (
            "=== Explanation ===\n"
            f"{explanation}\n\n"
            "=== Verification (FCFS vs. Suggested Adjustment) ===\n"
            f"Suggestion : {verification['suggestion']}\n"
            f"Before     : {verification['before']}\n"
            f"After      : {verification['after']}\n"
            f"Delta      : avg_wait {verification['wait_delta']:+.2f}, avg_tat {verification['tat_delta']:+.2f}\n"
        )
        self.analysis_summary = summary
        self.advisor_text.delete("1.0", tk.END)
        self.advisor_text.insert(tk.END, summary)

    def import_csv(self) -> None:
        path = filedialog.askopenfilename(
            title="Import Processes from CSV",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if not path:
            return
        try:
            processes = load_processes_csv(path)
        except (OSError, UnicodeDecodeError) as exc:
            messagebox.showerror("Import Failed", f"Could not read the file:\n{exc}")
            return
        except ValueError as exc:
            messagebox.showerror(
                "Invalid CSV",
                f"{exc}\n\nExpected format: one process per line as PID,Arrival,Burst "
                "(a header row is optional), for example:\nPID,Arrival,Burst\nP1,0,5",
            )
            return
        self.processes = processes
        self.pid_var.set(f"P{len(self.processes) + 1}")
        self._refresh_process_tree()
        self.run_simulation()
        messagebox.showinfo("Import Complete", f"Loaded {len(processes)} processes.")

    def _ensure_results(self) -> bool:
        if not self.results:
            messagebox.showwarning("Nothing to Export", "Add or import processes and run the simulation first.")
            return False
        return True

    def export_csv(self) -> None:
        if not self._ensure_results():
            return
        path = filedialog.asksaveasfilename(
            title="Export Results to CSV",
            defaultextension=".csv",
            initialfile="results.csv",
            filetypes=[("CSV files", "*.csv")],
        )
        if not path:
            return
        try:
            save_results_csv(path, self.processes, self.results)
        except OSError as exc:
            messagebox.showerror("Export Failed", f"Could not save the file (is it open in Excel?):\n{exc}")
            return
        messagebox.showinfo("Export Complete", f"Results saved to:\n{path}")

    def export_pdf(self) -> None:
        if not self._ensure_results():
            return
        path = filedialog.asksaveasfilename(
            title="Export PDF Report",
            defaultextension=".pdf",
            initialfile="report.pdf",
            filetypes=[("PDF files", "*.pdf")],
        )
        if not path:
            return
        try:
            save_report_pdf(path, self.processes, self.results, self.analysis_summary, self.os_run_text)
        except OSError as exc:
            messagebox.showerror("Export Failed", f"Could not save the file (is it open in a PDF viewer?):\n{exc}")
            return
        messagebox.showinfo("Export Complete", f"Report saved to:\n{path}")

    def on_algorithm_select(self, _event: object) -> None:
        selected = self.metrics_tree.selection()
        if not selected:
            return
        alg_name = str(self.metrics_tree.item(selected[0], "values")[0])
        if alg_name in self.results:
            self._draw_gantt(alg_name)

    def _draw_gantt(self, alg_name: str) -> None:
        self.gantt_canvas.delete("all")
        gantt = self.results[alg_name]["gantt"]
        if not gantt:
            return

        self.root.update_idletasks()
        width = max(self.gantt_canvas.winfo_width(), 500)
        total_time = max(end for _, _, end in gantt)
        if total_time <= 0:
            return

        pad_x = 20
        usable_w = width - 2 * pad_x
        top_y = 28
        bot_y = 78

        palette = ["#4e79a7", "#f28e2b", "#59a14f", "#e15759", "#76b7b2", "#edc948", "#b07aa1"]
        color_map: dict[str, str] = {}
        color_idx = 0

        self.gantt_canvas.create_text(pad_x, 12, text=f"Gantt Timeline — {alg_name}", anchor=tk.W, font=("Segoe UI", 10, "bold"))

        for pid, start, end in gantt:
            x1 = pad_x + (start / total_time) * usable_w
            x2 = pad_x + (end / total_time) * usable_w

            if pid == "IDLE":
                fill = "#e5e7eb"
                text_color = "#374151"
            else:
                if pid not in color_map:
                    color_map[pid] = palette[color_idx % len(palette)]
                    color_idx += 1
                fill = color_map[pid]
                text_color = "white"

            self.gantt_canvas.create_rectangle(x1, top_y, x2, bot_y, fill=fill, outline="#333333")
            if (x2 - x1) >= 24:
                self.gantt_canvas.create_text((x1 + x2) / 2, (top_y + bot_y) / 2, text=pid, fill=text_color, font=("Segoe UI", 9, "bold"))
            self.gantt_canvas.create_text(x1, bot_y + 12, text=str(start), anchor=tk.N, font=("Segoe UI", 8))

        last_end = gantt[-1][2]
        x_end = pad_x + (last_end / total_time) * usable_w
        self.gantt_canvas.create_text(x_end, bot_y + 12, text=str(last_end), anchor=tk.N, font=("Segoe UI", 8))


def main() -> None:
    root = tk.Tk()
    SchedulerGUI(root)
    root.mainloop()


if __name__ == "__main__":
    main()
