"""Command-line interface: python -m scalewithtech short|long|topics."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .pipeline import run
from .topics import all_curiosity_topics, all_topics


def _parse_date(value: str) -> date:
    return date.fromisoformat(value)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scalewithtech",
        description="ScaleWithTech premium tech video automation")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("topics", help="List the topic catalogue")

    for fmt in ("short", "long"):
        cmd = sub.add_parser(fmt, help=f"Generate a {fmt} video")
        cmd.add_argument("--topic", help="Topic slug override (see `topics`)")
        cmd.add_argument("--date", type=_parse_date, default=date.today(),
                         help="Rotation date YYYY-MM-DD (default: today)")
        cmd.add_argument("--out", type=Path, default=Path("output") / fmt,
                         help="Output directory")
        publish = cmd.add_mutually_exclusive_group()
        publish.add_argument("--publish", choices=("private", "unlisted", "public"),
                             help="Publish to YouTube with this visibility")
        publish.add_argument("--no-upload", action="store_true",
                             help="Render only (default behaviour)")
        cmd.add_argument("--dry-run", action="store_true",
                         help="Script + metadata only, no render")
        cmd.add_argument("--preview", action="store_true",
                         help="Half resolution / lower fps render for testing")
        cmd.add_argument("--silent", action="store_true",
                         help="Silent audio (local tests without TTS)")
        cmd.add_argument("--no-music", action="store_true", help="Disable music bed")
        cmd.add_argument("--no-llm", action="store_true",
                         help="Skip optional LLM script generation")
        cmd.add_argument("--voice", default=None,
                         help="Voice: kokoro am_echo (default) / eric / andrew / "
                              "brian / guy / christopher, or a full "
                              "edge-tts *Neural name; overrides SWT_VOICE")
        cmd.add_argument("--max-scenes", type=int, default=None,
                         help="Dev only: render only the first N scenes")
        cmd.add_argument("--slot", type=int, choices=(0, 1, 2), default=None,
                         help="Daily slot 0/1/2 for Shorts (default: from IST hour)")
        cmd.add_argument("--source", choices=("auto", "trending", "backup"),
                         default="auto",
                         help="Topic source: auto = trending first, then "
                              "evergreen backup (default)")
        cmd.add_argument("--no-trending", action="store_true",
                         help="Skip trending; use the evergreen backup only")
        cmd.add_argument("--rotation-offset", type=int, default=None,
                         help="Manual-rerun candidate offset (default: "
                              "GITHUB_RUN_NUMBER on workflow_dispatch, "
                              "else 0 = deterministic scheduled pick)")
        cmd.add_argument("--allow-repeat", action="store_true",
                         help="Publish even if uniqueness check finds this "
                              "episode already uploaded (deliberate repeats only)")
    return parser


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        datefmt="%H:%M:%S")
    args = build_parser().parse_args(argv)

    if args.command == "topics":
        topics = all_topics()
        for topic in topics:
            print(f"{topic.slug:42s} {topic.category:24s} {topic.title}")
        from .demos import all_demos
        demos = all_demos()
        for demo in demos:
            print(f"{demo.slug:42s} {'Coding Demo':24s} {demo.title}")
        # Generic curiosity catalogue (30% of Shorts, ~12.5% of
        # long-form): every slug here is a valid --topic override.
        curiosity = all_curiosity_topics()
        for topic in curiosity:
            print(f"{topic.slug:42s} {topic.category:24s} {topic.title}")
        print(f"\n{len(topics)} topics + {len(demos)} coding demos "
              f"(long-form, every third day) + {len(curiosity)} "
              f"tech-curiosity topics (30% of Shorts, ~12.5% of long-form)")
        return 0

    slot = args.slot
    if slot is None:
        if args.command == "short":
            ist_hour = datetime.now(timezone(timedelta(hours=5, minutes=30))).hour
            slot = 0 if ist_hour < 10 else 1 if ist_hour < 16 else 2
        else:
            slot = 0
    try:
        result = run(
            fmt=args.command, on=args.date, out_dir=args.out,
            topic_slug=args.topic, publish=args.publish,
            preview=args.preview, silent=args.silent, music=not args.no_music,
            voice=args.voice, dry_run=args.dry_run, max_scenes=args.max_scenes,
            use_llm=not args.no_llm, slot=slot,
            allow_repeat=args.allow_repeat,
            rotation_offset=args.rotation_offset,
            source="backup" if args.no_trending else args.source)
    except (KeyError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"Failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({k: result[k] for k in
                      ("format", "topic", "topic_source", "angle", "title",
                       "word_count", "fingerprint", "published")
                      if k in result}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
