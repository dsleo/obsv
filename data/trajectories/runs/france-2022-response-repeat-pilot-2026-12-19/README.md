# Synthetic response repeatability pilot

Two independent provider executions used the same initial panel state, same 5 December 2021 event, same response model/configuration, full reach and gain 1. Each had a separate empty cache and a 70-attempt cap. The maximum difference between their event-end candidate shares was 0.144 percentage points (Marine Le Pen); differences for Éric Zemmour and Emmanuel Macron were 0.080 and −0.067 points respectively (run B minus run A). This measures run-to-run response variability for one event under one model, not sensitivity across model families or whole campaigns. It provides no population or causal validation. Poll scores after this single event are not a full campaign evaluation.

Reproduce independently with distinct output, cache, and audit paths:

```sh
python3 -m scripts.trajectories.replay_2022_stateful --mode online --max-events 1 --max-attempts 70 --deadline-seconds 240 --audit-path NEW_AUDIT --cache-dir NEW_EMPTY_CACHE --output NEW_OUTPUT
```
