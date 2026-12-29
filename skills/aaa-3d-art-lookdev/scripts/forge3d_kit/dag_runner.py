"""
Declarative Modular 3D Pipeline DAG Engine with SHA-256 Checkpoint Caching (v3.1).
Programmable Tripo-Canvas equivalent: caches every node's inputs + params + artifact paths
so tweaking hair, cloth, or cel shading NEVER re-runs expensive 2D/3D upstream nodes.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set


TEMPLATES_DIR = Path(__file__).parent / "templates"


def _hash_payload(payload: Any, file_paths: List[str]) -> str:
    h = hashlib.sha256()
    h.update(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    for fp in sorted(file_paths):
        p = Path(fp)
        h.update(str(p).encode("utf-8"))
        if p.is_file():
            st = p.stat()
            # Hash size + mtime_ns + head/tail bytes for fast deterministic check
            h.update(f"{st.st_size}:{st.st_mtime_ns}".encode("utf-8"))
            with p.open("rb") as f:
                h.update(f.read(65536))
    return h.hexdigest()[:16]


class Forge3DDAG:
    """Stateful, disk-persisted DAG runner supporting G1 human checkpoints & dirty replay."""

    def __init__(self, graph_path: Path, data: Dict[str, Any]):
        self.graph_path = Path(graph_path)
        self.data = data

    @classmethod
    def from_template(
        cls,
        template_name: str,
        work_dir: Path,
        project_inputs: Dict[str, Any],
        overwrite: bool = False,
    ) -> "Forge3DDAG":
        work_dir = Path(work_dir)
        work_dir.mkdir(parents=True, exist_ok=True)
        graph_path = work_dir / "pipeline_graph.json"
        if graph_path.is_file() and not overwrite:
            return cls.load(graph_path)
        tpl_file = TEMPLATES_DIR / f"{template_name}.json"
        if not tpl_file.is_file():
            raise FileNotFoundError(f"Template not found: {tpl_file}")
        tpl = json.loads(tpl_file.read_text(encoding="utf-8"))
        tpl["work_dir"] = str(work_dir)
        tpl["project_inputs"] = project_inputs
        tpl["created_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        for node in tpl.get("nodes", []):
            node.setdefault("status", "pending")
            node.setdefault("cache_key", "")
            node.setdefault("artifacts", {})
            node.setdefault("metrics", {})
            node.setdefault("human_approved", False)
        dag = cls(graph_path, tpl)
        dag.save()
        return dag

    @classmethod
    def load(cls, graph_path: Path) -> "Forge3DDAG":
        p = Path(graph_path)
        return cls(p, json.loads(p.read_text(encoding="utf-8")))

    def save(self) -> None:
        self.graph_path.parent.mkdir(parents=True, exist_ok=True)
        self.graph_path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    def node_map(self) -> Dict[str, Dict[str, Any]]:
        return {n["id"]: n for n in self.data.get("nodes", [])}

    def topological_order(self) -> List[str]:
        nmap = self.node_map()
        indeg: Dict[str, int] = {nid: 0 for nid in nmap}
        children: Dict[str, List[str]] = {nid: [] for nid in nmap}
        for nid, n in nmap.items():
            for dep in n.get("depends_on", []):
                if dep in nmap:
                    indeg[nid] += 1
                    children[dep].append(nid)
        q = deque([nid for nid, d in indeg.items() if d == 0])
        order: List[str] = []
        while q:
            u = q.popleft()
            order.append(u)
            for v in children[u]:
                indeg[v] -= 1
                if indeg[v] == 0:
                    q.append(v)
        if len(order) != len(nmap):
            raise ValueError("Cycle detected in pipeline_graph.json!")
        return order

    def compute_node_cache_key(self, node_id: str) -> str:
        nmap = self.node_map()
        node = nmap[node_id]
        dep_keys = {d: nmap[d].get("cache_key", "") for d in node.get("depends_on", []) if d in nmap}
        dep_files: List[str] = []
        for d in node.get("depends_on", []):
            if d in nmap:
                for val in nmap[d].get("artifacts", {}).values():
                    if isinstance(val, str) and Path(val).exists():
                        dep_files.append(val)
        for val in self.data.get("project_inputs", {}).values():
            if isinstance(val, str) and Path(val).exists():
                dep_files.append(val)
        payload = {
            "id": node_id,
            "capability": node.get("capability"),
            "provider": node.get("provider"),
            "params": node.get("params", {}),
            "dep_keys": dep_keys,
        }
        return _hash_payload(payload, dep_files)

    def artifacts_exist(self, node: Dict[str, Any]) -> bool:
        arts = node.get("artifacts", {})
        if not arts:
            return False
        for v in arts.values():
            if isinstance(v, str) and (":\\" in v or v.startswith("/")):
                if not Path(v).exists():
                    return False
        return True

    def invalidate_downstream(self, node_id: str) -> List[str]:
        """Mark node_id and all downstream dependents dirty without touching upstream cache."""
        nmap = self.node_map()
        children: Dict[str, List[str]] = {nid: [] for nid in nmap}
        for nid, n in nmap.items():
            for dep in n.get("depends_on", []):
                if dep in children:
                    children[dep].append(nid)
        dirty: Set[str] = set()
        stack = [node_id]
        while stack:
            cur = stack.pop()
            if cur in dirty or cur not in nmap:
                continue
            dirty.add(cur)
            nmap[cur]["status"] = "pending"
            nmap[cur]["cache_key"] = ""
            stack.extend(children.get(cur, []))
        self.save()
        return sorted(dirty)

    def approve_checkpoint(self, node_id: str, approved: bool = True) -> None:
        nmap = self.node_map()
        nmap[node_id]["human_approved"] = bool(approved)
        if approved and nmap[node_id].get("status") == "awaiting_human":
            nmap[node_id]["status"] = "passed"
        self.save()

    def record_node_result(
        self,
        node_id: str,
        artifacts: Dict[str, Any],
        metrics: Optional[Dict[str, Any]] = None,
        status: str = "passed",
    ) -> None:
        nmap = self.node_map()
        node = nmap[node_id]
        node["artifacts"] = artifacts
        node["metrics"] = metrics or {}
        node["cache_key"] = self.compute_node_cache_key(node_id)
        node["status"] = status
        node["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.save()

    def run(
        self,
        handlers: Dict[str, Callable[[Dict[str, Any], "Forge3DDAG"], Dict[str, Any]]],
        stop_at_human_gate: bool = True,
    ) -> Dict[str, Any]:
        order = self.topological_order()
        nmap = self.node_map()
        summary = {"executed": [], "cached": [], "paused_at": None, "failed": None}
        for nid in order:
            node = nmap[nid]
            expected_key = self.compute_node_cache_key(nid)
            if (
                node.get("status") == "passed"
                and node.get("cache_key") == expected_key
                and self.artifacts_exist(node)
            ):
                summary["cached"].append(nid)
                continue
            if node.get("status") == "awaiting_human" and not node.get("human_approved"):
                summary["paused_at"] = nid
                break
            cap = node.get("capability", "")
            fn = handlers.get(nid) or handlers.get(cap)
            if fn is None:
                raise KeyError(f"No handler registered for node '{nid}' (capability='{cap}')")
            node["status"] = "running"
            self.save()
            try:
                res = fn(node, self)
                artifacts = res.get("artifacts", {})
                metrics = res.get("metrics", {})
                require_human = bool(node.get("require_human_checkpoint")) and not node.get("human_approved")
                new_status = "awaiting_human" if (require_human and stop_at_human_gate) else "passed"
                self.record_node_result(nid, artifacts, metrics, status=new_status)
                summary["executed"].append(nid)
                if new_status == "awaiting_human":
                    summary["paused_at"] = nid
                    break
            except Exception as exc:
                node["status"] = "failed"
                node["error"] = str(exc)
                self.save()
                summary["failed"] = {"node": nid, "error": str(exc)}
                raise
        return summary


def _self_test() -> None:
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        tmp_art = Path(td) / "dummy_out.txt"
        dag = Forge3DDAG.from_template(
            "modular_anime_character",
            Path(td),
            {"concept_image": str(tmp_art)},
            overwrite=True,
        )
        tmp_art.write_text("concept_v1", encoding="utf-8")
        order = dag.topological_order()
        assert len(order) >= 6, f"Expected >=6 nodes, got {order}"
        calls = []

        def fake_handler(node, _dag):
            calls.append(node["id"])
            out = Path(td) / f"{node['id']}.out"
            out.write_text(node["id"], encoding="utf-8")
            return {"artifacts": {"main": str(out)}, "metrics": {"ok": True}}

        all_handlers = {nid: fake_handler for nid in order}
        r1 = dag.run(all_handlers, stop_at_human_gate=True)
        assert r1["paused_at"] == "g1_proportion_wrap", f"Should pause at G1, got {r1}"
        dag.approve_checkpoint("g1_proportion_wrap", True)
        r2 = dag.run(all_handlers, stop_at_human_gate=True)
        assert r2["paused_at"] is None and len(r2["cached"]) >= 2, f"Expected cache hit after G1, got {r2}"
        # Dirty downstream replay test
        dirty = dag.invalidate_downstream("s2_anime_hair")
        assert "s05_part_extract" not in dirty and "s2_anime_hair" in dirty
        print(json.dumps({"status": "OK", "order": order, "dirty_replay": dirty}, indent=2))


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        _self_test()
