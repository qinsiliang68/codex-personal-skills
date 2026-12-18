---
name: multi-gpu-fleet
description: Plan and run authorized GPU training or inference across multiple GPUs and machines, minimize total delivery time, balance measured workloads, prepare resources in parallel, diagnose bottlenecks, and recover incomplete shards. Use for fleet scheduling, repeated video inference, concurrency benchmarking, and throughput or turnaround optimization.
---

# Multi-GPU Fleet Operations

Minimize elapsed time until all required results are validated and delivered. Use existing project entrypoints, task ledgers and artifact receipts. Follow current authorization, machine availability, thermal and power limits, other-user priorities, and data-transfer policy. A local workstation excluded from heavy compute remains excluded. Use the existing `train-ops` skill when available for detailed operational and artifact acceptance procedures.

## 1. Get every eligible device ready early

- Inventory eligible machines and each GPU in parallel, using one bounded query per host for identity, connectivity, runtime/driver, GPU memory, temperature, power settings, CPU/process use, available and committed memory, real input/output storage, free space, and task status. Check the correct device and environment after a reboot or reconnect. Distinguish unavailable evidence from an unavailable machine.
- Verify the frozen data/queue manifest, complete checkpoint identity, required inputs, output directory creation, write access, compatible inference entrypoint and background launcher before the formal wave. Reuse a verified setup for subsequent weights where its inputs and environment remain unchanged. Surface a failed preflight early while ready machines proceed within the approved plan.
- Plan training and inference together. A fast node occupied by another experiment can become the final straggler. Account for each node's expected release time, staging, and result-return costs. Start a ready long assignment promptly, with independent node launches in parallel by default. Honor explicit serial order or dependencies. Avoid extra training that blocks the approved test wave unless its expected benefit justifies the delay and the user requests it.
- Preserve data locality. Keep repeated training inputs and cache on an appropriate SSD, and fixed video shards on their approved real disks. Verify the physical device rather than its path label. Transfer small weights, configurations, scripts and receipts for each repeat; transfer large video shards between authorized nodes only when the projected time saved outweighs transfer and validation cost. Keep lightweight manifests/pointers on a management relay when its role is coordination.

## 2. Allocate by measured work and throughput

Equal file counts or equal disk bytes may produce unequal finish times. Measure comparable end-to-end throughput on each device under the intended decoding, model, input resolution, confidence and concurrency settings. Use decoded frames or duration for video when they predict cost; include per-clip overhead or measured historical clip duration when relevant. Use training epoch/step wall time for training, including required writes and validation. Record measured settings and recent variation. Re-measure after a material configuration or resource change.

For comparable work units, let `W` be total work, `r_i` the aggregate sustainable rate of device or node `i`, and `w_i` the work assigned to it. If readiness, setup and return overhead are negligible, the ideal balanced time is `T = W / sum(r_i)` and each target is `w_i = r_i * T`. Otherwise compare predicted finish times:

```text
finish_i = ready_i + setup_i + w_i / r_i + return_i
batch_finish = max(finish_i)
```

Respect locality, free space and whole-video or task boundaries. Prefer a simple assignment with larger tasks placed early on the eligible node with the earliest projected completion. Fixed route manifests should give every work unit one owner and stable ID, including the source asset and hash when required. Preserve already accepted work. Estimate the gain and re-evaluate the slowest few nodes before changing established routing. Rebalance repeatedly used fixed shards once when the evidence justifies it, then reuse the route until a material change. Treat ideal balance as an estimate and confirm actual wall time on the next comparable run.

For multiple GPUs on one machine, count physical GPU devices and their stable identities. Multiple disks or SSH sessions do not add GPU capacity. Account for shared decode/CPU, RAM, disk and network limits when estimating aggregate per-device or per-node capacity. For independent training arms, fill eligible devices with distinct approved runs. Use multi-GPU distributed training only if the existing training entrypoint supports it and measurement shows an end-to-end benefit without changing the experiment contract.

## 3. Choose concurrency and resources with evidence

- Compare the existing safe concurrency with feasible alternatives using the same representative work and settings. Measure aggregate completed work per wall-clock second, tail latency, peak memory, CPU/decode and disk activity, temperature and power. Increasing per-GPU streams or batch size can help until another resource saturates. Prefer the fastest sustainable completed-work rate; avoid treating maximal GPU utilization or maximal batch size as the goal.
- Inspect actual competing workloads before launch. Apply only authorized temporary CPU affinity, process priority, or other resource allocation. Record original settings by process identity and start time, and restore them after the workload that needed the restriction. Verify actual usage and recovery. Preserve unrelated processes and work; process termination or persistent policy changes require applicable authorization.
- Diagnose low throughput using actual CPU load and per-core saturation, disk throughput/latency/queue, memory headroom and commit, decode, GPU utilization/memory, clocks and temperatures. Compare the same machine under comparable conditions. An HDD path or momentary idle GPU alone does not establish the cause.
- Use the current per-device approved thermal envelope. Compare sustained temperature, power and throughput; allow the settings to settle before measuring. Change power or concurrency only within authorization and when needed for stable capacity. Remember verified stable settings in the private project ledger, including model, concurrency and conditions, and restore temporary changes when required. Avoid thermal interruptions and repeated restarts.

## 4. Run waves and recover specific gaps

- During checkpoint training, stage immutable inference inputs and verify readiness without disrupting the training job. If the existing checkpoint is fully written and approved, launch its inference with the verified runtime when resources are ready. Reuse the same fixed test scope, thresholds and acceptance criteria for comparisons.
- Record launch and actual processing start times, processed work, remaining work, last valid output, and predicted finish time per node. Inspect at a cadence tied to the next actionable event and thermal policy. Extend monitoring to the last accepted result, not the nominal process exit. Track ready-to-start delay, actual runtime, result return and validation separately.
- Investigate the slowest and second-slowest assignments as soon as their estimated completion diverges materially. Classify access, prerequisites, competing CPU or RAM work, decode/input bottleneck, thermal interruption, failed launch or output return using evidence. A disconnected controller alone does not mean computation stopped. If authorized, reassign only the unfinished units when doing so improves expected end time; reconcile old and new ownership, preserve accepted results, and verify input/output hashes where required.
- Report unexpected offline nodes promptly with evidence of their state, effect on coverage and revised ETA. Recovery choices such as waking, rebooting, ending processes or moving data follow the current authorization. Avoid automatic relaunches after ambiguous failures.
- Validate output identity, full unique ID coverage, checkpoint/config provenance and required content, then verify destination acceptance. Reuse valid immutable receipts instead of reprocessing all old results. Report the complete expected and accepted work counts, unresolved gaps, elapsed time, and verified restoration of temporary resources.

## 5. Learn from each completed delivery

Keep a compact private table by node and workload version with work units, readiness delay, processing time, sustainable throughput, peak resources, return/validation cost, failures and their causes. Compare recorded launches and finish times, fastest and slowest, and total delivery wall time. Distinguish measured performance from a projected improvement. Prioritize repeated causes of lost capacity or rework; update the existing routes/entrypoints and the operational handoff only when supported by evidence and authorization. Do not publish private fleet inventory, addresses, credentials, project data or logs in this reusable skill.
