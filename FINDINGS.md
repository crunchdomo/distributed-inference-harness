# Findings — Throughput vs. Concurrency

**Question:** How far does parallelism scale a batch-inference job on AWS before
something other than "add more workers" becomes the limit — and what is that
limit?

## Setup

- **Workload (held constant):** 50,000 SST-2 sentences, seeded sample, split into
  **100 shards** of 500 records each. The same shards are processed on every run,
  so concurrency is the *only* variable.
- **Worker:** container-image Lambda (DistilBERT sentiment model via ONNX Runtime,
  CPU), 3008 MB, model loaded once per container and reused across invocations.
- **Orchestration:** Step Functions Distributed Map. `MaxConcurrency` is passed in
  per execution — the single tuning knob.
- **Measured:** each run reports throughput, per-record latency percentiles,
  accuracy (vs. ground-truth labels), and estimated Lambda cost.

## Results

| Concurrency | Wall-clock | Throughput (rec/s) | Speedup vs. c=1 | Accuracy | Est. cost |
| ----------: | ---------: | -----------------: | --------------: | -------: | --------: |
|           1 |   2,099.8 s |               23.8 |           1.0× |   0.9883 |   $0.1014 |
|          10 |     180.0 s |              277.8 |          11.7× |   0.9883 |   $0.0792 |
|          50 |      49.2 s |            1,016.3 |          42.7× |   0.9883 |   $0.0787 |
|         100 |      28.4 s |            1,762.9 |          74.1× |   0.9883 |   $0.0787 |
|         500 |      26.6 s |            1,880.5 |          79.0× |   0.9883 |   $0.0789 |

![Throughput vs concurrency](experiment/throughput-20260608T141543Z.png)

## What the curve says

**Near-linear to 100, then flat.** Throughput scales ~74× going from 1 → 100
workers (≈74% of ideal-linear), then barely moves from 100 → 500 (74× → 79×).

**The bottleneck is shard granularity, not AWS.** There are only **100 shards**, so
once concurrency reaches 100, every shard already has its own worker; the 101st
through 500th workers have nothing to pick up. Past that point the run is bounded
by the **per-shard floor** — a container cold start plus the CPU inference time for
one 500-record shard — which is why wall-clock bottoms out around ~26 s regardless
of how much more concurrency is requested. To scale further you would re-shard
smaller (more, smaller chunks → more parallelizable units), not add workers.

## Secondary observations

- **Correctness is unaffected by parallelism.** Accuracy is 0.9883 at every level —
  fanning the work out doesn't change the answer, only how fast it arrives.
- **More parallel was also slightly cheaper.** Cost is flat (~$0.079) because total
  compute is constant; the c=1 run cost *more* ($0.1014) because the single worker
  stayed warm-idle far longer. Faster and cheaper moved together here.
- **Throttling degrades to latency, not failure.** Requesting concurrency above the
  account's Lambda ceiling produces 429s that are retried with backoff + full
  jitter, so excess parallelism shows up as longer wall-clock — a flattening
  curve — rather than lost work. This is what makes the >100 measurements valid.

## What I'd do next

- **Re-shard smaller** (e.g. 250/shard → 200 shards) to test the curve past 100
  workers and confirm the shard-count ceiling directly.
- **Separate cold-start from steady-state** by pre-warming workers, to isolate how
  much of the ~26 s floor is cold start vs. inference.
