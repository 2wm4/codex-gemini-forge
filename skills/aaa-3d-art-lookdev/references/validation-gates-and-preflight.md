# 5-Profile Validation Gate Matrix & Tiered Preflight Reference

Load before any export, milestone handoff, or visual sign-off. Understand the strict 3-tier hierarchy below so fast offline preflight NEVER substitutes for full-precision DCC/engine verification.

## 1. Anti-Degradation 3-Tier Verification Hierarchy (NEVER Confuse L0/L1 With L2!)
| Tier | Tool / Runtime | What It Verifies Deterministically | What It CANNOT Verify (Never Skip L2!) |
| :--- | :--- | :--- | :--- |
| **L0 Static Preflight** (`50–300 ms`, zero deps) | [visual_asset_preflight.py](../scripts/visual_asset_preflight.py) (Python stdlib) | PNG/JPEG/TGA/BMP/DDS(`DX10`)/EXR headers (POT, 8 vs 16-bit, Linear sRGB tag), BC7/BC5/BC4 VRAM, `character_manifest.json` tri/UV budgets, `.obj/.glb/.usda` topo/UV/NaN/`BLEND` Nanite hazard/USD Groom attrs, SHA-256 anti-stuck-frame | Pixel content (empty normal, Y-flip, lighting), binary `.fbx/.abc/.usdc/.blend`, rig weights, UV stretch/overlap, ortho IoU, GPU runtime |
| **L1 Pixel-Enhanced Preflight** (`0.2–6 s`, optional `PIL+NumPy`) | Same `visual_asset_preflight.py` (auto-upgrades when `PIL+numpy` present) | Everything in L0 **PLUS**: BaseColor anti-plastic linear `[0.012–0.90]` bounds, flat/empty or inverted-Z Tangent Normal pixel audit, `P2` wasted transparent alpha ratio, `P3` 16-bit SDF smooth gradient levels | Binary `.fbx/.abc/.blend` rig weights & FACS, 3D<->2D UV Jacobian stretch `p95`, ortho Pixel IoU, Zebra G2, UE5 Lumen/Overdraw/TSR |
| **L2 Full DCC / Engine Sign-off** (Authoritative) | Blender `bmesh`/Cycles + OpenCV + UE5 DX12 PIE + `read_file` | Exact `bmesh` UV stretch `p95<=1.50`/overlap/flip, FBX/Alembic `0.00 mm` alignment, 52 FACS & bone weights, ortho Pixel IoU `>=0.90`, Zebra G2, **Stage 4 & 6 `high`-res Visual Parity**, UE5 unthrottled PIE/Overdraw/TSR | Final sign-off requires **L0/L1 PASS + L2 PASS**. Preflight JSON hard-locks `"final_signoff_allowed": false` |

## 2. 5-Profile Archetype Gate Matrix (`BLOCK` / `WARN` / `EXEMPT`)
| Gate Check | `P0_Hero_SubD_Char` | `P1_Nanite_Env_Scan` | `P2_Foliage_Translucent_VFX` | `P3_Stylized_Anime_NPR` | `P4_Greybox_Draft` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Unit Scale (`1.0 m`/cm) & NaN/Inf** | **BLOCK** | **BLOCK** | **BLOCK** | **BLOCK** | **BLOCK** |
| **MCP / UE5 Level Safety & Cage/LP Split** | **BLOCK** | **BLOCK** | **BLOCK** | **BLOCK** | **BLOCK** |
| **Color Space (`sRGB` vs `Linear`/`TC_MASKS`)** | **BLOCK** | **BLOCK** | **BLOCK** | **BLOCK** | **WARN** |
| **16-bit Normal / Disp / AO / SDF Depth** | **BLOCK** (Norm/Disp/AO) | **BLOCK** (Disp/Norm) | **WARN** (Flow/Norm) | **BLOCK** (FaceSDF) / **WARN** | **EXEMPT** |
| **Texture POT & Resolution Cap** | **BLOCK** (`<=4K` R6/`8K` Ultra) | **BLOCK** (`<=4K` SVT) | **BLOCK** (`<=2K` flipbook) | **BLOCK** (`<=4K`, LUT non-mip) | **WARN** |
| **VRAM Ceiling (Per-Asset Pack)** | **BLOCK** (`<=450`/`900 MB`) | **BLOCK** (`<=300 MB`) | **BLOCK** (`<=128 MB`) | **BLOCK** (`<=256 MB`) | **EXEMPT** |
| **Manifest Tri/UV Budget (`character_manifest.json`)** | **BLOCK** (`75k` R6 / `500k` Ultra) | **EXEMPT** | **EXEMPT** | **WARN** | **EXEMPT** |
| **L1 Pixel Audits (Anti-Plastic / Flat Normal / Alpha / SDF)** | **BLOCK** (Flat Norm) / **WARN** | **BLOCK** (Flat Norm) / **WARN** | **WARN** (Empty Alpha `>75%`) | **BLOCK** (Binary 2-val SDF) | **EXEMPT** |
| **Quad Ratio (`>=90%` / `99%` SubD) & 0 N-gon** | **BLOCK** | **EXEMPT** (Tris OK) | **EXEMPT** (Cutout OK) | **WARN** (Face loops clean) | **EXEMPT** |
| **Non-Manifold `>2` & Zero-Area Faces** | **BLOCK** (`0`) | **BLOCK** (`0` zero-area) | **BLOCK** (`0` zero-area) | **BLOCK** (`0` `>2`-nm) | **WARN** |
| **UV0 Present, Zero-Area `0%`, Flip `<=0.1%`** | **BLOCK** | **BLOCK** | **BLOCK** | **BLOCK** (+ `UV2`/`COLOR_0`) | **EXEMPT** |
| **Multi-View IoU (`>=0.90`) & Zebra G2 (L2)** | **BLOCK** | **EXEMPT** (Scale bar) | **EXEMPT** | **WARN** (Silhouette) | **EXEMPT** |
| **Nanite OFF on `BLEND_TRANSLUCENT` Slots** | **BLOCK** | **BLOCK** | **BLOCK** | **BLOCK** | **WARN** |
| **3DGS Guard (No Relightable Hero GS)** | **BLOCK** | **BLOCK** (Backdrop/Src) | **BLOCK** | **BLOCK** | **WARN** |
| **Stage 4 Material Parity (`high`, L2)** | **BLOCK** (Photoreal 4-pt) | **BLOCK** (Delighting) | **WARN** (Overdraw) | **BLOCK** (Cel/Outline/SDF) | **EXEMPT** |
| **Motion SHA-256 Anti-Stuck-Frame Gate** | **BLOCK** (if animated) | **EXEMPT** | **BLOCK** (VFX/WPO) | **BLOCK** (if animated) | **EXEMPT** |

## 3. Tiered Visual QA, G1/G2/G3 Telemetry, Circuit Breaker & Canonical JSON Schema
- **v3.1 Quantitative Visual Gates (`scripts/forge3d_kit/visual_qa_gate.py`, empirically calibrated in `asset_registry.json`)**:
  - **G1 (Golden Human Checkpoint)**: Multi-view foreground Silhouette IoU & Precision + Red/Cyan Diff Overlay + `head_ratio` error — **pause ONCE for user sign-off** on body/face base before running G2/G3.
  - **G2 (Geometry & Drapery)**: Hair tip Z-stagger std (blocks flat `WWWW` icicles), Cloth normal curvature std (blocks stiff cardboard), `0.0%` zero-area UV self-heal, `DataTransfer` weights.
  - **G3 (Lookdev Parity)**: Foreground CIE-Lab Palette Delta-E (blocks chalky washout), Cel bimodal luminance contrast (blocks ambient wash), interior eroded Canny crease/lineart parity vs reference (blocks missing inner lines), SHA-256 anti-stuck-frame check.
- **Iterative Checks**: Pack `front/side/rear/3-4` or 4 animation phases into one `2×2` PNG and inspect at `MediaResolution: "medium"` (`"low"` for smoke checks).
- **Mandatory Full-Frame `high` Gates**: Strictly reserve `"high"` for (A) **Stage 4 Reference Material Parity** and (B) **Stage 6 Final Hero & 2K Baked Map Sign-off**.
- **Circuit Breaker**: After `>= 4` consecutive failed edits on one defect, STOP tweaking constants—report root cause and switch paradigm.
- **Canonical Preflight JSON Output Contract (`schema_version: "2.2"`)**:
  Hard-locks `"final_signoff_allowed": false`, reports `gate_tier`, `pixel_audit_backend`, `requires_dcc_engine_verification`, `manifest_mesh_budget` (when `character_manifest.json` is present), `summary`, and structured `issues`.

## 4. Preflight CLI Usage (`scripts/visual_asset_preflight.py`)
- **Run Audit (Auto L1 if `PIL+numpy` available, else L0 stdlib)**:
  `python scripts/visual_asset_preflight.py --profile P0_Hero_SubD_Char --target <dir_or_file> [--tier auto|r6_spec|ultra|hero_prop|env_modular] [--frames-dir <dir>] [--ultra] [--no-pixel-upgrade] [--json-out report.json]`
- **Self-Test Regression Suite**: `python scripts/visual_asset_preflight.py --self-test` (verifies pure-stdlib L0 + manifest/DDS/JPEG parsing + optional L1 pixel audits; exit `0` = PASS, `1` = BLOCK failure, `2` = CLI error).
