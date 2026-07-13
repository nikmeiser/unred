# unred

Redacts your Reddit posts and comments within a chosen date range by
overwriting them with Markov-chain-generated filler text. Content is
edited in place, not deleted.

## Setup

```
pip install -r requirements.txt
```

Create a Reddit "script" app at https://www.reddit.com/prefs/apps
(redirect URI can be `http://localhost:8080`), then export:

```
export REDDIT_CLIENT_ID=...
export REDDIT_CLIENT_SECRET=...
export REDDIT_USERNAME=...
export REDDIT_PASSWORD=...
export REDDIT_USER_AGENT="unred/0.1 by u/yourusername"
```

## Usage

Dry run (default, no changes made):

```
python redactor.py --start 2019-01-01 --end 2021-12-31
```

Actually apply the edits:

```
python redactor.py --start 2019-01-01 --end 2021-12-31 --execute
```

Posts only, skip comments:

```
python redactor.py --start 2019-01-01 --end 2021-12-31 --posts-only --execute
```

Use your own filler-source text instead of the bundled generic corpus:

```
python redactor.py --start 2019-01-01 --end 2021-12-31 --corpus mytext.txt --execute
```

## Notes / limitations

- Only self (text) posts can be redacted; link posts have no editable
  body on Reddit and are listed as skipped.
- Post titles cannot be edited via Reddit's API.
- Reddit retains its own edit history server-side; this tool only
  controls what the current visible content shows.
- Each run writes a JSON log (id, permalink, timestamp, word count —
  never original content) to `logs/`.
