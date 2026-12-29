"""从已封存的计时表重新计算汇总，可选重放 B0 的检测及转写。"""
import argparse
from annotation_study import SRC, ROOT, read, write_results


def replay_inputs():
    # 调用相同的 ONNX 管线，只读取训练候选，不向标注系统发请求。
    from runtime import Pipeline, getim, gt, match
    model = Pipeline("B0")
    rows = read(ROOT/"results/studio.json")["rows"]
    for row in rows:
        page = row["id"]
        pred = model.predict(getim(page))
        ref = gt(page)["boxes"]
        links = match([b["xyxy"] for b in pred], [b["xyxy"] for b in ref])
        hits = sum(k >= 0 for k in links)
        exact = sum(k >= 0 and b["text"] == ref[k]["text"] and bool(b["text"])
                    for k,b in zip(links,pred))
        expected = tuple(row[x] for x in ("tp","fp","miss","exact"))
        if (hits, len(pred)-hits, len(ref)-hits, exact) != expected:
            raise ValueError(f"B0 在第 {page} 号图的输出计数与原回放不符")
    print(f"B0 predictions match all {len(rows)} pages.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--model",action="store_true",help="一并运行 B0，需安装推理依赖")
    args = cli.parse_args()
    dest = ROOT / "replay/annotation"
    result = write_results(dest)
    if result != read(SRC / "summary.json"):
        raise ValueError("统计汇总与提交版本不同")
    if (dest/"paired.csv").read_bytes() != (SRC/"paired.csv").read_bytes():
        raise ValueError("逐图配对明细与提交版本不同")
    if args.model:
        replay_inputs()
    print("PASS records, plan, counts, round-one selections and both timing summaries.")

