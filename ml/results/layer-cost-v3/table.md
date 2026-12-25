Projection with bands, not a measurement. Win: cheaper than the input baseline and than device-only with the radio off.

## Headline baseline, all states, heads and t_edge values

| Model | Splits | Total MACs | Input frame (B) | Headline baseline | Combinations | Wins | Only with the connection kept | Only if JPEG costs 200 cycles per pixel | Needs both |
|---|---|---|---|---|---|---|---|---|---|
| C5 | 11 | 5,258,016 | 436 | s0c_mean | 1134 | 0 | 0 | 0 | 0 |
| MLPerfTiny-KWS-DSCNN | 12 | 2,656,768 | 566 | raw | 840 | 0 | 0 | 0 | 0 |
| MLPerfTiny-VWW-MobileNetV1-0.25 | 30 | 7,489,664 | 27,740 | jpeg75_mean | 2352 | 0 | 0 | 0 | 0 |
| MLPerfTiny-IC-ResNet8 | 7 | 32,562,192 | 3,164 | raw | 420 | 0 | 0 | 0 | 0 |
| MLPerfTiny-AD-FC-AE | 11 | 264,192 | 716 | raw | 756 | 0 | 166 | 0 | 0 |
| MobileNetV2-0.35-96 | 22 | 11,934,128 | 27,740 | jpeg75_mean | 1680 | 0 | 6 | 0 | 0 |
| Hannun2019-ECG-ResNet34 | 19 | 1,595,618,560 | 5,964 | raw | 1428 | 0 | 0 | 0 | 0 |

## Radio states

| State | PHY | Interval (ms) | Latency | P_conn (mW) | beta (uJ/B) | MAC per byte, FP32 | MAC per byte, INT8 k=2 / k=3 | Headline wins (extrapolated) | All wins (extrapolated) |
|---|---|---|---|---|---|---|---|---|---|
| base | 2M | 15.0 | 0 | 1.575 | 0.233 | 193 | 449 / 299 | 0 (0) | 186 (186) |
| k7.5 | 2M | 7.5 | 0 | 3.026 | 0.218 | 180 | 419 / 280 | 0 (0) | 60 (60) |
| k30 | 2M | 30.0 | 0 | 0.853 | 0.230 | 190 | 443 / 296 | 0 (0) | 280 (280) |
| k50 | 2M | 50.0 | 0 | 0.563 | 0.221 | 183 | 426 / 284 | 0 (0) | 306 (306) |
| k100 | 2M | 100.0 | 0 | 0.385 | 0.227 | 188 | 437 / 292 | 0 (0) | 328 (328) |
| L2 | 2M | 15.0 | 2 | 0.617 | 0.231 | 191 | 444 / 296 | 0 (0) | 312 (312) |
| L4 | 2M | 15.0 | 4 | 0.453 | 0.233 | 192 | 448 / 299 | 0 (0) | 325 (325) |
| L9 | 2M | 15.0 | 9 | 0.304 | 0.247 | 204 | 476 / 317 | 0 (0) | 354 (354) |
| 1M | 1M | 15.0 | 0 | 1.848 | 0.361 | 298 | 695 / 463 | 0 (0) | 178 (178) |
| len27 | 2M | 15.0 | 0 | 1.575 | 0.565 | 467 | 1087 / 725 | 0 (0) | 195 (195) |
| tx-8 | 2M | 15.0 | 0 | 1.567 | 0.225 | 186 | 432 / 288 | 0 (0) | 196 (196) |
| coded-k30 | CodedS8 | 30.0 | 0 | 2.119 | 3.810 | 3149 | 7336 / 4890 | 0 (0) | 0 (0) |
| coded-k30-len27 | CodedS8 | 30.0 | 0 | 2.119 | 3.854 | 3185 | 7419 / 4946 | 0 (0) | 0 (0) |
| 1M-k30 | 1M | 30.0 | 0 | 1.013 | 0.371 | 307 | 715 / 477 | 0 (0) | 292 (292) |

## Break-even JPEG encoding cost, JPEG 75 at the mean payload (cycles per pixel; smallest over the t_edge band, all splits)

| State | VWW-MobileNetV1-0.25, FP32 | VWW-MobileNetV1-0.25, INT8 k=2 | VWW-MobileNetV1-0.25, INT8 k=3 | MobileNetV2-0.35-96, FP32 | MobileNetV2-0.35-96, INT8 k=2 | MobileNetV2-0.35-96, INT8 k=3 |
|---|---|---|---|---|---|---|
| base | 1275 (s4) | none | 965 (s8) | 1757 (s3) | 895 (s5) | 1222 (s3) |
| k7.5 | 1207 (s4) | none | none | 1733 (s3) | none | 1197 (s3) |
| k30 | 1379 (s4) | 734 (s12) | 1003 (s8) | 1792 (s3) | 896 (s5) | 1256 (s3) |
| k50 | 1380 (s4) | 735 (s12) | 1004 (s8) | 1793 (s3) | 898 (s5) | 1257 (s3) |
| k100 | 1390 (s4) | 737 (s12) | 1008 (s8) | 1797 (s3) | 899 (s5) | 1261 (s3) |
| L2 | 1401 (s8) | 737 (s12) | 1017 (s8) | 1805 (s3) | 897 (s5) | 1269 (s3) |
| L4 | 1408 (s8) | 738 (s12) | 1024 (s8) | 1812 (s3) | 897 (s5) | 1276 (s3) |
| L9 | 1444 (s8) | 743 (s12) | 1060 (s8) | 1845 (s3) | 896 (s5) | 1309 (s3) |
| 1M | 1490 (s8) | none | none | 1886 (s3) | 887 (s5) | 1327 (s5) |
| len27 | 1673 (s12) | none | none | 2047 (s5) | 822 (s8) | 1315 (s5) |
| tx-8 | 1309 (s4) | none | 977 (s8) | 1768 (s3) | 895 (s5) | 1232 (s3) |
| coded-k30 | none | none | none | none | none | none |
| coded-k30-len27 | none | none | none | none | none | none |
| 1M-k30 | 1535 (s8) | none | 1089 (s12) | 1928 (s3) | 888 (s5) | 1329 (s5) |

## Break-even JPEG encoding cost over the 14 states and the t_edge band (cycles per pixel)

| Model | Head | Baseline | Head must fit 256 KB RAM | Smallest | Largest | States where no split beats device-only |
|---|---|---|---|---|---|---|
| VWW-MobileNetV1-0.25 | FP32 | jpeg75_mean | no | 1207 | 1673 | coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | FP32 | jpeg75_mean | yes | 1207 | 1673 | coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | FP32 | jpeg75_p95 | no | 1128 | 1435 | coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | FP32 | jpeg75_p95 | yes | 1128 | 1435 | coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | FP32 | jpeg90_mean | no | 1081 | 1292 | coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | FP32 | jpeg90_mean | yes | 1081 | 1292 | coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | FP32 | jpeg90_p95 | no | 947 | 1091 | coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | FP32 | jpeg90_p95 | yes | 947 | 1091 | coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | INT8 k=2 | jpeg75_mean | no | 734 | 743 | base, k7.5, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| VWW-MobileNetV1-0.25 | INT8 k=2 | jpeg75_mean | yes | 734 | 743 | base, k7.5, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| VWW-MobileNetV1-0.25 | INT8 k=2 | jpeg75_p95 | no | 625 | 638 | base, k7.5, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| VWW-MobileNetV1-0.25 | INT8 k=2 | jpeg75_p95 | yes | 625 | 638 | base, k7.5, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| VWW-MobileNetV1-0.25 | INT8 k=2 | jpeg90_mean | no | 554 | 580 | base, k7.5, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| VWW-MobileNetV1-0.25 | INT8 k=2 | jpeg90_mean | yes | 554 | 580 | base, k7.5, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| VWW-MobileNetV1-0.25 | INT8 k=2 | jpeg90_p95 | no | 383 | 439 | base, k7.5, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| VWW-MobileNetV1-0.25 | INT8 k=2 | jpeg90_p95 | yes | 383 | 439 | base, k7.5, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| VWW-MobileNetV1-0.25 | INT8 k=3 | jpeg75_mean | no | 965 | 1089 | k7.5, 1M, len27, coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | INT8 k=3 | jpeg75_mean | yes | 965 | 1089 | k7.5, 1M, len27, coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | INT8 k=3 | jpeg75_p95 | no | 880 | 942 | k7.5, 1M, len27, coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | INT8 k=3 | jpeg75_p95 | yes | 880 | 942 | k7.5, 1M, len27, coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | INT8 k=3 | jpeg90_mean | no | 828 | 871 | k7.5, 1M, len27, coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | INT8 k=3 | jpeg90_mean | yes | 828 | 871 | k7.5, 1M, len27, coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | INT8 k=3 | jpeg90_p95 | no | 614 | 708 | k7.5, 1M, len27, coded-k30, coded-k30-len27 |
| VWW-MobileNetV1-0.25 | INT8 k=3 | jpeg90_p95 | yes | 614 | 708 | k7.5, 1M, len27, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | FP32 | jpeg75_mean | no | 1733 | 2047 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | FP32 | jpeg75_mean | yes | none | none | base, k7.5, k30, k50, k100, L2, L4, L9, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| MobileNetV2-0.35-96 | FP32 | jpeg75_p95 | no | 1654 | 1809 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | FP32 | jpeg75_p95 | yes | none | none | base, k7.5, k30, k50, k100, L2, L4, L9, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| MobileNetV2-0.35-96 | FP32 | jpeg90_mean | no | 1606 | 1678 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | FP32 | jpeg90_mean | yes | none | none | base, k7.5, k30, k50, k100, L2, L4, L9, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| MobileNetV2-0.35-96 | FP32 | jpeg90_p95 | no | 1321 | 1498 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | FP32 | jpeg90_p95 | yes | none | none | base, k7.5, k30, k50, k100, L2, L4, L9, 1M, len27, tx-8, coded-k30, coded-k30-len27, 1M-k30 |
| MobileNetV2-0.35-96 | INT8 k=2 | jpeg75_mean | no | 822 | 899 | k7.5, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=2 | jpeg75_mean | yes | 822 | 899 | k7.5, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=2 | jpeg75_p95 | no | 584 | 810 | k7.5, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=2 | jpeg75_p95 | yes | 584 | 810 | k7.5, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=2 | jpeg90_mean | no | 440 | 758 | k7.5, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=2 | jpeg90_mean | yes | 440 | 758 | k7.5, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=2 | jpeg90_p95 | no | 96 | 634 | k7.5, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=2 | jpeg90_p95 | yes | 96 | 634 | k7.5, coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=3 | jpeg75_mean | no | 1197 | 1329 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=3 | jpeg75_mean | yes | 1197 | 1329 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=3 | jpeg75_p95 | no | 1078 | 1191 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=3 | jpeg75_p95 | yes | 1078 | 1191 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=3 | jpeg90_mean | no | 934 | 1120 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=3 | jpeg90_mean | yes | 934 | 1120 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=3 | jpeg90_p95 | no | 590 | 962 | coded-k30, coded-k30-len27 |
| MobileNetV2-0.35-96 | INT8 k=3 | jpeg90_p95 | yes | 590 | 962 | coded-k30, coded-k30-len27 |

## Wins against the headline baseline by sensitivity row

| Row | Wins |
|---|---|
| main | 0 |
| tc5_level | 0 |
| sv1_payload_form | 0 |
| eps_for_split | 0 |
| eps_against_split | 0 |
| int8_no_quant | 0 |
| byte_rule_per_channel | 0 |
| byte_rule_per_tensor | 0 |

## Break-even cycles per MAC of device-only with the radio off (t_edge 7.4 ms; C5 at the measured t_edge)

| State | C5, raw | C5, s0c_mean | KWS-DSCNN, raw | VWW-MobileNetV1-0.25, raw | VWW-MobileNetV1-0.25, jpeg75_mean | IC-ResNet8, raw | AD-FC-AE, raw | MobileNetV2-0.35-96, raw | MobileNetV2-0.35-96, jpeg75_mean | Hannun2019-ECG-ResNet34, raw |
|---|---|---|---|---|---|---|---|---|---|---|
| base | 1.22 | 1.15 | 2.49 | 4.99 | 1.20 | 0.30 | 25.70 | 3.13 | 0.75 | 0.13 |
| k7.5 | 2.29 | 2.22 | 4.59 | 5.80 | 1.91 | 0.47 | 46.77 | 3.64 | 1.20 | 0.26 |
| k30 | 0.69 | 0.61 | 1.45 | 4.86 | 0.81 | 0.22 | 15.18 | 3.05 | 0.51 | 0.07 |
| k50 | 0.47 | 0.39 | 1.00 | 4.59 | 0.64 | 0.18 | 10.76 | 2.88 | 0.40 | 0.04 |
| k100 | 0.35 | 0.28 | 0.76 | 4.50 | 0.57 | 0.16 | 8.37 | 2.82 | 0.36 | 0.03 |
| L2 | 0.54 | 0.47 | 1.13 | 4.85 | 0.70 | 0.19 | 12.13 | 3.05 | 0.44 | 0.05 |
| L4 | 0.41 | 0.34 | 0.91 | 4.79 | 0.62 | 0.17 | 9.76 | 3.01 | 0.39 | 0.03 |
| L9 | 0.32 | 0.24 | 0.71 | 5.16 | 0.57 | 0.16 | 7.93 | 3.24 | 0.36 | 0.02 |
| 1M | 1.49 | 1.38 | 3.06 | 7.66* | 1.56 | 0.40 | 31.86 | 4.80* | 0.98 | 0.16 |
| len27 | 1.38 | 1.20 | 2.90 | 11.73* | 1.76 | 0.46 | 30.67 | 7.36* | 1.10 | 0.14 |
| tx-8 | 1.22 | 1.14 | 2.50 | 5.14 | 1.17 | 0.30 | 25.85 | 3.22 | 0.74 | 0.13 |
| coded-k30 | 3.09 | 1.98 | 7.21 | 74.96* | 7.61* | 2.07* | 82.82 | 47.04* | 4.78* | 0.25 |
| coded-k30-len27 | 3.18 | 2.08 | 7.48 | 75.53* | 7.76* | 2.10* | 85.86 | 47.40* | 4.87* | 0.25 |
| 1M-k30 | 0.87 | 0.75 | 1.83 | 7.41* | 1.14 | 0.30 | 19.51 | 4.65* | 0.72 | 0.09 |

\* the head time exceeds the period at that value.

## Check on the C5 cycle at c_ref (eps = 0)

| Split | Frame (B) | Measured (uJ) | Model (uJ) | Error (%) | Version 2 error (%) | E_ctrl, not modelled (uJ) |
|---|---|---|---|---|---|---|
| 0 | 436 | 299.5 | 289.2 | -3.4 | -4.2 | 5.7 |
| 1 | 5956 | 1891.6 | 1850.0 | -2.2 | -2.7 | 6.3 |
| 2 | 3076 | 1705.9 | 1648.0 | -3.4 | -3.7 | 6.2 |
| 3 | 6084 | 3053.3 | 2980.0 | -2.4 | -2.1 | 6.3 |
| 4 | 3204 | 3284.7 | 3317.0 | +1.0 | +0.3 | 6.2 |
| 5 | 4772 | 4458.9 | 4555.3 | +2.2 | +1.5 | 6.4 |
| 6 | 2612 | 5133.7 | 5236.4 | +2.0 | +1.3 | 6.4 |
| 7 | 3460 | 6253.7 | 6278.9 | +0.4 | +0.0 | 6.2 |
| 8 | 1988 | 7059.4 | 6996.2 | -0.9 | -1.7 | 6.3 |
| 9 | 356 | 6738.1 | 6541.1 | -2.9 | -2.8 | 5.5 |
| 10 | 0 | 6545.7 | 6362.2 | -2.8 | -2.8 | 4.1 |

## Leave-one-out check of the ECHO interpolation

| State | Largest error (%) | At frame (B) | Error there (uJ) | Largest error (uJ) |
|---|---|---|---|---|
| base | 19.0 | 233 | +17.0 | 41.9 |
| k7.5 | 15.5 | 233 | +14.1 | 14.1 |
| k30 | 8.3 | 512 | -15.7 | 15.7 |
| k50 | 26.2 | 233 | +23.5 | 25.4 |
| k100 | 15.0 | 233 | +15.4 | 23.0 |
| L2 | 23.3 | 233 | +27.7 | 28.0 |
| L4 | 12.3 | 436 | +21.0 | 24.6 |
| L9 | 6.0 | 233 | -8.7 | 18.5 |
| 1M | 10.4 | 233 | +15.0 | 16.5 |
| len27 | 11.2 | 233 | +22.1 | 24.6 |
| tx-8 | 19.6 | 233 | +19.2 | 21.0 |
| coded-k30 | 8.1 | 233 | +77.6 | 98.7 |
| coded-k30-len27 | 7.1 | 233 | +75.1 | 130.5 |
| 1M-k30 | 15.9 | 233 | +20.7 | 20.7 |
