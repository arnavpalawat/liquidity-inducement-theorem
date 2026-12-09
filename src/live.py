"""Entry point for LIT live paper trading.

Usage::

    OANDA_API_TOKEN=xxx OANDA_ACCOUNT_ID=yyy python -m src.live

Optional environment variables:
    OANDA_INSTRUMENT    (default: EUR_USD)
    OANDA_LTF           (default: M5)
    OANDA_HTF           (default: H1)
    OANDA_RISK_PCT      (default: 1.0)
    OANDA_POLL_INTERVAL (default: 5.0)
    OANDA_MAX_DAILY_LOSS_PCT (default: 3.0)
"""

from __future__ import annotations

import argparse
import logging
import sys

from src.broker.config import OandaConfig, pair_to_oanda
from src.broker.live_runner import LiveRunner


def main() -> None:
    parser = argparse.ArgumentParser(
        description="LIT Live Paper Trading via OANDA",
    )
    parser.add_argument(
        "--instrument", type=str, default=None,
        help="Trading instrument (e.g. EURUSD, EUR_USD). Overrides OANDA_INSTRUMENT.",
    )
    parser.add_argument(
        "--ltf", type=str, default=None,
        help="Lower timeframe granularity (e.g. M5). Overrides OANDA_LTF.",
    )
    parser.add_argument(
        "--htf", type=str, default=None,
        help="Higher timeframe granularity (e.g. H1). Overrides OANDA_HTF.",
    )
    parser.add_argument(
        "--risk-pct", type=float, default=None,
        help="Risk per trade as %% of equity. Overrides OANDA_RISK_PCT.",
    )
    parser.add_argument(
        "--kelly", action=argparse.BooleanOptionalAction, default=True,
        help="Enable quarter-Kelly dynamic sizing (default: enabled). "
             "Use --no-kelly for fixed risk%%.",
    )
    parser.add_argument(
        "--log-level", type=str, default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (default: INFO).",
    )
    args = parser.parse_args()

    # Configure logging
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )

    # Load config from env
    try:
        config = OandaConfig.from_env()
    except ValueError as exc:
        logging.error("Configuration error: %s", exc)
        sys.exit(1)

    # Apply CLI overrides
    if args.instrument:
        config.instrument = pair_to_oanda(args.instrument)
    if args.ltf:
        config.ltf_granularity = args.ltf
    if args.htf:
        config.htf_granularity = args.htf
    if args.risk_pct is not None:
        config.risk_pct = args.risk_pct

    # Run
    runner = LiveRunner(config, use_kelly=args.kelly)
    runner.run()


if __name__ == "__main__":
    main()
