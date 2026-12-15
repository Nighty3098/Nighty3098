import os
import re
import requests
from collections import defaultdict

TOKEN = os.environ["STATS_TOKEN"]
USERNAME = os.environ["GITHUB_ACTOR"]
HEADERS = {"Authorization": f"Bearer {TOKEN}"}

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
        "https://github.com",
        json={"query": query, "variables": variables},
        headers=HEADERS,
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["data"]["user"]


def get_rest_counts(username):
    issues_resp = requests.get(
        f"https://github.com:{username}+type:issue+is:closed",
        headers=HEADERS,
        timeout=30,
    ).json()
    closed_issues = issues_resp.get("total_count", 0)

    events_resp = requests.get(
        f"https://github.com{username}/events/public?per_page=100",
        headers=HEADERS,
        timeout=30,
    ).json()
    pushes = sum(
        1 for e in events_resp if isinstance(e, dict) and e.get("type") == "PushEvent"
    )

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
        total_stars += repo["stargazerCount"]
        for edge in repo["languages"]["edges"]:
            lang_bytes[edge["node"]["name"]] += edge["size"]

    contrib = user_data["contributionsCollection"]
    commits = contrib["totalCommitContributions"]
    prs = contrib["totalPullRequestContributions"]

    total_bytes = sum(lang_bytes.values()) or 1
    top_languages = sorted(lang_bytes.items(), key=lambda x: x[1], reverse=True)[:6]

    lang_lines = []
    for lang, size in top_languages:
        pct = (size / total_bytes) * 100
        lang_lines.append(f"- **{lang}**: {pct:.1f}%")

    stats_md = f"""<!-- START_STATS -->
### GitHub

| :--- | :--- |
| 👥 Subs | **{followers}** |
| ⭐ Stars | **{total_stars}** |
| 📦 Repos | **{total_repos}** |
| 💻 Commits (last year) | **{commits}** |
| 🚀 Pushes (90 days) | **{recent_pushes}** |
| 🔀 PRs (last year) | **{prs}** |
| ✅ Closed Issues | **{closed_issues}** |

### 🛠 Top Langs:
{chr(10).join(lang_lines)}
<!-- END_STATS -->"""

    with open("README.md", "r", encoding="utf-8") as f:
        readme = f.read()

    updated_readme = re.sub(
        r"<!-- START_STATS -->.*?<!-- END_STATS -->", stats_md, readme, flags=re.DOTALL
    )

    with open("README.md", "w", encoding="utf-8") as f:
        f.write(updated_readme)


if __name__ == "__main__":
    main()
