#!/usr/bin/env python3
"""Convert a sing-box source rule-set JSON file to Anywhere's .arrs format.

Anywhere rule types (see NodePassProject/Anywhere Documentations/Routing.md):
    0 = IPv4 CIDR
    1 = IPv6 CIDR
    2 = Domain Suffix
    3 = Domain Keyword
    4 = Process Name (macOS only)

Mapping from sing-box rule-set fields:
    ip_cidr        -> 0 / 1 (chosen by address family)
    domain_suffix  -> 2
    domain         -> 2 (Anywhere has no exact-domain type; a Domain Suffix
                      also matches subdomains, which is the closest match)
    domain_keyword -> 3
    process_name   -> 4
    domain_regex   -> unsupported, skipped with a warning
    other fields   -> unsupported, skipped with a warning

Usage:
    python3 scripts/singbox_to_arrs.py INPUT.json OUTPUT.arrs \
        [--name NAME] [--routing default|direct|reject]
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import sys
from collections import Counter
from pathlib import Path

ROUTING = {"default": 0, "direct": 1, "reject": 2}
MAX_RULES = 100_000
MAX_VALUE_BYTES = 65_535

SUPPORTED_FIELDS = {
    "domain",
    "domain_suffix",
    "domain_keyword",
    "domain_regex",
    "ip_cidr",
    "process_name",
}


class ConversionError(Exception):
    """Raised when the input cannot be converted into a valid .arrs file."""


class Converter:
    def __init__(self) -> None:
        self.rules: list[tuple[int, str]] = []
        self._seen: set[tuple[int, str]] = set()
        self.warnings: Counter[str] = Counter()

    def _add(self, rule_type: int, value: str) -> None:
        value = value.strip()
        if not value:
            return
        if len(value.encode("utf-8")) > MAX_VALUE_BYTES:
            self.warnings["rule value longer than 65535 bytes"] += 1
            return
        if rule_type in (2, 3, 4):
            value = value.lower()
        key = (rule_type, value.lower() if rule_type == 4 else value)
        if key in self._seen:
            return
        self._seen.add(key)
        self.rules.append((rule_type, value))

    def _add_domain(self, value: object, *, field: str) -> None:
        if not isinstance(value, str):
            self.warnings[f"non-string value in {field}"] += 1
            return
        value = value.strip()
        if field in ("domain", "domain_suffix"):
            value = value.strip(".")
        if not value:
            return
        if any(ch.isspace() for ch in value) or "*" in value or "/" in value:
            self.warnings[f"invalid value in {field}"] += 1
            return
        if field == "domain":
            self.warnings["domain (exact) converted to Domain Suffix"] += 1
        self._add(2 if field in ("domain", "domain_suffix") else 3, value)

    def _add_ip_cidr(self, value: object) -> None:
        if not isinstance(value, str):
            self.warnings["non-string value in ip_cidr"] += 1
            return
        try:
            network = ipaddress.ip_network(value.strip(), strict=False)
        except ValueError:
            self.warnings["invalid ip_cidr value"] += 1
            return
        self._add(0 if network.version == 4 else 1, str(network))

    def _add_process_name(self, value: object) -> None:
        if not isinstance(value, str):
            self.warnings["non-string value in process_name"] += 1
            return
        self._add(4, value.strip())

    def add_rule(self, rule: object) -> None:
        if not isinstance(rule, dict):
            self.warnings["non-object rule"] += 1
            return
        if rule.get("invert") is True:
            self.warnings["inverted rule (invert: true)"] += 1
            return

        for field, raw_value in rule.items():
            if field == "invert":
                continue
            if field not in SUPPORTED_FIELDS:
                if raw_value:
                    self.warnings[f"unsupported field: {field}"] += 1
                continue

            values = raw_value if isinstance(raw_value, list) else [raw_value]
            if field == "domain_regex":
                if values:
                    self.warnings["unsupported field: domain_regex"] += len(values)
                continue

            for value in values:
                if field in ("domain", "domain_suffix", "domain_keyword"):
                    self._add_domain(value, field=field)
                elif field == "ip_cidr":
                    self._add_ip_cidr(value)
                elif field == "process_name":
                    self._add_process_name(value)

    def add_rules(self, rules: object) -> None:
        if not isinstance(rules, list):
            raise ConversionError('"rules" must be a list')
        for rule in rules:
            self.add_rule(rule)


def load_source(path: Path) -> dict:
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        raise ConversionError(f"cannot read {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConversionError("top-level JSON value must be an object")
    return data


def write_arrs(
    path: Path,
    name: str,
    routing: str,
    rules: list[tuple[int, str]],
    source_name: str,
) -> None:
    name = name.strip()
    if not name:
        raise ConversionError("rule-set name must not be empty")
    if any(ch in name for ch in "\r\n"):
        raise ConversionError("rule-set name must not contain newlines")

    lines = [
        f"# Generated from {source_name} by scripts/singbox_to_arrs.py",
        f"name = {name}",
        f"routing = {ROUTING[routing]}",
        "",
    ]
    lines.extend(f"{rule_type}, {value}" for rule_type, value in rules)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Convert a sing-box source rule-set JSON to Anywhere .arrs format."
    )
    parser.add_argument("input", type=Path, help="sing-box source rule-set JSON")
    parser.add_argument("output", type=Path, help="output .arrs file")
    parser.add_argument(
        "--name",
        default=None,
        help="rule-set display name (default: input file stem)",
    )
    parser.add_argument(
        "--routing",
        choices=sorted(ROUTING),
        default="default",
        help="initial Anywhere action on first import (default: default)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        data = load_source(args.input)
        converter = Converter()
        converter.add_rules(data.get("rules", []))
        if len(converter.rules) > MAX_RULES:
            raise ConversionError(
                f"converted rule count {len(converter.rules)} exceeds "
                f"Anywhere's limit of {MAX_RULES} rules per set"
            )
        if not converter.rules:
            raise ConversionError("no convertible rules found")
        write_arrs(
            args.output,
            name=args.name if args.name is not None else args.input.stem,
            routing=args.routing,
            rules=converter.rules,
            source_name=args.input.name,
        )
    except ConversionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    for message, count in sorted(converter.warnings.items()):
        print(f"warning: {message} ({count})", file=sys.stderr)

    print(
        f"wrote {args.output} ({len(converter.rules)} rules, "
        f"routing={args.routing})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
