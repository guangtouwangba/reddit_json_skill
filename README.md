# Reddit JSON Analyzer

A CLI tool to analyze Reddit subreddits for user pain points and product opportunities — no API key required.

Uses Reddit's hidden `.json` endpoint: append `/.json` to any Reddit URL to get structured data.

## Features

- **Subreddit validation** — catches typos, suggests corrections
- **Single post analysis** — extract post metadata + all nested comments
- **Batch subreddit analysis** — fetch, filter, and deep-analyze posts
- **Pain point extraction** — keyword-based detection of complaints, wishes, and workarounds
- **Multiple strategies** — filter by engagement, impact, problems, or opportunities
- **JSON export** — save full reports for further processing

## Quick Start

```bash
git clone https://github.com/guangtouwangba/reddit_json_skill.git
cd reddit_json_skill
pip install -r requirements.txt
```

## Usage

### Validate a subreddit name

```bash
python reddit_analyzer.py validate startups
# r/startups - 1,999,648 subscribers
#   Status: OK (5 recent posts)

python reddit_analyzer.py validate openclawd
# r/openclawd looks like a typo (0 subscribers, 0 posts)
# Did you mean:
#   r/OpenClaw          12,300 subs | ...
```

### Analyze a single post

```bash
python reddit_analyzer.py post "https://www.reddit.com/r/startups/comments/abc123/example" --analyze
```

### Batch analyze a subreddit

```bash
# Hot posts with default settings
python reddit_analyzer.py analyze startups

# Top posts from the past week, filtered for problem-related discussions
python reddit_analyzer.py analyze startups --sort top --time week --strategy problems

# Deep analysis with JSON export
python reddit_analyzer.py analyze startups --limit 50 --deep 15 --output report.json
```

### Filtering Strategies

| Strategy | What it does |
|----------|-------------|
| `all` | No filtering (default) |
| `high_engagement` | Posts with 50+ comments |
| `high_impact` | Posts with 100+ score |
| `problems` | Titles mentioning problems, frustrations, help requests |
| `opportunities` | Titles about alternatives, switching, comparisons |

## Use as a Claude Code Skill

This project also works as a [Claude Code](https://docs.anthropic.com/en/docs/claude-code) skill. Copy or symlink `skills/reddit-json-hack.md` into your skills directory:

```bash
# Example: add to your project's skills
cp skills/reddit-json-hack.md /path/to/your/project/.claude/skills/
```

Then Claude Code can use it to analyze Reddit data within conversations.

## How It Works

Reddit exposes a hidden JSON API on every page:

```
https://www.reddit.com/r/startups/hot/.json?limit=25
https://www.reddit.com/r/startups/top/.json?t=week&limit=50
https://www.reddit.com/r/startups/comments/abc123/.json
```

No authentication needed. The tool fetches this data, extracts comments recursively, and scans for pain/wish/workaround keywords to surface product insights.

## Rate Limiting

Reddit allows ~60 unauthenticated requests per minute. The tool adds a 2-second delay between requests automatically.

## License

[MIT](LICENSE)
