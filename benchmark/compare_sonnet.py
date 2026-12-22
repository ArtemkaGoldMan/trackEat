#!/usr/bin/env python3
"""Compare Sonnet 5.5 and Sonnet 5.6 on the same photos (pure stdlib).

Reads results.jsonl (5.5) and results_sonnet56.jsonl (5.6). The difference is
paired by photo: bootstrap over photos of (error 5.6 - error 5.5).
"""
import json
import os
import random
import statistics as st
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
ITEMS = {d["id"]: d for d in json.load(open(os.path.join(HERE, "dataset.json")))}


def load(name, model):
    groups, seen = defaultdict(lambda: defaultdict(list)), set()
    path = os.path.join(HERE, name)
    if not os.path.exists(path):
        return groups
    for line in open(path):
        r = json.loads(line)
        if "error" in r or r["model"] != model or r["key"] in seen:
            continue
        seen.add(r["key"])
        total = (r.get("parsed") or {}).get("total") or {}
        if not total.get("kcal"):
            continue
        r["total"] = total
        groups[(ITEMS[r["dish"]]["set"], r["mode"], r["effort"])][r["dish"]].append(r)
    return groups


def stats(by_item):
    ape, signed, runs = {}, {}, []
    for iid, rs in by_item.items():
        gt = ITEMS[iid]["kcal"]
        ape[iid] = st.mean(abs(float(r["total"]["kcal"]) - gt) / gt for r in rs)
        signed[iid] = st.mean((float(r["total"]["kcal"]) - gt) / gt for r in rs)
        runs += rs
    within = [abs(float(r["total"]["kcal"]) / ITEMS[r["dish"]]["kcal"] - 1) <= 0.2 for r in runs]

    def wape(m):
        return (sum(abs(float(r["total"][m + "_g"]) - ITEMS[r["dish"]][m]) for r in runs)
                / sum(ITEMS[r["dish"]][m] for r in runs))

    return ape, {
        "n": len(runs),
        "mape": 100 * st.mean(ape.values()),
        "bias": 100 * st.mean(signed.values()),
        "within20": 100 * st.mean(within),
        "protein": 100 * wape("protein"), "fat": 100 * wape("fat"), "carbs": 100 * wape("carbs"),
        "cost": 1000 * st.mean(r.get("cost_usd") or 0 for r in runs),
        "sec": st.mean(r["duration_ms"] for r in runs) / 1000,
    }


def diff_ci(a, b, rng):
    ids = sorted(set(a) & set(b))
    d = [b[i] - a[i] for i in ids]
    boots = sorted(st.mean(rng.choices(d, k=len(d))) for _ in range(10000))
    return 100 * st.mean(d), 100 * boots[250], 100 * boots[9749], sum(x < 0 for x in d), sum(x > 0 for x in d)


def day_error(groups, mode, effort, rng):
    dishes, snacks = groups.get(("dish", mode, effort)), groups.get(("snack", "photo", effort))
    if not dishes or not snacks:
        return None
    errs = []
    for _ in range(20000):
        day = [rng.choice(dishes[k]) for k in rng.sample(sorted(dishes), 3)]
        day.append(rng.choice(snacks[rng.choice(sorted(snacks))]))
        gt = sum(ITEMS[r["dish"]]["kcal"] for r in day)
        errs.append(abs(sum(float(r["total"]["kcal"]) for r in day) - gt) / gt)
    return 100 * st.mean(errs)


def table(old, new, label):
    rng = random.Random(7)
    print(f"\n== {label}")
    for key in sorted(set(old) & set(new)):
        (a, sa), (b, sb) = stats(old[key]), stats(new[key])
        d, lo, hi, better, worse = diff_ci(a, b, rng)
        print(f"{'|'.join(key):28} n={sa['n']}/{sb['n']} items={len(b)} "
              f"diff={d:+.1f} [{lo:+.1f},{hi:+.1f}] better/worse={better}/{worse}")
        for k in ["mape", "bias", "within20", "protein", "fat", "carbs", "cost", "sec"]:
            print(f"    {k:9} {sa[k]:7.1f} -> {sb[k]:7.1f}")
    print("  whole day (old -> new):")
    for mode in ["photo", "hint", "cooked", "rough", "main_weight", "weighed"]:
        a, b = day_error(old, mode, "low", rng), day_error(new, mode, "low", rng)
        if a is not None and b is not None:
            print(f"    {mode:12} {a:5.1f} -> {b:5.1f}")


if __name__ == "__main__":
    old = load("results.jsonl", "sonnet")
    new = load("results_sonnet56.jsonl", "sonnet56")
    table(old, new, "Sonnet 5.5 (November) -> Sonnet 5.6")
    control = load("results_sonnet55_control.jsonl", "sonnet")
    if control:
        table(old, control, "control: Sonnet 5.5 November -> Sonnet 5.5 today")
        table(control, new, "Sonnet 5.5 today -> Sonnet 5.6")

    # Per photo, photo only, effort low
    print("\n== per photo, photo|low: id, truth, median 5.5, median 5.6")
    for s in ["dish", "snack"]:
        for iid, rs in sorted(new.get((s, "photo", "low"), {}).items()):
            med = lambda x: st.median(float(r["total"]["kcal"]) for r in x)
            print(f"  {ITEMS[iid]['name'][:34]:34} {ITEMS[iid]['kcal']:6.0f} {med(old[(s, 'photo', 'low')][iid]):6.0f} {med(rs):6.0f}")
