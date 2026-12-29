"""用标准库复算两人交叉画框实验。只读取候选页标注、计时和 B0 回放统计。"""
import csv
import json
import argparse
from pathlib import Path
from decimal import Decimal as D, ROUND_HALF_UP
from statistics import mean, median
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "results/annotation"
MODES = ("manual", "pre")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def check(valid, message):
    if not valid:
        raise ValueError(message)


def number(value, unit="0.01"):
    # 原表按百分之一秒记录。只对最终展示值四舍五入，保留偶数样本中位数的半分秒。
    return float(D(value).quantize(D(unit), rounding=ROUND_HALF_UP))


def load_pairs():
    plan = read(ROOT / "data/plan.json")
    ids = plan["batches"][0][:12]
    check(len(set(ids)) == 12 and set(ids) <= set(plan["train"]), "候选清单异常")
    check(not set(ids).intersection(plan["cold"] + plan["test"] + plan["val"]), "分区重叠")
    initial = read(ROOT / "results/studio.json")
    baseline = {r["id"]: r for r in initial["rows"]}
    check(len(initial["rows"]) == len(ids) and set(baseline) == set(ids), "回放页码不符")
    pairs = {i: {"id":i, "b0":baseline[i]} for i in ids}
    with (SRC / "records.csv").open(encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            person, i, mode = r["person"], r["page"], r["mode"]
            check(person in {"A01","B01"} and i in pairs, "出现计划外记录")
            expected = MODES[(ids.index(i) + int(person == "B01")) % 2]
            check(mode == expected and mode not in pairs[i], f"{person} 在 {i} 的条件错误或重复")
            r["seconds"] = D(r["seconds"])
            check(0 < r["seconds"] < 86400, "用时不合法")
            for k in ("n","miss","fp"):
                r[k] = int(r[k])
            check(0 <= r["miss"] <= r["n"] and r["fp"] >= 0, "漏标或多余框数异常")
            pairs[i][mode] = r

    # 与封存的首轮增量清单取交集。人工计时不参与当初的选样或训练。
    first = {v:set(read(ROOT / f"data/versions/D{v}.json")["added"]) for v in ("F1","R1")}
    for i, pair in pairs.items():
        pair["selected"] = {v:i in chosen for v,chosen in first.items()}
        check(all(m in pair for m in MODES), f"{i} 缺少一方记录")
        gt = read(ROOT / f"data/train/{i}.json")
        n = len(gt["boxes"])
        b = pair["b0"]
        check(gt["split"] == "train" and all(pair[m]["n"] == n for m in MODES), f"{i} 分母不符")
        check(n == b["n"] == b["tp"] + b["miss"], f"{i} 初始标签不符")
        pair["interrupted"] = False
        pair["saved"] = pair["manual"]["seconds"] - pair["pre"]["seconds"]
        pair["errors"] = b["miss"] + b["fp"]
    # 原始计时没有暂停日志，单独提供当事小组补充的信息。只按事件排除整对，不能按耗时筛选。
    for event in read(SRC / "events.json")["events"]:
        pair = pairs[event["page"]]
        check(pair[event["mode"]]["person"] == event["person"], "中断信息与分配条件不符")
        if event["interrupted"]:
            pair["interrupted"] = True
    return list(pairs.values())


def by_mode(rows):
    sec = [r["seconds"] for r in rows]
    miss, n = sum(r["miss"] for r in rows), sum(r["n"] for r in rows)
    return dict(pages=len(rows), total_s=number(sum(sec)), mean_s=number(mean(sec)),
                median_s=number(median(sec)), median_unrounded_s=float(median(sec)),
                missed=miss, targets=n, miss_pct=number(100*D(miss)/n),
                extras=sum(r["fp"] for r in rows))


def compare(pairs):
    result = {m: by_mode([p[m] for p in pairs]) for m in MODES}
    pre = [p for p in pairs if p["saved"] > 0]
    slower = [p for p in pairs if p["saved"] < 0]
    savings = [p["saved"] for p in pairs]
    total = sum(p["manual"]["seconds"] for p in pairs)
    result.update(pairs=len(pairs), pre_faster=len(pre), pre_slower=len(slower),
                  slower_ids=[p["id"] for p in slower],
                  total_saved_s=number(sum(savings)), mean_saved_s=number(mean(savings)),
                  median_paired_saved_s=number(median(savings)),
                  total_saved_pct=number(100 * sum(savings) / total),
                  b0_errors=sum(p["errors"] for p in pairs),
                  b0_errors_slower=sum(p["errors"] for p in slower),
                  b0_miss=sum(p["b0"]["miss"] for p in pairs),
                  b0_extra=sum(p["b0"]["fp"] for p in pairs))
    result["round1_intersection"] = {
        v:dict(ids=[p["id"] for p in pairs if p["selected"][v]],
               slower_ids=[p["id"] for p in slower if p["selected"][v]])
        for v in ("F1","R1")
    }
    return result


def write_results(dest):
    pairs = load_pairs()
    dest.mkdir(parents=True, exist_ok=True)
    other = [p for p in pairs if not p["interrupted"]]
    result = dict(records_sha256=sha256((SRC/"records.csv").read_bytes()).hexdigest(),
                  all_pairs=compare(pairs), sensitivity=compare(other),
                  excluded_in_sensitivity=[p["id"] for p in pairs if p["interrupted"]],
                  per_person={x:{m:by_mode([p[m] for p in pairs if p[m]["person"] == x])
                                 for m in MODES} for x in ("A01","B01")})
    (dest/"summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    with (dest/"paired.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["顺序","图号","真值框","手工编号","手工秒","校正编号","校正秒","手工减校正秒",
                         "手工漏标","校正漏标","手工多余框","校正多余框","B0漏检","B0误检","F1入选","R1入选","计时说明"])
        for j,p in enumerate(pairs,1):
            a,b = p["manual"],p["pre"]
            writer.writerow([j,p["id"],a["n"],a["person"],a["seconds"],b["person"],b["seconds"],
                             f'{p["saved"]:.2f}',a["miss"],b["miss"],a["fp"],b["fp"],
                             p["b0"]["miss"],p["b0"]["fp"],
                             *("是" if p["selected"][v] else "否" for v in ("F1","R1")),"校正中断，时长未知" if p["interrupted"] else ""])
    for name in ("all_pairs","sensitivity"):
        print(name, result[name])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=SRC, help="另存汇总及逐页配对表")
    write_results(parser.parse_args().out)

