"""Build the public activity graphic with the workflow's built-in GitHub token."""
from collections import Counter
from datetime import date, timedelta
from html import escape
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

QUERY = """
query Profile($login: String!, $after: String) {
  user(login: $login) {
    repositories(first: 100, after: $after, privacy: PUBLIC, ownerAffiliations: OWNER) {
      pageInfo { hasNextPage endCursor }
      nodes { primaryLanguage { name } }
    }
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch():
    cursor = None
    languages = Counter()
    while True:
        variables = {"login": os.environ["GITHUB_REPOSITORY_OWNER"], "after": cursor}
        request = Request(
            "https://api.github.com/graphql",
            data=json.dumps({"query": QUERY, "variables": variables}).encode(),
            headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
                     "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=30) as response:
            result = json.load(response)
        if result.get("errors"):
            raise RuntimeError(result["errors"])
        user = result["data"]["user"]
        repos = user["repositories"]
        for repo in repos["nodes"]:
            language = repo["primaryLanguage"]
            languages[language["name"] if language else "Unclassified"] += 1
        if not repos["pageInfo"]["hasNextPage"]:
            break
        cursor = repos["pageInfo"]["endCursor"]

    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = {date.fromisoformat(day["date"]): day["contributionCount"]
            for week in weeks for day in week["contributionDays"]}
    return languages, days


def render(languages, days):
    if len(days) < 350:
        raise ValueError("Incomplete contribution calendar")
    latest = max(days)
    start = latest - timedelta(days=364)
    counts = [days[start + timedelta(days=i)] for i in range(365)]
    longest = run = 0
    for count in counts:
        run = run + 1 if count else 0
        longest = max(run, longest)

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="462" viewBox="0 0 960 462">',
           '<rect width="960" height="462" rx="16" fill="#030a14"/>',
           '<g font-family="Consolas, Liberation Mono, monospace" fill="#e8f3ff">']

    def text(x, y, value, size=17, color="#e8f3ff"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{escape(str(value))}</text>')

    cyan = "#53dbff"
    text(32, 40, "■ activity", 21, cyan)
    text(530, 40, "■ primary language by repo", 21, cyan)
    metrics = [(sum(counts), "contributions"), (sum(bool(n) for n in counts), "active days"),
               (longest, "best streak"), (sum(languages.values()), "public repos")]
    for i, (value, label) in enumerate(metrics):
        x = 32 + (i % 2) * 218
        y = 99 + (i // 2) * 87
        text(x, y, value, 38)
        text(x, y + 26, label, 17, "#9bb5d0")

    rows = sorted(languages.items(), key=lambda item: (-item[1], item[0]))
    if len(rows) > 6:
        rows = rows[:5] + [("Other", sum(n for _, n in rows[5:]))]
    for i, (name, count) in enumerate(rows):
        y = 74 + 29 * i
        text(530, y, name[:17], 16)
        for j in range(round(14 * count / max(n for _, n in rows))):
            svg.append(f'<rect x="{711+j*13}" y="{y-13}" width="10" height="14" rx="2" fill="#279fff"/>')
        text(905, y, count, 16, cyan)

    text(32, 272, "■ contributions", 21, cyan)
    text(624, 272, f"365 days ending {latest}", 17, "#9bb5d0")
    first_weekday = (start.weekday() + 1) % 7
    palette = ["#102035", "#124889", "#1472ca", "#12a7ed", "#60ebff"]
    for i, count in enumerate(counts):
        week, weekday = divmod(first_weekday + i, 7)
        x, y = 32 + week * 17, 311 + weekday * 17
        current = start + timedelta(days=i)
        if current.day == 1 and week < 51:
            text(x, 301, current.strftime("%b"), 14, "#9bb5d0")
        color = palette[sum(count >= limit for limit in (1, 3, 6, 10))]
        svg.append(f'<rect x="{x}" y="{y}" width="14" height="14" rx="2" fill="{color}">'
                   f'<title>{current}: {count}</title></rect>')
    return "\n".join(svg + ["</g></svg>"]) + "\n"


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "assets/activity.svg"
    target.write_text(render(*fetch()), encoding="utf-8")
