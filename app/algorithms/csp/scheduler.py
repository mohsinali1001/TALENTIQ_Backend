"""CSP Interview Scheduler using Backtracking + MRV + Forward Checking."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CandidateInput:
    candidate_id: str
    candidate_name: str
    rank: int
    available_slots: tuple[str, ...]
    rounds: tuple[str, ...]


@dataclass(frozen=True)
class InterviewerInput:
    interviewer_id: str
    name: str
    qualified_rounds: tuple[str, ...]
    available_slots: tuple[str, ...]


@dataclass(frozen=True)
class RoomInput:
    room_id: str
    name: str
    available_slots: tuple[str, ...]


@dataclass(frozen=True)
class DomainVal:
    slot: str
    interviewer_id: str
    room_id: str


def solve_interview_schedule(
    candidates: list[CandidateInput],
    interviewers: list[InterviewerInput],
    rooms: list[RoomInput],
    slot_order: list[str],
) -> dict[str, Any]:
    """Assign (slot, interviewer, room) to every (candidate, round) with 0 conflicts."""
    start_ts = time.perf_counter()
    slot_index = {s: idx for idx, s in enumerate(slot_order)}

    # Variables: (candidate_id, round_name)
    cand_map = {c.candidate_id: c for c in candidates}
    int_map = {i.interviewer_id: i for i in interviewers}
    room_map = {r.room_id: r for r in rooms}

    variables: list[tuple[str, str]] = []
    domains: dict[tuple[str, str], list[DomainVal]] = {}

    for cand in candidates:
        for rnd in cand.rounds:
            var = (cand.candidate_id, rnd)
            variables.append(var)
            vals: list[DomainVal] = []
            for slot in cand.available_slots:
                if slot not in slot_index:
                    continue
                for intr in interviewers:
                    if rnd not in intr.qualified_rounds or slot not in intr.available_slots:
                        continue
                    for rm in rooms:
                        if slot not in rm.available_slots:
                            continue
                        vals.append(DomainVal(slot=slot, interviewer_id=intr.interviewer_id, room_id=rm.room_id))
            # Prefer earlier slots for higher-ranked candidates
            vals.sort(key=lambda v: (slot_index[v.slot], v.interviewer_id, v.room_id))
            domains[var] = vals

    empty_vars = [f"{cand_map[cid].candidate_name} ({rnd})" for (cid, rnd), d in domains.items() if not d]
    if empty_vars:
        elapsed = round((time.perf_counter() - start_ts) * 1000, 3)
        return {
            "status": "unsatisfiable",
            "conflicts": 0,
            "scheduled_count": 0,
            "total_required": len(variables),
            "assignments": [],
            "solve_ms": elapsed,
            "reason": f"No valid (slot, interviewer, room) domain for: {', '.join(empty_vars)}.",
        }

    assignment: dict[tuple[str, str], DomainVal] = {}
    backtracks = 0

    def is_consistent(var: tuple[str, str], val: DomainVal) -> bool:
        cid, _rnd = var
        for other_var, other_val in assignment.items():
            if other_val.slot != val.slot:
                continue
            if other_val.interviewer_id == val.interviewer_id:
                return False
            if other_val.room_id == val.room_id:
                return False
            if other_var[0] == cid:
                return False
        return True

    def select_mrv_variable(cur_domains: dict[tuple[str, str], list[DomainVal]]) -> tuple[str, str]:
        unassigned = [v for v in variables if v not in assignment]
        return min(unassigned, key=lambda v: (len(cur_domains[v]), cand_map[v[0]].rank, v[0], v[1]))

    def forward_check(
        var: tuple[str, str],
        val: DomainVal,
        cur_domains: dict[tuple[str, str], list[DomainVal]],
    ) -> dict[tuple[str, str], list[DomainVal]] | None:
        cid, _rnd = var
        new_domains: dict[tuple[str, str], list[DomainVal]] = {}
        for other in variables:
            if other in assignment or other == var:
                continue
            pruned = [
                dv
                for dv in cur_domains[other]
                if not (
                    dv.slot == val.slot
                    and (
                        dv.interviewer_id == val.interviewer_id
                        or dv.room_id == val.room_id
                        or other[0] == cid
                    )
                )
            ]
            if not pruned:
                return None
            new_domains[other] = pruned
        return new_domains

    def backtrack(cur_domains: dict[tuple[str, str], list[DomainVal]]) -> bool:
        nonlocal backtracks
        if len(assignment) == len(variables):
            return True

        var = select_mrv_variable(cur_domains)
        for val in cur_domains[var]:
            if not is_consistent(var, val):
                continue
            assignment[var] = val
            next_domains = forward_check(var, val, cur_domains)
            if next_domains is not None and backtrack(next_domains):
                return True
            del assignment[var]
            backtracks += 1
        return False

    solved = backtrack(domains)
    elapsed = round((time.perf_counter() - start_ts) * 1000, 3)

    if not solved:
        return {
            "status": "unsatisfiable",
            "conflicts": 0,
            "scheduled_count": 0,
            "total_required": len(variables),
            "assignments": [],
            "backtracks": backtracks,
            "solve_ms": elapsed,
            "reason": "Constraints are too tight to schedule all candidates without conflict.",
        }

    results = []
    for (cid, rnd), val in sorted(assignment.items(), key=lambda item: (slot_index[item[1].slot], cand_map[item[0][0]].rank)):
        results.append(
            {
                "candidate_id": cid,
                "candidate_name": cand_map[cid].candidate_name,
                "rank": cand_map[cid].rank,
                "round": rnd,
                "slot": val.slot,
                "interviewer_id": val.interviewer_id,
                "interviewer_name": int_map[val.interviewer_id].name,
                "room_id": val.room_id,
                "room_name": room_map[val.room_id].name,
            }
        )

    return {
        "status": "solved",
        "conflicts": 0,
        "scheduled_count": len(results),
        "total_required": len(variables),
        "assignments": results,
        "backtracks": backtracks,
        "solve_ms": elapsed,
    }
