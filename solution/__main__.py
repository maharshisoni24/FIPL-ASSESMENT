"""CLI entrypoint: python -m solution <index|predict|evaluate|view> ..."""

import argparse
import sys
from pathlib import Path

from .config import DEFAULT_INDEX_DIR, DEFAULT_PAST_TICKETS


def build_parser() -> argparse.ArgumentParser:
    """Construct top-level CLI parser with the four required subcommands."""
    parser = argparse.ArgumentParser(
        prog="python -m solution",
        description="AI Support Ticket Assistant CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_idx = sub.add_parser("index", help="Build deterministic KB search index")
    p_idx.add_argument("--tickets", type=Path, default=DEFAULT_PAST_TICKETS)
    p_idx.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)

    p_pred = sub.add_parser("predict", help="Predict outputs for JSONL tickets")
    p_pred.add_argument("--input", type=Path, required=True)
    p_pred.add_argument("--output", type=Path, required=True)
    p_pred.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)

    p_eval = sub.add_parser("evaluate", help="Evaluate on gold dataset and write metrics.json")
    p_eval.add_argument("--gold", type=Path, required=True)
    p_eval.add_argument("--out", type=Path, required=True)
    p_eval.add_argument("--index-dir", type=Path, default=DEFAULT_INDEX_DIR)

    p_view = sub.add_parser("view", help="Render role-restricted JSON view for one ticket")
    p_view.add_argument("--predictions", type=Path, required=True)
    p_view.add_argument("--ticket-id", required=True)
    p_view.add_argument("--role", required=True)
    p_view.add_argument("--user", default="")
    p_view.add_argument("--assigned-to", default="")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Dispatch CLI subcommands."""
    args = build_parser().parse_args(argv)

    if args.command == "index":
        from .index import build_index

        build_index(tickets_path=args.tickets, index_dir=args.index_dir)
        return 0

    if args.command == "predict":
        from .evaluate import run_predict_file

        run_predict_file(input_path=args.input, output_path=args.output, index_dir=args.index_dir)
        return 0

    if args.command == "evaluate":
        from .evaluate import run_evaluate

        return run_evaluate(gold_path=args.gold, out_path=args.out, index_dir=args.index_dir)

    if args.command == "view":
        from .access import run_view_cli

        return run_view_cli(
            predictions_path=args.predictions,
            ticket_id=args.ticket_id,
            role=args.role,
            user=args.user,
            assigned_to=args.assigned_to,
        )

    return 2


if __name__ == "__main__":
    sys.exit(main())
