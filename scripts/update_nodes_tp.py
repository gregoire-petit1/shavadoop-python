#!/usr/bin/env python3
"""Scan des machines TP depuis https://tp.telecom-paris.fr/ajax.php et génération d'une liste triée.

Emprunté et simplifié depuis mapreduce_homemade-main/scripts/update_nodes.py.

Usage :
  python scripts/update_nodes_tp.py --output /tmp/tp_hosts_scan.txt --prefix tp-1a207 --limit 20
  python scripts/update_nodes_tp.py --output /tmp/tp_hosts_scan.txt              # sans filtre
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

URL = "https://tp.telecom-paris.fr/ajax.php"

DEFAULT_PRIORITIES = [
    "tp-1d23",
    "tp-3a101",
    "tp-3a107",
    "tp-3b01",
    "tp-1a226",
]


def fetch_data() -> list[list]:
    try:
        with urlopen(URL, timeout=10) as resp:  # type: ignore[arg-type]
            charset = resp.headers.get_content_charset() or "utf-8"
            text = resp.read().decode(charset, errors="replace")
    except (URLError, HTTPError) as e:
        print(f"[update_nodes_tp] Erreur HTTP/URL: {e}", file=sys.stderr)
        return []

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as e:
        print(f"[update_nodes_tp] Réponse JSON invalide: {e}", file=sys.stderr)
        return []

    data = payload.get("data")
    if not isinstance(data, list):
        print("[update_nodes_tp] Format inattendu: clé 'data' manquante ou non-liste.", file=sys.stderr)
        return []
    return data


def build_node_list(
    data: list[list],
    priorities: list[str],
    prefixes: list[str],
    limit: int | None,
) -> list[str]:
    nodes: list[str] = []
    for entry in data:
        # Chaque entrée attendue: [name, available, ...]
        if not isinstance(entry, list) or len(entry) < 2:
            continue
        name, available = entry[0], entry[1]
        if not isinstance(name, str):
            continue
        if available is True:
            nodes.append(name.strip())

    if not nodes:
        return []

    # Filtre par préfixes si demandé
    if prefixes:
        nodes = [n for n in nodes if any(n.startswith(p) for p in prefixes)]

    # Organisation par priorité puis le reste mélangé
    buckets: dict[str, list[str]] = {p: [] for p in priorities}
    others: list[str] = []
    for node in nodes:
        matched = None
        for prefix in priorities:
            if node.startswith(prefix):
                matched = prefix
                break
        if matched:
            buckets[matched].append(node)
        else:
            others.append(node)

    random.shuffle(others)
    ordered: list[str] = []
    for prefix in priorities:
        ordered.extend(buckets[prefix])
    ordered.extend(others)

    if limit and limit > 0:
        ordered = ordered[:limit]
    return ordered


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Génère une liste de machines TP disponibles.")
    parser.add_argument("--output", default="/tmp/tp_hosts_scan.txt", help="Fichier de sortie (une machine par ligne)")
    parser.add_argument("--limit", type=int, default=None, help="Limiter à N machines")
    parser.add_argument(
        "--prefix",
        action="append",
        default=[],
        help="Préfixe à inclure (ex: tp-1a207). Peut être passé plusieurs fois. Par défaut: aucun filtre.",
    )
    parser.add_argument(
        "--priorities",
        default=",".join(DEFAULT_PRIORITIES),
        help="Préfixes prioritaires séparés par des virgules (ordre respecté).",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    prefixes = [p for p in args.prefix if p]
    priorities = [p for p in args.priorities.split(",") if p]

    data = fetch_data()
    if not data:
        return 1

    nodes = build_node_list(data, priorities, prefixes, args.limit)
    if not nodes:
        print("[update_nodes_tp] Aucune machine disponible après filtrage.")
        return 1

    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(nodes) + "\n", encoding="utf-8")
    print(f"[update_nodes_tp] {len(nodes)} machines écrites dans {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
