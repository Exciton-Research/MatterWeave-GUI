#!/usr/bin/env python3
"""Preserve quota-failed outputs and repeat their identical planned inputs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil

from run import PROTOCOL, ROOT, cases, collect_case, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    environment = json.loads((out/"environment.json").read_text())
    if sha(PROTOCOL) != environment["protocol_sha256"] or sha(ROOT/"experiments/run.py") != environment["runner_sha256"]:
        raise ValueError("protocol or collector differs from the original attempt")
    import matterweave
    runtime = Path(matterweave.__file__).parent
    for name, digest in environment["runtime_sha256"].items():
        if sha(runtime/name) != digest:
            raise ValueError("engine differs from the original attempt")
    for name, digest in environment["gui_sha256"].items():
        if sha(ROOT/"matterweave_gui"/name) != digest:
            raise ValueError("desktop source differs from the original attempt")
    log = args.log.read_text()
    if "Disk quota exceeded" not in log:
        raise ValueError("recovery requires the original quota failure log")
    retained, repeat = [], []
    settings = json.loads(PROTOCOL.read_text())
    for case in cases(settings):
        path = out/"analysis"/(case["name"]+".json")
        try:
            record = json.loads(path.read_text())
        except (OSError, ValueError):
            record = {}
        if record.get("status") == "completed":
            folder = out/record["result_directory"]
            for name, digest in record["output_sha256"].items():
                if sha(folder/name) != digest:
                    raise ValueError("completed output differs: "+str(folder/name))
            retained.append(record)
        else:
            if case["family"] != "structure":
                raise ValueError("this storage recovery is restricted to the failed structure cases")
            if record.get("error") and "Disk quota exceeded" not in record["error"]:
                raise ValueError("failure was not a storage quota: "+case["name"])
            repeat.append(case)
    backup = out/"infrastructure-failure"
    backup.mkdir(exist_ok=False)
    (backup/"collector.log").write_text(log)
    shutil.copyfile(__file__, backup/"recover.py")
    identities = {case["name"]: sha(out/"inputs"/(case["name"]+".json")) for case in repeat}
    for case in repeat:
        name = case["name"]
        shutil.move(str(out/"raw"/name), str(backup/name))
        path = out/"analysis"/(name+".json")
        if path.exists():
            shutil.move(str(path), str(backup/(name+".json")))
    receipt = dict(reason="Scratch filesystem quota; preserve initial outputs and repeat identical inputs.",
                   cases=[case["name"] for case in repeat], input_sha256=identities,
                   recovery_sha256=sha(__file__), original_collector_log_sha256=sha(args.log))
    (out/"recovery.json").write_text(json.dumps(receipt, indent=2)+"\n")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda case: collect_case(out, settings, [None]*4, case), repeat))
    for case in repeat:
        if sha(out/"inputs"/(case["name"]+".json")) != identities[case["name"]]:
            raise ValueError("repeated input changed")
    records = sorted(retained+results, key=lambda row: row["name"])
    summary = dict(protocol_sha256=sha(PROTOCOL), count=len(records), cases=records,
                   failed=sum(row["status"] != "completed" for row in records),
                   recovery="recovery.json", limitations=settings["limitations"])
    (out/"summary.json").write_text(json.dumps(summary, indent=2)+"\n")
    if summary["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
