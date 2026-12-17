from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Iterable


@dataclass
class Process:
    pid: str
    arrival: int
    burst: int


def _normalize(processes: Iterable[Process]) -> list[Process]:
    items = list(processes)
    if not items:
        raise ValueError("Process list must not be empty")
    if any(p.arrival < 0 or p.burst < 0 for p in items):
        raise ValueError("Arrival and burst values must be non-negative")
    if len({p.pid for p in items}) != len(items):
        raise ValueError("Process IDs must be unique")
    return items


def _finish(processes: list[Process], gantt: list[tuple[str, int, int]],
            first_start: dict[str, int], completion: dict[str, int]) -> dict:
    n = len(processes)
    waiting_sum = 0
    turnaround_sum = 0
    for p in processes:
        turnaround = completion[p.pid] - p.arrival
        waiting_sum += turnaround - p.burst
        turnaround_sum += turnaround

    switches = 0
    for i in range(1, len(gantt)):
        if gantt[i][0] != gantt[i - 1][0] and gantt[i][0] != "IDLE" and gantt[i - 1][0] != "IDLE":
            switches += 1

    return {
        "gantt": gantt,
        "first_start": first_start,
        "completion": completion,
        "avg_waiting": waiting_sum / n,
        "avg_turnaround": turnaround_sum / n,
        "switches": switches,
    }


def _append_gantt(gantt: list[tuple[str, int, int]], pid: str,
                  start: int, end: int) -> None:
    if end <= start:
        return
    if gantt and gantt[-1][0] == pid and gantt[-1][2] == start:
        gantt[-1] = (pid, gantt[-1][1], end)
    else:
        gantt.append((pid, start, end))


def simulate_fcfs(processes: Iterable[Process]) -> dict:
    ps = sorted(_normalize(processes), key=lambda p: (p.arrival, p.pid))
    gantt: list[tuple[str, int, int]] = []
    first_start: dict[str, int] = {}
    completion: dict[str, int] = {}
    t = 0

    for p in ps:
        if t < p.arrival:
            _append_gantt(gantt, "IDLE", t, p.arrival)
            t = p.arrival
        first_start[p.pid] = t
        t += p.burst
        completion[p.pid] = t
        _append_gantt(gantt, p.pid, first_start[p.pid], t)

    return _finish(ps, gantt, first_start, completion)


def simulate_rr(processes: Iterable[Process], quantum: int = 2) -> dict:
    ps = _normalize(processes)
    if quantum <= 0:
        raise ValueError("Quantum must be positive")

    rem = {p.pid: p.burst for p in ps}
    arrival = {p.pid: p.arrival for p in ps}
    first_start: dict[str, int] = {}
    completion: dict[str, int] = {}
    gantt: list[tuple[str, int, int]] = []
    ready: deque[str] = deque()
    arrivals = sorted(ps, key=lambda p: (p.arrival, p.pid))
    next_arrival = 0
    t = 0

    while len(completion) < len(ps):
        while next_arrival < len(arrivals) and arrivals[next_arrival].arrival <= t:
            ready.append(arrivals[next_arrival].pid)
            next_arrival += 1

        if not ready:
            if next_arrival < len(arrivals):
                idle_start = t
                t = arrivals[next_arrival].arrival
                _append_gantt(gantt, "IDLE", idle_start, t)
            continue

        pid = ready.popleft()
        if pid not in first_start:
            first_start[pid] = t

        run = min(quantum, rem[pid])
        for _ in range(run):
            rem[pid] -= 1
            t += 1
            while next_arrival < len(arrivals) and arrivals[next_arrival].arrival <= t:
                ready.append(arrivals[next_arrival].pid)
                next_arrival += 1
        _append_gantt(gantt, pid, t - run, t)

        if rem[pid] == 0:
            completion[pid] = t
        else:
            ready.append(pid)

    return _finish(ps, gantt, first_start, completion)


def simulate_srtf(processes: Iterable[Process]) -> dict:
    ps = _normalize(processes)
    rem = {p.pid: p.burst for p in ps}
    first_start: dict[str, int] = {}
    completion: dict[str, int] = {}
    gantt: list[tuple[str, int, int]] = []
    t = 0
    done = 0

    while done < len(ps):
        available = [p for p in ps if p.arrival <= t and rem[p.pid] > 0]
        if not available:
            next_arrival = min(p.arrival for p in ps if rem[p.pid] > 0)
            _append_gantt(gantt, "IDLE", t, next_arrival)
            t = next_arrival
            continue

        p = min(available, key=lambda item: (rem[item.pid], item.arrival, item.pid))
        if p.pid not in first_start:
            first_start[p.pid] = t

        rem[p.pid] -= 1
        t += 1
        _append_gantt(gantt, p.pid, t - 1, t)

        if rem[p.pid] == 0:
            completion[p.pid] = t
            done += 1

    return _finish(ps, gantt, first_start, completion)


def simulate_mlfq(processes: Iterable[Process], quantums: tuple[int, ...] = (2, 4),
                 aging_interval: int | None = None) -> dict:
    ps = _normalize(processes)
    if not quantums or any(q <= 0 for q in quantums):
        raise ValueError("Quantums must be a non-empty tuple of positive integers")
    if aging_interval is not None and aging_interval <= 0:
        raise ValueError("Aging interval must be positive")

    rem = {p.pid: p.burst for p in ps}
    arrival = {p.pid: p.arrival for p in ps}
    first_start: dict[str, int] = {}
    completion: dict[str, int] = {}
    gantt: list[tuple[str, int, int]] = []

    level_count = len(quantums) + 1
    queues: list[deque[str]] = [deque() for _ in range(level_count)]
    used = {p.pid: 0 for p in ps}
    level = {p.pid: 0 for p in ps}
    waiting_since: dict[str, int] = {}
    arrivals = sorted(ps, key=lambda p: (p.arrival, p.pid))
    next_arrival = 0
    current: str | None = None
    t = 0

    while len(completion) < len(ps):
        while next_arrival < len(arrivals) and arrivals[next_arrival].arrival <= t:
            pid = arrivals[next_arrival].pid
            queues[0].append(pid)
            waiting_since[pid] = t
            next_arrival += 1

        if aging_interval is not None:
            for pid in list(waiting_since):
                if pid in rem and rem[pid] > 0:
                    if pid == current:
                        continue
                    waited = t - waiting_since[pid]
                    if waited >= aging_interval and level[pid] > 0:
                        queues[level[pid]].remove(pid)
                        level[pid] = 0
                        queues[0].append(pid)
                        waiting_since[pid] = t

        if current is not None:
            if rem[current] == 0:
                current = None
            else:
                current_level = level[current]
                if queues and queues[0] and current_level > 0:
                    queues[current_level].append(current)
                    current = None

        if current is None:
            current_level = next((i for i, queue in enumerate(queues) if queue), None)
            if current_level is not None:
                current = queues[current_level].popleft()
                waiting_since.pop(current, None)

        if current is None:
            idle_start = t
            if next_arrival < len(arrivals):
                t = max(t, arrivals[next_arrival].arrival)
            else:
                break
            _append_gantt(gantt, "IDLE", idle_start, t)
            continue

        if current not in first_start:
            first_start[current] = t

        rem[current] -= 1
        used[current] += 1
        t += 1
        _append_gantt(gantt, current, t - 1, t)

        if rem[current] == 0:
            completion[current] = t
            waiting_since.pop(current, None)
            current = None
            continue

        current_level = level[current]
        quantum_limit = quantums[current_level] if current_level < len(quantums) else None
        if quantum_limit is not None and used[current] >= quantum_limit:
            queues[current_level].remove(current) if current in queues[current_level] else None
            if current_level + 1 < level_count:
                level[current] = current_level + 1
            used[current] = 0
            queues[level[current]].append(current)
            waiting_since[current] = t
            current = None

    return _finish(ps, gantt, first_start, completion)
