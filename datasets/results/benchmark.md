# Engine scaling benchmark

Clinic: 16 doctors, 948 h of availability over 3 weeks, 425 h (45%) already booked.
Machine: arm64, Python 3.12.16. Median of 3 runs.

| Pending requests | Placed | Placed % | Critical placed % | Engine time (s) |
|---|---|---|---|---|
| 25 | 24 | 96.0 | 100.0 | 0.02 |
| 50 | 47 | 94.0 | 100.0 | 0.04 |
| 100 | 95 | 95.0 | 100.0 | 0.1 |
| 200 | 184 | 92.0 | 100.0 | 0.263 |
| 400 | 326 | 81.5 | 100.0 | 0.676 |
| 800 | 488 | 61.0 | 93.6 | 1.744 |

Requests ask for dates in the next two weeks, so placement falls once demand outgrows the free hours inside the requested specialty, dates and windows: capacity running out, not an engine fault. Higher-priority requests keep their slots longest (critical stays near 100%). Allocation is greedy, so time grows faster than linearly with queue size.
