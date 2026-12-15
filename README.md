# Codex-Gemini Engineering Forge (`codex-gemini-forge`)

基于 OpenAI 官方 *Using GPT-6.3*（5 段 Codex 系统提示词摘录）与 `openai/codex` `prompting-guide.md`（5 类 Astra 纠偏指南）提炼改造，专为 Google Antigravity 中的 **Gemini 4 Neon** 与 **Gemini 4 Hydrogen** 设计的独立纯提示词增强插件，聚焦软件工程与 3D 渲染/图形/物理/引擎开发。

## 设计原则

- **极简常驻 + 按需加载**：常驻 `rules/AGENTS.md` 保持高密度精炼；专项协议通过 `skills/` 渐进式披露，非 3D/长重构任务几乎零上下文开销。
- **与 `quota-guard` 互补零冲突**：不重复批处理/省配额指令，也不引入任何 PreToolUse 硬拦截钩子。
- **Codex × Antigravity 混合闭环**：
  - 吸收 Codex 的强行动导向、反半成品/反占位符、独立判断反驳错误假设、遇阻改道、规则冲突自报出处、去 AI Slop；
  - 保留 Antigravity 原生进度 UI（`update_focus`/`update_steps`），剔除每 60 秒文字播报；
  - 采用 **L1 精准静检 + L2 数学/3D 不变量 + L3 按需浏览器视觉闭环** 的分级验证策略。

## 插件组成

- `rules/AGENTS.md`：常驻极简工程内核（全任务生效，自适配 Neon 深度编排与 Hydrogen 高速执行）。
- `skills/3d-graphics-rigor/SKILL.md`：按需加载的 3D 渲染、Shader、布料物理、光学 BRDF 与 UE5 算法严谨协议。
- `skills/deep-refactor-horizon/SKILL.md`：按需加载的多文件重构、长程任务防漂移与子代理并行纪律协议。

---

## 给别人安装与更新（无需重启 Antigravity）

直接复制下方对应系统的命令执行即可。Antigravity 会自动发现并热加载，下一轮对话直接生效。

### 方式一：Git 安装（推荐，方便后续一键更新）

**Windows (PowerShell)**
```powershell
# 首次安装
git clone https://github.com/2wm4/codex-gemini-forge.git "$env:USERPROFILE\.gemini\config\plugins\codex-gemini-forge"

# 后续一键拉取更新
git -C "$env:USERPROFILE\.gemini\config\plugins\codex-gemini-forge" pull
```

**macOS / Linux**
```bash
# 首次安装
git clone https://github.com/2wm4/codex-gemini-forge.git ~/.gemini/config/plugins/codex-gemini-forge

# 后续一键拉取更新
git -C ~/.gemini/config/plugins/codex-gemini-forge pull
```

### 方式二：无 Git 离线拷贝

直接下载仓库 ZIP 压缩包并解压，将整个 `codex-gemini-forge` 文件夹（保证里面直接包含 `plugin.json`）放到：
- **Windows**：`%USERPROFILE%\.gemini\config\plugins\codex-gemini-forge`
- **macOS / Linux**：`~/.gemini/config/plugins/codex-gemini-forge`

### 开关与卸载

- **临时开关**：在 Antigravity 的 **Customizations** 页面找到 `Codex-Gemini Engineering Forge` 一键启停，实时生效。
- **卸载**：在 Customizations 页面卸载，或直接删除上述 `codex-gemini-forge` 目录。

---

## 维护者发布与同步（你的工作流）

1. 远程仓库已关联为 `https://github.com/2wm4/codex-gemini-forge.git`。
2. 后续你在本机直接修改规则或技能并在 Antigravity 中实测满意后，只需执行：
   ```powershell
   cd "$env:USERPROFILE\.gemini\config\plugins\codex-gemini-forge"
   git add -A
   git commit -m "你的改动说明"
   git push
   ```
3. 别人执行一次 `git pull` 即可热同步最新规则。
