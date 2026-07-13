#!/usr/bin/env python3
"""Redact your own Reddit posts and comments within a date range by
replacing their text with Markov-generated filler. Does NOT delete
anything -- content stays up but becomes unintelligible as personal data.

Setup:
  1. Create a Reddit "script" app at https://www.reddit.com/prefs/apps
     (type: script). This gives you a client id and client secret.
  2. Export credentials as environment variables:
       export REDDIT_CLIENT_ID=...
       export REDDIT_CLIENT_SECRET=...
       export REDDIT_USERNAME=...
       export REDDIT_PASSWORD=...
       export REDDIT_USER_AGENT="unred/0.1 by u/yourusername"
  3. Run with --dry-run first (the default) to review what would change.

Limitations:
  - Only self (text) posts can have their body redacted. Link posts have
    no editable body on Reddit's side and are listed as skipped.
  - Post titles are never modified (Reddit does not allow editing titles).
  - Reddit keeps edit history server-side regardless of this tool.
"""
import argparse
import datetime
import json
import os
import sys
import time

import praw
import prawcore

from markov import MarkovGenerator, load_corpus

DEFAULT_CORPUS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "corpus.txt")
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")


def parse_date(s):
    return datetime.datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=datetime.timezone.utc)


def build_reddit():
    required = ["REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USERNAME",
                "REDDIT_PASSWORD", "REDDIT_USER_AGENT"]
    missing = [v for v in required if not os.environ.get(v)]
    if missing:
        sys.exit(f"Missing environment variables: {', '.join(missing)}\n"
                  f"See the top of redactor.py for setup instructions.")
    return praw.Reddit(
        client_id=os.environ["REDDIT_CLIENT_ID"],
        client_secret=os.environ["REDDIT_CLIENT_SECRET"],
        username=os.environ["REDDIT_USERNAME"],
        password=os.environ["REDDIT_PASSWORD"],
        user_agent=os.environ["REDDIT_USER_AGENT"],
    )


def word_count(text):
    return max(1, len(text.split()))


def in_range(created_utc, start, end):
    ts = datetime.datetime.fromtimestamp(created_utc, tz=datetime.timezone.utc)
    return start <= ts <= end


def collect_items(reddit, start, end, include_comments, limit):
    me = reddit.user.me()
    submissions, comments, skipped_links = [], [], []

    for sub in me.submissions.new(limit=limit):
        if not in_range(sub.created_utc, start, end):
            continue
        if sub.is_self:
            submissions.append(sub)
        else:
            skipped_links.append(sub)

    if include_comments:
        for c in me.comments.new(limit=limit):
            if in_range(c.created_utc, start, end):
                comments.append(c)

    return submissions, comments, skipped_links


def redact(items, kind, generator, dry_run, log_entries):
    for item in items:
        original = item.selftext if kind == "post" else item.body
        if original.strip() in ("[deleted]", "[removed]", ""):
            continue
        replacement = generator.generate(word_count(original))
        permalink = f"https://reddit.com{item.permalink}"
        created = datetime.datetime.fromtimestamp(
            item.created_utc, tz=datetime.timezone.utc).isoformat()

        print(f"[{'DRY-RUN' if dry_run else 'EDIT'}] {kind} {item.id} "
              f"({created}) {permalink}")
        print(f"    {word_count(original)} words -> replaced with filler")

        log_entries.append({
            "id": item.id,
            "kind": kind,
            "permalink": permalink,
            "created_utc": item.created_utc,
            "original_word_count": word_count(original),
            "dry_run": dry_run,
            "acted_at": datetime.datetime.now(tz=datetime.timezone.utc).isoformat(),
        })

        if not dry_run:
            item.edit(replacement)
            time.sleep(1.1)  # stay well under Reddit's rate limits


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--start", required=True, help="Start date, YYYY-MM-DD (inclusive)")
    p.add_argument("--end", required=True, help="End date, YYYY-MM-DD (inclusive)")
    p.add_argument("--posts-only", action="store_true",
                    help="Skip comments, only redact self-post bodies")
    p.add_argument("--corpus", default=DEFAULT_CORPUS,
                    help="Path to a text file used to build the filler-text model")
    p.add_argument("--limit", type=int, default=None,
                    help="Max items to scan per listing (default: all, via PRAW pagination)")
    p.add_argument("--execute", action="store_true",
                    help="Actually perform edits. Without this flag, runs in dry-run mode.")
    p.add_argument("--yes", action="store_true",
                    help="Skip the interactive confirmation prompt before executing")
    args = p.parse_args()

    start = parse_date(args.start)
    end = parse_date(args.end) + datetime.timedelta(days=1) - datetime.timedelta(seconds=1)
    if start > end:
        sys.exit("--start must be on or before --end")

    generator = MarkovGenerator(load_corpus(args.corpus))
    reddit = build_reddit()

    try:
        submissions, comments, skipped_links = collect_items(
            reddit, start, end, include_comments=not args.posts_only, limit=args.limit)
    except prawcore.exceptions.ResponseException as e:
        sys.exit(f"Reddit API error: {e}")

    print(f"Found {len(submissions)} self-post(s), {len(comments)} comment(s) "
          f"in range {args.start} to {args.end}.")
    if skipped_links:
        print(f"Skipping {len(skipped_links)} link post(s) in range "
              f"(Reddit does not allow editing link post bodies):")
        for s in skipped_links:
            print(f"    - {s.id}  https://reddit.com{s.permalink}")

    if not submissions and not comments:
        print("Nothing to do.")
        return

    dry_run = not args.execute
    if not dry_run and not args.yes:
        resp = input(f"About to permanently overwrite {len(submissions)} post(s) and "
                      f"{len(comments)} comment(s) with generated filler text. "
                      f"This cannot be undone via this tool. Type 'yes' to proceed: ")
        if resp.strip().lower() != "yes":
            print("Aborted.")
            return

    log_entries = []
    redact(submissions, "post", generator, dry_run, log_entries)
    redact(comments, "comment", generator, dry_run, log_entries)

    os.makedirs(LOG_DIR, exist_ok=True)
    log_path = os.path.join(
        LOG_DIR, f"run-{datetime.datetime.now().strftime('%Y%m%dT%H%M%S')}.json")
    with open(log_path, "w", encoding="utf-8") as f:
        json.dump(log_entries, f, indent=2)
    print(f"\nLog written to {log_path}")
    if dry_run:
        print("This was a dry run. Re-run with --execute to actually apply changes.")


if __name__ == "__main__":
    main()
