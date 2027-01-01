# SPDX-License-Identifier: AGPL-3.0-or-later
"""Read the bundled DAS Keyboard layout XML files.

The app always loads the layout XML copies under ``assets/layouts``. This
module only parses the XML at runtime and never modifies the files.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping
from xml.parsers import expat

from .paths import asset_path

UNICODE_LAYOUT_FILE = "03 Unicode.xml"
CLASSIC_LAYOUT_FILE = "01 Classic.xml"


@dataclass(frozen=True, slots=True)
class KeyMapping:
    """What one Windows virtual-key code produces in a layout."""

    vk: int
    normal: str
    shift: str
    normal_option: str = ""
    shift_option: str = ""


@dataclass(frozen=True, slots=True)
class Shortcut:
    alt: bool
    ctrl: bool
    shift: bool
    key_code: int


@dataclass(frozen=True, slots=True)
class JukRule:
    """One sequence replacement rule from the <Juks> section."""

    seq: str
    out: str


@dataclass(frozen=True, slots=True)
class Layout:
    name: str
    icon_name: str
    shortcut: Shortcut
    keys: Mapping[int, KeyMapping]
    juks: Mapping[str, str]
    juk_rules: tuple[JukRule, ...]
    max_juk_len: int
    source_path: Path


def bundled_layouts_dir() -> Path:
    """Return the layout folder bundled with DAS Keyboard."""

    return asset_path("layouts")


def default_layouts_dir() -> Path:
    """Return the bundled folder containing the runtime layout XML files."""

    return bundled_layouts_dir()


class _XmlNode:
    __slots__ = ("tag", "attrib", "text", "children")

    def __init__(self, tag: str, attrib: dict[str, str]) -> None:
        self.tag = tag
        self.attrib = attrib
        self.text = ""
        self.children: list[_XmlNode] = []


def _parse_xml(source: Path) -> _XmlNode:
    """Parse layout XML with expat directly to keep startup imports small."""

    root: _XmlNode | None = None
    stack: list[_XmlNode] = []

    def start(name: str, attrs: dict[str, str]) -> None:
        nonlocal root
        node = _XmlNode(name, attrs)
        if stack:
            stack[-1].children.append(node)
        else:
            root = node
        stack.append(node)

    def end(_name: str) -> None:
        stack.pop()

    def data(text: str) -> None:
        if stack:
            stack[-1].text += text

    parser = expat.ParserCreate()
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = data
    parser.Parse(source.read_bytes(), True)
    if root is None:
        raise ValueError(f"Empty layout XML: {source}")
    return root


def _child(parent: _XmlNode | None, tag: str) -> _XmlNode | None:
    if parent is None:
        return None
    for child in parent.children:
        if child.tag == tag:
            return child
    return None


def _children(parent: _XmlNode | None, tag: str) -> list[_XmlNode]:
    if parent is None:
        return []
    return [child for child in parent.children if child.tag == tag]


def _element_text(parent: _XmlNode, tag: str) -> str:
    child = _child(parent, tag)
    if child is None:
        return ""
    return child.text


def _parse_bool(text: str) -> bool:
    return text.strip().lower() == "true"


def load_layout(path: str | os.PathLike[str]) -> Layout:
    """Parse one DAS Keyboard layout XML file into a Layout object."""

    source = Path(path)
    if not source.is_file():
        raise FileNotFoundError(f"Layout XML not found: {source}")

    root = _parse_xml(source)
    if root.tag != "KeyLayout":
        raise ValueError(f"Not a DAS Keyboard KeyLayout file: {source}")

    shortcut_node = _child(root, "Shortcut")
    if shortcut_node is None:
        raise ValueError(f"Missing <Shortcut> in {source}")
    shortcut = Shortcut(
        alt=_parse_bool(_element_text(shortcut_node, "Alt")),
        ctrl=_parse_bool(_element_text(shortcut_node, "Ctrl")),
        shift=_parse_bool(_element_text(shortcut_node, "Shift")),
        key_code=int(_element_text(shortcut_node, "KeyCode")),
    )

    keys: dict[int, KeyMapping] = {}
    for key_node in _children(_child(root, "Keys"), "Key"):
        vk = int(key_node.attrib["KeyCode"])
        if vk in keys:
            raise ValueError(f"Duplicate KeyCode {vk} in {source}")
        # Do not strip: spaces are meaningful in key output and Juk rules.
        keys[vk] = KeyMapping(
            vk=vk,
            normal=_element_text(key_node, "Normal"),
            shift=_element_text(key_node, "Shift"),
            normal_option=key_node.attrib.get("Normal_Option", ""),
            shift_option=key_node.attrib.get("Shift_Option", ""),
        )

    juks: dict[str, str] = {}
    rules: list[JukRule] = []
    for juk_node in _children(_child(root, "Juks"), "Juk"):
        seq = _element_text(juk_node, "Seq")
        out = _element_text(juk_node, "Out")
        if not seq:
            raise ValueError(f"Empty Juk sequence in {source}")
        if seq in juks:
            raise ValueError(f"Duplicate Juk sequence {seq!r} in {source}")
        juks[seq] = out
        rules.append(JukRule(seq=seq, out=out))

    # Longest first, keeping the XML order for equal lengths.
    rules.sort(key=lambda rule: -len(rule.seq))
    max_len = max((len(rule.seq) for rule in rules), default=0)
    return Layout(
        name=_element_text(root, "Name"),
        icon_name=_element_text(root, "IconName"),
        shortcut=shortcut,
        keys=keys,
        juks=juks,
        juk_rules=tuple(rules),
        max_juk_len=max_len,
        source_path=source,
    )


def load_unicode_layout(layouts_dir: str | os.PathLike[str] | None = None) -> Layout:
    base = Path(layouts_dir) if layouts_dir is not None else default_layouts_dir()
    return load_layout(base / UNICODE_LAYOUT_FILE)


def load_classic_layout(layouts_dir: str | os.PathLike[str] | None = None) -> Layout:
    base = Path(layouts_dir) if layouts_dir is not None else default_layouts_dir()
    return load_layout(base / CLASSIC_LAYOUT_FILE)
