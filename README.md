# Publish Skill to GitHub

把用户的一个想法或已有的本地 Skill，变成可开源的 GitHub 项目并发布：脚手架、`SKILL.md`、`agents/openai.yaml`、测试校验、README、MIT LICENSE、安全审计、Git/gh 检查与登录、建仓推送、Tag 与 Release、issue/PR 巡检。

> **别人的 Skill 是为了让你降本增效；这个 Skill 是为了让你能通过自己的创意去赚钱。**

大多数 Skill 帮你把已有的事做得更快、更省。这个 Skill 不帮你“省时间”，它帮你把脑子里的**鬼点子和创意**变成看得见、用得上、能持续积累的公开作品：从一句想法出发，生成规范的 Skill 项目，测试、审计、发布到 GitHub，配上 README、Tag 和 Release。

当你的创意变成一个别人可以搜索、安装、使用的开源项目，它就有了被看见、被认可、被付费的机会——个人品牌、合作邀约、咨询、定制开发，或者把某个点子继续做成产品。创意本身要有价值，但首先，它得先能被做出来、被发出去。

## 1. 项目解决什么问题

做一个开源 Skill 并不只是写一份 `SKILL.md`。从初始化目录、写触发描述、用真实输入测试、补全 README 和许可证，到检查有没有泄露 Token 或本地路径，再到安装 Git/gh、完成浏览器登录、确认公开范围、创建仓库、推送、打 Tag、发 Release、回复 issue 和审查 PR，中间有十几步容易遗漏，也容易在某个环节出错。

本 Skill 把这一整套流程固化成 Agent 可以自动执行的步骤和检查点：用户只需要说清楚自己的想法，并在“仓库名/公开范围”和“浏览器授权”这两个必须由本人决定的环节确认一下，其余操作由 Agent 带着校验和审计逐步完成。

## 2. 主要功能

- **从想法生成脚手架**：`scaffold` 子命令创建 `SKILL.md`、`agents/openai.yaml`、`LICENSE`、`.gitignore` 和最小目录结构；也兼容官方 `init_skill.py`。
- **Skill 校验**：`validate` 子命令检查 frontmatter（`name`、`description`、字符限制）、目录名和必要文件。
- **发布前安全审计**：`audit` 子命令扫描 Token/密钥、邮箱、本地绝对路径、临时/缓存文件和待办标记，先报告、后发布。
- **Git 与 GitHub CLI 检查**：`doctor` 子命令查看 git、gh 安装与登录状态；缺失时按操作系统给出官方安装方式，涉及管理员权限或系统修改先征求同意。
- **浏览器登录引导**：`gh auth login --web` 设备码流程，用户本人在浏览器输入一次性代码；不要求把密码或 Token 发到对话中。
- **一键发布**：`publish` 子命令创建 GitHub 仓库、添加 `origin`、推送 `main`，可选创建 `v0.1.0` 附注标签与 GitHub Release；不加 `--yes` 时只打印计划。
- **发布后巡检**：检查 issue 与 PR，给出是否需要修复或合并的建议，不自动合并。

## 3. 安装方法

本 Skill 是纯文本指令加一个只依赖 Python 标准库的辅助脚本，无需 `pip install` 或 `npm install`。

1. 把这个文件夹复制到你的 Agent 会加载的 skills 目录（保持 `SKILL.md` 位于文件夹顶层），例如项目内的 `skills/` 目录或个人 skills 目录。
2. 确认本机有 Python 3（仅辅助脚本需要）：
   ```bash
   python --version
   ```
3. 发布到 GitHub 时需要 `git` 和 GitHub CLI `gh`。如果还没安装，可以直接让 Agent 运行本 Skill，它会检查并按系统给出安装步骤；也可以自己安装：
   - Windows：Git for Windows 官方安装包；GitHub CLI 官方 Windows ZIP 或安装包
   - macOS：`brew install git gh` 或官方安装包
   - Linux：系统包管理器或 GitHub 官方 apt/dnf 仓库

## 4. 使用方法

### 推荐：直接对话使用

对 Agent 说一句：

```text
用 publish-skill-to-github 把这个想法做成开源 Skill 并发布到 GitHub：
<描述你的 Skill：名称、解决什么问题、输入输出、不支持什么、仓库名>
```

Agent 会依次完成并在关键节点暂停：

1. 确认需求、仓库名和公开范围（Public / Private）
2. 用脚本或官方初始化工具生成目录骨架
3. 编写 `SKILL.md`、`agents/openai.yaml`、`README.md`、`LICENSE`
4. 用多种输入测试并校验
5. 运行安全审计并报告结果
6. 检查/安装 Git 与 gh；未登录时给出设备码，由你本人在浏览器完成授权
7. 初始化 `main` 分支并提交
8. 列出发布计划，等你确认后创建仓库并推送
9. 按需创建 `v0.1.0` Tag 和 GitHub Release

### 直接用脚本（进阶）

在 Skill 文件夹下运行（`<skill-dir>` 换成实际路径）：

```bash
python scripts/skill_publisher.py doctor
python scripts/skill_publisher.py scaffold my-skill --path ./skills --description "做什么 + 何时使用"
python scripts/skill_publisher.py validate ./skills/my-skill
python scripts/skill_publisher.py audit ./skills/my-skill
python scripts/skill_publisher.py init ./skills/my-skill --message "Initial commit"
python scripts/skill_publisher.py publish ./skills/my-skill --repo my-skill --visibility public --yes
```

带 Tag 与 Release 的发布：

```bash
python scripts/skill_publisher.py publish ./skills/my-skill --repo my-skill --visibility public \
  --tag v0.1.0 --title "v0.1.0 — My Skill 首个版本" --notes-file release-notes.md --yes
```

`publish` 不加 `--yes` 只打印发布计划，不会创建仓库或推送。

### 分步提示词

不想自动执行时，可以直接复制 [`references/prompt-templates.md`](references/prompt-templates.md) 中的提示词，按顺序交给任意 Agent。

## 5. 输入输出示例

### 输入

```text
用 publish-skill-to-github 把这个想法做成开源 Skill 并发布到 GitHub：
做一个“会议纪要转行动项”的 Skill：输入会议纪要文本，输出负责人、截止时间、任务清单；
没有明确负责人的写“待定”；仓库名 meeting-actions-to-todos，公开。
```

### 输出（示意）

```text
已完成并发布 meeting-actions-to-todos：

- 本地项目：./skills/meeting-actions-to-todos
  - SKILL.md（含触发描述、工作流、输出模板、自检清单）
  - agents/openai.yaml
  - README.md（问题、功能、安装、使用、输入输出示例）
  - LICENSE（MIT）
- 校验：validate 通过；审计：未发现 Token、隐私、绝对路径、临时文件
- 仓库：https://github.com/<owner>/meeting-actions-to-todos （Public，main）
- 发布：v0.1.0 Tag + Release
- 后续巡检：0 个 issue，0 个 PR
```

当仓库名或可见性未得到你的确认时，Agent 会停在发布前，不会创建远程仓库。

## 文件结构

```
publish-skill-to-github/
├── SKILL.md                       # 主流程与安全规则
├── agents/
│   └── openai.yaml                # 界面展示信息
├── scripts/
│   └── skill_publisher.py         # scaffold / validate / audit / init / doctor / publish
├── references/
│   └── prompt-templates.md        # 分步提示词模板
├── LICENSE                        # MIT
└── README.md
```

## License

[MIT License](LICENSE)