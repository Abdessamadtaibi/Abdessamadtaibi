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

    ink, muted, teal = "#f2f6fc", "#acbfd3", "#65e6cd"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="644" viewBox="0 0 960 644">',
        '<rect x=".5" y=".5" width="959" height="643" rx="16" fill="#0b1321" stroke="#213148"/>',
        '<g font-family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, Arial, sans-serif">',
    ]

    def text(x, y, value, size=16, color=ink, weight=400, anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                   f'font-weight="{weight}" text-anchor="{anchor}">{escape(str(value))}</text>')

    def rect(x, y, w, h, color, r=3):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')

    text(32, 48, "GitHub activity", 28, ink, 700)
    text(928, 46, f"{start:%d %b %Y} – {latest:%d %b %Y}", 17, muted, 400, "end")
    rect(32, 72, 896, 96, "#121f32", 12)
    metrics = [(f"{sum(counts):,}", "Contributions"), (sum(bool(n) for n in counts), "Active days"),
               (f"{longest} day" + ("" if longest == 1 else "s"), "Longest streak"),
               (sum(languages.values()), "Public repositories")]
    for i, (value, label) in enumerate(metrics):
        x = 56 + i * 224
        if i:
            rect(x - 24, 92, 1, 56, "#2b3b52")
        text(x, 108, label, 17, muted)
        text(x, 147, value, 32, teal if not i else ink, 700)

    text(32, 212, "Monthly contributions", 20, ink, 700)
    months = Counter()
    for i, count in enumerate(counts):
        months[(start + timedelta(days=i)).replace(day=1)] += count
    peak = max(1, max(months.values()))
    for y in (260, 317, 374):
        rect(32, y, 453, 1, "#213148")
    for i, (month, count) in enumerate(months.items()):
        x = 32 + round((i + .5) * 453 / len(months))
        height = round(114 * count / peak)
        if count:
            rect(x - 10, 374 - height, 20, height, teal if count == peak else "#399e9e")
            text(x, 365 - height, count, 14, ink, 600, "middle")
        text(x, 398, month.strftime("%b"), 14, muted, 400, "middle")

    text(536, 212, "Repositories by primary language", 20, ink, 700)
    rows = sorted(languages.items(), key=lambda pair: (pair[0] == "Unclassified", -pair[1], pair[0]))
    if len(rows) > 6:
        rows = rows[:5] + [("Other", sum(n for _, n in rows[5:]))]
    if not rows:
        text(536, 260, "No public repositories", 16, muted)
    for i, (name, count) in enumerate(rows):
        y = 251 + 29 * i
        text(536, y, name if len(name) <= 17 else name[:16] + "…")
        rect(696, y - 10, 190, 8, "#1c2c42")
        width = round(190 * count / max(1, max(languages.values()), rows[-1][1]))
        rect(696, y - 10, width, 8, "#62738c" if name == "Unclassified" else "#739dff")
        text(928, y, count, 16, ink, 600, "end")

    rect(32, 425, 896, 1, "#213148")
    text(32, 466, "Daily contributions", 20, ink, 700)
    palette = ["#1c2c42", "#185562", "#228587", "#3bb9ab", teal]
    text(754, 465, "Less", 15, muted)
    for i, color in enumerate(palette):
        rect(796 + i * 17, 453, 13, 13, color)
    text(928, 465, "More", 15, muted, 400, "end")
    first_weekday = (start.weekday() + 1) % 7
    for i, label in enumerate(("Mon", "Wed", "Fri")):
        text(32, 536 + 32 * i, label, 14, muted)
    for i, count in enumerate(counts):
        week, weekday = divmod(first_weekday + i, 7)
        x, y = 80 + week * 16, 509 + weekday * 16
        current = start + timedelta(days=i)
        if current.day == 1 and week < 52:
            text(x, 499, current.strftime("%b"), 14, muted)
        rect(x, y, 13, 13, palette[sum(count >= limit for limit in (1, 3, 6, 10))])
    return "\n".join(svg + ["</g></svg>"]) + "\n"


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "assets/activity.svg"
    target.write_text(render(*fetch()), encoding="utf-8")
