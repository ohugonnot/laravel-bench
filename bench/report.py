#!/usr/bin/env python3
"""Aggregates results/raw and results/static.json into results/summary.json, results/SUMMARY.md and SVG charts."""
import json
import math
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "results" / "raw"
CHARTS = ROOT / "results" / "charts"

STACKS = ["laravel-go", "laravel-rust", "laravel-php-octane", "laravel-php-fpm", "go-stdlib"]
LABEL = {"laravel-go": "Laravel Go", "laravel-rust": "Laravel Rust", "laravel-php-octane": "Laravel PHP Octane",
         "laravel-php-fpm": "Laravel PHP-FPM", "go-stdlib": "Plain Go"}
# Charts come in English (README) and French (the blog post): only the words change.
TEXT = {
    "en": {"go-stdlib": "Plain Go", "conns": "concurrent connections (log scale)", "app": "stack colour: application", "idle": "idle",
           "peak": "peak under load", "MiB": "MiB",
           "Throughput": "Throughput", "Latency": "Latency", "CPU": "CPU", "Memory": "Memory", "Jobs": "Jobs", "Code": "Code", "Build": "Build",
           "t-max": "Peak throughput on the post list, requests per second",
           "t-scaling": "Requests per second on the post list by number of concurrent connections",
           "t-p99": "p99 latency of the post list at 200 requests per second, milliseconds (log scale)",
           "t-health": "Requests per second on a route that does nothing: the framework alone",
           "t-cpu": "CPU milliseconds per request on the post list at 200 requests per second: application, then PostgreSQL",
           "t-memory": "Anonymous memory idle and at peak load, mebibytes",
           "t-queue": "Jobs processed per second by a single worker",
           "t-radar": "Multi-criteria radar per stack, plain Go dashed for reference"},
    "fr": {"go-stdlib": "Go sans framework", "conns": "connexions simultanées (échelle log)", "app": "couleur de la pile : application", "idle": "au repos",
           "peak": "pic sous charge", "MiB": "Mio",
           "Throughput": "Débit", "Latency": "Latence", "CPU": "CPU", "Memory": "Mémoire", "Jobs": "Jobs", "Code": "Code", "Build": "Build",
           "t-max": "Débit maximal sur la liste d'articles, en requêtes par seconde",
           "t-scaling": "Requêtes par seconde sur la liste d'articles selon le nombre de connexions simultanées",
           "t-p99": "Latence p99 de la liste à 200 requêtes par seconde, en millisecondes (échelle logarithmique)",
           "t-health": "Requêtes par seconde sur une route qui ne fait rien : le coût du framework seul",
           "t-cpu": "Millisecondes de CPU par requête sur la liste à 200 requêtes par seconde : application puis PostgreSQL",
           "t-memory": "Mémoire anonyme au repos et au pic de charge, en mébioctets",
           "t-queue": "Jobs traités par seconde par un worker unique",
           "t-radar": "Radar multicritère par pile, Go sans framework en pointillés pour référence"},
}
lang = "en"


def tr(key):
    return TEXT[lang].get(key, key)


def label(stack):
    return TEXT[lang].get(stack, LABEL[stack])
COLOR = {"laravel-go": "#2b6cb0", "laravel-rust": "#a84f2d", "laravel-php-octane": "#6d3fc0",
         "laravel-php-fpm": "#a98ad6", "go-stdlib": "#267d42"}
CODEBASE = {"laravel-php-octane": "laravel-php", "laravel-php-fpm": "laravel-php"}
QUEUE = {"laravel-php-fpm": "laravel-php-octane"}
INK, MUTED, GRID = "#2a2a2e", "#5a6270", "#e3e6ea"
LIST_CONNS = [1, 8, 32, 128, 512]


def med(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def spread(values):
    values = [v for v in values if v is not None]
    return (min(values), max(values)) if values else (None, None)


def aggregate():
    summary = {}
    static = json.loads((ROOT / "results" / "static.json").read_text()) if (ROOT / "results" / "static.json").exists() else {}
    for stack in STACKS:
        runs = [json.loads(p.read_text()) for p in sorted((RAW / stack).glob("http-rep*.json"))]
        queue_runs = [json.loads(p.read_text()) for p in sorted((RAW / QUEUE.get(stack, stack)).glob("queue-rep*.json"))]
        if not runs:
            continue
        entry = {"reps": len(runs), "startup_s": med([r["startup_s"] for r in runs]),
                 "idle_rss_mb": med([r["idle_rss_kb"] / 1024 for r in runs]), "scenarios": {}}
        for name in runs[0]["scenarios"]:
            cells = [r["scenarios"][name] for r in runs]
            rps = [c["oha"]["summary"]["requestsPerSec"] for c in cells]
            total = [sum(c["oha"]["statusCodeDistribution"].values()) for c in cells]
            entry["scenarios"][name] = {
                "rps": med(rps), "rps_range": spread(rps),
                "p50_ms": med([1000 * c["oha"]["latencyPercentiles"]["p50"] for c in cells]),
                "p99_ms": med([1000 * c["oha"]["latencyPercentiles"]["p99"] for c in cells]),
                "success": med([c["ok_requests"] / t if t else 0 for c, t in zip(cells, total)]),
                "app_cpu_ms": med([c["app_cpu_ms_per_req"] for c in cells]),
                "pg_cpu_ms": med([c["pg_cpu_ms_per_req"] for c in cells]),
                "app_cores": med([c["app_cores_used"] for c in cells]),
                "peak_rss_mb": med([c["peak_rss_kb"] / 1024 for c in cells]),
            }
        entry["peak_rss_mb"] = max(s["peak_rss_mb"] for s in entry["scenarios"].values())
        entry["list_max_rps"] = max(entry["scenarios"][f"list-c{c}"]["rps"] for c in LIST_CONNS)
        if queue_runs:
            entry["queue"] = {"jobs_per_s": med([q["jobs_per_s"] for q in queue_runs]),
                              "jobs_per_s_range": spread([q["jobs_per_s"] for q in queue_runs]),
                              "worker_cpu_ms_per_job": med([1000 * q["worker_cpu_s"] / q["queued_seen"] for q in queue_runs]),
                              "worker_peak_rss_mb": med([q["worker_peak_rss_kb"] / 1024 for q in queue_runs])}
        if CODEBASE.get(stack, stack) in static:
            entry["static"] = static[CODEBASE.get(stack, stack)]
        summary[stack] = entry
    return summary


# Radar: every axis scores 10 for the best stack, and loses 5 points per factor of 10 behind it.
RADAR_AXES = [
    ("Throughput", lambda e: e["list_max_rps"], True),
    ("Latency", lambda e: e["scenarios"]["list-rate200"]["p99_ms"], False),
    ("CPU", lambda e: e["scenarios"]["list-rate200"]["app_cpu_ms"] + e["scenarios"]["list-rate200"]["pg_cpu_ms"], False),
    ("Memory", lambda e: e["peak_rss_mb"], False),
    ("Jobs", lambda e: e.get("queue", {}).get("jobs_per_s"), True),
    ("Code", lambda e: e.get("static", {}).get("hand_written", {}).get("code_lines"), False),
    # Incremental rebuild is what a developer waits for; under half a second feels instant.
    ("Build", lambda e: max(e.get("static", {}).get("incremental_build_s", 0), 0.5) if "static" in e else None, False),
]


def radar_scores(summary):
    scores = {s: {} for s in summary}
    for axis, value, higher in RADAR_AXES:
        values = {s: value(e) for s, e in summary.items()}
        known = [v for v in values.values() if v]
        if not known:
            continue
        best = max(known) if higher else min(known)
        for stack, v in values.items():
            if not v:
                scores[stack][axis] = None
                continue
            behind = best / v if higher else v / best
            scores[stack][axis] = round(max(0.0, 10 - 5 * math.log10(behind)), 1)
    return scores


def fmt(value, digits=0):
    if value is None:
        return "n/a"
    text = f"{value:,.{digits}f}"
    return text.replace(",", "\u202f").replace(".", ",") if lang == "fr" else text


def markdown(summary, scores):
    lines = ["# Results", "", "Medians of the repetitions. Hardware and method: see README.md.", ""]
    lines += ["## HTTP", "", "| | " + " | ".join(LABEL[s] for s in summary) + " |", "|---" * (len(summary) + 1) + "|"]
    rows = [("Startup (s)", lambda e: fmt(e["startup_s"], 2)), ("Idle RAM (MiB)", lambda e: fmt(e["idle_rss_mb"], 1)),
            ("Peak RAM (MiB)", lambda e: fmt(e["peak_rss_mb"], 1)), ("/health req/s", lambda e: fmt(e["scenarios"]["health"]["rps"]))]
    rows += [(f"list c={c} req/s", lambda e, c=c: fmt(e["scenarios"][f"list-c{c}"]["rps"])) for c in LIST_CONNS]
    rows += [("list c=32 p99 (ms)", lambda e: fmt(e["scenarios"]["list-c32"]["p99_ms"], 1)),
             ("list @200 req/s p99 (ms)", lambda e: fmt(e["scenarios"]["list-rate200"]["p99_ms"], 1)),
             ("list @1000 req/s served", lambda e: fmt(e["scenarios"]["list-rate1000"]["rps"])),
             ("list @1000 req/s p99 (ms)", lambda e: fmt(e["scenarios"]["list-rate1000"]["p99_ms"], 1)),
             ("list app CPU ms/req (@200 req/s)", lambda e: fmt(e["scenarios"]["list-rate200"]["app_cpu_ms"], 2)),
             ("list PostgreSQL CPU ms/req (@200 req/s)", lambda e: fmt(e["scenarios"]["list-rate200"]["pg_cpu_ms"], 2)),
             ("show req/s", lambda e: fmt(e["scenarios"]["show"]["rps"])), ("create req/s", lambda e: fmt(e["scenarios"]["create"]["rps"])),
             ("queue jobs/s (1 worker)", lambda e: fmt(e.get("queue", {}).get("jobs_per_s"))),
             ("hand-written code lines", lambda e: fmt(e.get("static", {}).get("hand_written", {}).get("code_lines"))),
             ("clean build (s)", lambda e: fmt(e.get("static", {}).get("clean_build_s"), 1)),
             ("dependencies", lambda e: fmt(e.get("static", {}).get("dependencies")))]
    for title, getter in rows:
        lines.append(f"| {title} | " + " | ".join(getter(e) for e in summary.values()) + " |")
    lines += ["", "## Radar scores (10 = best, minus 5 per factor of 10 behind)", "",
              "| | " + " | ".join(a for a, _, _ in RADAR_AXES) + " |", "|---" * (len(RADAR_AXES) + 1) + "|"]
    for stack, axis_scores in scores.items():
        lines.append(f"| {LABEL[stack]} | " + " | ".join(fmt(axis_scores.get(a), 1) for a, _, _ in RADAR_AXES) + " |")
    return "\n".join(lines) + "\n"


def svg(width, height, title, body):
    return (f'<svg viewBox="0 0 {width} {height}" xmlns="http://www.w3.org/2000/svg" role="img" '
            f'style="width:100%;max-width:480px;display:block;margin:0 auto;height:auto;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;">'
            f"<title>{title}</title>{body}</svg>\n")


def text(x, y, content, size=14, fill=INK, anchor="start", weight="400"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" font-weight="{weight}">{content}</text>'


def bar_chart(rows, unit, title, log=False, digits=0):
    """rows: (stack, value, note). Horizontal bars, label left, value right."""
    left, right, row_h = 150, 330, 30
    top = 6
    known = [v for _, v, _ in rows if v]
    vmax = max(known)
    vmin = min(known)
    body = ""
    for i, (stack, value, note) in enumerate(rows):
        y = top + i * row_h
        body += text(0, y + 16, label(stack), weight="700" if stack.startswith("laravel-go") else "400")
        if value:
            if log:
                floor = vmin / 2
                width = (right - left) * math.log10(value / floor) / math.log10(vmax / floor)
            else:
                width = (right - left) * value / vmax
            body += f'<rect x="{left}" y="{y + 2}" width="{max(width, 2):.1f}" height="20" rx="3" fill="{COLOR[stack]}"/>'
            value_text = fmt(value, digits) + (f" {unit}" if unit else "") + (f" {note}" if note else "")
            body += text(left + width + 6, y + 17, value_text, weight="700", fill=COLOR[stack])
        else:
            body += text(left, y + 17, note or "n/a", fill=MUTED)
    height = top + len(rows) * row_h + 4
    return svg(480, height, title, body)


def scaling_chart(summary):
    left, top, width, height = 58, 14, 234, 230
    vmax = max(summary[s]["scenarios"][f"list-c{c}"]["rps"] for s in summary for c in LIST_CONNS)
    ymax = math.ceil(vmax / 500) * 500
    x = lambda conns: left + width * math.log(conns) / math.log(LIST_CONNS[-1])
    y = lambda v: top + height * (1 - v / ymax)
    body = ""
    for tick in range(0, ymax + 1, 500 if ymax <= 4000 else 2000):
        body += f'<line x1="{left}" x2="{left + width}" y1="{y(tick):.1f}" y2="{y(tick):.1f}" stroke="{GRID}"/>'
        body += text(left - 6, y(tick) + 5, fmt(tick), fill=MUTED, anchor="end")
    for conns in LIST_CONNS:
        body += text(x(conns), top + height + 20, str(conns), fill=MUTED, anchor="middle")
    body += text(left + width / 2, top + height + 40, tr("conns"), fill=MUTED, anchor="middle")
    label_y = {}
    for stack in sorted(summary, key=lambda s: summary[s]["scenarios"][f"list-c{LIST_CONNS[-1]}"]["rps"]):
        wanted = y(summary[stack]["scenarios"][f"list-c{LIST_CONNS[-1]}"]["rps"]) + 5
        label_y[stack] = min([wanted] + [v - 17 for v in label_y.values()])
    for stack in summary:
        points = [(x(c), y(summary[stack]["scenarios"][f"list-c{c}"]["rps"])) for c in LIST_CONNS]
        path = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
        dash = ' stroke-dasharray="5 4"' if stack == "go-stdlib" else ""
        body += f'<polyline points="{path}" fill="none" stroke="{COLOR[stack]}" stroke-width="2.5"{dash}/>'
        body += "".join(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="3" fill="{COLOR[stack]}"/>' for px, py in points)
        body += text(points[-1][0] + 8, label_y[stack], label(stack), fill=COLOR[stack], weight="700")
    return svg(480, top + height + 48, tr("t-scaling"), body)


def cpu_chart(summary):
    left, right, row_h, top = 150, 330, 30, 26
    # At a fixed 200 req/s nobody saturates: closed-loop runs inflate PostgreSQL CPU for the fastest stacks.
    rows = [(s, summary[s]["scenarios"]["list-rate200"]["app_cpu_ms"], summary[s]["scenarios"]["list-rate200"]["pg_cpu_ms"]) for s in summary]
    vmax = max(a + p for _, a, p in rows)
    scale = (right - left) / vmax
    stripes = "".join(f'<rect x="{4 * k}" y="2" width="4" height="12" fill="{COLOR[c]}"/>' for k, c in enumerate(("laravel-go", "laravel-rust", "laravel-php-octane")))
    body = (stripes + text(18, 13, tr("app"), fill=MUTED)
            + f'<rect x="280" y="2" width="12" height="12" rx="2" fill="#9aa3ad"/>' + text(298, 13, "PostgreSQL", fill=MUTED))
    for i, (stack, app, pg) in enumerate(rows):
        y = top + i * row_h
        body += text(0, y + 16, label(stack))
        body += f'<rect x="{left}" y="{y + 2}" width="{app * scale:.1f}" height="20" rx="3" fill="{COLOR[stack]}"/>'
        body += f'<rect x="{left + app * scale:.1f}" y="{y + 2}" width="{pg * scale:.1f}" height="20" fill="#9aa3ad"/>'
        body += text(left + (app + pg) * scale + 6, y + 17, f"{fmt(app, 2)} + {fmt(pg, 2)} ms", weight="700", fill=COLOR[stack])
    return svg(480, top + len(rows) * row_h + 4, tr("t-cpu"), body)


def memory_chart(summary):
    left, right, row_h, top = 150, 330, 30, 26
    vmax = max(e["peak_rss_mb"] for e in summary.values())
    scale = (right - left) / vmax
    body = (f'<rect x="{left}" y="2" width="12" height="12" rx="2" fill="{INK}"/>' + text(left + 18, 13, tr("idle"), fill=MUTED)
            + f'<rect x="{left + 95}" y="2" width="12" height="12" rx="2" fill="{INK}" fill-opacity="0.3"/>' + text(left + 113, 13, tr("peak"), fill=MUTED))
    for i, (stack, e) in enumerate(summary.items()):
        y = top + i * row_h
        body += text(0, y + 16, label(stack))
        body += f'<rect x="{left}" y="{y + 2}" width="{max(e["peak_rss_mb"] * scale, 2):.1f}" height="20" rx="3" fill="{COLOR[stack]}" fill-opacity="0.3"/>'
        body += f'<rect x="{left}" y="{y + 2}" width="{max(e["idle_rss_mb"] * scale, 2):.1f}" height="20" rx="3" fill="{COLOR[stack]}"/>'
        body += text(left + e["peak_rss_mb"] * scale + 6, y + 17, f"{fmt(e['idle_rss_mb'])} → {fmt(e['peak_rss_mb'])} {tr('MiB')}", weight="700", fill=COLOR[stack])
    return svg(480, top + len(summary) * row_h + 4, tr("t-memory"), body)


def radar_chart(summary, scores):
    axes = [a for a, _, _ in RADAR_AXES]
    stacks = [s for s in summary if s != "go-stdlib"]
    cell_w, cell_h, radius = 240, 236, 62
    cols = 2
    body = ""

    def polygon(cx, cy, stack):
        points = []
        for k, axis in enumerate(axes):
            angle = -math.pi / 2 + 2 * math.pi * k / len(axes)
            r = radius * (scores[stack].get(axis) or 0) / 10
            points.append(f"{cx + r * math.cos(angle):.1f},{cy + r * math.sin(angle):.1f}")
        return " ".join(points)

    for n, stack in enumerate(stacks):
        cx = (n % cols) * cell_w + cell_w / 2
        cy = (n // cols) * cell_h + cell_h / 2 + 8
        for ring in (2.5, 5, 7.5, 10):
            ring_points = " ".join(f"{cx + radius * ring / 10 * math.cos(-math.pi / 2 + 2 * math.pi * k / len(axes)):.1f},"
                                   f"{cy + radius * ring / 10 * math.sin(-math.pi / 2 + 2 * math.pi * k / len(axes)):.1f}" for k in range(len(axes)))
            body += f'<polygon points="{ring_points}" fill="none" stroke="{GRID}"/>'
        for k, axis in enumerate(axes):
            angle = -math.pi / 2 + 2 * math.pi * k / len(axes)
            body += f'<line x1="{cx}" y1="{cy}" x2="{cx + radius * math.cos(angle):.1f}" y2="{cy + radius * math.sin(angle):.1f}" stroke="{GRID}"/>'
            lx, ly = cx + (radius + 8) * math.cos(angle), cy + (radius + 10) * math.sin(angle)
            anchor = "middle" if abs(math.cos(angle)) < 0.3 else ("start" if math.cos(angle) > 0 else "end")
            body += text(lx, ly + 5, tr(axis), fill=MUTED, anchor=anchor)
        body += f'<polygon points="{polygon(cx, cy, "go-stdlib")}" fill="none" stroke="{COLOR["go-stdlib"]}" stroke-width="1.5" stroke-dasharray="4 3"/>'
        body += f'<polygon points="{polygon(cx, cy, stack)}" fill="{COLOR[stack]}" fill-opacity="0.25" stroke="{COLOR[stack]}" stroke-width="2"/>'
        body += text(cx, cy - radius - 26, label(stack), size=15, fill=COLOR[stack], anchor="middle", weight="700")
    rows = math.ceil(len(stacks) / cols)
    return svg(cols * cell_w, rows * cell_h + 16, tr("t-radar"), body)


def main():
    summary = aggregate()
    scores = radar_scores(summary)
    (ROOT / "results" / "summary.json").write_text(json.dumps({"summary": summary, "radar": scores}, indent=1))
    (ROOT / "results" / "SUMMARY.md").write_text(markdown(summary, scores))
    global lang
    for lang in ("en", "fr"):
        write_charts(summary, scores, CHARTS / lang)
    lang = "en"
    print((ROOT / "results" / "SUMMARY.md").read_text())


def write_charts(summary, scores, out):
    out.mkdir(parents=True, exist_ok=True)
    order = sorted(summary, key=lambda s: -summary[s]["list_max_rps"])
    (out / "list-max-rps.svg").write_text(bar_chart([(s, summary[s]["list_max_rps"], "") for s in order], "req/s", tr("t-max")))
    (out / "list-scaling.svg").write_text(scaling_chart({s: summary[s] for s in order}))
    by_p99 = sorted(summary, key=lambda s: summary[s]["scenarios"]["list-rate200"]["p99_ms"])
    (out / "list-p99-200.svg").write_text(bar_chart(
        [(s, summary[s]["scenarios"]["list-rate200"]["p99_ms"], "") for s in by_p99], "ms", tr("t-p99"), log=True, digits=1))
    by_health = sorted(summary, key=lambda s: -summary[s]["scenarios"]["health"]["rps"])
    (out / "health-rps.svg").write_text(bar_chart([(s, summary[s]["scenarios"]["health"]["rps"], "") for s in by_health], "req/s", tr("t-health")))
    (out / "cpu-per-request.svg").write_text(cpu_chart({s: summary[s] for s in order}))
    (out / "memory.svg").write_text(memory_chart({s: summary[s] for s in sorted(summary, key=lambda s: summary[s]["peak_rss_mb"])}))
    with_queue = sorted((s for s in summary if "queue" in summary[s] and s != "laravel-php-fpm"), key=lambda s: -summary[s]["queue"]["jobs_per_s"])
    (out / "queue.svg").write_text(bar_chart([(s, summary[s]["queue"]["jobs_per_s"], "") for s in with_queue], "jobs/s", tr("t-queue")))
    (out / "radar.svg").write_text(radar_chart(summary, scores))


if __name__ == "__main__":
    main()
