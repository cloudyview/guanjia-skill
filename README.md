# 管家 · Guanjia Skill

> **跨 AI Harness 共享的个人总入口、路由表与习惯升级框架**  
> 让 Claude Code、Codex、Antigravity、Cursor、Gemini CLI 共享同一张能力路由表、同一本选择台账、同一套「从记忆升到程序」的习惯进化闭环。

作者：戴军（[daijun.info](https://daijun.info/resources)） · MIT License · 零第三方依赖（Python 3.8+ 标准库）

---

## 为什么需要「管家」？

当你同时用两三家 AI Coding Agent、手里攒了几十个 Skill 和自研脚本时，很快会撞上四个痛点：

1. **装了 50 个 Skill，开会话照样忘用**：模型不记得你上周刚写过一个更好的工具，直接重头乱造。
2. **多 Agent 记忆割裂**：你在 Claude Code 里叮嘱过三遍的规矩，切到 Codex 或 Antigravity 全忘光了。
3. **规则文件越堆越长，越长越不遵守**：把所有提醒一股脑塞进 `AGENTS.md` / `CLAUDE.md`，最后模型还是照样漏。
4. **要么太保守、要么太越权**：AI 不经允许乱启流程让人烦；每次都问又太啰嗦。

**管家的核心思路只有三句话：**

1. **管家是一个角色，不是另一个后台服务**  
   不管此刻谁在跟你对话，只要它开场读同一份 `routes.json` 和 `习惯档案.md`，它就是你的同一个管家。管家自己不干活，只负责把对的事交给对的 Skill / 工具。
2. **渐进式授权：`先问` → 连续答应 3 次 → 亲口确认才升为 `直接做`**  
   新路由默认从「先问」起步；只有连续被你采纳 3 次，管家才会提议固定，且**必须记录你的原话**才允许升级为「直接做」。30 天不用或连续拒绝 2 次，自动提名退场（`retire`），防止路由表无限膨胀。
3. **纠正驱动的四级可靠性阶梯：`记忆` → `规矩` → `Skill` → `程序`**  
   同一条路由在当前层级被你纠正满 **2 次**，`review` 会自动亮灯提名升级：

| 层级 | 载体 | 特点与适用场景 |
| :--- | :--- | :--- |
| **1. 记忆** | 某家 Harness 的临时记忆 | 最轻，但也最容易忘，且别家看不到 |
| **2. 规矩** | 开场文件（`AGENTS.md` / `CLAUDE.md`） | 每次载入，但本质仍是软提示；适合「一句话判断原则」 |
| **3. Skill** | 独立 `SKILL.md` 操作规范 | 命中场景时完整读取步骤；适合「多步标准流程」 |
| **4. 程序** | CLI 脚本 / Git Hook / 校验器 | 确定性执行，不靠模型记性；适合「零例外、可自动判对错的规则」 |

> 升级后记得删除旧层级里的重复提醒；如果已经是「程序」仍被纠正 2 次，管家会提示去排查代码 Bug，而不是继续往提示词里叠一句话。

---

## 快速安装（1 分钟用起来）

推荐放进一个统一目录，再通过软链接挂给所有你使用的 AI Harness，这样它们天然共享同一份数据：

```bash
# 1. 克隆到统一目录
git clone https://github.com/cloudyview/guanjia-skill.git ~/guanjia-skill

# 2. 初始化你的个人路由表（会从 routes.example.json 生成私有的 routes.json）
python3 ~/guanjia-skill/guanjia.py init --owner "你的名字"

# 3. 挂载给你使用的任意 AI Harness（按需选择）
mkdir -p ~/.claude/skills && ln -s ~/guanjia-skill ~/.claude/skills/guanjia
mkdir -p ~/.codex/skills && ln -s ~/guanjia-skill ~/.codex/skills/guanjia
mkdir -p ~/.gemini/config/skills && ln -s ~/guanjia-skill ~/.gemini/config/skills/guanjia
```

> **提示**：你也可以设置环境变量 `GUANJIA_DATA_DIR=~/my-private-vault/guanjia`，把个人 `routes.json` / `ledger.jsonl` 存到你自己的 iCloud / Obsidian / 私有同步盘里，代码与个人数据完全解耦。

---

## 日常怎么和管家对话

装好后，在你的全局指令（如 `~/.claude/CLAUDE.md` 或 `AGENTS.md`）里加一句：
> 「每个会话开场先静默运行 `python3 ~/guanjia-skill/guanjia.py brief`，按 `guanjia` Skill 的规则做我的总入口管家。」

之后直接说自然语言即可：

- **「管家，这个任务该用什么？」** → 查路由表并推荐你手头现成的工具
- **「以后画架构图都直接用 SVG Skill」** → 自动执行 `fix` 固定，以后免问直接干
- **「别再直接开 XX 了」** → 执行 `unfix` 退回「先问」
- **「你记了我哪些习惯？」** → 执行 `show` 原样展示路由表、使用次数与被纠正次数
- **「有什么该升该撤的？」** → 执行 `review` 一次列出全部待升级 / 待固定 / 待退场候选，逐条等你拍板

---

## CLI 命令一览

```bash
python3 guanjia.py init --owner "你的名字"      # 首次初始化个人 routes.json
python3 guanjia.py brief                       # 会话开场紧凑简报
python3 guanjia.py show                        # 完整摊开路由表 + 使用/纠正统计
python3 guanjia.py review                      # 列出所有该升级 / 该固定 / 该撤掉的行

# 添加与使用记录
python3 guanjia.py add --id my-tool --say "触发场景" --use "对应工具或Skill" --where "任何目录" --form skill
python3 guanjia.py log <id> yes|no|used --by claude
python3 guanjia.py correct <id> --quote "用户纠正原话" --by codex

# 授权、升降级与退场（全部记录原话依据）
python3 guanjia.py fix <id> --quote "以后这类事直接用"
python3 guanjia.py unfix <id> --quote "先问我再开"
python3 guanjia.py form <id> 程序 --quote "改成脚本自动检查"
python3 guanjia.py retire <id> --quote "这个流程不用了"

# 跨 Harness 习惯沉淀
python3 guanjia.py habit "发布公开代码前必须做密钥与路径扫描" --by antigravity
python3 guanjia.py habits                      # 刷新生成 习惯档案.md
```

---

## 仓库结构

```text
guanjia-skill/
├── SKILL.md             # 供 Claude Code / Codex / Antigravity 读取的管家角色规范
├── guanjia.py           # 零依赖 Python 3 CLI（路由 / 台账 / 升级检查 / 习惯档案）
├── routes.example.json  # 开箱即用的通用示例路由表
├── .gitignore           # 自动忽略私有 routes.json / ledger.jsonl / 习惯档案，防止误提交隐私
└── LICENSE              # MIT License
```

## 更多实战 Skill 与资源

欢迎访问我的个人网站与 AI 资源站：**[https://daijun.info/resources](https://daijun.info/resources)**，持续更新真机实测的 AI Skill、开源项目与避坑指南。
