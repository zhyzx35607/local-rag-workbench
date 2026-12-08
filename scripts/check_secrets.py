"""检查提交历史和工作区，输出不包含密钥原值。需要已安装 gitleaks。"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_NAME = re.compile(r"(?:API_KEY|TOKEN|PASSWORD|SECRET|CREDENTIAL)(?:_|$)", re.I)
ENV_TEMPLATES = {".env.example", ".env.sample", ".env.template"}


def git_paths(*arguments: str) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z", *arguments], cwd=ROOT, check=True, capture_output=True
    )
    return [Path(os.fsdecode(name)) for name in result.stdout.split(b"\0") if name]


def main() -> int:
    executable = shutil.which("gitleaks")
    if not executable:
        print("缺少 gitleaks；请先安装 https://github.com/gitleaks/gitleaks，再重新检查。", file=sys.stderr)
        return 2

    tracked = git_paths()
    workspace = sorted(set(tracked + git_paths("--others", "--exclude-standard")))
    problems = []
    for path in tracked:
        if (path.name == ".env" or path.name.startswith(".env.")) and path.name not in ENV_TEMPLATES:
            problems.append(f"禁止提交真实环境配置文件：{path}")

    # 检查本次进程实际持有的密钥；只报告变量名和文件路径。
    secrets = {
        name: value.encode()
        for name, value in os.environ.items()
        if SECRET_NAME.search(name) and len(value) >= 8
    }
    with tempfile.TemporaryDirectory(prefix="rag-secret-check-") as directory:
        snapshot = Path(directory)
        for path in workspace:
            source = ROOT / path
            if not source.is_file() or source.is_symlink():
                continue
            data = source.read_bytes()
            for name, value in secrets.items():
                if value in data:
                    problems.append(f"文件包含当前环境密钥 {name} 的原值：{path}")
            destination = snapshot / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(data)

        failed = bool(problems)
        for problem in problems:
            print(problem, file=sys.stderr)
        for label, arguments in (
            ("Git 提交历史", ["--source", str(ROOT), "--log-opts=--all"]),
            ("工作区资料和代码", ["--no-git", "--source", str(snapshot)]),
        ):
            print(f"正在检查{label}……", flush=True)
            result = subprocess.run(
                [executable, "detect", "--redact", "--no-banner", *arguments],
                cwd=ROOT,
                check=False,
                capture_output=True,
            )
            if result.returncode:
                # gitleaks 原始输出可能含命中的整行，统一隐藏并让检查失败。
                print(f"{label}检查失败（退出码 {result.returncode}）；请用 gitleaks --redact 在本机核查。", file=sys.stderr)
                failed = True
            else:
                print(f"{label}检查通过。")
    if not failed:
        print("脱敏与密钥检查通过，未发现当前环境密钥原值。")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
