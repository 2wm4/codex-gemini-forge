# Codex-Gemini Engineering Forge (`codex-gemini-forge`)

专为 **Google Antigravity** 打造的纯提示词工程增强插件，原生适配 **Gemini Neon / Carbon**（深度架构与规划）、**Gemini Helium / Hydrogen**（高速执行与并行子代理）以及 **Orchestrator** 双模型协作模式。参考 OpenAI 官方 *Using GPT-6.3*（Codex 系统提示词摘录）与 `openai/codex` `prompting-guide.md` 提炼改写，并针对 Antigravity 底座与配额机制重新设计，覆盖通用软件工程、3D 渲染/图形/物理引擎开发以及 3A 级 3D 资产建模与 Lookdev（Blender 5.1+ MCP / DAZ / UE5）。

## 核心特性

- **极简常驻 + 按需加载**：常驻规则 `rules/AGENTS.md` 严控在 500 词以内；领域专项协议通过 `skills/` 渐进式披露，普通任务几乎零额外上下文开销。
- **零侵入、生态软联动**：纯提示词层（Rules + Skills），不含强制拦截 Hook，与 `quota-guard` 无冲突共存；若同时安装了 `doc-sniffer-guard`，3D 资产缺参考或查新版 DCC/UE API 时会自动软联动其检索与探测能力，未安装时亦可独立运行。
- **Codex × Antigravity 融合机制**：
  - **强行动与连续闭环**：可逆开发任务直接自证假设并连续推进完工，避免常规疑问打断执行与缓存命中；拒绝占位符、`TODO` 与“够用就好”的半成品。
  - **独立判断与 Orchestrator 分层交接**：按代码与数学证据回应质疑；单模型模式下遇阻主动在范围内换路，Orchestrator 执行层（Helium / Hydrogen）本地解决战术小错，遇连续校验失败或接口偏离计划时规范交还 Planner（Neon / Carbon）重规划。
  - **规则透明与高思考档防冗长**：显式声明用户指令优先于 Skill 指南；在 `High` / `Extra` 思考档位下依然保持高信噪比输出，剔除套话、过渡废话与冗余免责声明。
  - **三级按需验证阶梯**：L1 精准静检/单测（拒绝无意义镜像测试）+ L2 数学与 3D 管线不变量核验 + L3 重大视觉改动按需唤起浏览器核查。
  - **Helium 友好并行委派**：单文件与强耦合改动保持本地执行；独立跨模块检索与互不冲突的切片实现，明确鼓励委派给高速 Helium 级子代理并行提速。

## 插件结构（v3.0.0 — 7 个正交模块化核心 Skill + Universal Neuro-Symbolic 3D L3 引擎 + 5 套零依赖预检/渲染/统计/V&V CLI）

- `rules/AGENTS.md`：常驻极简工程内核（`2.0 KB`，v2.0.0 零膨胀），内置防死循环硬熔断、反指标造假、PowerShell 5.1 安全语法与 Neon↔Helium 协作纪律。
- `skills/3d-graphics-rigor/SKILL.md` + 5 份 0-token 手册（`fabric-and-material-optics.md`、`realtime-shaders-and-solvers.md`、`realtime-gpu-architecture.md`、`ue5-rendering-pipeline-internals.md`、`offline-pathtracing-aov-compositing.md`）+ **零依赖双模渲染管线审计 CLI** `scripts/render_pipeline_audit.py`（11/11 自测：真二进制 OpenEXR 2.0/3.0 多部件与 Deep 头解析、AOV 能量守恒、UE5 `ProfileGPU` 瓶颈分桶、9 项实时 CVar 契约、Halton Jitter 与蒙皮/布料运动矢量校验）：覆盖 DX12 Work Graphs / Vulkan 1.4 / WebGPU / VisBuffer / ReSTIR / Froxels / OIT、UE 5.5–5.8 C++ RDG/VSM/Lumen/MegaLights/TSR、Cycles 5.x OpenPGL & EXR/Cryptomatte/MRG 离线合成以及反塑料感织物与 Substrate 光学。
- `skills/aaa-3d-art-lookdev/SKILL.md`（**v6.0 Universal Neuro-Symbolic & 5-Lane Fusion**）+ **Tier A 核心生产 7 册** + **Tier B 万物专科图鉴 4 册** + **`scripts/forge3d_kit/` 生产套件**：
  - `artist_hands/`（8 模块）：人类美术师视觉-运动闭环工具集（24 锚点 `LandmarkDB`、干净裁切 `Mask-Extract`、Blender 5.3 `LINEAR` 防爆布料缝合、测地线 3D 雕刻、3 层曲线发片、纯 NumPy JFA 16-bit `Face_SDF`、真实 BVH 4 通道 `LightMap`、平滑法线 `GN_AnimeOutline` 与 6 不变量自动审计）；
  - `universal_l3/`（8 模块）：拓扑无关万物通用 L3 神经符号层（$5\times 5\times 5$ 三次 B-Spline SVF + $S=6$ RK2 可证明零折叠微分同胚场、纯 PyTorch CUDA 双深度/软光栅、三平面特征提升 `Uni3D-Cerebellum-Net` + `Uni3D-Critic-Net` 单调信赖域混合求解、`Blender-Artist-Gym` RLVR/Dr.GRPO 轨迹与实时 `Ctrl+Z` 反事实录制、3D 情景记忆库、1:1 PureRef 50% 叠图切分）；支持 **3 档自动降级**（本地有 PyTorch CUDA + `.pt` 权重 → `Tier1_neural_hybrid_cuda`；仅有 PyTorch CUDA → `Tier2_pure_cuda_diffeo`；无 PyTorch → 自动无感降级 `Tier3_v5_blender_fallback`，可选通过环境变量 `FORGE3D_L3_CKPT_DIR` 或放置到 `universal_l3/checkpoints/` 激活 Tier 1）；
  - 永久封禁 `fallback_2d_ortho_loft` 与 `cv2.Canny` 伪门禁，新增 `visual_qa_gate.py --v5-audit` 与 `--v6-l3-audit` 双重自动化门禁。
- `skills/scientific-multiphysics/SKILL.md` + 6 份双轴 0-token 手册（`continuum-fluids-solids-waves.md`、`fields-plasma-quantum-relativity.md`、`chemistry-materials-electrochem.md`、`biology-stochastic-complex-systems.md`、`multiphysics-coupling-inverse-uq.md`、`numerical-structure-vv-sciml.md`）+ **6 引擎零依赖 V&V CLI** `scripts/vv_audit.py`（MMS、无精确解三网格非均匀 Roache GCI、辛积分 vs 长期漂移线性回归、耗散热力学第二定律、化学计量/复厄米 Jacobi 量子 CPTP、Sokal $\tau_{\text{int}}$）。
- `skills/algo-architecture-lab/SKILL.md`（内置 T1/T2/T3 算力分诊）+ 5 份 0-token 手册（`architecture-and-scaling.md`、`multimodal-diffusion-flow.md`、`training-and-rlvr-systems.md`、`hpc-kernels-and-inference.md`、`ablation-and-eval-rigor.md`）+ **科研级零依赖统计消融 CLI** `scripts/ablation_stats.py`（v2.0：兼容 v1、小样本精确置换 + Student-t CI + `LOW_POWER` 预警、Cliff's $\delta$/Hedges' $g$、多变体 Holm–Bonferroni / BH-FDR、原始与可行 Pareto 前沿）。
- `skills/fullstack-software-forge/SKILL.md` + 5 份 0-token 手册（`01-polyglot-contracts-and-web.md`、`02-desktop-ipc-and-workstation.md`、`03-persistence-concurrency-ops.md`、`04-appsec-owasp2025-compliance.md`、`05-testing-observability-gates.md`：覆盖多语言契约/C++ FFI/五大桌面 IPC 与 Windows Job Object/三态存储/OWASP Top 10:2025）+ **极速零依赖 Node.js ESM 预检 CLI** `scripts/fullstack-preflight.mjs`（55 ms 级，覆盖密钥/脱敏/Electron & Tauri v2/CORS/SQLi/XSS/Python `shell=True`/反序列化/PII 日志/Fail-Open 空 catch/破坏性 SQL 迁移/Docker/Lockfile/C++ FFI/OpenAPI/UTF-8 BOM 与 `--self-test`）。
- `skills/game-dev-forge/SKILL.md`：游戏核心框架（ECS/GAS/状态机/存档）、世界观与剧情任务图防软锁设计、玩法系统与数值平衡无头仿真协议。
- `skills/deep-refactor-horizon/SKILL.md`：多文件重构、Strangler Fig/Expand-Backfill-Contract 绿色检查点、Orchestrator 交接规范与 Helium 并行子代理切片纪律协议。

---

## 安装与更新（无需重启 Antigravity）

安装完成后 Antigravity 会自动发现并热加载，下一轮对话直接生效。

### 方式一：Git 安装（推荐，支持一键更新）

**Windows (PowerShell)**
```powershell
# 首次安装
git clone https://github.com/2wm4/codex-gemini-forge.git "$env:USERPROFILE\.gemini\config\plugins\codex-gemini-forge"

# 后续拉取更新
git -C "$env:USERPROFILE\.gemini\config\plugins\codex-gemini-forge" pull
```

**macOS / Linux**
```bash
# 首次安装
git clone https://github.com/2wm4/codex-gemini-forge.git ~/.gemini/config/plugins/codex-gemini-forge

# 后续拉取更新
git -C ~/.gemini/config/plugins/codex-gemini-forge pull
```

### 方式二：离线压缩包安装

点击仓库页面的 **Code → Download ZIP** 下载并解压，将 `codex-gemini-forge` 文件夹（确保目录内直接包含 `plugin.json`）放入对应路径：
- **Windows**：`%USERPROFILE%\.gemini\config\plugins\codex-gemini-forge`
- **macOS / Linux**：`~/.gemini/config/plugins/codex-gemini-forge`

## 启停与卸载

- **临时开关**：打开 Antigravity 的 **Customizations** 页面，找到 **Codex-Gemini Engineering Forge** 一键启用或停用，实时生效。
- **卸载**：在 Customizations 页面卸载，或直接删除上述 `codex-gemini-forge` 目录。
