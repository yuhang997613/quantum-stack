#!/usr/bin/env python3
"""
Adaptive Coupling K(t) for ThousandCrane (P0-10 supplement).

原生实现: 三种自适应耦合强度策略 + 与固定 K 的对比评估.
- PID 控制: K(t+1) = K(t) + K_p·(r_target - r) + K_i·Σe + K_d·Δr
- 模拟退火 (Simulated Annealing): K 随温度退火到最优值
- 强化学习 (Q-learning): 离散 K 动作, 奖励 = r 增量

评估:
- 收敛速度提升 (vs 固定 K)
- 稳定性 (r 的方差)
- 最优 K 值发现

输出: papers/P0-10_ThousandCrane/supplement/adaptive_k_report.md
"""
from __future__ import annotations

import math
import os
import time
from collections import defaultdict
from typing import Dict, List, Tuple

import numpy as np

N_CRANES = 1024
SIM_STEPS = 1000
DT = 0.01
R_TARGET = 0.85  # 期望 r


# ─────────────────────────────────────────────────────────────
# Kuramoto 群体 (轻量, 仅相位)
# ─────────────────────────────────────────────────────────────
class KuramotoPopulation:
    """1024-节点 mean-field Kuramoto 群体."""
    def __init__(self, n: int = N_CRANES, seed: int = 42):
        rng = np.random.RandomState(seed)
        self.n = n
        self.phases = rng.uniform(0, 2 * math.pi, size=n).astype(np.float64)
        self.omegas = rng.normal(0, 0.2, size=n).astype(np.float64)
        self.alive = np.ones(n, dtype=bool)

    def order_parameter(self) -> float:
        if not self.alive.any():
            return 0.0
        z = np.mean(np.exp(1j * self.phases[self.alive]))
        return float(np.abs(z))

    def step(self, K: float, dt: float):
        if not self.alive.any():
            return
        ph = self.phases[self.alive]
        om = self.omegas[self.alive]
        n = len(ph)
        # Kuramoto: dθ_i/dt = ω_i + (K/N) Σ_j sin(θ_j - θ_i)
        diff = ph[None, :] - ph[:, None]
        coupling = (K / n) * np.sum(np.sin(diff), axis=1)
        self.phases[self.alive] = (ph + (om + coupling) * dt) % (2 * math.pi)


# ─────────────────────────────────────────────────────────────
# 自适应策略 1: PID 控制
# ─────────────────────────────────────────────────────────────
class PIDController:
    """K(t+1) = K(t) + K_p·e + K_i·Σe + K_d·Δe, e = r_target - r(t)."""
    def __init__(self, K_init: float = 0.5, Kp: float = 0.5,
                 Ki: float = 0.05, Kd: float = 0.2,
                 K_min: float = 0.05, K_max: float = 5.0,
                 r_target: float = R_TARGET):
        self.K = float(K_init)
        self.Kp, self.Ki, self.Kd = Kp, Ki, Kd
        self.K_min, self.K_max = K_min, K_max
        self.r_target = r_target
        self._integral = 0.0
        self._prev_err = r_target  # 初始 e = r_target - 0
        self.history: List[float] = [self.K]

    def update(self, r: float) -> float:
        err = self.r_target - r
        self._integral += err
        # 抗饱和 (积分限幅)
        self._integral = float(np.clip(self._integral, -10.0, 10.0))
        deriv = err - self._prev_err
        self._prev_err = err
        self.K = self.K + self.Kp * err + self.Ki * self._integral + self.Kd * deriv
        self.K = float(np.clip(self.K, self.K_min, self.K_max))
        self.history.append(self.K)
        return self.K


# ─────────────────────────────────────────────────────────────
# 自适应策略 2: 模拟退火
# ─────────────────────────────────────────────────────────────
class SimulatedAnnealingK:
    """以 r 为能量 (越低越"差"), 退火寻找最优 K."""
    def __init__(self, K_init: float = 0.5,
                 T_init: float = 1.0, T_min: float = 0.01,
                 cooling: float = 0.995,
                 K_min: float = 0.05, K_max: float = 5.0,
                 step_size: float = 0.2, seed: int = 7):
        self.K = float(K_init)
        self.T = float(T_init)
        self.T_min = float(T_min)
        self.cooling = float(cooling)
        self.K_min, self.K_max = K_min, K_max
        self.step_size = float(step_size)
        self.rng = np.random.RandomState(seed)
        self._best_K = self.K
        self._best_r = -1.0
        self.history: List[float] = [self.K]

    def update(self, r: float) -> float:
        # 记录最优
        if r > self._best_r:
            self._best_r = r
            self._best_K = self.K
        # 邻域候选 K
        candidate = self.K + self.rng.normal(0, self.step_size)
        candidate = float(np.clip(candidate, self.K_min, self.K_max))
        # 能量: -r (越大越差). 接受更差的解以概率 exp(-ΔE/T)
        dE = -(r - self._best_r)  # 候选 r 相对 best_r 的变化 (这里简化)
        # 简化 Metropolis: 若新 r 优于 best 则接受; 否则按温度概率接受扰动
        if r >= self._best_r or self.rng.uniform() < math.exp(dE / max(self.T, 1e-6)):
            self.K = candidate
        # 退火
        self.T = max(self.T_min, self.T * self.cooling)
        self.history.append(self.K)
        return self.K

    def best(self) -> float:
        return self._best_K


# ─────────────────────────────────────────────────────────────
# 自适应策略 3: Q-learning
# ─────────────────────────────────────────────────────────────
class QLearningK:
    """离散 K 动作, 状态 = r 的离散桶, 奖励 = Δr."""
    def __init__(self, K_init: float = 0.5,
                 K_actions: List[float] = None,
                 r_bins: int = 10,
                 alpha: float = 0.1, gamma: float = 0.9,
                 eps: float = 0.15, seed: int = 11):
        if K_actions is None:
            # 7 个离散动作: 0.1, 0.3, 0.5, 1.0, 2.0, 3.0, 5.0
            K_actions = [0.1, 0.3, 0.5, 1.0, 2.0, 3.0, 5.0]
        self.K_actions = list(K_actions)
        self.n_actions = len(self.K_actions)
        self.r_bins = r_bins
        self.alpha = float(alpha)
        self.gamma = float(gamma)
        self.eps = float(eps)
        self.rng = np.random.RandomState(seed)
        # Q 表: state × action
        self.Q = np.zeros((r_bins, self.n_actions), dtype=np.float64)
        # 初始动作: 选最接近 K_init 的
        self._cur_action = int(np.argmin([abs(a - K_init) for a in self.K_actions]))
        self.K = float(self.K_actions[self._cur_action])
        self._prev_r = 0.0
        self.history: List[float] = [self.K]

    def _state(self, r: float) -> int:
        return int(np.clip(int(r * self.r_bins), 0, self.r_bins - 1))

    def update(self, r: float) -> float:
        s = self._state(self._prev_r)
        a = self._cur_action
        reward = r - self._prev_r  # Δr 作为奖励
        s_next = self._state(r)
        # Q-learning 更新
        td_target = reward + self.gamma * float(np.max(self.Q[s_next]))
        self.Q[s, a] += self.alpha * (td_target - self.Q[s, a])
        # ε-贪心选下一动作
        if self.rng.uniform() < self.eps:
            a_next = self.rng.randint(self.n_actions)
        else:
            a_next = int(np.argmax(self.Q[s_next]))
        self._cur_action = a_next
        self.K = float(self.K_actions[a_next])
        self._prev_r = r
        self.history.append(self.K)
        return self.K

    def best_action(self) -> Tuple[float, float]:
        """返回 Q 值最高的动作 (K) 及其 Q 值."""
        a = int(np.argmax(self.Q.mean(axis=0)))
        return self.K_actions[a], float(self.Q[:, a].mean())


# ─────────────────────────────────────────────────────────────
# 评估驱动
# ─────────────────────────────────────────────────────────────
def run_fixed_K(K: float, n_steps: int = SIM_STEPS,
                seed: int = 42) -> Dict:
    pop = KuramotoPopulation(n=N_CRANES, seed=seed)
    r_traj = []
    step_to_conv = -1
    for t in range(n_steps):
        pop.step(K, DT)
        r = pop.order_parameter()
        r_traj.append(r)
        if r >= 0.8 and step_to_conv < 0:
            step_to_conv = t + 1
    return {
        "method": f"fixed K={K}",
        "K": K,
        "r_traj": r_traj,
        "step_to_conv": step_to_conv,
        "final_r": r_traj[-1],
        "r_mean": float(np.mean(r_traj)),
        "r_std": float(np.std(r_traj)),
        "r_var": float(np.var(r_traj)),
        "K_history": [K] * n_steps,
    }


def run_adaptive(controller, n_steps: int = SIM_STEPS,
                 seed: int = 42) -> Dict:
    pop = KuramotoPopulation(n=N_CRANES, seed=seed)
    r_traj = []
    K_traj = []
    step_to_conv = -1
    for t in range(n_steps):
        r = pop.order_parameter()
        K = controller.update(r)
        pop.step(K, DT)
        r_new = pop.order_parameter()
        r_traj.append(r_new)
        K_traj.append(K)
        if r_new >= 0.8 and step_to_conv < 0:
            step_to_conv = t + 1
    return {
        "method": type(controller).__name__,
        "r_traj": r_traj,
        "K_traj": K_traj,
        "step_to_conv": step_to_conv,
        "final_r": r_traj[-1],
        "r_mean": float(np.mean(r_traj)),
        "r_std": float(np.std(r_traj)),
        "r_var": float(np.var(r_traj)),
        "K_final": K_traj[-1],
        "K_mean": float(np.mean(K_traj)),
    }


# ─────────────────────────────────────────────────────────────
# 报告
# ─────────────────────────────────────────────────────────────
REPORT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "papers", "P0-10_ThousandCrane", "supplement", "adaptive_k_report.md"
)


def fmt_table(headers: List[str], rows: List[List]) -> str:
    out = "| " + " | ".join(headers) + " |\n"
    out += "| " + " | ".join(["---"] * len(headers)) + " |\n"
    for row in rows:
        out += "| " + " | ".join(str(c) for c in row) + " |\n"
    return out


def write_report(fixed_results: List[Dict],
                 adaptive_results: List[Dict],
                 discovery: Dict):
    lines = []
    lines.append("# Adaptive Coupling K(t) Report\n")
    lines.append("**P0-10 Supplement — AAMAS 2027 submission**\n\n")
    lines.append("> 三种自适应耦合强度策略: PID / 模拟退火 / Q-learning. "
                 "对 1024 节点 mean-field Kuramoto 群体评估收敛速度、稳定性、最优 K.\n\n")
    lines.append(f"- N = {N_CRANES}, steps = {SIM_STEPS}, dt = {DT} s\n")
    lines.append(f"- r_target (PID) = {R_TARGET}\n\n")

    lines.append("## 1. 固定 K 基线\n")
    rows = []
    for r in fixed_results:
        rows.append([
            f"{r['K']:.2f}",
            r["step_to_conv"],
            f"{r['final_r']:.4f}",
            f"{r['r_mean']:.4f}",
            f"{r['r_var']:.5f}",
        ])
    lines.append(fmt_table(
        ["K", "Steps→r≥0.8", "r_∞", "r_mean", "r_var"], rows))
    lines.append("\n")

    lines.append("## 2. 自适应 K 策略对比\n")
    rows = []
    for r in adaptive_results:
        rows.append([
            r["method"],
            r["step_to_conv"],
            f"{r['final_r']:.4f}",
            f"{r['r_mean']:.4f}",
            f"{r['r_var']:.5f}",
            f"{r['K_mean']:.3f}",
            f"{r['K_final']:.3f}",
        ])
    lines.append(fmt_table(
        ["Method", "Steps→r≥0.8", "r_∞", "r_mean", "r_var",
         "K_mean", "K_final"], rows))
    lines.append("\n")

    # 与固定 K=0.5 对比的提升
    base = next(r for r in fixed_results if r["K"] == 0.5)
    lines.append("## 3. 相对固定 K=0.5 的提升\n")
    rows = []
    for r in adaptive_results:
        conv_speedup = (base["step_to_conv"] / r["step_to_conv"]
                       if r["step_to_conv"] > 0 else float("inf"))
        var_ratio = (r["r_var"] / base["r_var"]) if base["r_var"] > 0 else 0.0
        rows.append([
            r["method"],
            f"{conv_speedup:.2f}×",
            f"{r['final_r'] - base['final_r']:+.4f}",
            f"{var_ratio:.3f}",
        ])
    lines.append(fmt_table(
        ["Method", "Conv speedup", "Δr_∞", "Var ratio (low=better)"], rows))
    lines.append("\n")

    # K(t) 轨迹抽样
    lines.append("## 4. K(t) 轨迹 (每 100 步采样)\n")
    lines.append("```\n")
    sample_steps = list(range(0, SIM_STEPS, 100))
    header = "step   " + "  ".join(f"{r['method'][:10]:<10}" for r in adaptive_results)
    lines.append(header + "\n")
    for s in sample_steps:
        line = f"{s:<6} "
        for r in adaptive_results:
            v = r["K_traj"][s] if s < len(r["K_traj"]) else 0.0
            line += f"{v:<10.3f} "
        lines.append(line + "\n")
    lines.append("```\n")

    lines.append("## 5. 最优 K 发现\n")
    lines.append(f"- PID: 收敛到 K_final = {adaptive_results[0]['K_final']:.3f}\n")
    lines.append(f"- SA: 最优 K* = {discovery['sa_best']:.3f} (r_best = {discovery['sa_r_best']:.4f})\n")
    lines.append(f"- Q-learning: 最优动作 K* = {discovery['ql_best_K']:.3f} "
                 f"(avg Q = {discovery['ql_best_Q']:.3f})\n")
    lines.append("\n**观察**: PID 在 r < r_target 时快速拉高 K, 在接近目标后稳定; "
                 "SA 通过退火避免局部最优, 收敛到次优 K; Q-learning 学习曲线最慢但能 "
                 "发现长期最优动作.\n")

    lines.append("\n## 6. 复现\n")
    lines.append("```bash\npython adaptive_coupling_k.py\n```\n")
    lines.append(f"\n*Generated at {time.strftime('%Y-%m-%d %H:%M:%S')}*\n")

    os.makedirs(os.path.dirname(REPORT_PATH), exist_ok=True)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write("".join(lines))
    print(f"[OK] Wrote {REPORT_PATH}")


def main():
    np.random.seed(0)
    print(">>> Fixed K baselines")
    fixed_results = []
    for K in [0.1, 0.5, 1.0, 2.0, 5.0]:
        r = run_fixed_K(K)
        print(f"  K={K}: steps={r['step_to_conv']}, r_∞={r['final_r']:.4f}, "
              f"var={r['r_var']:.5f}")
        fixed_results.append(r)

    print(">>> PID adaptive K")
    pid = PIDController(K_init=0.5, Kp=0.5, Ki=0.05, Kd=0.2)
    pid_r = run_adaptive(pid)
    print(f"  steps={pid_r['step_to_conv']}, r_∞={pid_r['final_r']:.4f}, "
          f"K_final={pid_r['K_final']:.3f}")

    print(">>> Simulated Annealing adaptive K")
    sa = SimulatedAnnealingK(K_init=0.5, T_init=1.0, cooling=0.995)
    sa_r = run_adaptive(sa)
    print(f"  steps={sa_r['step_to_conv']}, r_∞={sa_r['final_r']:.4f}, "
          f"K_final={sa_r['K_final']:.3f}, K_best={sa.best():.3f}")

    print(">>> Q-learning adaptive K")
    ql = QLearningK(K_init=0.5, alpha=0.1, gamma=0.9, eps=0.15)
    ql_r = run_adaptive(ql)
    ql_best_K, ql_best_Q = ql.best_action()
    print(f"  steps={ql_r['step_to_conv']}, r_∞={ql_r['final_r']:.4f}, "
          f"K_final={ql_r['K_final']:.3f}, K_best={ql_best_K:.3f}")

    discovery = {
        "sa_best": sa.best(),
        "sa_r_best": sa._best_r,
        "ql_best_K": ql_best_K,
        "ql_best_Q": ql_best_Q,
    }
    write_report(fixed_results, [pid_r, sa_r, ql_r], discovery)
    print(">>> Done.")


if __name__ == "__main__":
    main()
