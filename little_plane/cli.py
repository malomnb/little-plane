import argparse
import csv
import json
import re
import sys
from datetime import date, datetime, timedelta
from typing import List, Optional

from .clients.imap import IMAPClient
from .clients.pop3 import POP3Client
from .config import load_config
from .extractor import TokenMatch, extract_tokens


def _parse_date(value: str) -> date:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise argparse.ArgumentTypeError(
        f"Cannot parse date '{value}'. Accepted formats: YYYY-MM-DD, DD/MM/YYYY, MM/DD/YYYY."
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="little-plane",
        description="Extract tokens from emails via IMAP or POP3.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Extract 6-digit OTP codes from the last 7 days
  python main.py -r '\\b[0-9]{6}\\b' --since 2026-05-28

  # Extract bearer tokens, filter by sender, output as JSON
  python main.py -r 'Bearer [A-Za-z0-9._-]+' --sender noreply@example.com -o json

  # Extract tokens from a custom mailbox, deduplicated
  python main.py -r '[A-Z0-9]{32}' --mailbox "Phishing/Samples" --unique
""",
    )

    parser.add_argument(
        "--config", "-c",
        metavar="FILE",
        help="Path to YAML config file (default: ./config.yaml or ~/.little-plane.yaml)",
    )
    parser.add_argument(
        "--since",
        metavar="DATE",
        type=_parse_date,
        help="Fetch emails sent on or after this date (inclusive)",
    )
    parser.add_argument(
        "--until",
        metavar="DATE",
        type=_parse_date,
        help="Fetch emails sent on or before this date (inclusive)",
    )
    parser.add_argument(
        "--regex", "-r",
        metavar="PATTERN",
        required=True,
        help="Regex pattern used to extract tokens from email subject and body",
    )
    parser.add_argument(
        "--sender",
        metavar="ADDRESS",
        help="Filter emails by sender address (substring match, case-insensitive)",
    )
    parser.add_argument(
        "--receiver",
        metavar="ADDRESS",
        help="Filter emails by receiver address in To/Cc (substring match, case-insensitive)",
    )
    parser.add_argument(
        "--mailbox",
        metavar="FOLDER",
        default="INBOX",
        help="Mailbox/folder to search (IMAP only, default: INBOX)",
    )
    parser.add_argument(
        "--output", "-o",
        choices=["plain", "json", "csv"],
        default="plain",
        help="Output format (default: plain — one token per line)",
    )
    parser.add_argument(
        "--limit", "-n",
        metavar="N",
        type=int,
        default=1000,
        help="Maximum number of emails to scan, starting from the latest (default: 1000). Use 0 for no limit.",
    )
    parser.add_argument(
        "--unique",
        action="store_true",
        help="Deduplicate: output each distinct token only once",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Print progress information to stderr",
    )
    return parser


def _emit(matches: List[TokenMatch], fmt: str, unique: bool) -> None:
    if unique:
        seen: set = set()
        deduped: List[TokenMatch] = []
        for m in matches:
            if m.token not in seen:
                seen.add(m.token)
                deduped.append(m)
        matches = deduped

    if not matches:
        print("No tokens found.", file=sys.stderr)
        return

    if fmt == "plain":
        for m in matches:
            print(m.token)
    elif fmt == "json":
        print(json.dumps([m._asdict() for m in matches], indent=2, ensure_ascii=False))
    elif fmt == "csv":
        writer = csv.DictWriter(sys.stdout, fieldnames=TokenMatch._fields)
        writer.writeheader()
        for m in matches:
            writer.writerow(m._asdict())


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    try:
        re.compile(args.regex)
    except re.error as exc:
        parser.error(f"Invalid regex: {exc}")

    try:
        config = load_config(args.config)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Config error: {exc}", file=sys.stderr)
        sys.exit(1)

    # Make --until inclusive: IMAP BEFORE is exclusive, so add one day.
    before_date: Optional[date] = None
    if args.until:
        before_date = args.until + timedelta(days=1)

    client = IMAPClient(config.server) if config.server.protocol == "imap" else POP3Client(config.server)

    log = (lambda msg: print(msg, file=sys.stderr)) if args.verbose else (lambda msg: None)

    log(f"Connecting to {config.server.protocol.upper()} {config.server.host}:{config.server.port} ...")

    try:
        with client:
            log("Connected. Fetching emails...")
            limit = None if args.limit == 0 else args.limit
            messages = client.fetch_emails(
                since=args.since,
                before=before_date,
                sender=args.sender,
                receiver=args.receiver,
                mailbox=args.mailbox,
                limit=limit,
            )
            log(f"Fetched {len(messages)} email(s). Extracting tokens...")

            all_matches: List[TokenMatch] = []
            for msg in messages:
                all_matches.extend(extract_tokens(msg, args.regex))

            log(f"Found {len(all_matches)} match(es).")
            _emit(all_matches, args.output, args.unique)

    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        sys.exit(130)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        if args.verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)
