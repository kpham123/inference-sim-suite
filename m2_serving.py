#!/usr/bin/env python3
"""Model 2, workload and serving: two public predictors against our H100 measurement
(https://kismetlabs.xyz/blog/measured-h100-mi300x/). Llama 3.1 8B, BF16, one H100 SXM, 1,024 tokens out.
Neither is tuned or calibrated to our run.

  AIConfigurator 0.12.0  https://github.com/ai-dynamo/aiconfigurator   pip install aiconfigurator==0.12.0
  BLIS, commit c849761   https://github.com/inference-sim/inference-sim   go build -o blis .

Decides: throughput and time per token for a prompt length and concurrency, before renting anything.
Checked against: the eight measured points below. Passes when throughput is within 15% at every one.
Cannot tell you: anything about hardware neither tool has data for, including the target companies' chips.
Paths: AIC (default ~/sim-tools/aic-venv/bin/aiconfigurator), BLIS_DIR (default ~/sim-tools/blis).
usage: m2_serving.py        writes m2_results.json, exits 1 if a tool misses the 15% mark
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
AIC = os.environ.get("AIC", os.path.expanduser("~/sim-tools/aic-venv/bin/aiconfigurator"))
BLIS_DIR = os.environ.get("BLIS_DIR", os.path.expanduser("~/sim-tools/blis"))
OUT = 1024
LIMIT = 0.15
# measured with vLLM 0.34.0: (prompt tokens, concurrency): (output tokens/s, time per token p50 ms, first token p50 ms)
MEASURED = {(1024, 1): (157.9, 6.3, 29), (1024, 4): (618.7, 6.4, 94), (1024, 16): (2101.8, 7.3, 289), (1024, 32): (3492.2, 8.8, 402),
            (1024, 64): (5287.4, 11.6, 542), (8192, 1): (150.0, 6.5, 219), (8192, 8): (745.6, 9.9, 849), (8192, 32): (1310.0, 23.6, 893)}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout)[-2000:])
    return r.stdout


def aiconfigurator(prompt, conc):
    """(output tokens/s, time per token ms, first token ms)"""
    text = run([AIC, "cli", "estimate", "--model-path", "NousResearch/Meta-Llama-3.1-8B-Instruct", "--system", "h100_sxm", "--backend", "vllm",
                "--estimate-mode", "agg", "--isl", str(prompt), "--osl", str(OUT), "--batch-size", str(conc),
                "--gemm-quant-mode", "bfloat16", "--kvcache-quant-mode", "bfloat16", "--no-color"])

    def value(key):
        return float(re.search(r"^\s*" + key + r":\s+([\d,.]+)", text, re.M).group(1).replace(",", ""))
    return value("tokens/s"), value("TPOT"), value("TTFT")


def blis(prompt, conc):
    def fixed(name, v):
        return [x for suffix in ("", "-min", "-max") for x in (f"--{name}{suffix}", str(v))] + [f"--{name}-stdev", "0"]
    m = json.loads(run([os.path.join(BLIS_DIR, "blis"), "run", "--scenarios", os.path.join(HERE, "blis"), "--scenario", "llama31-8b-h100.yaml",
                        "--defaults-filepath", os.path.join(BLIS_DIR, "defaults.yaml"), "--concurrency", str(conc),
                        "--num-requests", str(max(20, 10 * conc)), *fixed("prompt-tokens", prompt), *fixed("output-tokens", OUT)]))["metrics"]
    ttft = m.get("ttft_p50_ms", m["ttft_mean_ms"])
    return m["request_throughput"]["value"] * OUT, m["tpot_p50_ms"]["value"], ttft["value"]


def main():
    results, ok = {}, True
    for name, tool in (("AIConfigurator", aiconfigurator), ("BLIS", blis)):
        rows = []
        for (prompt, conc), measured in MEASURED.items():
            got = tool(prompt, conc)
            rows.append(dict(prompt=prompt, concurrency=conc, **{k: dict(predicted=round(g, 1), measured=m, error=round(g / m - 1, 3))
                             for k, g, m in zip(("throughput", "time_per_token", "first_token"), got, measured)}))
        worst = {k: max(abs(r[k]["error"]) for r in rows) for k in ("throughput", "time_per_token", "first_token")}
        passed = worst["throughput"] <= LIMIT
        ok &= passed
        results[name] = dict(passed=passed, worst_error=worst, rows=rows)
        print(f"\n{name}: {'passes' if passed else 'FAILS'}. Worst error: throughput {worst['throughput']:.0%}, "
              f"time per token {worst['time_per_token']:.0%}, first token {worst['first_token']:.0%}")
        print(f"{'prompt':>7} {'users':>6} {'measured':>9} {'predicted':>10} {'error':>7}")
        for r in rows:
            t = r["throughput"]
            print(f"{r['prompt']:7} {r['concurrency']:6} {t['measured']:9.0f} {t['predicted']:10.0f} {t['error']:+7.0%}")
    with open(os.path.join(HERE, "m2_results.json"), "w") as f:
        json.dump(results, f, indent=1)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
