| slug | date | tier | REQ | steps | st/REQ | iter | it/st | chg | bud | SQ | wall h | wall-idle h | agent h | prod ln | test ln | fix72 | retro |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| test-refresh-core | 2026-09-28 | Full | - | 15 | - | - | - | 16 | 16 | - | 10.2 | 3.6 | 8.7 | - | - | 7 | correct |
| test-refresh-rework | 2026-09-28 | Standard | - | - | - | - | - | 4 | 8 | - | 0.7 | 0.7 | 0.5 | - | - | - | correct |
| acceptance-independence | 2026-09-29 | Full | 19 | 16 | 0.84 | - | - | 16 | 16 | - | 9.7 | 9.7 | 1.1 | - | - | 3 | correct |
| selection-gaps-dogfood | 2026-09-30 | Standard | 10 | 8 | 0.8 | - | - | 7 | 8 | 2 | 36.2 | 2.9 | 1.6 | - | - | 0 | correct |
| wal-slug-attribution | 2026-10-01 | Standard | 10 | 10 | 1.0 | - | - | 12 | 16 | 2 | 2.6 | 2.6 | 2.9 | - | - | 2 | correct |
| quant-acceptance-criteria | 2026-10-01 | Standard | 6 | 17 | 2.83 | - | - | 15 | 16 | 1 | 2.5 | 2.5 | 2.0 | - | - | 1 | under-calibrat |
| gate-liveness-prod | 2026-10-02 | Standard | 11 | 27 | 2.45 | - | - | 16 | 16 | 5 | 31.9 | 9.3 | 4.1 | - | - | 8 | under-calibrat |
| dashboard-overview | 2026-10-03 | Standard | 11 | 14 | 1.27 | - | - | 16 | 16 | 7 | 2.4 | 2.4 | 2.0 | - | - | 0 | under-calibrat |
| wal-retention | 2026-10-03 | Full | 30 | 15 | 0.5 | - | - | 20 | 32 | 3 | 8.3 | 5.0 | 3.6 | - | - | 5 | under-calibrat |
| merge-triggers | 2026-10-03 | Standard | 19 | 8 | 0.42 | 1 | 0.12 | 16 | 16 | 0 | 2.9 | 2.9 | 2.2 | - | - | 1 | correct |
| step-schema | 2026-10-04 | Full | 13 | 21 | 1.62 | - | - | 17 | 32 | 3 | 12.2 | 3.9 | 2.5 | 524 | 598 | 3 | under-calibrat |
| step-loop-driver | 2026-10-05 | Full | 38 | 34 | 0.89 | - | - | 36 | 32 | 5 | 10.2 | 10.2 | 5.3 | - | - | 1 | under-calibrat |
| step-loop-dogfood | 2026-10-08 | Full | 12 | 15 | 1.25 | 8 | 0.53 | 12 | 32 | 3 | 3.7 | 3.7 | 2.2 | 435 | 458 | 2 | correct |
| ralph-lite | 2026-10-08 | Standard | 27 | 43 | 1.59 | 68 | 1.58 | 9 | 16 | 6 | 12.9 | 12.9 | 9.5 | 3769 | 8839 | 4 | under-calibrat |
| likec4-diagram-craft | 2026-10-04 | Full | 17 | 30 | 1.76 | - | - | 32 | 32 | 6 | 145.4 | 139.5 | 11.2 | 2307 | 1873 | 6 | correct |
| commands-to-skills | 2026-10-11 | Full | 24 | 21 | 0.88 | 25 | 1.19 | 15 | 32 | 11 | 11.6 | 11.6 | 5.7 | 2452 | 938 | 9 | correct |
| adherence-eval | 2026-10-12 | Full | 26 | 17 | 0.65 | 26 | 1.53 | 11 | 32 | 2 | 8.7 | 8.7 | 5.7 | 8887 | 8125 | 6 | under-calibrat |
| lean-spawn-pilot | 2026-10-16 | Full | 23 | 35 | 1.52 | 30 | 0.86 | 26 | 32 | 1 | 75.4 | 30.2 | 12.0 | 2138 | 2321 | 2 | under-calibrat |
| lean-spawn-continuation | 2026-10-19 | Full | 16 | 49 | 3.06 | 51 | 1.04 | 31 | 32 | 0 | 70.1 | 31.6 | 15.3 | 3428 | 2888 | 1 | correct |
| loop-gate-hardening | 2026-10-20 | Full | 17 | 14 | 0.82 | 15 | 1.07 | 17 | 32 | 0 | 24.4 | 14.7 | 3.7 | 412 | 797 | 1 | under-calibrat |
| loop-gate-followups | 2026-10-22 | Full | 21 | 24 | 1.14 | 30 | 1.25 | 27 | 32 | 3 | 14.6 | 14.6 | 5.5 | 749 | 1371 | 0 | correct |
| gate-repairs | 2026-10-27 | Full | 13 | 9 | 0.69 | 18 | 2.0 | 13 | 32 | 1 | 11.7 | 11.7 | 5.4 | 424 | 744 | 0 | under-calibrat |
| main-session-adherence | 2026-10-28 | Full | 14 | 34 | 2.43 | 42 | 1.24 | 22 | 32 | 5 | 287.1 | 21.1 | 9.6 | 7739 | 7017 | 7 | correct |
| adr-move-readiness | 2026-10-29 | Full | 11 | 21 | 1.91 | 25 | 1.19 | 19 | 32 | 8 | 22.6 | 11.6 | 3.4 | 1668 | 1550 | 1 | correct |
| apply-rule-moves | 2026-10-31 | Full | 22 | 19 | 0.86 | 38 | 2.0 | 12 | 32 | 5 | 12.0 | 12.0 | 4.7 | 1951 | 3200 | 3 | correct |
| model-routing-move | 2026-11-01 | Standard | 15 | 17 | 1.13 | 18 | 1.06 | 9 | 16 | 2 | 8.2 | 8.2 | 2.3 | 651 | 1059 | 5 | correct |
| eval-kit-repairs | 2026-11-01 | Standard | 21 | 22 | 1.05 | 30 | 1.36 | 8 | 16 | 1 | 12.9 | 12.9 | 5.0 | 1238 | 1858 | 3 | under-calibrat |
| routing-facts | 2026-11-02 | Standard | 15 | 10 | 0.67 | 19 | 1.9 | 10 | 16 | 7 | 9.3 | 9.3 | 3.4 | 381 | 407 | 0 | correct |
| project-gating | 2026-11-05 | Full | 14 | 18 | 1.29 | 31 | 1.72 | 19 | 32 | 14 | 56.3 | 16.8 | 10.0 | 2039 | 2582 | 2 | correct |
| lean-writers | 2026-11-07 | Full | 11 | 24 | 2.18 | 29 | 1.21 | 10 | 32 | 4 | 32.7 | 24.5 | 5.1 | 1079 | 1308 | 3 | under-calibrat |
| audience-split | 2026-11-09 | Standard | 12 | 8 | 0.67 | 13 | 1.62 | 12 | 16 | 4 | 10.9 | 10.9 | 4.2 | 712 | 899 | 5 | correct |
| install-refresh | 2026-11-10 | Standard | 25 | 10 | 0.4 | 21 | 2.1 | 7 | 16 | 6 | 16.4 | 16.4 | 4.2 | 1876 | 3277 | 7 | correct |
| hook-report-channel | 2026-11-11 | Standard | 5 | 5 | 1.0 | 6 | 1.2 | 3 | 16 | 2 | 9.8 | 9.8 | 1.8 | 189 | 3232 | 5 | correct |
| hand-path-instructions | 2026-11-11 | Standard | 17 | 10 | 0.59 | 15 | 1.5 | 12 | 16 | 4 | 8.4 | 8.4 | 3.1 | 652 | 1629 | 7 | correct |
| process-principles | 2026-11-12 | Standard | 12 | 18 | 1.5 | 20 | 1.11 | 14 | 16 | 32 | 24.1 | 11.7 | 3.2 | 386 | 341 | 3 | correct |
| memory-to-artifacts | 2026-11-13 | Full | 23 | 24 | 1.04 | 1 | 0.04 | 16 | 32 | 5 | 42.1 | 17.7 | 4.4 | 15 | 0 | 1 | correct |
| refactoring-delivery | 2026-11-15 | Full | 23 | 29 | 1.26 | 86 | 2.97 | 22 | 32 | 6 | 39.0 | 39.0 | 11.9 | 4376 | 10601 | 5 | under-calibrat |
| handoff-lessons | 2026-11-15 | Standard | - | - | - | - | - | 4 | 16 | - | 0.8 | 0.8 | 0.3 | - | - | - | correct |
| driver-repairs | 2026-11-17 | Full | 43 | 29 | 0.67 | 37 | 1.28 | 19 | 32 | 11 | 37.3 | 37.3 | 8.2 | 1819 | 3339 | 9 | correct |
| liveness-eval-rows | 2026-11-19 | Standard | 17 | 22 | 1.29 | 31 | 1.41 | 8 | 16 | 13 | 33.2 | 19.4 | 4.3 | 1196 | 1902 | 5 | prose: The mea |
| per-step-gate | 2026-11-21 | Standard | 19 | 10 | 0.53 | 11 | 1.1 | 8 | 16 | 3 | 25.1 | 12.4 | 2.6 | 825 | 1121 | 3 | correct |
| selection-audit-verdict | 2026-11-24 | Standard | 14 | 22 | 1.57 | 21 | 0.95 | 8 | 16 | 7 | 46.4 | 25.9 | 3.9 | 287 | 1119 | 0 | correct |
| project-lifecycle | 2026-11-28 | Full | 40 | 95 | 2.38 | 166 | 1.75 | 43 | 32 | 35 | 98.6 | 52.2 | 17.9 | 25654 | 28774 | 3 | prose: Full wa |
