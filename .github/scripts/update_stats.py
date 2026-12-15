import os
import re
from collections import defaultdict

import requests

TOKEN = os.environ.get("STATS_TOKEN") or os.environ.get("GITHUB_TOKEN")
REPO = os.environ.get("GITHUB_REPOSITORY", "Nighty3098/Nighty3098")
USERNAME = os.environ.get("PROFILE_USERNAME") or REPO.split("/")[0]
if not TOKEN:
    raise SystemExit("Missing STATS_TOKEN or GITHUB_TOKEN")

HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
}

QUERY = """
query($login: String!) {
  user(login: $login) {
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
    }
  }
}
"""


def run_graphql(query, variables):
    resp = requests.post(
        "https://api.github.com/graphql",
        json={"query": query, "variables": variables},
        headers=HEADERS,
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    if payload.get("errors"):
        raise RuntimeError(payload["errors"])
    return payload["data"]["user"]


def get_rest_counts(username):
    issues_resp = requests.get(
        "https://api.github.com/search/issues",
        params={"q": f"author:{username} type:issue is:closed", "per_page": 1},
        headers=HEADERS,
        timeout=30,
    )
    issues_resp.raise_for_status()
    closed_issues = issues_resp.json().get("total_count", 0)

    pushes = 0
    events_resp = requests.get(
        f"https://api.github.com/users/{username}/events/public",
        params={"per_page": 100},
        headers=HEADERS,
        timeout=30,
    )
    if events_resp.ok:
        events = events_resp.json()
        if isinstance(events, list):
            pushes = sum(1 for e in events if isinstance(e, dict) and e.get("type") == "PushEvent")

    return closed_issues, pushes


def main():
    user_data = run_graphql(QUERY, {"login": USERNAME})
    closed_issues, recent_pushes = get_rest_counts(USERNAME)

    followers = user_data["followers"]["totalCount"]
    repos_data = user_data["repositories"]
    total_repos = repos_data["totalCount"]

    total_stars = 0
    lang_bytes = defaultdict(int)
    for repo in repos_data["nodes"]:
        total_stars += repo.get("stargazerCount", 0)
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge.get("node", {}).get("name")
            size = edge.get("size", 0)
            if name:
                lang_bytes[name] += size

    contrib = user_data["contributionsCollection"]
    commits = contrib["totalCommitContributions"]
    prs = contrib["totalPullRequestContributions"]
    issues = contrib["totalIssueContributions"]

    total_bytes = sum(lang_bytes.values()) or 1
    top_languages = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:8]
    stats_rows = [
        ("Followers", followers),
        ("Stars", total_stars),
        ("Public repos", total_repos),
        ("Commits (last year)", commits),
        ("Push events (recent)", recent_pushes),
        ("PRs (last year)", prs),
        ("Issues (last year)", issues),
        ("Closed issues (authored)", closed_issues),
    ]
    lang_rows = [(lang, f"{(size / total_bytes) * 100:.1f}%") for lang, size in top_languages]
    if not lang_rows:
        lang_rows = [("No data", "0.0%")]

    rows = []
    for i in range(max(len(stats_rows), len(lang_rows))):
        metric, value = stats_rows[i] if i < len(stats_rows) else ("", "")
        lang, share = lang_rows[i] if i < len(lang_rows) else ("", "")
        value_cell = f"<strong>{value}</strong>" if value != "" else ""
        share_cell = f"<strong>{share}</strong>" if share else ""
        rows.append(
            f"<tr><td align=\"left\">{metric}</td><td align=\"right\">{value_cell}</td>"
            f"<td align=\"left\">{lang}</td><td align=\"right\">{share_cell}</td></tr>"
        )

    stats_md = f"""<!-- START_STATS -->
### GitHub Stats

<table>
{chr(10).join(rows)}
</table>
<!-- END_STATS -->"""

    with open("README.md", "r", encoding="utf-8") as f:
        readme = f.read()

    pattern = r"<!-- START_STATS -->.*?<!-- END_STATS -->"
    if not re.search(pattern, readme, flags=re.DOTALL):
        raise SystemExit("README.md missing START_STATS/END_STATS markers")

    updated_readme = re.sub(pattern, stats_md, readme, flags=re.DOTALL)
    with open("README.md", "w", encoding="utf-8") as f:
        f.write(updated_readme)


if __name__ == "__main__":
    main()
