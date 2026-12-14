#!/usr/bin/env python3
"""Runs one ring all-reduce in ASTRA-sim across chip counts, link speeds and hop latencies, and writes
m3_astra_results.json for test_m3.py to compare with model 3's arithmetic.

ASTRA-sim (https://github.com/astra-sim/astra-sim), analytical network, congestion aware, one switch, its own
1 MiB all-reduce traces and ring collective with dataset splits set to 1. A simulator checked against our
formula says they agree with each other, not that either matches hardware.

Build (no sudo): micromamba create -p ~/sim-tools/mm/astra -c conda-forge cmake libprotobuf=3.21 protobuf=4.21 \
  make compilers boost-cpp zlib; add `#include <cstdint>` to extern/helper/cxxopts/cxxopts.hpp;
  build/astra_analytical/build.sh -t congestion_aware
Paths: ASTRA_DIR (default ~/sim-tools/astra-sim), ASTRA_LIB (default ~/sim-tools/mm/astra/lib).
usage: m3_astra.py
"""
import json
import os
import re
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ASTRA = os.environ.get("ASTRA_DIR", os.path.expanduser("~/sim-tools/astra-sim"))
LIB = os.environ.get("ASTRA_LIB", os.path.expanduser("~/sim-tools/mm/astra/lib"))
BYTES = 1048576


def one(n, gib_s, hop_ns, tmp):
    ex = os.path.join(ASTRA, "examples")
    with open(os.path.join(ex, "system/native_collectives/HGX-H100-validated.json")) as f:
        system = json.load(f)
    system["preferred-dataset-splits"] = 1
    sys_path, net_path = os.path.join(tmp, "system.json"), os.path.join(tmp, "network.yml")
    with open(sys_path, "w") as f:
        json.dump(system, f)
    with open(net_path, "w") as f:
        f.write(f"topology: [ Switch ]\nnpus_count: [ {n} ]\nbandwidth: [ {gib_s}.0 ]\nlatency: [ {hop_ns} ]\n")
    out = subprocess.run([os.path.join(ASTRA, "build/astra_analytical/build/bin/AstraSim_Analytical_Congestion_Aware"),
                          f"--workload-configuration={ex}/workload/microbenchmarks/all_reduce/{n}npus_1MB/all_reduce",
                          f"--system-configuration={sys_path}",
                          f"--remote-memory-configuration={ex}/remote_memory/analytical/no_memory_expansion.json",
                          f"--network-configuration={net_path}"],
                         capture_output=True, text=True, cwd=tmp, env=dict(os.environ, LD_LIBRARY_PATH=LIB), check=True)
    return int(re.search(r"Comm time: (\d+)", out.stdout + out.stderr).group(1))


def main():
    commit = subprocess.run(["git", "-C", ASTRA, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        for n in (4, 8, 16):
            for hop_ns in (936.25, 5000):
                for gib_s in (400, 100):
                    ns = one(n, gib_s, hop_ns, tmp)
                    runs.append(dict(chips=n, hop_ns=hop_ns, link_gib_s=gib_s, bytes=BYTES, astra_ns=ns))
                    print(f"{n:3} chips, {gib_s} GiB/s, {hop_ns} ns hop: {ns / 1000:.1f} us")
    with open(os.path.join(HERE, "m3_astra_results.json"), "w") as f:
        json.dump(dict(astra_commit=commit, runs=runs), f, indent=1)


if __name__ == "__main__":
    main()
