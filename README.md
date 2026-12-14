# inference-sim-suite

Small, checked models for asking whether an inference chip or rack can compete with NVIDIA's GB300 NVL72, speed by speed. They back the posts on [kismetlabs.xyz](https://kismetlabs.xyz): [A farewell to GPUs](https://kismetlabs.xyz/blog/a-farewell-to-gpus/) and [Stop buying FLOPS](https://kismetlabs.xyz/blog/stop-buying-flops/).

Every input lives in `targets/*.yaml` as a value with a source: a public URL, `assumed: why`, or `scenario`. The loader refuses a number without one, and the model code holds no company numbers.

```
python3 -m unittest discover                # every test (needs PyYAML; the widget test needs Node)
python3 m3_network.py [target]              # one model, printed for a target (default: normal)
python3 make_workbook.py normal out.xlsx    # the verification workbook (needs openpyxl)
python3 check_workbook.py                    # recalculates the workbook in LibreOffice and compares it with the Python
```

| Model | Decides | Checked against | Cannot tell you |
|---|---|---|---|
| m1 capacity and cost | speed tier, rack count, price at parity | the vendor's own stated points | model, context length or precision when the chart names none |
| m2 serving | throughput by prompt length and concurrency | one H100 run, 8 points | first-token time under load |
| m3 chip-to-chip network | tensor or expert parallel, link latency and bandwidth needed | an all-reduce measured on 8 B200 GPUs; ASTRA-sim within 6% | any target chip's own link; congestion |
| m4 rack power | shelf count, busbar rating, 50 V or 800 V | power shelf datasheet ratings | droop, converter behaviour |
| m5 airflow | air, fan power, chip power limit | a documented DGX H100 heat balance; an OpenFOAM case conserves air and heat | anything resting on the assumed fan, heatsink or geometry (unvalidated) |
| m6 coolant loop | flow, racks per cooling unit, pressure budget | published unit ratings and a rack pressure budget | branch balance, transients |
| m7 reliability | spare servers, blast radius | Meta's Llama 3 run (calibration) | any target chip's failure rate |
| m8 serviceability | repair hours | nothing public (unvalidated) | real repair times |

A spreadsheet with the same inputs and the equations as live formulas is linked from the posts; `make_workbook.py` generates it from these files and `check_workbook.py` checks it.

Vendor figures belong to their owners. Where a figure is an assumption, its source says so.

License: MIT for the code (see `LICENSE`). The site's text and diagrams stay all rights reserved.

This repository is a one-way export of a private working tree. Issues and measured figures that would move a result are welcome.
