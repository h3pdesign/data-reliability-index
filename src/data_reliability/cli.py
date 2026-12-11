from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from contextlib import ExitStack, nullcontext
from collections.abc import Iterable
from typing import Any, ContextManager, TextIO

from .core import DataTier, ReliabilityPolicy
from .database import decision_to_document, metadata_to_document
from .dataset import DatasetRequirement, DatasetTally, report_to_document
from .reference import ReferenceValue
from .scanner import ReliabilityProfile, ReliabilityScanner, ValidationEvidence, climate_record_profile, default_profile, scientific_profile


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="dri", description="Scan JSON records with Data Reliability Index.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    scan_parser = subparsers.add_parser("scan", help="Scan JSON or JSONL records.")
    scan_parser.add_argument("input", nargs="?", default="-", help="JSON/JSONL input file, or '-' for stdin.")
    scan_parser.add_argument("--jsonl", action="store_true", help="Read newline-delimited JSON records.")
    scan_parser.add_argument("--profile", choices=["default", "scientific", "climate-record"], default="default")
    scan_parser.add_argument("--source-id", default="cli", help="Source id for records without --source-id-field.")
    scan_parser.add_argument("--source-id-field", help="Use this field from each JSON object as the source id.")
    scan_parser.add_argument("--required-field", action="append", default=[], help="Required field; repeat for multiple fields.")
    scan_parser.add_argument("--minimum-score", type=int, default=70)
    scan_parser.add_argument("--maximum-tier", type=int, choices=[1, 2, 3], default=2)
    scan_parser.add_argument("--allow-unverified-timestamp", action="store_true")
    scan_parser.add_argument("--evidence", help="JSON object with ValidationEvidence fields.")
    scan_parser.add_argument("--references", help="JSON file containing a list of predefined ReferenceValue objects.")
    scan_parser.add_argument("--require-reference-checks", action="store_true")
    scan_parser.add_argument("--fail-on-rejection", action="store_true", help="Exit with status 1 if any record is rejected.")
    scan_parser.add_argument(
        "--minimum-accepted", type=int,
        help="Declared dataset requirement: exit with status 3 unless at least this many records are accepted.",
    )
    scan_parser.add_argument(
        "--minimum-acceptance-rate", type=float,
        help="With --minimum-accepted: also require this share (0-1) of records to be accepted.",
    )
    scan_parser.add_argument(
        "--report", help="With --minimum-accepted: write the JSON dataset report to this file instead of standard error.",
    )
    scan_parser.add_argument(
        "--accepted-output",
        help="With --minimum-accepted: write accepted records here, only if the dataset requirement is met.",
    )

    args = parser.parse_args(argv)
    if args.command == "scan":
        _validate_dataset_args(scan_parser, args)
        return _scan_command(args)
    return 2


def _scan_command(args: argparse.Namespace) -> int:
    scanner = ReliabilityScanner(profile=_profile(args.profile))
    policy = ReliabilityPolicy(
        minimum_score=args.minimum_score,
        maximum_tier=DataTier(args.maximum_tier),
        require_timestamp_verified=not args.allow_unverified_timestamp,
        require_reference_checks=args.require_reference_checks,
    )
    evidence = ValidationEvidence.model_validate(json.loads(args.evidence)) if args.evidence else None
    references = None
    if args.references:
        with open(args.references, encoding="utf-8") as handle:
            definitions = json.load(handle)
        if not isinstance(definitions, list) or not definitions:
            raise ValueError("--references must contain a non-empty JSON list")
        references = [ReferenceValue.model_validate(item) for item in definitions]
    requirement = None
    if args.minimum_accepted is not None:
        requirement = DatasetRequirement(
            policy=policy,
            minimum_accepted=args.minimum_accepted,
            minimum_acceptance_rate=args.minimum_acceptance_rate,
            profile=scanner.profile,
        )
    rejected = False
    tally = DatasetTally(requirement) if requirement is not None else None
    # Fail closed: outputs from an earlier run must not survive a run that fails or crashes.
    for path in (args.accepted_output, args.report):
        if path is not None:
            _remove_if_present(path)

    with ExitStack() as stack:
        accepted_handle = None
        if args.accepted_output is not None:
            directory = os.path.dirname(os.path.abspath(args.accepted_output))
            accepted_handle = stack.enter_context(tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=directory, prefix=".dri-accepted-", suffix=".tmp", delete=False,
            ))
            stack.callback(_remove_if_present, accepted_handle.name)
        handle = stack.enter_context(_open_input(args.input))
        records = _read_jsonl(handle) if args.jsonl else _read_json(handle)
        for record in records:
            source_id = _source_id(record, args.source_id, args.source_id_field)
            reliable = scanner.scan(record, source_id=source_id, evidence=evidence, required_fields=args.required_field, references=references)
            decision = policy.assess(reliable.reliability, scanner.profile)
            rejected = rejected or not decision.accepted
            output = {
                "value": reliable.unchecked_value(),
                "reliability": metadata_to_document(reliable.reliability),
                "decision": decision_to_document(decision),
            }
            line = json.dumps(output, sort_keys=True)
            print(line)
            if tally is not None and not tally.add(reliable.reliability) and accepted_handle is not None:
                accepted_handle.write(line + "\n")

        if tally is None:
            return 1 if rejected and args.fail_on_rejection else 0

        report = tally.report()
        if accepted_handle is not None:
            accepted_handle.close()
            if report.sufficient:
                _publish(accepted_handle.name, args.accepted_output)
            else:
                # Fail closed: never leave a previous run's accepted records where a loader could pick them up.
                _remove_if_present(args.accepted_output)
        encoded = json.dumps(report_to_document(report), sort_keys=True)
        if args.report is not None:
            _write_atomically(args.report, encoded + "\n")
        else:
            print(encoded, file=sys.stderr)
        if not report.sufficient:
            return 3
    return 1 if rejected and args.fail_on_rejection else 0


def _validate_dataset_args(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    if args.minimum_accepted is None:
        for flag, value in (
            ("--minimum-acceptance-rate", args.minimum_acceptance_rate),
            ("--report", args.report),
            ("--accepted-output", args.accepted_output),
        ):
            if value is not None:
                parser.error(f"{flag} requires --minimum-accepted")
        return
    if args.minimum_accepted < 1:
        parser.error("--minimum-accepted must be at least 1")
    rate = args.minimum_acceptance_rate
    if rate is not None and not (math.isfinite(rate) and 0.0 <= rate <= 1.0):
        parser.error("--minimum-acceptance-rate must be between 0 and 1")
    outputs = [(flag, value) for flag, value in (("--report", args.report), ("--accepted-output", args.accepted_output)) if value is not None]
    seen = {os.path.realpath(args.input): "the input file"} if args.input != "-" else {}
    for flag, value in outputs:
        if not value or os.path.isdir(value):
            parser.error(f"{flag} must name a file")
        directory = os.path.dirname(os.path.abspath(value))
        if not os.path.isdir(directory) or not os.access(directory, os.W_OK):
            parser.error(f"{flag}: directory {directory} does not exist or is not writable")
        resolved = os.path.realpath(value)
        if resolved in seen:
            parser.error(f"{flag} must differ from {seen[resolved]}")
        seen[resolved] = flag


def _write_atomically(path: str, text: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=directory, prefix=".dri-report-", suffix=".tmp", delete=False) as handle:
        handle.write(text)
    try:
        _publish(handle.name, path)
    finally:
        _remove_if_present(handle.name)


def _publish(temporary: str, path: str) -> None:
    # NamedTemporaryFile creates 0600 files; apply the normal umask-based mode before replacing the target.
    umask = os.umask(0)
    os.umask(umask)
    os.chmod(temporary, 0o666 & ~umask)
    os.replace(temporary, path)


def _remove_if_present(path: str) -> None:
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def _profile(name: str) -> ReliabilityProfile:
    if name == "scientific":
        return scientific_profile()
    if name == "climate-record":
        return climate_record_profile()
    return default_profile()


def _open_input(path: str) -> ContextManager[TextIO]:
    if path == "-":
        return nullcontext(sys.stdin)
    return open(path, encoding="utf-8")


def _read_json(handle: TextIO) -> Iterable[Any]:
    data = json.load(handle)
    if isinstance(data, list):
        return data
    return [data]


def _read_jsonl(handle: TextIO) -> Iterable[Any]:
    return (json.loads(line) for line in handle if line.strip())


def _source_id(record: Any, fallback: str, source_id_field: str | None) -> str:
    if source_id_field is None:
        return fallback
    if not isinstance(record, dict):
        raise ValueError("--source-id-field requires JSON object records")
    return str(record[source_id_field])


if __name__ == "__main__":
    raise SystemExit(main())
