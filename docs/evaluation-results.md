# Evaluation and model-comparison results

The seeded reference dataset contains 20 synthetic cases per organization and is stored separately from production conversations.

| Configuration | Accuracy | Compliance recall | Mean score deviation | Average latency | Estimated dataset cost | Promotion |
|---|---:|---:|---:|---:|---:|---|
| `mock-baseline-v1` | 100% | 100% | 0 | 420 ms | $0.044 | Allowed |
| `mock-cheap-v1` | 75% | 0% | 11 | 170 ms | $0.008 | **Blocked** |

The cheap configuration reduces simulated cost and latency but incorrectly marks policy-violation and contradiction cases as compliant. The deterministic gate requires recall of at least 90%, so automatic promotion is prevented.

Actual results are recalculated and persisted whenever a reviewer runs the dataset from the Regression screen. Each case records expected and predicted classifications, expected and predicted scores, latency, tokens, cost, and pass/fail status.
