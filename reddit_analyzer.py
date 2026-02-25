#!/usr/bin/env python3
# MIT License - Copyright (c) 2026 guangtouwangba
"""
Reddit JSON Analyzer - Fetch and analyze Reddit data using the .json API hack.

No API key required. Supports:
  - Subreddit name validation and typo correction
  - Single post extraction (post + comments)
  - Subreddit batch analysis (hot/new/top/rising)
  - Pain point and product opportunity discovery
  - Trend analysis

Usage:
  # Validate a subreddit name
  python reddit_analyzer.py validate openclawd

  # Analyze a single post
  python reddit_analyzer.py post "https://www.reddit.com/r/startups/comments/abc123/example"

  # Batch analyze a subreddit
  python reddit_analyzer.py analyze startups --sort hot --limit 25 --strategy problems

  # Analyze top posts from the past week
  python reddit_analyzer.py analyze startups --sort top --time week --limit 50

  # Export results to JSON
  python reddit_analyzer.py analyze startups --output results.json
"""

import argparse
import json
import re
import sys
import time
from collections import Counter
from datetime import datetime, timedelta

try:
    import requests
except ImportError:
    print("Error: 'requests' package is required. Install with: pip install requests")
    sys.exit(1)

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; RedditAnalyzer/1.0)"}
RATE_LIMIT_DELAY = 2  # seconds between requests


# =============================================================================
# Core: Reddit JSON Fetching
# =============================================================================

def get_reddit_json(url: str) -> dict:
    """Fetch any Reddit URL as JSON by appending /.json."""
    if not url.endswith(".json"):
        url = url.rstrip("/") + "/.json"
    response = requests.get(url, headers=HEADERS)
    response.raise_for_status()
    return response.json()


def extract_post_data(data: dict) -> dict:
    """Extract post metadata from Reddit JSON response."""
    post = data[0]["data"]["children"][0]["data"]
    return {
        "title": post["title"],
        "author": post["author"],
        "subreddit": post["subreddit"],
        "score": post["score"],
        "created_utc": post["created_utc"],
        "num_comments": post["num_comments"],
        "selftext": post.get("selftext", ""),
        "url": post["url"],
        "permalink": post.get("permalink", ""),
    }


def extract_comments(data: dict, max_depth: int = 10) -> list:
    """Recursively extract all comments from Reddit JSON response."""
    comments = []

    def recurse(node, depth=0):
        if not isinstance(node, dict) or depth > max_depth:
            return
        kind = node.get("kind")
        d = node.get("data", {})
        if kind == "t1":
            body = d.get("body", "")
            if body and body not in ("[deleted]", "[removed]"):
                comments.append({
                    "author": d.get("author"),
                    "body": body,
                    "score": d.get("score", 0),
                    "depth": depth,
                    "created_utc": d.get("created_utc"),
                })
            replies = d.get("replies")
            if isinstance(replies, dict):
                for child in replies.get("data", {}).get("children", []):
                    recurse(child, depth + 1)

    if len(data) > 1:
        for child in data[1].get("data", {}).get("children", []):
            recurse(child, 0)

    return comments


# =============================================================================
# Subreddit Name Validation
# =============================================================================

def validate_subreddit(name: str) -> dict:
    """
    Validate subreddit name. Returns status and suggestions if likely typo.

    Returns:
        {'status': 'ok', 'name': ..., 'subscribers': ..., 'description': ...}
        {'status': 'likely_typo', 'name': ..., 'suggestions': [...]}
        {'status': 'not_found', 'name': ..., 'suggestions': [...]}
    """
    # 1. Check about info
    about_url = f"https://www.reddit.com/r/{name}/about.json"
    resp = requests.get(about_url, headers=HEADERS)

    if resp.status_code == 404:
        return {"status": "not_found", "name": name, "suggestions": search_similar(name)}

    if resp.status_code == 403:
        return {"status": "private_or_banned", "name": name}

    about = resp.json().get("data", {})
    subscribers = about.get("subscribers", 0)

    if about.get("quarantine"):
        return {"status": "quarantined", "name": name, "subscribers": subscribers}

    # 2. Check if there are posts
    hot_url = f"https://www.reddit.com/r/{name}/hot/.json?limit=5"
    hot_resp = requests.get(hot_url, headers=HEADERS)
    hot_data = hot_resp.json()
    post_count = len(hot_data.get("data", {}).get("children", []))

    # 3. Evaluate
    if subscribers < 10 and post_count == 0:
        return {
            "status": "likely_typo",
            "name": name,
            "subscribers": subscribers,
            "posts": post_count,
            "suggestions": search_similar(name),
        }

    return {
        "status": "ok",
        "name": name,
        "display_name": about.get("display_name", name),
        "subscribers": subscribers,
        "description": about.get("public_description", ""),
        "posts": post_count,
    }


def search_similar(name: str) -> list:
    """Search for subreddits similar to the input name using multiple variants."""
    variants = [name]
    # Remove possible extra trailing letters
    if len(name) > 4:
        variants.append(name[:-1])
        variants.append(name[:-2])
    # Insert spaces at camelCase boundaries
    spaced = re.sub(r"([a-z])([A-Z])", r"\1 \2", name)
    if spaced != name:
        variants.append(spaced)
    # Double letter -> single letter
    for ch in set(name):
        if name.count(ch * 2) > 0:
            variants.append(name.replace(ch * 2, ch, 1))

    seen = set()
    results = []

    for query in variants[:4]:
        url = f"https://www.reddit.com/subreddits/search.json?q={query}&limit=5"
        try:
            resp = requests.get(url, headers=HEADERS)
            data = resp.json()
            for child in data.get("data", {}).get("children", []):
                d = child["data"]
                display = d["display_name"]
                if display.lower() not in seen:
                    seen.add(display.lower())
                    results.append({
                        "name": display,
                        "subscribers": d.get("subscribers", 0),
                        "description": d.get("public_description", "")[:100],
                    })
        except Exception:
            continue
        time.sleep(1)

    results.sort(key=lambda x: x["subscribers"], reverse=True)
    return results[:8]


# =============================================================================
# Subreddit Post Fetching
# =============================================================================

def get_subreddit_posts(subreddit: str, sort: str = "hot", limit: int = 25,
                        time_filter: str = None) -> list:
    """
    Fetch posts from a subreddit.

    Args:
        subreddit: Subreddit name (e.g., 'startups')
        sort: 'hot', 'new', 'top', 'rising'
        limit: Number of posts (max 100)
        time_filter: For 'top' sort - 'hour', 'day', 'week', 'month', 'year', 'all'
    """
    url = f"https://www.reddit.com/r/{subreddit}/{sort}/.json?limit={limit}"
    if time_filter and sort == "top":
        url += f"&t={time_filter}"

    response = requests.get(url, headers=HEADERS)
    response.raise_for_status()
    data = response.json()

    posts = []
    for child in data["data"]["children"]:
        post = child["data"]
        posts.append({
            "id": post["id"],
            "title": post["title"],
            "author": post["author"],
            "score": post["score"],
            "num_comments": post["num_comments"],
            "created_utc": post["created_utc"],
            "selftext": post.get("selftext", ""),
            "permalink": post["permalink"],
            "url": f"https://www.reddit.com{post['permalink']}",
        })

    return posts


# =============================================================================
# Post Filtering
# =============================================================================

def filter_posts(posts: list, strategy: str = "high_engagement") -> list:
    """Filter posts based on analysis strategy."""
    if strategy == "high_engagement":
        return [p for p in posts if p["num_comments"] >= 50]
    elif strategy == "high_impact":
        return [p for p in posts if p["score"] >= 100]
    elif strategy == "problems":
        keywords = ["problem", "issue", "frustrated", "hate", "annoying",
                     "struggling", "help", "advice", "recommendation"]
        return [p for p in posts if any(kw in p["title"].lower() for kw in keywords)]
    elif strategy == "opportunities":
        keywords = ["alternative", "switching", "looking for", "recommendation",
                     "vs", "compared", "better than", "replace"]
        return [p for p in posts if any(kw in p["title"].lower() for kw in keywords)]
    return posts


# =============================================================================
# Content Analysis
# =============================================================================

PAIN_KEYWORDS = [
    "hate", "annoying", "frustrating", "sucks", "terrible",
    "painful", "broken", "useless", "waste", "problem",
]

WISH_KEYWORDS = [
    "wish", "want", "need", "looking for", "would love",
    "if only", "dream of", "hope", "expect",
]

WORKAROUND_KEYWORDS = [
    "workaround", "hack", "temporary fix", "manual process",
    "using excel", "spreadsheet", "script", "automation",
]


def analyze_for_opportunities(comments: list) -> dict:
    """Analyze comments to extract pain points, wishes, and workarounds."""
    findings = {
        "pain_points": [],
        "feature_requests": [],
        "product_wishes": [],
        "workarounds": [],
    }

    for comment in comments:
        text = comment["body"].lower()

        if any(kw in text for kw in PAIN_KEYWORDS):
            findings["pain_points"].append({
                "text": comment["body"][:200],
                "score": comment["score"],
                "author": comment["author"],
            })

        if any(kw in text for kw in WISH_KEYWORDS):
            findings["product_wishes"].append({
                "text": comment["body"][:200],
                "score": comment["score"],
            })

        if any(kw in text for kw in WORKAROUND_KEYWORDS):
            findings["workarounds"].append({
                "text": comment["body"][:200],
                "score": comment["score"],
            })

    return findings


def categorize_topic(title: str) -> str:
    """Categorize a post title into a topic."""
    categories = {
        "pricing": ["price", "cost", "expensive", "cheap", "money", "afford"],
        "features": ["feature", "function", "capability", "missing", "lack"],
        "ux_ui": ["interface", "design", "usability", "confusing", "difficult"],
        "performance": ["slow", "fast", "speed", "lag", "crash", "bug"],
        "support": ["support", "help", "customer service", "response"],
        "integration": ["integrate", "connect", "sync", "api", "import", "export"],
    }
    title_lower = title.lower()
    for category, keywords in categories.items():
        if any(kw in title_lower for kw in keywords):
            return category
    return "general"


def get_hot_topics(posts: list, top_n: int = 10) -> list:
    """Extract trending topics from post titles."""
    words = []
    for post in posts:
        title_words = re.findall(r"\b[a-zA-Z]{4,}\b", post["title"].lower())
        words.extend(title_words)
    return Counter(words).most_common(top_n)


# =============================================================================
# Full Analysis Pipeline
# =============================================================================

def analyze_subreddit(subreddit: str, sort: str = "hot", limit: int = 25,
                      time_filter: str = None, strategy: str = "all",
                      max_deep_posts: int = 10) -> dict:
    """
    Full subreddit analysis pipeline.

    1. Validate subreddit name
    2. Fetch posts
    3. Filter by strategy
    4. Deep-analyze top posts (fetch comments)
    5. Aggregate findings
    """
    # 1. Validate
    validation = validate_subreddit(subreddit)
    if validation["status"] != "ok":
        return {"error": "validation_failed", "validation": validation}

    print(f"Analyzing r/{subreddit} ({validation['subscribers']:,} subscribers)...")

    # 2. Fetch posts
    posts = get_subreddit_posts(subreddit, sort=sort, limit=limit, time_filter=time_filter)
    print(f"  Fetched {len(posts)} posts")

    # 3. Filter
    if strategy != "all":
        filtered = filter_posts(posts, strategy=strategy)
        print(f"  Filtered to {len(filtered)} posts (strategy: {strategy})")
    else:
        filtered = posts

    # 4. Deep-analyze top posts
    deep_posts = sorted(filtered, key=lambda p: p["num_comments"], reverse=True)[:max_deep_posts]
    print(f"  Deep-analyzing top {len(deep_posts)} posts by comment count...")

    all_findings = {
        "pain_points": [],
        "product_wishes": [],
        "workarounds": [],
        "topics": {},
    }
    total_comments = 0

    for i, post in enumerate(deep_posts):
        try:
            print(f"  [{i+1}/{len(deep_posts)}] {post['title'][:60]}...")
            post_data = get_reddit_json(post["url"])
            comments = extract_comments(post_data)
            total_comments += len(comments)

            analysis = analyze_for_opportunities(comments)
            all_findings["pain_points"].extend(analysis["pain_points"])
            all_findings["product_wishes"].extend(analysis["product_wishes"])
            all_findings["workarounds"].extend(analysis["workarounds"])

            topic = categorize_topic(post["title"])
            all_findings["topics"].setdefault(topic, []).append({
                "title": post["title"],
                "pain_count": len(analysis["pain_points"]),
                "score": post["score"],
            })

            time.sleep(RATE_LIMIT_DELAY)
        except Exception as e:
            print(f"  Error: {e}")
            continue

    # 5. Build report
    pain_sorted = sorted(all_findings["pain_points"], key=lambda x: x["score"], reverse=True)
    wish_sorted = sorted(all_findings["product_wishes"], key=lambda x: x["score"], reverse=True)
    workaround_sorted = sorted(all_findings["workarounds"], key=lambda x: x["score"], reverse=True)

    report = {
        "subreddit": subreddit,
        "subscribers": validation["subscribers"],
        "summary": {
            "total_posts_fetched": len(posts),
            "posts_analyzed": len(deep_posts),
            "total_comments_analyzed": total_comments,
            "sort": sort,
            "strategy": strategy,
        },
        "pain_points": {
            "count": len(pain_sorted),
            "top": pain_sorted[:20],
        },
        "product_wishes": {
            "count": len(wish_sorted),
            "top": wish_sorted[:20],
        },
        "workarounds": {
            "count": len(workaround_sorted),
            "top": workaround_sorted[:20],
        },
        "topics": all_findings["topics"],
        "trending_keywords": get_hot_topics(posts),
    }

    return report


# =============================================================================
# CLI
# =============================================================================

def cmd_validate(args):
    """Handle 'validate' subcommand."""
    result = validate_subreddit(args.name)
    if result["status"] == "ok":
        print(f"r/{result['display_name']} - {result['subscribers']:,} subscribers")
        print(f"  {result['description'][:100]}")
        print(f"  Status: OK ({result['posts']} recent posts)")
    elif result["status"] == "likely_typo":
        print(f"r/{result['name']} looks like a typo ({result['subscribers']} subscribers, {result['posts']} posts)")
        print("\nDid you mean:")
        for s in result["suggestions"]:
            print(f"  r/{s['name']:25s} {s['subscribers']:>10,} subs | {s['description']}")
    elif result["status"] == "not_found":
        print(f"r/{result['name']} does not exist.")
        print("\nSimilar subreddits:")
        for s in result["suggestions"]:
            print(f"  r/{s['name']:25s} {s['subscribers']:>10,} subs | {s['description']}")
    else:
        print(f"r/{result['name']}: {result['status']}")


def cmd_post(args):
    """Handle 'post' subcommand."""
    data = get_reddit_json(args.url)
    post = extract_post_data(data)
    comments = extract_comments(data)

    print(f"Title: {post['title']}")
    print(f"Author: u/{post['author']} | Score: {post['score']} | Comments: {post['num_comments']}")
    print(f"Subreddit: r/{post['subreddit']}")
    if post["selftext"]:
        print(f"\n{post['selftext'][:500]}")

    print(f"\n--- {len(comments)} comments extracted ---")

    if args.analyze:
        analysis = analyze_for_opportunities(comments)
        print(f"\nPain points: {len(analysis['pain_points'])}")
        for p in sorted(analysis["pain_points"], key=lambda x: x["score"], reverse=True)[:5]:
            print(f"  [{p['score']:+d}] {p['text'][:120]}")
        print(f"\nProduct wishes: {len(analysis['product_wishes'])}")
        for p in sorted(analysis["product_wishes"], key=lambda x: x["score"], reverse=True)[:5]:
            print(f"  [{p['score']:+d}] {p['text'][:120]}")
        print(f"\nWorkarounds: {len(analysis['workarounds'])}")
        for p in sorted(analysis["workarounds"], key=lambda x: x["score"], reverse=True)[:5]:
            print(f"  [{p['score']:+d}] {p['text'][:120]}")

    if args.output:
        result = {"post": post, "comments": comments}
        if args.analyze:
            result["analysis"] = analyze_for_opportunities(comments)
        with open(args.output, "w") as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"\nSaved to {args.output}")


def cmd_analyze(args):
    """Handle 'analyze' subcommand."""
    report = analyze_subreddit(
        subreddit=args.subreddit,
        sort=args.sort,
        limit=args.limit,
        time_filter=args.time,
        strategy=args.strategy,
        max_deep_posts=args.deep,
    )

    if "error" in report:
        v = report["validation"]
        if v["status"] == "likely_typo":
            print(f"\nr/{v['name']} looks like a typo. Did you mean:")
            for s in v["suggestions"]:
                print(f"  r/{s['name']:25s} {s['subscribers']:>10,} subs")
        elif v["status"] == "not_found":
            print(f"\nr/{v['name']} does not exist. Similar:")
            for s in v["suggestions"]:
                print(f"  r/{s['name']:25s} {s['subscribers']:>10,} subs")
        else:
            print(f"\nValidation failed: {v}")
        sys.exit(1)

    # Print summary
    s = report["summary"]
    print(f"\n{'='*60}")
    print(f"REPORT: r/{report['subreddit']} ({report['subscribers']:,} subscribers)")
    print(f"Posts fetched: {s['total_posts_fetched']} | Analyzed: {s['posts_analyzed']} | Comments: {s['total_comments_analyzed']}")
    print(f"{'='*60}")

    print(f"\nPAIN POINTS ({report['pain_points']['count']} found):")
    for p in report["pain_points"]["top"][:10]:
        print(f"  [{p['score']:+d}] {p['text'][:120]}")

    print(f"\nPRODUCT WISHES ({report['product_wishes']['count']} found):")
    for p in report["product_wishes"]["top"][:10]:
        print(f"  [{p['score']:+d}] {p['text'][:120]}")

    print(f"\nWORKAROUNDS ({report['workarounds']['count']} found):")
    for p in report["workarounds"]["top"][:10]:
        print(f"  [{p['score']:+d}] {p['text'][:120]}")

    print(f"\nTOPIC DISTRIBUTION:")
    for topic, items in sorted(report["topics"].items(), key=lambda x: len(x[1]), reverse=True):
        print(f"  {topic}: {len(items)} posts")

    print(f"\nTRENDING KEYWORDS:")
    for word, count in report["trending_keywords"]:
        print(f"  {word}: {count}")

    if args.output:
        with open(args.output, "w") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        print(f"\nFull report saved to {args.output}")


def main():
    parser = argparse.ArgumentParser(
        description="Reddit JSON Analyzer - Analyze subreddits for pain points and opportunities",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s validate openclawd
  %(prog)s post "https://www.reddit.com/r/startups/comments/abc123/example" --analyze
  %(prog)s analyze startups --sort top --time week --strategy problems
  %(prog)s analyze startups --limit 50 --deep 15 --output report.json
        """,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # validate
    p_validate = subparsers.add_parser("validate", help="Validate a subreddit name and suggest corrections")
    p_validate.add_argument("name", help="Subreddit name to validate")

    # post
    p_post = subparsers.add_parser("post", help="Analyze a single Reddit post")
    p_post.add_argument("url", help="Reddit post URL")
    p_post.add_argument("--analyze", action="store_true", help="Run pain point analysis on comments")
    p_post.add_argument("--output", "-o", help="Save results to JSON file")

    # analyze
    p_analyze = subparsers.add_parser("analyze", help="Batch analyze a subreddit")
    p_analyze.add_argument("subreddit", help="Subreddit name")
    p_analyze.add_argument("--sort", choices=["hot", "new", "top", "rising"], default="hot")
    p_analyze.add_argument("--time", choices=["hour", "day", "week", "month", "year", "all"],
                           help="Time filter (only for --sort top)")
    p_analyze.add_argument("--limit", type=int, default=25, help="Number of posts to fetch (max 100)")
    p_analyze.add_argument("--strategy", choices=["all", "high_engagement", "high_impact", "problems", "opportunities"],
                           default="all", help="Post filtering strategy")
    p_analyze.add_argument("--deep", type=int, default=10, help="Number of top posts to deep-analyze with comments")
    p_analyze.add_argument("--output", "-o", help="Save full report to JSON file")

    args = parser.parse_args()

    if args.command == "validate":
        cmd_validate(args)
    elif args.command == "post":
        cmd_post(args)
    elif args.command == "analyze":
        cmd_analyze(args)


if __name__ == "__main__":
    main()
