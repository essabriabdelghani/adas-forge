"""Étape 2 — Parseur déterministe de diagrammes Mermaid `flowchart` → SystemModel.

Aucun LLM ici : c'est le « juge » qui doit être fiable et reproductible.
Syntaxe supportée : nœuds [..] (..) ([..]) [[..]] ((..)) {..}, arêtes -->, ---, -.->, ==>,
étiquettes -->|txt| ou -- txt -->, chaînes A --> B --> C, groupes A & B, classes :::sensor
et lignes `class A,B sensor`.
"""
from __future__ import annotations

import re

from app.domain.models import Block, BlockKind, Issue, Link, SystemModel

_OPENERS = [("[[", "]]"), ("((", "))"), ("([", "])"), ("[(", ")]"), ("{{", "}}"),
            ("[", "]"), ("(", ")"), ("{", "}"), (">", "]")]
_EDGE = re.compile(r"\s*(<)?(-{2,}>|={2,}>|-\.+->|-{2,}|={2,}|-\.+-)(?:\|([^|]*)\|)?\s*")
_ID = re.compile(r"[A-Za-z_]\w*")
_LABEL_START = re.compile(r"--\s+[^->|\s]")
_SKIP = ("classdef", "style", "linkstyle", "subgraph", "end", "direction", "click", "%%")

_KEYWORDS: dict[BlockKind, tuple[str, ...]] = {
    BlockKind.sensor: ("radar", "camera", "lidar", "ultraso", "sensor", "imu", "gps"),
    BlockKind.actuator: ("brake", "actuator", "steering", "throttle", "motor", "eps", "esc"),
    BlockKind.hmi: ("hmi", "display", "warning", "alert", "cluster", "buzzer", "haptic"),
    BlockKind.actor: ("driver", "pedestrian", "user", "operator", "environment"),
    BlockKind.controller: ("controller", "ecu", "fusion", "planner", "logic", "aeb", "lka", "acc"),
}


def infer_kind(label: str) -> BlockKind:
    low = label.lower()
    for kind in (BlockKind.hmi, BlockKind.actuator, BlockKind.sensor, BlockKind.actor, BlockKind.controller):
        if any(k in low for k in _KEYWORDS[kind]):
            return kind
    return BlockKind.other


def _parse_node(s: str, i: int) -> tuple[tuple[str, str | None, str | None], int] | None:
    m = _ID.match(s, i)
    if not m:
        return None
    node_id, i, label = m.group(0), m.end(), None
    for op, cl in _OPENERS:
        if s.startswith(op, i):
            j = i + len(op)
            if s.startswith('"', j):
                end = s.find('"', j + 1)
                if end == -1:
                    return None
                label, j = s[j + 1:end], end + 1
                if not s.startswith(cl, j):
                    return None
                i = j + len(cl)
            else:
                end = s.find(cl, j)
                if end == -1:
                    return None
                label, i = s[j:end], end + len(cl)
            break
    cls = None
    if s.startswith(":::", i):
        m2 = _ID.match(s, i + 3)
        if m2:
            cls, i = m2.group(0), m2.end()
    return (node_id, label.strip() if label else None, cls), i


def _parse_group(s: str, i: int):
    nodes = []
    while True:
        res = _parse_node(s, i)
        if not res:
            return None
        node, i = res
        nodes.append(node)
        m = re.compile(r"\s*&\s*").match(s, i)
        if not m:
            return nodes, i
        i = m.end()


def _class_statement(line: str) -> tuple[list[str], str] | None:
    """`class a,b name;` assigns a class to nodes. Split on spaces, so long input costs linear time."""
    head, *rest = line.removesuffix(";").split() or [""]
    if head != "class" or len(rest) < 2 or not all(re.fullmatch(r"[\w,]+", part) for part in rest) or "," in rest[-1]:
        return None
    return re.split(r"[,\s]+", " ".join(rest[:-1])), rest[-1]


def _inline_labels(line: str) -> str:
    """`A -- text --> B` means `A -->|text| B`. Each arrow is searched once, back to the previous `>`."""
    *heads, tail = line.split("-->")
    out = []
    for head in heads:
        start = head.rfind(">") + 1
        mark = _LABEL_START.search(head, start)
        if mark and head[-1].isspace():
            out.append(f"{head[:mark.start()]}-->|{head[mark.end() - 1:].rstrip()}|")
        else:
            out.append(head + "-->")
    return "".join(out) + tail


def _clean(label: str) -> str:
    return re.sub(r"<br\s*/?>", " ", label).replace("\\n", " ").strip()


def parse_mermaid(source: str, title: str = "Untitled") -> tuple[SystemModel, list[Issue]]:
    issues: list[Issue] = []
    labels: dict[str, str] = {}
    classes: dict[str, str] = {}
    order: list[str] = []
    links: list[Link] = []
    header_seen = False

    def register(node):
        nid, label, cls = node
        if nid not in order:
            order.append(nid)
        if label:
            labels[nid] = _clean(label)
        if cls:
            classes[nid] = cls

    for lineno, raw in enumerate(source.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("%%"):
            continue
        low = line.lower()
        if not header_seen:
            if re.match(r"(flowchart|graph)\b", low):
                header_seen = True
                continue
            issues.append(Issue(code="P001", message="Only `flowchart`/`graph` diagrams are supported.", line=lineno))
            break
        if assigned := _class_statement(line):
            names, cls = assigned
            for nid in names:
                classes[nid] = cls
            continue
        if low.startswith(_SKIP):
            continue
        line = _inline_labels(line)
        for stmt in [p for p in line.split(";") if p.strip()]:
            stmt = stmt.strip()
            res = _parse_group(stmt, 0)
            if not res:
                issues.append(Issue(code="P002", message=f"Cannot parse statement: `{stmt}`", line=lineno))
                continue
            group, i = res
            for n in group:
                register(n)
            while i < len(stmt):
                em = _EDGE.match(stmt, i)
                if not em:
                    issues.append(Issue(code="P002", message=f"Unexpected syntax near `{stmt[i:i+20]}`", line=lineno))
                    break
                nxt = _parse_group(stmt, em.end())
                if not nxt:
                    issues.append(Issue(code="P002", message=f"Missing target after edge in `{stmt}`", line=lineno))
                    break
                targets, i = nxt
                for n in targets:
                    register(n)
                for a in group:
                    for b in targets:
                        links.append(Link(source=a[0], target=b[0], label=_clean(em.group(3) or "")))
                group = targets

    if not header_seen and not issues:
        issues.append(Issue(code="P001", message="Empty diagram: start with `flowchart LR`.", line=1))

    blocks = []
    for nid in order:
        label = labels.get(nid, nid)
        cls = classes.get(nid)
        kind = BlockKind(cls) if cls in BlockKind._value2member_map_ else infer_kind(label)
        blocks.append(Block(id=nid, label=label, kind=kind))
    return SystemModel(title=title, blocks=blocks, links=links), issues
