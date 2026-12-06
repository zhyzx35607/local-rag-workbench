"""Shared Simplified Chinese formatting for command-line help."""

from __future__ import annotations

import argparse


class ChineseHelpFormatter(argparse.HelpFormatter):
    def _format_usage(self, usage, actions, groups, prefix):
        return super()._format_usage(usage, actions, groups, "用法：\n" if prefix is None else prefix)


class ChineseArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, add_help: bool = True, **kwargs):
        kwargs["formatter_class"] = ChineseHelpFormatter
        super().__init__(*args, add_help=False, **kwargs)
        self._positionals.title = "位置参数"
        self._optionals.title = "选项"
        if add_help:
            self.add_argument("-h", "--help", action="help", help="显示此帮助信息并退出")

    def error(self, message: str) -> None:
        self.exit(2, f"{self.prog}: 参数错误：{message}\n请使用 --help 查看用法。\n")
