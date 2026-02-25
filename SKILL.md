---
name: reddit-json-hack
description: Use when analyzing Reddit content, extracting data from Reddit posts or subreddits, discovering product opportunities through batch analysis, or needing structured conversation data from Reddit threads
---

# Reddit JSON Hack

## Overview

Reddit provides a hidden JSON API by appending `/.json` to any Reddit post URL. This returns the complete post data including all comments, metadata, and vote counts in machine-readable JSON format.

## Companion Script

This skill comes with a ready-to-use CLI script: `reddit_analyzer.py` (located in the same directory as this SKILL.md).

**Setup:**
```bash
pip install requests  # only dependency
```

**Quick usage:**
```bash
# Validate a subreddit name (catches typos, suggests corrections)
python reddit_analyzer.py validate openclawd

# Analyze a single post with pain point extraction
python reddit_analyzer.py post "https://www.reddit.com/r/startups/comments/abc123/example" --analyze

# Batch analyze a subreddit for pain points and opportunities
python reddit_analyzer.py analyze startups --sort top --time week --strategy problems

# Export full report to JSON
python reddit_analyzer.py analyze startups --limit 50 --deep 15 --output report.json
```

**When to use the script vs. inline code:**
- Use the script for quick CLI analysis or when you need structured JSON output
- Use the inline code snippets below when you need to customize the analysis logic within a conversation

## When to Use

- **Product Discovery**: Find user pain points, product opportunities, and market demands
- **Competitive Analysis**: Analyze user complaints about competing products
- **Feature Research**: Understand what features users want
- **Market Validation**: Validate whether product ideas have real demand
- Analyzing Reddit conversations programmatically
- Extracting data from Reddit posts for research
- Building datasets from Reddit discussions
- Archiving Reddit threads
- Processing Reddit content without web scraping

## Quick Reference

### Single Post Analysis

| Action | URL Pattern | Output |
|--------|-------------|--------|
| Post JSON | `https://www.reddit.com/r/subreddit/comments/post_id/.json` | Full post + comments |
| User profile JSON | `https://www.reddit.com/user/username/.json` | User submissions/comments |

### Subreddit Bulk Analysis

| Action | URL Pattern | Parameters |
|--------|-------------|------------|
| Hot posts | `/r/subreddit/hot/.json` | `limit` (max 100) |
| New posts | `/r/subreddit/new/.json` | `limit` |
| Top posts | `/r/subreddit/top/.json` | `t=hour/day/week/month/year/all` |
| Rising posts | `/r/subreddit/rising/.json` | `limit` |

**Examples:**
```bash
# Get r/startups hot posts
curl "https://www.reddit.com/r/startups/hot/.json?limit=25"

# Get this week's top posts
curl "https://www.reddit.com/r/startups/top/.json?t=week&limit=50"

# Get latest posts
curl "https://www.reddit.com/r/startups/new/.json?limit=25"
```

## Subreddit Name Validation (Required First Step)

**Before fetching any data, you must first validate the subreddit name.** User input may contain typos (e.g., `openclawd` vs `openclaw`), and fetching directly would return empty data and waste time.

### Validation Flow

```
User inputs name → 1. Fetch about.json to check if it exists
                 → 2. Check subscribers count and whether posts are empty
                 → 3. If abnormal (<10 subscribers or 0 posts) → Search similar names → Ask user to confirm
                 → 4. Proceed to formal analysis after confirmation
```

### Step 1: Verify subreddit exists and is active

```bash
# Get subreddit basic info
curl -s -A "Mozilla/5.0 (compatible; AnalysisBot/1.0)" \
  "https://www.reddit.com/r/{name}/about.json"

# Also fetch post list to check if there is content
curl -s -A "Mozilla/5.0 (compatible; AnalysisBot/1.0)" \
  "https://www.reddit.com/r/{name}/hot/.json?limit=5"
```

**Decision criteria:**

| Situation | about.json response | hot.json children | Action |
|-----------|--------------------|--------------------|--------|
| Active | subscribers > 100 | Has posts | Proceed to analysis |
| Exists but empty | subscribers < 10, children=[] | Empty | **Likely typo, trigger search** |
| Does not exist | 404 or error | N/A | **Trigger search** |
| Private/banned | 403 or quarantine=true | N/A | Notify user |

### Step 2: Search for similar subreddits

When validation fails, use Reddit's search API to find the subreddit the user likely intended:

```bash
# Search subreddits by keyword
curl -s -A "Mozilla/5.0 (compatible; AnalysisBot/1.0)" \
  "https://www.reddit.com/subreddits/search.json?q={keyword}&limit=10"
```

**Search strategies:**
1. Search with the original name (e.g., `openclawd`)
2. Remove possible typo suffixes and search again (e.g., remove trailing `d` -> `openclaw`)
3. Split into multiple keywords and search (e.g., `open claw`, `open claude`)

```python
import requests, json

def validate_subreddit(name: str) -> dict:
    """
    Validate subreddit name and return validation result.
    Must be called before any analysis.
    """
    headers = {'User-Agent': 'Mozilla/5.0 (compatible; AnalysisBot/1.0)'}

    # 1. Check about info
    about_url = f"https://www.reddit.com/r/{name}/about.json"
    resp = requests.get(about_url, headers=headers)

    if resp.status_code == 404:
        return {'status': 'not_found', 'name': name, 'suggestion': search_similar(name)}

    about = resp.json().get('data', {})
    subscribers = about.get('subscribers', 0)

    # 2. Check if there are posts
    hot_url = f"https://www.reddit.com/r/{name}/hot/.json?limit=5"
    hot_resp = requests.get(hot_url, headers=headers)
    hot_data = hot_resp.json()
    post_count = len(hot_data.get('data', {}).get('children', []))

    # 3. Evaluate
    if subscribers < 10 and post_count == 0:
        return {
            'status': 'likely_typo',
            'name': name,
            'subscribers': subscribers,
            'posts': post_count,
            'suggestion': search_similar(name)
        }

    return {
        'status': 'ok',
        'name': name,
        'display_name': about.get('display_name', name),
        'subscribers': subscribers,
        'description': about.get('public_description', ''),
        'posts': post_count,
    }


def search_similar(name: str) -> list:
    """
    Search for subreddits similar to the input name.
    Try multiple variants to improve hit rate.
    """
    headers = {'User-Agent': 'Mozilla/5.0 (compatible; AnalysisBot/1.0)'}

    # Generate search variants
    variants = [name]
    # Remove possible extra letters from the end
    if len(name) > 4:
        variants.append(name[:-1])
        variants.append(name[:-2])
    # Insert spaces at camelCase/concatenation boundaries
    import re
    spaced = re.sub(r'([a-z])([A-Z])', r'\1 \2', name)
    if spaced != name:
        variants.append(spaced)
    # Common spelling fix: double letter -> single letter
    for ch in set(name):
        if name.count(ch * 2) > 0:
            variants.append(name.replace(ch * 2, ch, 1))

    seen = set()
    results = []

    for query in variants[:4]:  # Try up to 4 variants
        url = f"https://www.reddit.com/subreddits/search.json?q={query}&limit=5"
        try:
            resp = requests.get(url, headers=headers)
            data = resp.json()
            for child in data.get('data', {}).get('children', []):
                d = child['data']
                display = d['display_name']
                if display.lower() not in seen:
                    seen.add(display.lower())
                    results.append({
                        'name': display,
                        'subscribers': d.get('subscribers', 0),
                        'description': d.get('public_description', '')[:100],
                    })
        except Exception:
            continue

    # Sort by subscriber count, most relevant first
    results.sort(key=lambda x: x['subscribers'], reverse=True)
    return results[:8]
```

### Step 3: Present candidates and confirm

When a likely typo is detected, present candidates to the user:

```markdown
## ⚠️ Subreddit Name Validation

`r/{input_name}` doesn't look right ({subscribers} subscribers, {posts} posts).

You might be looking for:

| Subreddit | Subscribers | Description |
|-----------|-------------|-------------|
| r/xxx | 45,175 | xxx... |
| r/yyy | 12,300 | yyy... |
| r/zzz | 8,900  | zzz... |

Which subreddit would you like to analyze?
```

### Complete usage example

```bash
# 1. Validate first (two requests in parallel)
curl -s -A "Mozilla/5.0 (compatible; AnalysisBot/1.0)" \
  "https://www.reddit.com/r/openclawd/about.json" -o /tmp/reddit_about.json &
curl -s -A "Mozilla/5.0 (compatible; AnalysisBot/1.0)" \
  "https://www.reddit.com/r/openclawd/hot/.json?limit=5" -o /tmp/reddit_check.json &
wait

# 2. Quick check with python
python3 -c "
import json
about = json.load(open('/tmp/reddit_about.json')).get('data', {})
hot = json.load(open('/tmp/reddit_check.json'))
posts = len(hot.get('data', {}).get('children', []))
subs = about.get('subscribers', 0)
print(f'subscribers={subs}, posts={posts}')
if subs < 10 and posts == 0:
    print('WARNING: likely typo, searching similar...')
"

# 3. If abnormal, search for similar names
curl -s -A "Mozilla/5.0 (compatible; AnalysisBot/1.0)" \
  "https://www.reddit.com/subreddits/search.json?q=openclaw&limit=10" | \
  python3 -c "
import json, sys
data = json.load(sys.stdin)
for c in data['data']['children']:
    d = c['data']
    print(f\"r/{d['display_name']:20s} {d.get('subscribers',0):>8,} subs | {d.get('public_description','')[:60]}\")
"
```

## Implementation

### Python Example

```python
import requests
import json

def get_reddit_json(url: str) -> dict:
    """
    Fetch Reddit post as JSON.
    Add .json suffix to any Reddit post URL.
    """
    # Ensure URL ends with .json
    if not url.endswith('.json'):
        url = url.rstrip('/') + '/.json'

    headers = {
        'User-Agent': 'Mozilla/5.0 (compatible; AnalysisBot/1.0)'
    }

    response = requests.get(url, headers=headers)
    response.raise_for_status()
    return response.json()

def extract_post_data(data: dict) -> dict:
    """Extract relevant fields from Reddit JSON structure."""
    post = data[0]['data']['children'][0]['data']

    return {
        'title': post['title'],
        'author': post['author'],
        'subreddit': post['subreddit'],
        'score': post['score'],
        'created_utc': post['created_utc'],
        'num_comments': post['num_comments'],
        'selftext': post.get('selftext', ''),
        'url': post['url'],
    }

def extract_comments(data: dict) -> list:
    """Extract all comments from Reddit JSON."""
    comments = []

    def recurse_comments(node, depth=0):
        """Recursively extract comment tree."""
        if not isinstance(node, dict):
            return

        kind = node.get('kind')
        comment_data = node.get('data', {})

        if kind == 't1':  # t1 = comment
            comments.append({
                'author': comment_data.get('author'),
                'body': comment_data.get('body'),
                'score': comment_data.get('score'),
                'depth': depth,
                'created_utc': comment_data.get('created_utc'),
            })

            # Recurse into replies
            replies = comment_data.get('replies')
            if isinstance(replies, dict):
                children = replies.get('data', {}).get('children', [])
                for child in children:
                    recurse_comments(child, depth + 1)

    # Start from comments listing
    if len(data) > 1:
        for child in data[1].get('data', {}).get('children', []):
            recurse_comments(child, 0)

    return comments

# Usage
url = "https://www.reddit.com/r/AskReddit/comments/abc123/example_post"
data = get_reddit_json(url)
post = extract_post_data(data)
comments = extract_comments(data)
```

### JavaScript Example

```javascript
async function getRedditJson(url) {
    // Ensure URL ends with .json
    const jsonUrl = url.endsWith('.json')
        ? url
        : `${url.replace(/\/$/, '')}/.json`;

    const response = await fetch(jsonUrl, {
        headers: {
            'User-Agent': 'Mozilla/5.0 (compatible; AnalysisBot/1.0)'
        }
    });

    if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
    }

    return response.json();
}

function extractPostData(data) {
    const post = data[0].data.children[0].data;

    return {
        title: post.title,
        author: post.author,
        subreddit: post.subreddit,
        score: post.score,
        createdUtc: post.created_utc,
        numComments: post.num_comments,
        selfText: post.selftext || '',
        url: post.url
    };
}

// Usage
const url = 'https://www.reddit.com/r/AskReddit/comments/abc123/example_post';
const data = await getRedditJson(url);
const post = extractPostData(data);
```

### cURL Example

```bash
# Get post as JSON
curl -A "Mozilla/5.0 (compatible; AnalysisBot/1.0)" \
     "https://www.reddit.com/r/AskReddit/comments/abc123/.json"

# Save to file
curl -A "Mozilla/5.0 (compatible; AnalysisBot/1.0)" \
     "https://www.reddit.com/r/AskReddit/comments/abc123/.json" \
     -o post_data.json
```

## JSON Structure

```json
[
  {
    "kind": "Listing",
    "data": {
      "children": [
        {
          "kind": "t3",
          "data": {
            "title": "Post Title",
            "author": "username",
            "subreddit": "subreddit_name",
            "score": 1234,
            "num_comments": 56,
            "selftext": "Post body text",
            "created_utc": 1640000000.0,
            "url": "https://...",
            "permalink": "/r/subreddit/comments/..."
          }
        }
      ]
    }
  },
  {
    "kind": "Listing",
    "data": {
      "children": [
        {
          "kind": "t1",
          "data": {
            "author": "commenter",
            "body": "Comment text",
            "score": 42,
            "created_utc": 1640000100.0,
            "replies": {
              "data": {
                "children": [...]
              }
            }
          }
        }
      ]
    }
  }
]
```

**Structure Notes:**
- Array index 0: Post listing (always has 1 child - the post)
- Array index 1: Comments listing (nested tree structure)
- `kind`: `t1` = comment, `t3` = post/submission
- Comments have nested `replies` containing child comments

## Rate Limiting

- Reddit enforces rate limits on API requests
- Default limit: ~60 requests per minute for unauthenticated requests
- Add delays between requests: `time.sleep(2)` or equivalent
- Use proper User-Agent headers
- Consider OAuth for higher rate limits

## Common Mistakes

| Mistake | Fix |
|---------|-----|
| **Fetching without validating subreddit name first** | **Must validate with about.json first -- typos return empty data and waste time** |
| Missing User-Agent | Always include descriptive User-Agent header |
| Wrong URL format | Ensure `.json` is at the end, not replacing path segments |
| Ignoring rate limits | Add delays between requests |
| Not handling pagination | More comments? = fetch `after` parameter |
| Assuming flat structure | Comments are nested; use recursion |

## Important Notes

- **No authentication required** for basic read access
- **OAuth available** for higher rate limits and user-specific data
- **Comments may be truncated** for very long threads (check `after` for more)
- **Some posts/comments** may be deleted or removed (check `body` for `[deleted]`)
- **Reddit may change** this API without notice (unofficial endpoint)

## Content Analysis Framework

### Discovering Pain Points

When analyzing Reddit discussions, focus on the following complaint signals:

| Complaint Type | Keyword Signals | Analysis Focus |
|---------------|----------------|----------------|
| **Existing product defects** | "broken", "doesn't work", "sucks", "frustrating" | What features don't work? Why? |
| **Cumbersome processes** | "too complicated", "annoying", "takes forever" | Which steps drive people crazy? |
| **Overpricing** | "overpriced", "too expensive", "not worth" | Where are the pricing pain points? |
| **Missing features** | "wish it had", "missing", "why can't" | What features do users expect? |
| **Alternative demand** | "alternative to", "switching from", "looking for" | Why do users want to switch? |

### Discovering Product Opportunities

Identify potential new product demands:

```python
def analyze_for_opportunities(comments: list) -> dict:
    """
    Analyze comments to extract pain points and product opportunities
    """
    opportunities = {
        'pain_points': [],      # Pain point list
        'feature_requests': [], # Feature requests
        'product_wishes': [],   # Product wishes
        'workarounds': [],      # Temporary solutions (important!)
    }

    # Complaint-related keywords
    pain_keywords = [
        'hate', 'annoying', 'frustrating', 'sucks', 'terrible',
        'painful', 'broken', 'useless', 'waste', 'problem'
    ]

    # Wish-related keywords
    wish_keywords = [
        'wish', 'want', 'need', 'looking for', 'would love',
        'if only', 'dream of', 'hope', 'expect'
    ]

    # Workaround signals (how people temporarily solve problems)
    workaround_keywords = [
        'workaround', 'hack', 'temporary fix', 'manual process',
        'using excel', 'spreadsheet', 'script', 'automation'
    ]

    for comment in comments:
        text = comment['body'].lower()

        # Extract complaints
        if any(kw in text for kw in pain_keywords):
            opportunities['pain_points'].append({
                'text': comment['body'][:200],
                'score': comment['score'],
                'author': comment['author']
            })

        # Extract product wishes
        if any(kw in text for kw in wish_keywords):
            opportunities['product_wishes'].append({
                'text': comment['body'][:200],
                'score': comment['score']
            })

        # Extract workarounds (key signal!)
        if any(kw in text for kw in workaround_keywords):
            opportunities['workarounds'].append({
                'text': comment['body'][:200],
                'score': comment['score']
            })

    return opportunities
```

### Analysis Dimensions

**1. Vote-Weighted Pains**
```python
def get_top_pains(comments, min_score=10):
    """Filter for highly agreed-upon complaints"""
    return [
        c for c in comments
        if c['score'] > min_score
        and any(kw in c['body'].lower()
                for kw in ['hate', 'problem', 'wish'])
    ]
```

**2. Solution Signals**
- Temporary solutions mentioned by users (Excel, scripts, manual processes)
- "I use X + Y to achieve Z"
- "Every time I have to manually do..."

**3. Emotional Intensity**
- ALL CAPS words = strong emotions
- Multiple exclamation marks = urgent needs
- "literally" / "actually" = emphasizing real pain points

### Analysis Output Template

```markdown
## Analysis Results: [Subreddit/Topic]

### 🔴 Top Pain Points
1. **[Pain point description]** - Mentioned X times, highest upvotes Y
   - Specific complaint: "..."
   - Affected audience: [inference]

2. **[Pain point description]** ...

### 💡 Product Opportunities
1. **[Product idea]**
   - Problem solved: [pain point]
   - User demand: "..." (quote)
   - Feasibility: High/Medium/Low
   - Target users: [description]

2. **[Product idea]** ...

### 🔧 Workarounds (Validated Demands)
- What temporary solutions are users currently using?
- What real demands do these workarounds indicate?

### 📊 Sentiment Analysis
- Positive: X%
- Negative: X%
- Neutral: X%
- Primary sentiment: [summary]
```

## Subreddit Batch Analysis

### Get Subreddit Post List

```python
def get_subreddit_posts(subreddit: str, sort: str = 'hot', limit: int = 25) -> list:
    """
    Get subreddit post list

    Args:
        subreddit: Subreddit name (e.g., 'startups', 'Entrepreneur')
        sort: Sort method - 'hot', 'new', 'top', 'rising'
        limit: Number to fetch (max 100)
    """
    url = f"https://www.reddit.com/r/{subreddit}/{sort}/.json?limit={limit}"

    headers = {
        'User-Agent': 'Mozilla/5.0 (compatible; AnalysisBot/1.0)'
    }

    response = requests.get(url, headers=headers)
    response.raise_for_status()
    data = response.json()

    posts = []
    for child in data['data']['children']:
        post = child['data']
        posts.append({
            'title': post['title'],
            'author': post['author'],
            'score': post['score'],
            'num_comments': post['num_comments'],
            'created_utc': post['created_utc'],
            'selftext': post.get('selftext', ''),
            'permalink': post['permalink'],
            'url': f"https://www.reddit.com{post['permalink']}",
        })

    return posts
```

### Post Filtering Strategies

Choose different filtering methods based on analysis goals:

| Strategy | Use Case | Parameters |
|----------|----------|------------|
| **Hot first** | Understand current trending topics | `sort='hot'`, `limit=50` |
| **High engagement** | Find pain point clusters | Filter `num_comments > 50` |
| **High agreement** | Find universal problems | Filter `score > 100` |
| **Latest updates** | Track trend changes | `sort='new'`, time filter |
| **Best of the week** | Find quality discussions | `sort='top'`, `t='week'` |

```python
def filter_posts(posts: list, strategy: str = 'high_engagement') -> list:
    """
    Filter posts based on strategy
    """
    if strategy == 'high_engagement':
        # High engagement = likely more pain points/opinions
        return [p for p in posts if p['num_comments'] >= 50]

    elif strategy == 'high_impact':
        # High agreement = universal problems
        return [p for p in posts if p['score'] >= 100]

    elif strategy == 'problems':
        # Titles containing problem keywords
        problem_keywords = ['problem', 'issue', 'frustrated', 'hate', 'annoying',
                           'struggling', 'help', 'advice', 'recommendation']
        return [
            p for p in posts
            if any(kw in p['title'].lower() for kw in problem_keywords)
        ]

    elif strategy == 'opportunities':
        # Looking for alternatives/solutions
        opp_keywords = ['alternative', 'switching', 'looking for', 'recommendation',
                       'vs', 'compared', 'better than', 'replace']
        return [
            p for p in posts
            if any(kw in p['title'].lower() for kw in opp_keywords)
        ]

    return posts
```

### Batch Analysis Workflow

```python
def analyze_subreddit(subreddit: str, max_posts: int = 20) -> dict:
    """
    Fully analyze a subreddit

    Returns:
        {
            'summary': {
                'total_posts_analyzed': int,
                'total_comments': int,
                'date_range': (start, end),
            },
            'pain_points': [...],
            'opportunities': [...],
            'workarounds': [...],
            'trending_topics': [...],
            'detailed_findings': [...]
        }
    """
    # 1. Get posts
    posts = get_subreddit_posts(subreddit, sort='hot', limit=50)

    # 2. Filter posts worth analyzing
    filtered = filter_posts(posts, strategy='high_engagement')
    filtered = filtered[:max_posts]  # Limit quantity

    all_findings = {
        'pain_points': [],
        'opportunities': [],
        'workarounds': [],
        'topics': {}
    }

    # 3. Analyze one by one
    for post in filtered:
        try:
            # Get detailed content and comments
            post_data = get_reddit_json(post['url'])
            comments = extract_comments(post_data)

            # Analyze
            analysis = analyze_for_opportunities(comments)

            # Aggregate results
            all_findings['pain_points'].extend(analysis['pain_points'])
            all_findings['opportunities'].extend(analysis['product_wishes'])
            all_findings['workarounds'].extend(analysis['workarounds'])

            # Categorize by topic
            topic = categorize_topic(post['title'])
            if topic:
                all_findings['topics'].setdefault(topic, []).append({
                    'title': post['title'],
                    'pain_points': len(analysis['pain_points']),
                    'score': post['score']
                })

            # Rate limiting
            time.sleep(2)

        except Exception as e:
            print(f"Error analyzing {post['title']}: {e}")
            continue

    return all_findings

def categorize_topic(title: str) -> str:
    """
    Categorize topic based on title
    """
    categories = {
        'pricing': ['price', 'cost', 'expensive', 'cheap', 'money', 'afford'],
        'features': ['feature', 'function', 'capability', 'missing', 'lack'],
        'ux_ui': ['interface', 'design', 'usability', 'confusing', 'difficult'],
        'performance': ['slow', 'fast', 'speed', 'lag', 'crash', 'bug'],
        'support': ['support', 'help', 'customer service', 'response'],
        'integration': ['integrate', 'connect', 'sync', 'api', 'import', 'export'],
    }

    title_lower = title.lower()
    for category, keywords in categories.items():
        if any(kw in title_lower for kw in keywords):
            return category
    return 'general'
```

### Trend Analysis

```python
def analyze_trends(posts: list, days: int = 30) -> dict:
    """
    Analyze recent trends
    """
    import datetime

    cutoff = datetime.datetime.now() - datetime.timedelta(days=days)
    recent_posts = [
        p for p in posts
        if datetime.datetime.fromtimestamp(p['created_utc']) > cutoff
    ]

    return {
        'total_posts': len(recent_posts),
        'avg_score': sum(p['score'] for p in recent_posts) / len(recent_posts),
        'avg_comments': sum(p['num_comments'] for p in recent_posts) / len(recent_posts),
        'hot_topics': get_hot_topics(recent_posts),
        'pain_velocity': calculate_pain_velocity(recent_posts),
    }

def get_hot_topics(posts: list, top_n: int = 5) -> list:
    """
    Extract hot topics (aggregated by title keywords)
    """
    from collections import Counter
    import re

    # Extract meaningful words (simple version)
    words = []
    for post in posts:
        # Remove stop words and short words
        title_words = re.findall(r'\b[a-zA-Z]{4,}\b', post['title'].lower())
        words.extend(title_words)

    return Counter(words).most_common(top_n)
```

### Practical CLI Tools

Use the companion `reddit_analyzer.py` script in this directory:

```bash
# Validate name first (catches typos!)
python reddit_analyzer.py validate openclawd

# Quick pain point analysis
python reddit_analyzer.py analyze startups --strategy problems --deep 10

# Deep analysis with full export
python reddit_analyzer.py analyze startups --sort top --time month --limit 50 --deep 20 --output report.json

# Single post deep-dive
python reddit_analyzer.py post "https://www.reddit.com/r/SaaS/comments/xyz/my_post" --analyze --output post.json
```

## Privacy Considerations

- Respect user privacy when analyzing Reddit data
- Follow Reddit's content policy and terms of service
- Consider whether analysis results should be published
- Be aware of GDPR and other data protection regulations when processing user data
