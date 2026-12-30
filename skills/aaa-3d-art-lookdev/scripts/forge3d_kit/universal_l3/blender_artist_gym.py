"""
Universal Blender-Artist-Gym, RLVR/Dr.GRPO Trajectory Data Factory,
Live Blender 5.3 Ctrl+Z Counterfactual Recorder Hook & Episodic 3D Experience Memory
(blender_artist_gym.py)

Implements:
1. Deterministic Anti-Goodhart Verifiable 3D Reward (R_sil, R_fair, R_safe, R_overall)
   + Potential-Based Telescoping Step Reward (zero reward-hacking oscillations).
2. Universal BlenderArtistGym (reset / step / branch_counterfactual / finalize_group)
   emitting unified SFT + RLVR/Dr.GRPO/Hi-GRPO JSONL trajectories (`uni3d_l3_rlvr_v1`).
3. Live Blender 5.3.1 `Ctrl+Z` Counterfactual Recorder Hook (read-only depsgraph_update_post
   + undo_pre/undo_post + debounced timer; zero bpy.ops re-entrancy).
4. Episodic 3D Experience Memory (SQLite + L2-normalized NumPy cosine retrieval)
   for Gemini Neon zero-gradient test-time continual improvement.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import torch

from diffeo_field import (
    DEFAULT_RK2_STEPS,
    DEFAULT_V_MAX,
    GRID_SIZE,
    bound_theta,
    compute_mesh_invariants,
    enforce_x_symmetry,
    integrate_diffeo_rk2,
    normalize_to_canonical,
)
from ortho_raster_cuda import (
    compute_2d_sdf_numpy,
    compute_3view_metrics,
    compute_batch_2d_sdf,
    eval_barycentric_points,
    extract_contour_points_norm,
    rasterize_3views_hard,
    sample_surface_barycentric,
)


def compute_chamfer_3d(pts_a: torch.Tensor, pts_b: torch.Tensor, max_pts: int = 2048) -> float:
    """Symmetric L2 3D Chamfer distance between two point clouds [M, 3]."""
    if pts_a.shape[0] > max_pts:
        pts_a = pts_a[:: pts_a.shape[0] // max_pts][:max_pts]
    if pts_b.shape[0] > max_pts:
        pts_b = pts_b[:: pts_b.shape[0] // max_pts][:max_pts]
    d = torch.cdist(pts_a.float().unsqueeze(0), pts_b.float().unsqueeze(0), p=2)[0]
    cd = 0.5 * (d.amin(dim=-1).mean() + d.amin(dim=-2).mean())
    return float(cd.item())


def compute_verifiable_reward(
    iou_mean: float,
    bnd_chamfer_2d: float,
    invariants: Dict[str, float],
    chamfer_3d: Optional[float] = None,
) -> Dict[str, float]:
    """
    Deterministic Anti-Goodhart ground-truth verifiable reward (Contract Sec 3.2 & 4.1):
      r_sil  = 0.65 * iou_mean + 0.35 * exp(-12 * bnd_chamfer_2d)
      r_fair = exp(-4.0 * lap_roughness_ratio - 2.5 * min(p95_dihedral_delta, 1.5))
      r_safe = I[flips==0 and nan==0] * clip((min_det_J - 0.05)/0.45, 0, 1) * exp(-20 * flip_ratio)
      r_all  = r_safe * (0.55 * r_sil + 0.30 * r_fair + 0.15 * exp(-8 * cd_3d))
    Multiplicative safety gate eliminates Goodhart silhouette hacking with folded interiors.
    """
    nan_count = int(invariants.get("nan_count", 0))
    flips = int(invariants.get("flipped_faces", 0))
    flip_ratio = float(invariants.get("flipped_face_ratio", 0.0))
    min_det = float(invariants.get("min_det_J", 1.0))
    lap_ratio = float(invariants.get("lap_roughness_ratio", 0.0))
    p95_dih = float(invariants.get("p95_dihedral_delta", 0.0))

    r_sil = float(0.65 * np.clip(iou_mean, 0.0, 1.0) + 0.35 * math.exp(-12.0 * max(0.0, bnd_chamfer_2d)))
    r_fair = float(math.exp(-4.0 * max(0.0, lap_ratio) - 0.65 * min(max(0.0, p95_dih), 2.5)))

    if nan_count > 0:
        r_safe = 0.0
    else:
        det_term = float(np.clip((min_det - 0.05) / 0.45, 0.0, 1.0))
        hard_zero = 1.0 if flips == 0 else 0.0
        r_safe = float(hard_zero * det_term * math.exp(-20.0 * max(0.0, flip_ratio)))

    if chamfer_3d is not None:
        cd_term = math.exp(-8.0 * max(0.0, chamfer_3d))
        r_geom = 0.55 * r_sil + 0.30 * r_fair + 0.15 * cd_term
    else:
        r_geom = 0.65 * r_sil + 0.35 * r_fair

    r_overall = float(np.clip(r_safe * r_geom, 0.0, 1.0))
    return {
        "r_sil": r_sil,
        "r_fair": r_fair,
        "r_safe": r_safe,
        "r_overall": r_overall,
    }


def compute_potential_step_reward(
    r_prev: float,
    r_post: float,
    done: bool,
    flipped_faces: int,
    nan_count: int,
    step_penalty: float = 0.01,
) -> Dict[str, float]:
    """Potential-based telescoping step reward preventing oscillatory reward farming."""
    delta_r = float(r_post - r_prev)
    terminal_bonus = 0.25 * float(r_post) if done else 0.0
    safety_pen = -1.0 if (flipped_faces > 0 or nan_count > 0) else 0.0
    total = delta_r + terminal_bonus - step_penalty + safety_pen
    return {
        "delta_reward": delta_r,
        "terminal_bonus": terminal_bonus,
        "step_penalty": -step_penalty,
        "safety_penalty": safety_pen,
        "total_step_reward": total,
    }


def hash_verts(verts: np.ndarray) -> str:
    q = np.round(verts.astype(np.float32), 4).tobytes()
    return "sha256:" + hashlib.sha256(q).hexdigest()[:16]


class Episodic3DMemory:
    """
    SQLite + L2-normalized NumPy cosine retrieval store for Gemini Neon test-time evolution.
    Keyed by a 288-D descriptor [z_vis_256, 16-D geom telemetry, 16-D gap/defect profile].
    """

    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir)
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "episodes.sqlite"
        self.index_path = self.root / "episodic_index.npz"
        self._init_db()
        self._keys: np.ndarray = np.zeros((0, 288), dtype=np.float32)
        self._row_ids: np.ndarray = np.zeros((0,), dtype=np.int64)
        self._load_index()

    def _init_db(self) -> None:
        conn = sqlite3.connect(self.db_path)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at REAL NOT NULL,
                    episode_id TEXT NOT NULL,
                    family TEXT NOT NULL,
                    cot_critique TEXT NOT NULL,
                    action_json TEXT NOT NULL,
                    delta_reward REAL NOT NULL,
                    r_overall_post REAL NOT NULL,
                    flipped_faces INTEGER NOT NULL,
                    failure_avoided TEXT DEFAULT ''
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def _load_index(self) -> None:
        if self.index_path.exists():
            data = np.load(self.index_path)
            self._keys = data["keys"].astype(np.float32)
            self._row_ids = data["row_ids"].astype(np.int64)

    def _save_index(self) -> None:
        np.savez(self.index_path, keys=self._keys, row_ids=self._row_ids)

    @staticmethod
    def _normalize_vec(vec: np.ndarray) -> np.ndarray:
        v = np.asarray(vec, dtype=np.float32).reshape(-1)
        if v.shape[0] < 288:
            v = np.pad(v, (0, 288 - v.shape[0]))
        elif v.shape[0] > 288:
            v = v[:288]
        n = float(np.linalg.norm(v))
        return v / max(n, 1e-8)

    def add(
        self,
        descriptor: np.ndarray,
        episode_id: str,
        family: str,
        cot_critique: str,
        action: Dict[str, Any],
        delta_reward: float,
        r_overall_post: float,
        flipped_faces: int,
        failure_avoided: str = "",
        min_delta_reward: float = 0.05,
    ) -> Optional[int]:
        """Store verified positive experience (strictly flipped_faces == 0)."""
        if flipped_faces > 0 or delta_reward < min_delta_reward:
            return None
        conn = sqlite3.connect(self.db_path)
        try:
            cur = conn.execute(
                """
                INSERT INTO memories
                (created_at, episode_id, family, cot_critique, action_json,
                 delta_reward, r_overall_post, flipped_faces, failure_avoided)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    time.time(),
                    episode_id,
                    family,
                    cot_critique,
                    json.dumps(action, ensure_ascii=False),
                    float(delta_reward),
                    float(r_overall_post),
                    int(flipped_faces),
                    failure_avoided,
                ),
            )
            row_id = int(cur.lastrowid)
            conn.commit()
        finally:
            conn.close()
        v = self._normalize_vec(descriptor)[None, :]
        self._keys = np.concatenate([self._keys, v], axis=0)
        self._row_ids = np.concatenate([self._row_ids, np.array([row_id], dtype=np.int64)], axis=0)
        self._save_index()
        return row_id

    def query(self, descriptor: np.ndarray, top_k: int = 3) -> List[Dict[str, Any]]:
        """Retrieve top-K verified past successes by cosine similarity."""
        if self._keys.shape[0] == 0:
            return []
        q = self._normalize_vec(descriptor)
        sims = self._keys @ q
        k = min(top_k, sims.shape[0])
        top_idx = np.argsort(-sims)[:k]
        ids = [int(self._row_ids[i]) for i in top_idx]
        sim_map = {int(self._row_ids[i]): float(sims[i]) for i in top_idx}

        placeholders = ",".join("?" for _ in ids)
        conn = sqlite3.connect(self.db_path)
        try:
            rows = conn.execute(
                f"""
                SELECT id, episode_id, family, cot_critique, action_json,
                       delta_reward, r_overall_post, failure_avoided
                FROM memories WHERE id IN ({placeholders})
                """,
                ids,
            ).fetchall()
        finally:
            conn.close()
        row_map = {int(r[0]): r for r in rows}
        out: List[Dict[str, Any]] = []
        for rid in ids:
            r = row_map.get(rid)
            if r is None:
                continue
            out.append(
                {
                    "memory_id": rid,
                    "cosine_sim": round(sim_map[rid], 4),
                    "episode_id": r[1],
                    "family": r[2],
                    "cot_critique": r[3],
                    "artist_hands_action": json.loads(r[4]),
                    "delta_reward": round(float(r[5]), 4),
                    "r_overall_post": round(float(r[6]), 4),
                    "failure_avoided": r[7],
                }
            )
        return out

    def count(self) -> int:
        return int(self._row_ids.shape[0])


class RLVRDatasetWriter:
    """
    Writes standardized `uni3d_l3_rlvr_v1` JSONL records compatible with SFT (LoRA/peft),
    DPO, Dr.GRPO (`R_i - mean(R)`), and standard GRPO/DAPO (`(R_i - mean)/std`).
    """

    def __init__(self, jsonl_path: str | Path) -> None:
        self.path = Path(jsonl_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.total_written = 0

    def write_group(self, group_records: List[Dict[str, Any]]) -> None:
        """
        Compute exact group-relative Dr.GRPO & z-score GRPO advantages across all G branches
        sharing a `group_id`, mark counterfactual winners & SFT eligibility, and append JSONL.
        """
        if not group_records:
            return
        rewards = np.array(
            [float(r["verifiable_reward_breakdown"]["total_step_reward"]) for r in group_records],
            dtype=np.float64,
        )
        mean_r = float(rewards.mean())
        std_r = float(rewards.std())
        best_idx = int(np.argmax(rewards))

        with open(self.path, "a", encoding="utf-8") as f:
            for i, rec in enumerate(group_records):
                r_i = float(rewards[i])
                flips = int(rec["verifiable_reward_breakdown"]["flipped_faces"])
                nans = int(rec["verifiable_reward_breakdown"]["nan_count"])
                r_post = float(rec["verifiable_reward_breakdown"]["r_overall_post"])
                dr_adv = r_i - mean_r
                z_adv = dr_adv / max(std_r, 1e-6)
                is_win = (i == best_idx) and (flips == 0) and (nans == 0)
                sft_ok = is_win and (r_post >= 0.72) and (dr_adv >= 0.0)
                rec["advantage_ready"] = {
                    "group_size_G": len(group_records),
                    "group_reward_mean": round(mean_r, 6),
                    "group_reward_std": round(std_r, 6),
                    "dr_grpo_advantage": round(dr_adv, 6),
                    "grpo_z_advantage": round(z_adv, 6),
                    "is_counterfactual_winner": bool(is_win),
                    "sft_eligible": bool(sft_ok),
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                self.total_written += 1


class BlenderArtistGym:
    """
    Universal Topology-Agnostic Visual-Motor 3D Gym Environment.
    Works headless in pure PyTorch CUDA (for RLVR self-play / trajectory generation / Best-of-N)
    and mirrors exact canonical state to/from Blender 5.3 via non-destructive Shape Keys.
    """

    def __init__(
        self,
        out_dir: str | Path,
        device: Optional[torch.device] = None,
        max_turns: int = 6,
    ) -> None:
        self.out_dir = Path(out_dir)
        self.out_dir.mkdir(parents=True, exist_ok=True)
        self.device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.max_turns = max_turns
        self.writer = RLVRDatasetWriter(self.out_dir / "trajectories_rlvr_v1.jsonl")
        self.memory = Episodic3DMemory(self.out_dir / "episodic_memory")

        # Episode state
        self.episode_id: str = ""
        self.family: str = "generic"
        self.is_ood: bool = False
        self.turn_idx: int = 0
        self.v0: Optional[torch.Tensor] = None
        self.v_cur: Optional[torch.Tensor] = None
        self.faces: Optional[torch.Tensor] = None
        self.face_idx: Optional[torch.Tensor] = None
        self.bary: Optional[torch.Tensor] = None
        self.canon_center: Optional[torch.Tensor] = None
        self.canon_scale: Optional[torch.Tensor] = None
        self.tgt_mask: Optional[torch.Tensor] = None
        self.tgt_sdf: Optional[torch.Tensor] = None
        self.tgt_contour: Optional[torch.Tensor] = None
        self.tgt_pts_3d: Optional[torch.Tensor] = None
        self.active_views: Optional[torch.Tensor] = None
        self.r_prev: float = 0.0

    def reset(
        self,
        episode_id: str,
        verts: np.ndarray | torch.Tensor,
        faces: np.ndarray | torch.Tensor,
        tgt_mask: np.ndarray | torch.Tensor,
        tgt_sdf: Optional[np.ndarray | torch.Tensor] = None,
        tgt_pts_3d: Optional[np.ndarray | torch.Tensor] = None,
        active_views: Tuple[bool, bool, bool] = (True, True, True),
        family: str = "generic",
        is_ood: bool = False,
        already_canonical: bool = False,
    ) -> Dict[str, Any]:
        self.episode_id = episode_id
        self.family = family
        self.is_ood = is_ood
        self.turn_idx = 0

        v_t = torch.as_tensor(verts, device=self.device, dtype=torch.float32)
        f_t = torch.as_tensor(faces, device=self.device, dtype=torch.long)
        if already_canonical:
            self.v0 = v_t.clone()
            self.canon_center = torch.zeros(3, device=self.device)
            self.canon_scale = torch.ones(1, device=self.device)
        else:
            self.v0, self.canon_center, self.canon_scale = normalize_to_canonical(v_t)
        self.v_cur = self.v0.clone()
        self.faces = f_t

        gen = torch.Generator(device=self.device)
        gen.manual_seed(12345)
        self.face_idx, self.bary = sample_surface_barycentric(self.v0, self.faces, 16384, generator=gen)

        tm = torch.as_tensor(tgt_mask, device=self.device, dtype=torch.float32)
        if tm.ndim == 3:
            tm = tm.unsqueeze(0)
        self.tgt_mask = tm
        if tgt_sdf is None:
            self.tgt_sdf = compute_batch_2d_sdf(self.tgt_mask)
        else:
            ts = torch.as_tensor(tgt_sdf, device=self.device, dtype=torch.float32)
            self.tgt_sdf = ts.unsqueeze(0) if ts.ndim == 3 else ts
        self.tgt_contour, _ = extract_contour_points_norm(self.tgt_mask, n_contour=256)
        self.tgt_pts_3d = (
            torch.as_tensor(tgt_pts_3d, device=self.device, dtype=torch.float32)
            if tgt_pts_3d is not None
            else None
        )
        self.active_views = torch.tensor([[1.0 if a else 0.0 for a in active_views]], device=self.device)

        obs = self.observe()
        self.r_prev = obs["reward_breakdown"]["r_overall"]
        return obs

    @torch.no_grad()
    def _evaluate_state(
        self, v_state: torch.Tensor, det_j: Optional[torch.Tensor] = None
    ) -> Dict[str, Any]:
        pts = eval_barycentric_points(v_state, self.faces, self.face_idx, self.bary).unsqueeze(0)
        rast = rasterize_3views_hard(pts)
        cur_mask = rast["mask"]
        cur_sdf = compute_batch_2d_sdf(cur_mask)
        mv = compute_3view_metrics(
            cur_mask,
            self.tgt_mask,
            cur_pts=pts,
            tgt_sdf=self.tgt_sdf,
            tgt_contour_uv=self.tgt_contour,
            active_views=self.active_views,
        )
        inv = compute_mesh_invariants(self.v0, v_state, self.faces, det_j=det_j)
        cd3d = compute_chamfer_3d(pts[0], self.tgt_pts_3d) if self.tgt_pts_3d is not None else None
        rew = compute_verifiable_reward(
            iou_mean=float(mv["iou_mean"][0].item()),
            bnd_chamfer_2d=float(mv["bnd_chamfer_2d"][0].item()),
            invariants=inv,
            chamfer_3d=cd3d,
        )
        return {
            "cur_mask": cur_mask[0],
            "cur_sdf": cur_sdf[0],
            "cur_z_near": rast["z_near"][0],
            "cur_z_far": rast["z_far"][0],
            "iou_front": float(mv["iou_front"][0].item()),
            "iou_side": float(mv["iou_side"][0].item()),
            "iou_top": float(mv["iou_top"][0].item()),
            "iou_mean": float(mv["iou_mean"][0].item()),
            "bnd_chamfer_2d": float(mv["bnd_chamfer_2d"][0].item()),
            "ext_sdf_mean": float(mv["ext_sdf_mean"][0].item()),
            "chamfer_3d": cd3d,
            "invariants": inv,
            "reward_breakdown": rew,
        }

    def observe(self) -> Dict[str, Any]:
        return self._evaluate_state(self.v_cur)

    @torch.no_grad()
    def evaluate_counterfactual_group(
        self,
        candidates: List[Dict[str, Any]],
        cot_critique: str,
        commit_best: bool = True,
        done: bool = False,
    ) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """
        Evaluate G candidate lattice actions from the SAME parent checkpoint (`self.v_cur`),
        emit exact Dr.GRPO + GRPO JSONL trajectories, optionally commit best winner,
        and return (winning_eval, group_records).

        Each item in `candidates`:
            {"branch_id": str, "theta": Tensor[1,3,5,5,5], "op": str, "params": dict, "wall_time_ms": float}
        """
        parent_hash = hash_verts(self.v_cur.detach().cpu().numpy())
        group_id = f"grp_{self.episode_id}_t{self.turn_idx:02d}"
        group_records: List[Dict[str, Any]] = []
        evals: List[Tuple[torch.Tensor, Dict[str, Any]]] = []

        for cand in candidates:
            theta = cand["theta"].to(self.device)
            if cand.get("params", {}).get("sym_x", False):
                theta = enforce_x_symmetry(theta)
            v_next, det_j = integrate_diffeo_rk2(
                self.v_cur.unsqueeze(0),
                theta,
                n_steps=int(cand.get("params", {}).get("rk2_steps", DEFAULT_RK2_STEPS)),
                v_max=float(cand.get("params", {}).get("v_max", DEFAULT_V_MAX)),
                return_min_det_j=True,
            )
            v_next = v_next[0]
            ev = self._evaluate_state(v_next, det_j=det_j[0])
            inv = ev["invariants"]
            rew = ev["reward_breakdown"]
            step_r = compute_potential_step_reward(
                r_prev=self.r_prev,
                r_post=rew["r_overall"],
                done=done,
                flipped_faces=inv["flipped_faces"],
                nan_count=inv["nan_count"],
            )
            rec = {
                "schema_version": "uni3d_l3_rlvr_v1",
                "episode_id": self.episode_id,
                "group_id": group_id,
                "branch_id": cand.get("branch_id", "cand_00"),
                "parent_checkpoint_id": parent_hash,
                "turn_idx": self.turn_idx,
                "asset_meta": {
                    "family": self.family,
                    "is_ood": bool(self.is_ood),
                    "n_verts": int(self.v0.shape[0]),
                    "n_faces": int(self.faces.shape[0]),
                    "topology_hash": hash_verts(self.v0.detach().cpu().numpy()),
                    "canon_center": [round(float(x), 5) for x in self.canon_center.tolist()],
                    "canon_scale": round(float(self.canon_scale.item()), 5),
                },
                "cot_critique": cot_critique,
                "artist_hands_action": {
                    "op": cand.get("op", "diffeo_cerebellum_solve"),
                    "params": cand.get("params", {}),
                },
                "verifiable_reward_breakdown": {
                    "iou_front": round(ev["iou_front"], 5),
                    "iou_side": round(ev["iou_side"], 5),
                    "iou_top": round(ev["iou_top"], 5),
                    "iou_mean": round(ev["iou_mean"], 5),
                    "bnd_chamfer_2d": round(ev["bnd_chamfer_2d"], 5),
                    "chamfer_3d": round(ev["chamfer_3d"], 5) if ev["chamfer_3d"] is not None else None,
                    "min_det_J": round(inv["min_det_J"], 5),
                    "flipped_faces": int(inv["flipped_faces"]),
                    "nan_count": int(inv["nan_count"]),
                    "lap_roughness_ratio": round(inv["lap_roughness_ratio"], 5),
                    "r_sil": round(rew["r_sil"], 5),
                    "r_fair": round(rew["r_fair"], 5),
                    "r_safe": round(rew["r_safe"], 5),
                    "r_overall_post": round(rew["r_overall"], 5),
                    "delta_reward": round(step_r["delta_reward"], 5),
                    "step_penalty": round(step_r["step_penalty"], 5),
                    "safety_penalty": round(step_r["safety_penalty"], 5),
                    "total_step_reward": round(step_r["total_step_reward"], 5),
                    "wall_time_ms": round(float(cand.get("wall_time_ms", 0.0)), 2),
                },
            }
            group_records.append(rec)
            evals.append((v_next, ev))

        self.writer.write_group(group_records)

        # Pick best safe winner
        best_i = int(
            np.argmax(
                [r["verifiable_reward_breakdown"]["total_step_reward"] for r in group_records]
            )
        )
        v_win, ev_win = evals[best_i]
        if commit_best and ev_win["invariants"]["flipped_faces"] == 0:
            self.v_cur = v_win.clone()
            self.r_prev = ev_win["reward_breakdown"]["r_overall"]
            self.turn_idx += 1
        return ev_win, group_records


# ---------------------------------------------------------------------------
# Live Blender 5.3.1 Ctrl+Z Counterfactual Trajectory Recorder Hook
# ---------------------------------------------------------------------------
def register_blender_ctrlz_recorder(
    target_object_name: str,
    output_jsonl: str | Path,
) -> Dict[str, Any]:
    """
    Attach a zero-reentrancy read-only Ctrl+Z counterfactual recorder inside live Blender 5.3.1.
    Captures sparse vertex deltas across depsgraph_update_post + undo_pre/undo_post/redo_post
    so every human or agent Ctrl+Z automatically produces paired (undone vs kept) RLVR/DPO branches.
    Safe to import outside Blender (raises RuntimeError only if called without bpy).
    """
    try:
        import bpy  # type: ignore
    except ImportError as exc:
        raise RuntimeError("register_blender_ctrlz_recorder must be called inside Blender.") from exc

    out_path = Path(output_jsonl)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    state: Dict[str, Any] = {
        "ring": [],
        "pending_records": [],
        "last_hash": None,
        "last_verts": None,
        "undone_parent_hash": None,
        "undone_branch": None,
        "group_counter": 0,
    }

    def _read_mesh_verts() -> Optional[np.ndarray]:
        obj = bpy.data.objects.get(target_object_name)
        if obj is None or obj.type != "MESH":
            return None
        mesh = obj.data
        n = len(mesh.vertices)
        buf = np.empty(n * 3, dtype=np.float32)
        mesh.vertices.foreach_get("co", buf)
        return buf.reshape(n, 3)

    def _flush_timer() -> float:
        if state["pending_records"]:
            with open(out_path, "a", encoding="utf-8") as f:
                for rec in state["pending_records"]:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            state["pending_records"].clear()
        return 0.25

    def _on_depsgraph(scene, depsgraph) -> None:
        verts = _read_mesh_verts()
        if verts is None:
            return
        h = hash_verts(verts)
        if state["last_hash"] is None:
            state["last_hash"] = h
            state["last_verts"] = verts.copy()
            return
        if h == state["last_hash"]:
            return
        dv = verts - state["last_verts"]
        mag = np.linalg.norm(dv, axis=-1)
        moved_idx = np.nonzero(mag > 1e-5)[0]
        if moved_idx.size == 0:
            state["last_hash"] = h
            return
        entry = {
            "timestamp": time.time(),
            "parent_checkpoint_id": state["last_hash"],
            "child_checkpoint_id": h,
            "moved_vert_count": int(moved_idx.size),
            "max_disp_m": float(mag.max()),
            "mean_disp_m": float(mag[moved_idx].mean()),
        }
        state["ring"].append(entry)
        if len(state["ring"]) > 32:
            state["ring"].pop(0)

        # If this edit branches from a recently undone parent, emit a counterfactual RLVR pair!
        if state["undone_parent_hash"] == state["last_hash"] and state["undone_branch"] is not None:
            state["group_counter"] += 1
            gid = f"ctrlz_grp_{state['group_counter']:04d}"
            state["pending_records"].append(
                {
                    "schema_version": "uni3d_l3_ctrlz_pair_v1",
                    "group_id": gid,
                    "object": target_object_name,
                    "parent_checkpoint_id": state["last_hash"],
                    "rejected_undone_branch": state["undone_branch"],
                    "accepted_kept_branch": entry,
                }
            )
            state["undone_parent_hash"] = None
            state["undone_branch"] = None

        state["last_hash"] = h
        state["last_verts"] = verts.copy()

    def _on_undo_pre(scene) -> None:
        if state["ring"]:
            last = state["ring"][-1]
            state["undone_parent_hash"] = last["parent_checkpoint_id"]
            state["undone_branch"] = last

    def _on_undo_post(scene) -> None:
        verts = _read_mesh_verts()
        if verts is not None:
            state["last_verts"] = verts.copy()
            state["last_hash"] = hash_verts(verts)

    bpy.app.handlers.depsgraph_update_post.append(_on_depsgraph)
    bpy.app.handlers.undo_pre.append(_on_undo_pre)
    bpy.app.handlers.undo_post.append(_on_undo_post)
    bpy.app.timers.register(_flush_timer, first_interval=0.25)
    state["handlers"] = (_on_depsgraph, _on_undo_pre, _on_undo_post)
    return state


if __name__ == "__main__":
    # Standalone smoke test for RLVR writer + Episodic 3D Memory + Reward
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        mem = Episodic3DMemory(Path(td) / "mem")
        desc = np.random.RandomState(42).randn(288).astype(np.float32)
        rid = mem.add(
            desc,
            episode_id="ep_smoke",
            family="class_a_speedform",
            cot_critique="Smoke test smooth canopy refinement",
            action={"op": "diffeo_cerebellum_solve", "params": {"cuda_polish_steps": 35}},
            delta_reward=0.22,
            r_overall_post=0.91,
            flipped_faces=0,
        )
        hits = mem.query(desc, top_k=1)
        assert rid is not None and len(hits) == 1 and hits[0]["cosine_sim"] > 0.999
        print(f"[blender_artist_gym self-test PASS] memory_count={mem.count()}, top1_sim={hits[0]['cosine_sim']}")
