# Startup evidence

Threshold: every worker must complete application lifespan startup within 8.0 seconds of the process-manager start marker. All samples used the same immutable image digest, two workers, 0.5 CPU, and 1 GiB RAM.

| replacement | worker 1 | worker 2 | image pull and scheduling |
| --- | ---: | ---: | ---: |
| 1 | 6.1 s | 6.2 s | 41 s |
| 2 | 7.0 s | 8.2 s | 45 s |
| 3 | 6.4 s | 6.5 s | 39 s |

The average worker startup is below 8 seconds. Image pull, scheduling, target registration, and draining are outside the process-startup claim and must be reported separately.
