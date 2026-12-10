"""Shared Simplified Chinese formatting for command-line help."""

from __future__ import annotations

import argparse


_CHINESE_METAVARS = {
    "action": "操作",
    "answer": "答案序号",
    "collection": "资料集",
    "compute_type": "计算类型",
    "count": "数量",
    "deck_id": "卡组编号",
    "device": "设备",
    "dimension": "维度",
    "document": "资料编号",
    "document_a_id": "资料甲编号",
    "document_b_id": "资料乙编号",
    "export": "导出路径",
    "file": "文件",
    "file_type": "扩展名",
    "filter": "筛选条件",
    "format": "格式",
    "group_by": "分组列",
    "host": "地址",
    "limit": "行数",
    "markdown": "输出路径",
    "metric": "数值列",
    "model": "模型",
    "modified_after": "起始日期",
    "modified_before": "截止日期",
    "name": "名称",
    "new_name": "新名称",
    "operation": "操作",
    "output": "输出目录",
    "archive": "压缩包路径",
    "out": "输出路径",
    "path": "路径",
    "port": "端口",
    "query": "查询词",
    "question": "问题",
    "questions": "问题清单",
    "run_id": "运行编号",
    "session": "会话文件",
    "sheet": "工作表",
    "source": "资料",
    "table_arguments": "表格命令参数",
    "topic": "主题",
}


class ChineseHelpFormatter(argparse.HelpFormatter):
    def _format_usage(self, usage, actions, groups, prefix):
        return super()._format_usage(usage, actions, groups, "用法：\n" if prefix is None else prefix)

    def _get_default_metavar_for_optional(self, action):
        return _CHINESE_METAVARS.get(action.dest, super()._get_default_metavar_for_optional(action))

    def _get_default_metavar_for_positional(self, action):
        return _CHINESE_METAVARS.get(action.dest, super()._get_default_metavar_for_positional(action))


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
