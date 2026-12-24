#!/usr/bin/env python3
"""Helper for scaffolding, validating, auditing and publishing an open-source Agent Skill.

Subcommands:
  scaffold  Create a new Skill folder (SKILL.md, agents/openai.yaml, LICENSE, .gitignore)
  validate  Check SKILL.md frontmatter and required files
  audit     Scan a Skill folder for secrets, privacy leaks, absolute paths and junk files
  init      Initialize a git repository on main and create the first commit
  doctor    Show git / gh installation and gh auth status
  publish   Create the GitHub repository, push main, and optionally tag + release

Only the Python standard library is required.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_FRONTMATTER_KEYS = {"name", "description", "license", "allowed-tools", "metadata"}
JUNK_DIR_NAMES = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", "node_modules", ".venv", "venv"}
JUNK_FILE_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
JUNK_FILE_PATTERNS = ("~$",)
JUNK_SUFFIXES = (".pyc", ".pyo", ".log", ".tmp", ".bak", ".swp")

PLACEHOLDER_EMAIL = "skill-contributors" + "@" + "users.noreply.github.com"


def run(cmd, cwd=None, check=False, capture=False):
    kwargs = {"cwd": cwd, "text": True}
    if capture:
        kwargs["capture_output"] = True
    result = subprocess.run(cmd, **kwargs)
    if check and result.returncode != 0:
        raise SystemExit(result.returncode)
    return result


def git_available():
    return shutil.which("git")


def gh_available():
    return shutil.which("gh")


def parse_frontmatter(text):
    if not text.startswith("---"):
        return None, "SKILL.md 开头缺少 YAML frontmatter（---）"
    match = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.DOTALL)
    if not match:
        return None, "frontmatter 格式不正确，应为 --- 包裹的 YAML"
    data = {}
    for raw in match.group(1).splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = value[1:-1]
        elif len(value) >= 2 and value[0] == "'" and value[-1] == "'":
            value = value[1:-1].replace("''", "'")
        data[key] = value
    return data, None


def validate_skill(skill_dir: Path):
    errors, warnings = [], []
    skill_md = skill_dir / "SKILL.md"
    if not skill_dir.is_dir():
        return ["目录不存在: %s" % skill_dir], warnings
    if not skill_md.is_file():
        return ["缺少 SKILL.md"], warnings
    text = skill_md.read_text(encoding="utf-8", errors="ignore")
    fm, err = parse_frontmatter(text)
    if err:
        return [err], warnings
    extra = set(fm) - ALLOWED_FRONTMATTER_KEYS
    if extra:
        errors.append("frontmatter 含未允许字段: %s" % ", ".join(sorted(extra)))
    name = str(fm.get("name", "")).strip()
    if not name:
        errors.append("缺少 name 字段")
    else:
        if not re.match(r"^[a-z0-9-]+$", name):
            errors.append("name 只能包含小写字母、数字和连字符: %s" % name)
        if name.startswith("-") or name.endswith("-") or "--" in name:
            errors.append("name 不能以连字符开头/结尾或包含连续连字符")
        if len(name) > 64:
            errors.append("name 超过 64 个字符")
        if name != skill_dir.name:
            warnings.append("name (%s) 与目录名 (%s) 不一致" % (name, skill_dir.name))
    desc = str(fm.get("description", "")).strip()
    if not desc:
        errors.append("缺少 description 字段")
    else:
        if len(desc) > 1024:
            errors.append("description 超过 1024 个字符 (%d)" % len(desc))
        if "<" in desc or ">" in desc:
            errors.append("description 不能包含尖括号 < 或 >")
        if desc.upper().startswith("待填写"):
            errors.append("description 仍是占位内容")
    yaml_path = skill_dir / "agents" / "openai.yaml"
    if not yaml_path.is_file():
        warnings.append("建议添加 agents/openai.yaml 以提供界面展示信息")
    else:
        yaml_text = yaml_path.read_text(encoding="utf-8", errors="ignore")
        for key in ("display_name", "short_description", "default_prompt"):
            if key + ":" not in yaml_text:
                warnings.append("agents/openai.yaml 缺少 %s" % key)
    return errors, warnings


def cmd_validate(args):
    errors, warnings = validate_skill(Path(args.dir).resolve())
    for w in warnings:
        print("WARN: " + w)
    if errors:
        for e in errors:
            print("ERROR: " + e)
        print("Skill 校验失败")
        return 1
    print("Skill is valid!")
    return 0


def build_audit_patterns():
    slash = "/"
    secret_keywords = "|".join(["api[_-]?key", "access[_-]?secret", "secret[_-]?key", "auth[_-]?token", "passwd", "password", "secret", "token"])
    patterns = [
        ("secret", "疑似密钥/Token", re.compile("AKIA" + r"[0-9A-Z]{16}")),
        ("secret", "疑似 GitHub Token", re.compile(r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{20,}")),
        ("secret", "疑似 sk- 开头密钥", re.compile("s" + "k-" + r"[A-Za-z0-9]{20,}")),
        ("secret", "疑似私钥文件内容", re.compile("-----BEGIN " + r"[A-Z ]*PRIVATE KEY-----")),
        ("secret", "疑似硬编码凭据赋值", re.compile(r"(?i)\b(?:" + secret_keywords + r")\b\s*[:=]\s*['\"]?[A-Za-z0-9_\-\.]{12,}")),
        ("privacy", "疑似邮箱地址", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")),
        ("path", "疑似 Windows 绝对路径", re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]")),
        ("path", "疑似 macOS 用户目录绝对路径", re.compile(slash + "Users" + slash + r"[A-Za-z0-9._-]+")),
        ("path", "疑似 Linux 用户目录绝对路径", re.compile(slash + "home" + slash + r"[A-Za-z0-9._-]+")),
        ("unfinished", "疑似待办标记", re.compile(r"\b(?:" + "TO" + "DO" + "|FIX" + "ME" + "|" + "X" * 3 + r")\b")),
    ]
    return patterns


def is_probably_binary(path: Path):
    try:
        with path.open("rb") as f:
            chunk = f.read(1024)
        return b"\x00" in chunk
    except OSError:
        return True


def audit_dir(skill_dir: Path):
    findings = []
    if not skill_dir.is_dir():
        findings.append({"type": "error", "rule": "目录不存在", "file": str(skill_dir), "line": 0, "text": ""})
        return findings
    patterns = build_audit_patterns()
    for root, dirs, files in os.walk(skill_dir):
        for d in list(dirs):
            full = Path(root) / d
            rel = full.relative_to(skill_dir).as_posix()
            if d in JUNK_DIR_NAMES:
                if d != ".git":
                    findings.append({"type": "junk", "rule": "临时/缓存目录", "file": rel, "line": 0, "text": ""})
                dirs.remove(d)
        for fn in files:
            full = Path(root) / fn
            rel = full.relative_to(skill_dir).as_posix()
            if fn in JUNK_FILE_NAMES or fn.startswith(JUNK_FILE_PATTERNS) or fn.lower().endswith(JUNK_SUFFIXES):
                findings.append({"type": "junk", "rule": "临时/垃圾文件", "file": rel, "line": 0, "text": ""})
                continue
            if is_probably_binary(full) or full.stat().st_size > 2 * 1024 * 1024:
                continue
            try:
                lines = full.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for lineno, line in enumerate(lines, 1):
                for kind, rule, regex in patterns:
                    if regex.search(line):
                        findings.append({"type": kind, "rule": rule, "file": rel, "line": lineno, "text": line.strip()[:160]})
    return findings


def cmd_audit(args):
    skill_dir = Path(args.dir).resolve()
    findings = audit_dir(skill_dir)
    if args.json:
        print(json.dumps(findings, ensure_ascii=False, indent=2))
    else:
        if not findings:
            print("审计通过：未发现 Token、隐私、绝对路径、临时文件或待办标记。")
        for f in findings:
            loc = f["file"] + ((":" + str(f["line"])) if f["line"] else "")
            print("[%s] %s | %s | %s" % (f["type"], f["rule"], loc, f["text"]))
        if findings:
            print("\n共发现 %d 处，请逐条确认或修复后再发布。" % len(findings))
    return 1 if findings else 0


def cmd_scaffold(args):
    name = args.name.strip()
    if not re.match(r"^[a-z0-9-]+$", name) or name.startswith("-") or name.endswith("-") or "--" in name or len(name) > 64:
        print("ERROR: skill 名称需为小写字母、数字和连字符组成，长度不超过 64，且不能以连字符开头/结尾或连续连字符")
        return 1
    parent = Path(args.path).resolve()
    skill_dir = parent / name
    if skill_dir.exists():
        print("ERROR: 目录已存在: %s" % skill_dir)
        return 1
    parent.mkdir(parents=True, exist_ok=True)
    (skill_dir / "agents").mkdir(parents=True)
    (skill_dir / "references").mkdir(exist_ok=True)
    (skill_dir / "scripts").mkdir(exist_ok=True)
    title = args.title or " ".join(w.capitalize() for w in name.split("-"))
    desc = args.description or "待填写：说明这个 Skill 做什么，以及用户在什么场景下应该使用它。"
    skill_md = (
        "---\n"
        "name: %s\n"
        'description: "%s"\n'
        "license: MIT\n"
        "---\n\n"
        "# %s\n\n"
        "## 目标\n\n"
        "用一两句话说明这个 Skill 为 Agent 增加什么能力。\n\n"
        "## 工作流程\n\n"
        "1. 读取输入并确认边界。\n"
        "2. 按步骤执行核心任务。\n"
        "3. 自检后输出结果。\n\n"
        "## 输出格式\n\n"
        "在这里写清输出的结构或模板。\n"
    ) % (name, desc.replace('"', '\\"'), title)
    (skill_dir / "SKILL.md").write_text(skill_md, encoding="utf-8", newline="\n")
    yaml_text = (
        "interface:\n"
        '  display_name: "%s"\n'
        '  short_description: "%s"\n'
        '  default_prompt: "使用 $%s 帮我完成这个任务。"\n'
    ) % (title, desc.replace('"', '\\"')[:80], name)
    (skill_dir / "agents" / "openai.yaml").write_text(yaml_text, encoding="utf-8", newline="\n")
    year = datetime.now(timezone.utc).year
    license_text = (
        "MIT License\n\n"
        "Copyright (c) %d %s contributors\n\n"
        "Permission is hereby granted, free of charge, to any person obtaining a copy\n"
        "of this software and associated documentation files (the \"Software\"), to deal\n"
        "in the Software without restriction, including without limitation the rights\n"
        "to use, copy, modify, merge, publish, distribute, sublicense, and/or sell\n"
        "copies of the Software, and to permit persons to whom the Software is\n"
        "furnished to do so, subject to the following conditions:\n\n"
        "The above copyright notice and this permission notice shall be included in all\n"
        "copies or substantial portions of the Software.\n\n"
        "THE SOFTWARE IS PROVIDED \"AS IS\", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR\n"
        "IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,\n"
        "FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE\n"
        "AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER\n"
        "LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,\n"
        "OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE\n"
        "SOFTWARE.\n"
    ) % (year, name)
    (skill_dir / "LICENSE").write_text(license_text, encoding="utf-8", newline="\n")
    (skill_dir / ".gitignore").write_text("__pycache__/\n*.pyc\n.DS_Store\nThumbs.db\n*.log\n", encoding="utf-8", newline="\n")
    readme_text = (
        "# %s\n\n"
        "%s\n\n"
        "## 1. 项目解决什么问题\n\n待填写。\n\n"
        "## 2. 主要功能\n\n- 待填写。\n\n"
        "## 3. 安装方法\n\n把本文件夹复制到 Agent 的 skills 目录，保持 SKILL.md 位于顶层。\n\n"
        "## 4. 使用方法\n\n用触发语让 Agent 使用本 Skill，或粘贴输入内容。\n\n"
        "## 5. 输入输出示例\n\n待填写：给出真实可运行的输入与对应输出。\n\n"
        "## License\n\nMIT\n"
    ) % (title, desc)
    (skill_dir / "README.md").write_text(readme_text, encoding="utf-8", newline="\n")
    print("已创建 Skill 目录: %s" % skill_dir)
    print("下一步：完善 SKILL.md、agents/openai.yaml、README.md，并运行 validate 与 audit。")
    return 0


def cmd_init(args):
    skill_dir = Path(args.dir).resolve()
    if not (skill_dir / "SKILL.md").is_file():
        print("ERROR: 目录下没有 SKILL.md，请确认这是 Skill 项目根目录")
        return 1
    if not git_available():
        print("ERROR: 未找到 git，请先安装 Git")
        return 1
    if not (skill_dir / ".git").exists():
        run(["git", "init", "-b", "main"], cwd=skill_dir, check=True)
    name_proc = subprocess.run(["git", "config", "user.name"], cwd=skill_dir, text=True, capture_output=True)
    email_proc = subprocess.run(["git", "config", "user.email"], cwd=skill_dir, text=True, capture_output=True)
    if not name_proc.stdout.strip():
        run(["git", "config", "user.name", args.author_name or PLACEHOLDER_EMAIL.split("@")[0]], cwd=skill_dir, check=True)
    if not email_proc.stdout.strip():
        run(["git", "config", "user.email", args.author_email or PLACEHOLDER_EMAIL], cwd=skill_dir, check=True)
    run(["git", "add", "-A"], cwd=skill_dir, check=True)
    status = subprocess.run(["git", "status", "--porcelain"], cwd=skill_dir, text=True, capture_output=True)
    if not status.stdout.strip():
        print("没有待提交的改动。")
        return 0
    run(["git", "commit", "-m", args.message], cwd=skill_dir, check=True)
    log = subprocess.run(["git", "log", "--oneline", "-1"], cwd=skill_dir, text=True, capture_output=True)
    print("已提交: %s" % log.stdout.strip())
    return 0


def cmd_doctor(_args):
    git_path = git_available()
    gh_path = gh_available()
    print("git: %s" % (git_path or "未安装"))
    if git_path:
        run(["git", "--version"])
    print("gh: %s" % (gh_path or "未安装"))
    if gh_path:
        run(["gh", "--version"])
        print("--- gh auth status ---")
        auth = run(["gh", "auth", "status"])
        print("auth_ok=%s" % (auth.returncode == 0))
    return 0


def cmd_publish(args):
    skill_dir = Path(args.dir).resolve()
    if not args.yes:
        print("即将执行发布操作（未加 --yes，尚未执行）：")
        print("  - 仓库名称: %s" % args.repo)
        print("  - 可见性: %s" % args.visibility)
        print("  - 项目目录: %s" % skill_dir)
        print("  - 远程名称: origin，分支: main")
        if args.tag:
            print("  - 创建并推送标签: %s" % args.tag)
            if args.title:
                print("  - 创建 GitHub Release: %s" % args.title)
        print("请先让用户确认仓库名称、公开范围和操作，再加 --yes 重新运行。")
        return 2
    if not git_available() or not gh_available():
        print("ERROR: 需要先安装 git 和 GitHub CLI (gh)")
        return 1
    if not (skill_dir / ".git").exists():
        print("ERROR: 尚未初始化 Git 仓库，请先运行 init 子命令")
        return 1
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=skill_dir, text=True, capture_output=True).stdout.strip()
    if branch != "main":
        print("ERROR: 当前分支是 %s，请先切换到 main" % (branch or "(detached)"))
        return 1
    status = subprocess.run(["git", "status", "--porcelain"], cwd=skill_dir, text=True, capture_output=True).stdout.strip()
    if status:
        print("ERROR: 工作区有未提交的改动，请先提交：\n%s" % status)
        return 1
    auth = subprocess.run(["gh", "auth", "status"], text=True, capture_output=True)
    if auth.returncode != 0:
        print("ERROR: gh 尚未登录。请先运行 gh auth login，并由用户本人在浏览器完成授权。")
        print(auth.stdout + auth.stderr)
        return 1
    remotes = subprocess.run(["git", "remote"], cwd=skill_dir, text=True, capture_output=True).stdout.split()
    if "origin" in remotes:
        print("ERROR: 已存在 origin 远程，请确认是否已发布过")
        return 1
    owner = subprocess.run(["gh", "api", "user", "--jq", ".login"], text=True, capture_output=True).stdout.strip()
    if not owner:
        print("ERROR: 无法获取 GitHub 用户名")
        return 1
    exists = subprocess.run(["gh", "repo", "view", "%s/%s" % (owner, args.repo)], text=True, capture_output=True)
    if exists.returncode == 0:
        print("ERROR: 仓库 %s/%s 已存在" % (owner, args.repo))
        return 1
    visibility_flag = "--public" if args.visibility == "public" else "--private"
    print("创建仓库 %s/%s (%s)..." % (owner, args.repo, args.visibility))
    created = run(["gh", "repo", "create", args.repo, visibility_flag, "--source", ".", "--remote", "origin"], cwd=skill_dir)
    if created.returncode != 0:
        return created.returncode
    pushed = run(["git", "push", "-u", "origin", "main"], cwd=skill_dir)
    if pushed.returncode != 0:
        return pushed.returncode
    if args.tag:
        tag_exists = subprocess.run(["git", "rev-parse", "-q", "--verify", "refs/tags/" + args.tag], cwd=skill_dir, text=True, capture_output=True)
        if tag_exists.returncode != 0:
            msg = args.tag_message or ("%s: initial release" % args.tag)
            run(["git", "tag", "-a", args.tag, "-m", msg], cwd=skill_dir, check=True)
        run(["git", "push", "origin", args.tag], cwd=skill_dir, check=True)
        if args.title or args.notes_file or args.notes:
            rel_cmd = ["gh", "release", "create", args.tag, "--verify-tag"]
            if args.title:
                rel_cmd += ["--title", args.title]
            if args.notes_file:
                rel_cmd += ["--notes-file", str(Path(args.notes_file).resolve())]
            elif args.notes:
                rel_cmd += ["--notes", args.notes]
            else:
                rel_cmd += ["--generate-notes"]
            result = run(rel_cmd, cwd=skill_dir)
            if result.returncode != 0:
                return result.returncode
    url = subprocess.run(["gh", "repo", "view", args.repo, "--json", "url", "--jq", ".url"], cwd=skill_dir, text=True, capture_output=True).stdout.strip()
    print("发布完成: %s" % (url or ("https://github.com/%s/%s" % (owner, args.repo))))
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Scaffold, validate, audit and publish an Agent Skill to GitHub.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("scaffold", help="创建新的 Skill 目录骨架")
    p.add_argument("name", help="Skill 名称（小写字母、数字、连字符）")
    p.add_argument("--path", required=True, help="父目录，Skill 将创建在 <path>/<name>")
    p.add_argument("--description", default="", help="Skill 的 description（做什么 + 何时使用）")
    p.add_argument("--title", default="", help="界面显示名称")
    p.set_defaults(func=cmd_scaffold)

    p = sub.add_parser("validate", help="校验 SKILL.md frontmatter 与必要文件")
    p.add_argument("dir")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("audit", help="扫描敏感信息、隐私、绝对路径、临时文件")
    p.add_argument("dir")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("init", help="初始化 main 分支并创建首次提交")
    p.add_argument("dir")
    p.add_argument("--message", default="Initial commit")
    p.add_argument("--author-name", default="")
    p.add_argument("--author-email", default="")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("doctor", help="检查 git / gh / 登录状态")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("publish", help="创建 GitHub 仓库并推送 main（可同时创建 tag 与 Release）")
    p.add_argument("dir")
    p.add_argument("--repo", required=True, help="GitHub 仓库名称")
    p.add_argument("--visibility", choices=["public", "private"], default="public")
    p.add_argument("--tag", default="", help="例如 v0.1.0")
    p.add_argument("--tag-message", default="")
    p.add_argument("--title", default="", help="Release 标题")
    p.add_argument("--notes-file", default="")
    p.add_argument("--notes", default="")
    p.add_argument("--yes", action="store_true", help="用户已确认仓库名称与可见性后才可加此参数")
    p.set_defaults(func=cmd_publish)
    return parser


def main():
    parser = build_parser()
    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()