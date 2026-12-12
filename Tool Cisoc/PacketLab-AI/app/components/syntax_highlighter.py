"""Cisco IOS / ASA CLI syntax highlighter for QPlainTextEdit."""

from __future__ import annotations

import re

from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat


class CiscoIOSHighlighter(QSyntaxHighlighter):
    """Highlights Cisco IOS/ASA configuration syntax cleanly."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._rules: list[tuple[re.Pattern[str], QTextCharFormat]] = []

        def fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        # Comments
        self._rules.append((re.compile(r"^\s*!.*$"), fmt("#6C86A3", italic=True)))
        # Section headers
        self._rules.append(
            (
                re.compile(
                    r"^\s*(?:interface|router|vlan|ip\s+dhcp\s+pool|ip\s+access-list|line|hostname|banner)\b.*$",
                    re.I,
                ),
                fmt("#58A6FF", bold=True),
            )
        )
        # Keywords
        self._rules.append(
            (
                re.compile(
                    r"\b(?:ip|ipv6|address|switchport|mode|access|trunk|allowed|native|encapsulation|dot1Q|"
                    r"network|area|route|nat|inside|outside|overload|static|permit|deny|no|shutdown|"
                    r"enable|secret|username|password|ssh|version|spanning-tree|port-security|"
                    r"channel-group|default-gateway|default-router|dns-server|excluded-address|clock\s+rate)\b",
                    re.I,
                ),
                fmt("#E9A23B", bold=True),
            )
        )
        # IPv4 addresses
        self._rules.append((re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}(?:/\d{1,2})?\b"), fmt("#6EE7B7")))
        # Interfaces
        self._rules.append(
            (
                re.compile(r"\b(?:GigabitEthernet|FastEthernet|Ethernet|Serial|Vlan|Loopback|Port-channel)\S+", re.I),
                fmt("#C4B5FD"),
            )
        )

    def highlightBlock(self, text: str) -> None:
        for rx, fmt in self._rules:
            for m in rx.finditer(text):
                self.setFormat(m.start(), m.end() - m.start(), fmt)
