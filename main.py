"""CLI entry point for the Omni-Channel Marketing Strategist Agent."""

from __future__ import annotations

import argparse
import sys

from src.config.settings import ConfigurationError, redact_secrets, validate_credentials
from src.graph.workflow import format_campaign_result, run_campaign_sync
from src.schemas.campaign import CampaignValidationError, normalize_channels


def build_arg_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Omni-Channel Marketing Strategist Multi-Agent System (LangChain + LangGraph)"
    )
    parser.add_argument(
        "--goal",
        type=str,
        help="Natural-language marketing goal or product description.",
    )
    parser.add_argument(
        "--audience",
        type=str,
        default="",
        help="Optional target audience description.",
    )
    parser.add_argument(
        "--channels",
        type=str,
        default="",
        help="Comma-separated target channels (linkedin,x,blog,email).",
    )
    parser.add_argument(
        "--tone",
        type=str,
        default="",
        help="Optional brand voice or tone.",
    )
    parser.add_argument(
        "--no-review",
        action="store_true",
        help="Skip the Quality Review Agent step.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Print structured CampaignResult JSON instead of formatted text.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the marketing campaign CLI workflow."""
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    print("--- Omni-Channel Marketing Strategist Agent ---")

    try:
        validate_credentials()

        goal = args.goal
        if not goal:
            goal = input(
                "\nEnter your marketing goal "
                "(e.g., 'Promote our new seasonal whole-grain loaf on LinkedIn and Email'): "
            )

        if not goal or not goal.strip():
            print("No marketing goal entered. Exiting.")
            return 1

        if args.audience or args.channels or args.tone:
            payload: str | dict[str, object] = {
                "product_or_service": goal.strip(),
                "objective": goal.strip(),
                "target_audience": args.audience.strip(),
                "channels": normalize_channels(args.channels) if args.channels else None,
                "tone": args.tone.strip(),
                "raw_request": goal.strip(),
            }
        else:
            payload = goal.strip()

        print("\n[Orchestrator] Validated request. Running multi-agent workflow...\n")
        result = run_campaign_sync(payload, include_reviewer=not args.no_review)

        print("=" * 60)
        print("CAMPAIGN WORKFLOW RESULT")
        print("=" * 60)
        if args.json:
            print(result.model_dump_json(indent=2))
        else:
            print(format_campaign_result(result))

        return 0 if result.status in {"completed", "partial"} else 1

    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        return 130
    except (ConfigurationError, CampaignValidationError) as exc:
        print(f"\nConfiguration/Input Error: {redact_secrets(str(exc))}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"\nUnexpected error: {redact_secrets(str(exc))}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
