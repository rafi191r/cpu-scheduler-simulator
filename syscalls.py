"""
=============================================================================
  SYSTEM CALL LAYER  (CSE323 requirement: the project must use system calls)
=============================================================================

Every operating-system service the project uses goes through this file.
Each place that makes a real system call is marked with a banner like:

    # >>>>>>>>>> SYSTEM CALL: fork() <<<<<<<<<<

and every call is also recorded in a log (SYSCALL_LOG) so that the GUI,
the terminal demo and the PDF report can show exactly which system calls
ran, with their arguments and return values.

What the system calls are used for
----------------------------------
1. Process management:  the schedule produced by FCFS / RR / SRTF / MLFQ is
   executed on REAL operating-system processes.  For every simulated process
   the scheduler creates a real child process (fork), gives it CPU time
   slices in the order of the Gantt chart, stops and resumes it on every
   context switch (kill with SIGSTOP / SIGCONT), and finally collects its
   exit status (waitpid).
2. Inter-process communication:  the parent (the "dispatcher") and every
   child talk through pipes (pipe, read, write, close).
3. File I/O:  importing a CSV, exporting results and saving the PDF report
   use the low-level open / read / write / close system calls directly
   instead of Python's built-in open().

Linux / macOS use fork() directly.  Windows has no fork(), so on Windows the
child is created with CreateProcess (through subprocess.Popen) and the
SIGSTOP / SIGCONT step is replaced by the child blocking on read() of its
pipe.  The table SYSCALL_TABLE below lists the equivalents.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, Iterable

IS_POSIX = hasattr(os, "fork")
HAS_SIGNALS = IS_POSIX and hasattr(__import__("signal"), "SIGSTOP")

# Python function -> Linux/POSIX system call -> Windows equivalent
SYSCALL_TABLE = [
    ("os.getpid()", "getpid()", "GetCurrentProcessId()", "Get the ID of the calling process"),
    ("os.getppid()", "getppid()", "(parent process ID)", "Get the ID of the parent process"),
    ("os.fork()", "fork()", "CreateProcess()", "Create a new child process"),
    ("os.pipe()", "pipe()", "CreatePipe()", "Create a one-way channel between processes"),
    ("os.kill(pid, SIGSTOP)", "kill(SIGSTOP)", "(child blocks on read)", "Stop (pre-empt) a process"),
    ("os.kill(pid, SIGCONT)", "kill(SIGCONT)", "(child unblocked by write)", "Resume (dispatch) a process"),
    ("os.waitpid()", "waitpid()", "WaitForSingleObject()", "Wait for a child to stop or exit"),
    ("os._exit()", "_exit()", "ExitProcess()", "Terminate the calling process"),
    ("os.open()", "open()", "CreateFile()", "Open a file and get a file descriptor"),
    ("os.read()", "read()", "ReadFile()", "Read bytes from a file descriptor"),
    ("os.write()", "write()", "WriteFile()", "Write bytes to a file descriptor"),
    ("os.close()", "close()", "CloseHandle()", "Release a file descriptor"),
]


# ---------------------------------------------------------------------------
# System call log (used to HIGHLIGHT every call in the GUI / terminal / PDF)
# ---------------------------------------------------------------------------

@dataclass
class SyscallRecord:
    seq: int
    category: str  # "process", "ipc", "signal", "file"
    name: str      # e.g. "fork()"
    detail: str    # arguments / what it was used for
    result: str    # return value

    def line(self) -> str:
        return f"[SYSCALL #{self.seq:03d}] {self.name:<16} {self.detail}  ->  {self.result}"


SYSCALL_LOG: list[SyscallRecord] = []
_listeners: list[Callable[[SyscallRecord], None]] = []
ECHO = False  # set True to print every system call to the terminal as it happens


def add_listener(fn: Callable[[SyscallRecord], None]) -> None:
    _listeners.append(fn)


def clear_log() -> None:
    SYSCALL_LOG.clear()


def _log(category: str, name: str, detail: str, result: object) -> None:
    rec = SyscallRecord(len(SYSCALL_LOG) + 1, category, name, detail, str(result))
    SYSCALL_LOG.append(rec)
    if ECHO and sys.stdout is not None:
        print(rec.line(), flush=True)
    for fn in _listeners:
        fn(rec)


def log_summary() -> dict[str, int]:
    """Number of times each system call was made, e.g. {'fork()': 5, ...}."""
    counts: dict[str, int] = {}
    for rec in SYSCALL_LOG:
        counts[rec.name] = counts.get(rec.name, 0) + 1
    return counts


# ---------------------------------------------------------------------------
# Wrappers: each function performs exactly ONE real system call and logs it
# ---------------------------------------------------------------------------

def sys_getpid() -> int:
    # >>>>>>>>>> SYSTEM CALL: getpid() <<<<<<<<<<
    pid = os.getpid()
    _log("process", "getpid()", "ID of this (scheduler) process", pid)
    return pid


def sys_getppid() -> int:
    # >>>>>>>>>> SYSTEM CALL: getppid() <<<<<<<<<<
    ppid = os.getppid()
    _log("process", "getppid()", "ID of the parent process", ppid)
    return ppid


def sys_pipe(purpose: str) -> tuple[int, int]:
    # >>>>>>>>>> SYSTEM CALL: pipe() <<<<<<<<<<
    r, w = os.pipe()
    _log("ipc", "pipe()", purpose, f"read_fd={r}, write_fd={w}")
    return r, w


def sys_fork(label: str) -> int:
    # >>>>>>>>>> SYSTEM CALL: fork() <<<<<<<<<<
    pid = os.fork()
    if pid != 0:  # only the parent logs; the child has its own copy of memory
        _log("process", "fork()", f"create child for {label}", f"child pid={pid}")
    return pid


def sys_kill(pid: int, sig: int, label: str) -> None:
    import signal
    name = {signal.SIGSTOP: "SIGSTOP", signal.SIGCONT: "SIGCONT"}.get(sig, str(sig))
    # >>>>>>>>>> SYSTEM CALL: kill() <<<<<<<<<<
    os.kill(pid, sig)
    action = "pre-empt (stop)" if name == "SIGSTOP" else "dispatch (resume)"
    _log("signal", f"kill({name})", f"{action} {label} pid={pid}", 0)


def sys_waitpid(pid: int, options: int, label: str) -> int:
    # >>>>>>>>>> SYSTEM CALL: waitpid() <<<<<<<<<<
    _, status = os.waitpid(pid, options)
    if os.WIFSTOPPED(status):
        result = "child stopped"
    elif os.WIFEXITED(status):
        result = f"child exited, status={os.WEXITSTATUS(status)}"
    else:
        result = f"status={status}"
    _log("process", "waitpid()", f"{label} pid={pid}", result)
    return status


def sys_open(path: str, flags: int, mode: int = 0o644) -> int:
    # >>>>>>>>>> SYSTEM CALL: open() <<<<<<<<<<
    fd = os.open(path, flags | getattr(os, "O_BINARY", 0), mode)
    how = "read" if (flags & (os.O_WRONLY | os.O_RDWR)) == 0 else "write"
    _log("file", "open()", f"{os.path.basename(path)} for {how}", f"fd={fd}")
    return fd


def sys_read(fd: int, size: int, what: str, log: bool = True) -> bytes:
    # >>>>>>>>>> SYSTEM CALL: read() <<<<<<<<<<
    data = os.read(fd, size)
    if log:
        _log("ipc" if what.startswith("pipe") else "file", "read()", f"fd={fd} {what}", f"{len(data)} bytes")
    return data


def sys_write(fd: int, data: bytes, what: str, log: bool = True) -> int:
    # >>>>>>>>>> SYSTEM CALL: write() <<<<<<<<<<
    n = os.write(fd, data)
    if log:
        _log("ipc" if what.startswith("pipe") else "file", "write()", f"fd={fd} {what}", f"{n} bytes")
    return n


def sys_close(fd: int, what: str) -> None:
    # >>>>>>>>>> SYSTEM CALL: close() <<<<<<<<<<
    os.close(fd)
    _log("ipc" if what.startswith("pipe") else "file", "close()", f"fd={fd} {what}", 0)


# ---------------------------------------------------------------------------
# File I/O built on open/read/write/close (used by report_io.py)
# ---------------------------------------------------------------------------

def read_file(path: str) -> bytes:
    """Reads a whole file using the open(), read() and close() system calls."""
    fd = sys_open(path, os.O_RDONLY)
    chunks = []
    try:
        while True:
            chunk = sys_read(fd, 4096, os.path.basename(path))
            if not chunk:  # read() returns 0 bytes at end of file
                break
            chunks.append(chunk)
    finally:
        sys_close(fd, os.path.basename(path))
    return b"".join(chunks)


def write_file(path: str, data: bytes) -> None:
    """Writes a whole file using the open(), write() and close() system calls."""
    fd = sys_open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    try:
        view = memoryview(data)
        while view:  # write() may write fewer bytes than asked, so loop
            n = sys_write(fd, bytes(view[:65536]), os.path.basename(path))
            view = view[n:]
    finally:
        sys_close(fd, os.path.basename(path))


# ---------------------------------------------------------------------------
# Child process (the "real" process that receives CPU time slices)
# ---------------------------------------------------------------------------

def _read_line(fd: int) -> str:
    buf = b""
    while not buf.endswith(b"\n"):
        chunk = os.read(fd, 1)  # system call read(), done by the child
        if not chunk:
            break
        buf += chunk
    return buf.decode().strip()


def _child_main(rfd: int, wfd: int, time_unit: float) -> None:
    """Runs inside the child. Waits for a time slice on its pipe, burns CPU
    for that many time units, reports back, and exits when told to."""
    my_pid = os.getpid()      # system call getpid() (in the child)
    parent = os.getppid()     # system call getppid() (in the child)
    total = 0
    while True:
        msg = _read_line(rfd)  # blocks here until the dispatcher sends a slice
        units = int(msg or "0")
        if units == 0:
            break
        end = time.perf_counter() + units * time_unit
        while time.perf_counter() < end:  # real CPU work (busy loop)
            pass
        total += units
        os.write(wfd, f"ACK {my_pid} {units} {total}\n".encode())  # system call write()
    os.write(wfd, f"EXIT {my_pid} {parent} {total}\n".encode())


# ---------------------------------------------------------------------------
# Execute a schedule (Gantt chart) on real OS processes
# ---------------------------------------------------------------------------

@dataclass
class _Child:
    label: str
    os_pid: int
    to_child: int        # write end of parent -> child pipe
    from_child: int      # read end of child -> parent pipe
    popen: subprocess.Popen | None = None
    units: int = 0
    slices: int = 0


@dataclass
class OSRunResult:
    mode: str
    parent_pid: int
    children: dict[str, int] = field(default_factory=dict)     # simulated PID -> real OS pid
    units_run: dict[str, int] = field(default_factory=dict)    # CPU units each child reported
    slices: dict[str, int] = field(default_factory=dict)       # how many times each was dispatched
    exit_status: dict[str, int] = field(default_factory=dict)
    child_parent: dict[str, int] = field(default_factory=dict) # getppid() seen by each child
    seconds: float = 0.0
    syscall_counts: dict[str, int] = field(default_factory=dict)


def _create_child(label: str, time_unit: float, use_fork: bool) -> _Child:
    if use_fork:
        p2c_r, p2c_w = sys_pipe(f"dispatcher -> {label}")
        c2p_r, c2p_w = sys_pipe(f"{label} -> dispatcher")
        pid = sys_fork(label)
        if pid == 0:
            # ---------------- CHILD PROCESS ----------------
            os.close(p2c_w)
            os.close(c2p_r)
            code = 0
            try:
                _child_main(p2c_r, c2p_w, time_unit)
            except BaseException:
                code = 1
            # >>>>>>>>>> SYSTEM CALL: _exit() <<<<<<<<<<
            os._exit(code)  # leave at once, without running the parent's cleanup code
        # ---------------- PARENT PROCESS ----------------
        sys_close(p2c_r, f"pipe read end (child's copy) of {label}")
        sys_close(c2p_w, f"pipe write end (child's copy) of {label}")
        child = _Child(label, pid, p2c_w, c2p_r)
        if HAS_SIGNALS:
            import signal
            # New process starts in the READY state: stop it until it is dispatched.
            sys_kill(pid, signal.SIGSTOP, label)
            sys_waitpid(pid, os.WUNTRACED, f"confirm {label} is stopped")
        return child

    # Windows (no fork): CreateProcess via subprocess, then talk over its pipes.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    # >>>>>>>>>> SYSTEM CALL: CreateProcess() (Windows equivalent of fork + exec) <<<<<<<<<<
    proc = subprocess.Popen(
        [sys.executable, os.path.abspath(__file__), "--worker", str(time_unit)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=flags,
    )
    _log("process", "CreateProcess()", f"create child for {label} (fork() is not available)", f"child pid={proc.pid}")
    _log("ipc", "pipe()", f"stdin/stdout pipes of {label}",
         f"write_fd={proc.stdin.fileno()}, read_fd={proc.stdout.fileno()}")
    return _Child(label, proc.pid, proc.stdin.fileno(), proc.stdout.fileno(), popen=proc)


def _dispatch(child: _Child, units: int) -> None:
    if child.popen is None and HAS_SIGNALS:
        import signal
        sys_kill(child.os_pid, signal.SIGCONT, child.label)
    sys_write(child.to_child, f"{units}\n".encode(), f"pipe: give {child.label} {units} time unit(s)")
    reply = _read_reply(child)
    if child.popen is None and HAS_SIGNALS:
        import signal
        sys_kill(child.os_pid, signal.SIGSTOP, child.label)
        sys_waitpid(child.os_pid, os.WUNTRACED, f"context switch: {child.label} stopped")
    parts = reply.split()
    if len(parts) != 4 or parts[0] != "ACK":
        raise RuntimeError(f"Unexpected reply from {child.label}: {reply!r}")
    child.units = int(parts[3])
    child.slices += 1


def _read_reply(child: _Child) -> str:
    buf = b""
    while not buf.endswith(b"\n"):
        chunk = sys_read(child.from_child, 128, f"pipe: reply from {child.label}", log=not buf)
        if not chunk:
            raise RuntimeError(f"{child.label} closed its pipe unexpectedly")
        buf += chunk
    return buf.decode().strip()


def _finish_child(child: _Child, result: OSRunResult) -> None:
    if child.popen is None and HAS_SIGNALS:
        import signal
        sys_kill(child.os_pid, signal.SIGCONT, child.label)
    sys_write(child.to_child, b"0\n", f"pipe: tell {child.label} to exit")
    reply = _read_reply(child).split()
    if len(reply) == 4 and reply[0] == "EXIT":
        result.child_parent[child.label] = int(reply[2])
        child.units = int(reply[3])
    if child.popen is None:
        sys_close(child.to_child, f"pipe write end of {child.label}")
        sys_close(child.from_child, f"pipe read end of {child.label}")
        status = sys_waitpid(child.os_pid, 0, f"collect exit status of {child.label}")
        code = os.WEXITSTATUS(status) if os.WIFEXITED(status) else -1
    else:
        child.popen.stdin.close()
        _log("ipc", "close()", f"pipe write end of {child.label}", 0)
        # >>>>>>>>>> SYSTEM CALL: WaitForSingleObject() (Windows equivalent of waitpid) <<<<<<<<<<
        code = child.popen.wait()
        child.popen.stdout.close()
        _log("process", "WaitForSingleObject()", f"collect exit status of {child.label} pid={child.os_pid}",
             f"child exited, status={code}")
    result.exit_status[child.label] = code
    result.units_run[child.label] = child.units
    result.slices[child.label] = child.slices


def run_schedule_on_os(gantt: Iterable[tuple[str, int, int]], time_unit: float = 0.01,
                       force_spawn: bool = False) -> OSRunResult:
    """Executes a Gantt chart on real processes.

    Each simulated process becomes a real child process the first time it is
    scheduled. For every Gantt slice the dispatcher resumes that child, sends
    it the slice length over a pipe, waits for it to finish the slice, and
    stops it again (a real context switch). When the schedule ends, each child
    is told to exit and its exit status is collected with waitpid().
    """
    use_fork = IS_POSIX and not force_spawn
    result = OSRunResult(mode="fork()" if use_fork else "CreateProcess()", parent_pid=sys_getpid())
    sys_getppid()
    children: dict[str, _Child] = {}
    start = time.perf_counter()
    try:
        for pid, t0, t1 in gantt:
            if pid == "IDLE":
                time.sleep((t1 - t0) * time_unit)  # CPU idle: nobody is dispatched
                continue
            if pid not in children:
                children[pid] = _create_child(pid, time_unit, use_fork)
                result.children[pid] = children[pid].os_pid
            _dispatch(children[pid], t1 - t0)
        for child in children.values():
            _finish_child(child, result)
    except BaseException:
        _kill_all(children)
        raise
    result.seconds = time.perf_counter() - start
    result.syscall_counts = log_summary()
    return result


def _kill_all(children: dict[str, _Child]) -> None:
    for child in children.values():
        try:
            if child.popen is not None:
                child.popen.kill()
                child.popen.wait()
            else:
                import signal
                os.kill(child.os_pid, signal.SIGKILL)
                os.waitpid(child.os_pid, 0)
        except OSError:
            pass


def format_os_run(result: OSRunResult, processes: Iterable) -> str:
    lines = [
        f"Executed on real OS processes using {result.mode}",
        f"Scheduler (parent) pid = {result.parent_pid}",
        "",
        f"{'Process':<8} {'OS pid':>8} {'Parent':>8} {'Burst':>6} {'CPU units run':>14} {'Dispatches':>11} {'Exit':>5}",
    ]
    for p in processes:
        lines.append(
            f"{p.pid:<8} {result.children.get(p.pid, '-'):>8} {result.child_parent.get(p.pid, '-'):>8} "
            f"{p.burst:>6} {result.units_run.get(p.pid, 0):>14} {result.slices.get(p.pid, 0):>11} "
            f"{result.exit_status.get(p.pid, '-'):>5}"
        )
    lines.append("")
    lines.append(f"Wall time: {result.seconds:.2f} s")
    lines.append("System calls made:")
    items = [f"{k} x{v}" for k, v in result.syscall_counts.items()]
    for i in range(0, len(items), 4):
        lines.append("    " + ", ".join(items[i:i + 4]))
    return "\n".join(lines)


if __name__ == "__main__" and len(sys.argv) >= 3 and sys.argv[1] == "--worker":
    # Child process on Windows: stdin (fd 0) and stdout (fd 1) are the pipes.
    _child_main(0, 1, float(sys.argv[2]))
    sys.exit(0)
