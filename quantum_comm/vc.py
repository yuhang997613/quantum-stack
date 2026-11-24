"""quantum_comm.vc — QuantumVersionControl (formal quantum domain)

Git-for-quantum-states on top of quantum_base:

    commit    persist an IMMUTABLE deep copy of the current worktree state
              (self.state) as a commit; commit_id is a deterministic content
              hash over {message, author, branch, parent, state}.
    branch    create a new branch pointer at the current branch tip (git-like).
    checkout  switch branch AND truly restore the worktree state to the deep
              copy captured by the branch's tip commit (uncommitted changes are
              discarded -> contract: commit, mutate, checkout restores).
    merge     superposition merge: the merged state is the renormalized sum of
              the current branch tip state and the source branch tip state
                |psi_m> = ( |psi_target> + |psi_source> ) / || ... ||
              then recorded as a merge commit on the current branch.
    log       history of the CURRENT branch only (per-branch filtering; fixes
              the old global-list bug).
    push      appends pending local commits to the remote commit list.

Bridge compatibility: repo_name / branches (name -> tip commit id) /
current_branch / commits / remote_commits attributes and the commit, branch,
checkout, merge, log, push methods above.
"""
from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np

from quantum_base import StateVector

from quantum_comm._helpers import canonical_json, state_bytes

__all__ = ["QuantumVersionControl"]


class QuantumVersionControl:
    """Version control over real quantum states."""

    def __init__(self, repo_name: str = "quantum_repo", n_qubits: int = 4,
                 rng: Optional[np.random.Generator] = None):
        self.repo_name = repo_name
        self.n_qubits = int(n_qubits)
        if self.n_qubits < 1:
            raise ValueError("n_qubits must be >= 1")
        self.state = StateVector(self.n_qubits, rng=rng)   # mutable worktree
        self.branches: Dict[str, Optional[str]] = {"main": None}   # name -> tip commit id
        self.current_branch = "main"
        self.commits: List[Dict[str, Any]] = []
        self.remote_commits: List[Dict[str, Any]] = []
        self.commit_counter = 0

    # ------------------------------------------------------------------ 提交
    def commit(self, message: str, author: str = "quantum_user") -> str:
        """Persist a deep copy of the current state as an immutable commit.

        commit_id is a deterministic content hash: identical content (message,
        author, branch, parent, state) yields the identical commit_id.
        """
        branch = self.current_branch
        parent = self.branches.get(branch)
        state_copy = self.state.copy()
        payload = {
            "message": message,
            "author": author,
            "branch": branch,
            "parent": parent,
            "state": state_bytes(state_copy.amplitudes).hex(),
        }
        commit_id = hashlib.sha256(
            canonical_json(payload).encode("utf-8")).hexdigest()[:16]
        commit = {
            "commit_id": commit_id,
            "message": message,
            "author": author,
            "timestamp": datetime.now().isoformat(),
            "branch": branch,
            "parent": parent,
            "state": state_copy,                # immutable snapshot
            "state_hash": hashlib.sha256(
                state_bytes(state_copy.amplitudes)).hexdigest()[:16],
        }
        self.commits.append(commit)
        self.branches[branch] = commit_id
        self.commit_counter += 1
        return commit_id

    # ------------------------------------------------------------------ 分支
    def branch(self, new_branch_name: str) -> str:
        """Create a branch pointer at the current branch tip (git-like)."""
        if new_branch_name in self.branches:
            raise ValueError(f"分支已存在: {new_branch_name}")
        self.branches[new_branch_name] = self.branches.get(self.current_branch)
        return new_branch_name

    def checkout(self, branch_name: str) -> "QuantumVersionControl":
        """Switch branch and restore the worktree state to its tip commit's
        snapshot (deep copy).  Branches with no commit reset to |0...0>."""
        if branch_name not in self.branches:
            raise ValueError(f"分支不存在: {branch_name}")
        self.current_branch = branch_name
        tip = self.branches[branch_name]
        if tip is not None:
            commit = self._find_commit(tip)
            self.state = commit["state"].copy()     # true restore
        else:
            self.state = StateVector(self.n_qubits)
        return self

    def _find_commit(self, commit_id: str) -> Dict[str, Any]:
        for c in reversed(self.commits):
            if c["commit_id"] == commit_id:
                return c
        raise ValueError(f"提交不存在: {commit_id}")

    # ------------------------------------------------------------------ 合并
    def merge(self, source_branch: str) -> str:
        """Superposition merge of the source branch tip state into the current
        branch:  |psi_m> = normalize(|psi_target> + |psi_source>).

        Source/target states are the deep copies stored in the branch tip
        commits (or |0...0> for branches without commits).  Records a merge
        commit on the current branch and returns its commit_id.
        """
        if source_branch not in self.branches:
            raise ValueError(f"分支不存在: {source_branch}")
        if source_branch == self.current_branch:
            raise ValueError("不能合并分支到自身")
        target_state = self._branch_state(self.current_branch)
        source_state = self._branch_state(source_branch)
        merged_amps = (target_state.amplitudes + source_state.amplitudes)
        norm = float(np.linalg.norm(merged_amps))
        if norm <= 1e-12:
            raise ValueError("两支态叠加为零, 无法归一化")
        merged_amps = merged_amps / norm
        self.state = StateVector(self.n_qubits, amplitudes=merged_amps)
        msg = f"Merge branch '{source_branch}' into {self.current_branch}"
        return self.commit(message=msg, author="quantum_merge")

    def _branch_state(self, branch_name: str) -> StateVector:
        tip = self.branches.get(branch_name)
        if tip is not None:
            return self._find_commit(tip)["state"].copy()
        return StateVector(self.n_qubits)

    # ------------------------------------------------------------------ 其他
    def log(self, n: int = 10) -> List[Dict]:
        """History of the CURRENT branch only (last n commits)."""
        branch_commits = [c for c in self.commits
                          if c["branch"] == self.current_branch]
        recent = branch_commits[-max(0, int(n)):]
        out = []
        for c in recent:
            entry = dict(c)
            entry.pop("state", None)             # keep dicts light
            out.append(entry)
        return out

    def push(self) -> int:
        """Push pending local commits to the remote list; returns count."""
        n_pending = len(self.commits) - len(self.remote_commits)
        if n_pending > 0:
            for c in self.commits[len(self.remote_commits):]:
                entry = dict(c)
                entry.pop("state", None)
                self.remote_commits.append(entry)
        return n_pending
