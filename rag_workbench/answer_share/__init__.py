"""生成、打开和撤销带原文出处的回答分享页。"""

from .core import create_share, get_share, list_shares, render_share_html, revoke_share

__all__ = ["create_share", "get_share", "list_shares", "render_share_html", "revoke_share"]
