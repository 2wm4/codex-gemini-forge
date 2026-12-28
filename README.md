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

## 插件结构（v1.6.0 — 7 个正交核心 Skill）

- `rules/AGENTS.md`：常驻极简工程内核（~1.9 KB），内置防死循环硬熔断、反指标造假、PowerShell 5.1 安全语法与 Neon↔Helium 协作纪律。
- `skills/3d-graphics-rigor/SKILL.md` + `references/fabric-and-material-optics.md`：实时 3D 渲染代码、Three.js/WebGL/WebGPU、GLSL/WGSL Shader、布料物理、程序化光学、反塑料感 6 大材质/织物 BRDF 与 UE5 线性 Fuzz 换算协议。
- `skills/aaa-3d-art-lookdev/SKILL.md`（v1.5）+ 4 份 0-token 按需工业手册（`modeling-and-lookdev.md`、`rigging-and-animation.md`、`lighting-camera-and-post.md`、`2d-and-stylized-art.md`）：完整覆盖 3D/2D 美术、拓扑与工艺倒角、UV/UDIM/Padding、2K PBR 烘焙、参考材质肉眼对标门禁（P2）、跨资产反惯性重置（P3）、灯光/镜头/OCIO/后期与实时性能、骨骼/动画/布料/Alembic 与 2D/二次元 NPR 渲染。
- `skills/scientific-multiphysics/SKILL.md`：覆盖全尺度现实世界与人类前沿科学知识（力学/流体/断裂/电磁/热统/量子/相对论/化学材料/生命与复杂系统）的第一性原理仿真与 V&V 验证协议。
- `skills/algo-architecture-lab/SKILL.md`：AI 自主算法与 ML 架构创新、计算几何/图算法优化、可控基准与消融实验、以及 C++/SIMD/GPU Compute 高性能剖析协议。
- `skills/fullstack-software-forge/SKILL.md`：Web 全栈与桌面客户端（Qt/Electron/Tauri/WinUI/IPC）架构、数据库迁移安全、API 契约、安全防护与测试金字塔协议。
- `skills/game-dev-forge/SKILL.md`：游戏核心框架（ECS/GAS/状态机/存档）、世界观与剧情任务图防软锁设计、玩法系统与数值平衡无头仿真协议。
- `skills/deep-refactor-horizon/SKILL.md`：多文件重构、架构迁移、Orchestrator 交接规范与 Helium 并行子代理切片纪律协议。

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
