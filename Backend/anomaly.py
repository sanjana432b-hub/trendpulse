from collections import defaultdict

def detect_anomalies(results):
    aspect_counts = defaultdict(lambda: {"baseline": 0, "current": 0})

    split = max(1, int(len(results) * 0.5))
    baseline = results[:split]
    current = results[split:]

    for r in baseline:
        if r["sentiment"] == "negative":
            aspect_counts[r["aspect"]]["baseline"] += 1

    for r in current:
        if r["sentiment"] == "negative":
            aspect_counts[r["aspect"]]["current"] += 1

    alerts = []

    for aspect, data in aspect_counts.items():
        base = data["baseline"] + 1
        curr = data["current"]

        spike = (curr / base) * 100

        if spike > 150:
            alerts.append(f"🚨 {aspect} issue spike detected!")

    return alerts