POST HOC rule r4, printed next to the main rule r3. Projection with bands, not a measurement.

r4: device-only is the cheapest form of the whole network that fits 1 MB flash and 256 KB RAM; without one there is no such comparator. The head must fit too. A split wins by more than the interpolation error of the state.

## Which whole networks fit

| Model | INT8 weights (B) | FP32 | INT8, parameters copied to RAM | INT8, parameters in flash | Device-only comparator |
|---|---|---|---|---|---|
| C5 | 109,653 | yes | yes | yes | yes |
| MLPerfTiny-KWS-DSCNN | 22,604 | yes | yes | yes | yes |
| MLPerfTiny-VWW-MobileNetV1-0.25 | 210,850 | yes | yes | yes | yes |
| MLPerfTiny-IC-ResNet8 | 203,746 | no | yes | yes | yes |
| MLPerfTiny-AD-FC-AE | 265,864 | no | yes | yes | yes |
| MobileNetV2-0.35-96 | 1,670,088 | no | no | no | no |
| Hannun2019-ECG-ResNet34 | 10,464,300 | no | no | no | no |

## Combinations that win against the headline baseline: r3 / r4 (r4 within the interpolation error)

| Model | Baseline | INT8 measured | INT8 flash-low | INT8 flash-high | INT8 k=2 | INT8 k=3 |
|---|---|---|---|---|---|---|
| C5 | s0c_mean | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) |
| MLPerfTiny-KWS-DSCNN | raw | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) |
| MLPerfTiny-VWW-MobileNetV1-0.25 | jpeg75_mean | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) |
| MLPerfTiny-IC-ResNet8 | raw | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) |
| MLPerfTiny-AD-FC-AE | raw | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) |
| MobileNetV2-0.35-96 | jpeg75_mean | 0 / 16 (12) | 0 / 2 (14) | 0 / 0 (16) | 0 / 32 (8) | 0 / 16 (4) |
| Hannun2019-ECG-ResNet34 | raw | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) | 0 / 0 (0) |

Combinations are states x heads (FP32 and INT8) x t_edge values x splits. The FP32 rows are repeated in every column, because the comparator can be the INT8 form. With the parameters in flash a win counts only at both measured values: 0 combinations.

## Best split per state where a split is cheaper under r4

| INT8 setting | Model | Head | State | Split | Split (uJ) | Baseline (uJ) | Cheaper by (%) | Interpolation error (%) | Label |
|---|---|---|---|---|---|---|---|---|---|
| flash-high | MobileNetV2-0.35-96 | INT8 | coded-k30 | s8 (block7) | 11024 | 11845 | 6.9 | 8.1 | within_interpolation_error |
| flash-high | MobileNetV2-0.35-96 | INT8 | coded-k30-len27 | s8 (block7) | 11226 | 12077 | 7.0 | 7.1 | within_interpolation_error |
| flash-low | MobileNetV2-0.35-96 | INT8 | coded-k30 | s8 (block7) | 10934 | 11845 | 7.7 | 8.1 | within_interpolation_error |
| flash-low | MobileNetV2-0.35-96 | INT8 | coded-k30-len27 | s8 (block7) | 11137 | 12077 | 7.8 | 7.1 | win |
| k=2 | MobileNetV2-0.35-96 | INT8 | coded-k30 | s8 (block7) | 8865 | 11845 | 25.2 | 8.1 | win |
| k=2 | MobileNetV2-0.35-96 | INT8 | coded-k30-len27 | s8 (block7) | 9067 | 12077 | 24.9 | 7.1 | win |
| k=3 | MobileNetV2-0.35-96 | INT8 | coded-k30 | s8 (block7) | 10225 | 11845 | 13.7 | 8.1 | win |
| k=3 | MobileNetV2-0.35-96 | INT8 | coded-k30-len27 | s8 (block7) | 10428 | 12077 | 13.7 | 7.1 | win |
| measured | MobileNetV2-0.35-96 | INT8 | coded-k30 | s8 (block7) | 9933 | 11845 | 16.1 | 8.1 | win |
| measured | MobileNetV2-0.35-96 | INT8 | coded-k30-len27 | s8 (block7) | 10135 | 12077 | 16.1 | 7.1 | win |

## Cycles per MAC below which the best INT8 split of a network that does not fit is cheaper, and wins

| Model | State | t_edge (ms) | Cheaper below | Split | Wins below | Split |
|---|---|---|---|---|---|---|
| MobileNetV2-0.35-96 | coded-k30 | 7.4 | 4.19 | 8 | 3.49 | 8 |
| MobileNetV2-0.35-96 | coded-k30 | 99.5 | 4.19 | 8 | 3.49 | 8 |
| MobileNetV2-0.35-96 | coded-k30-len27 | 7.4 | 4.21 | 8 | 3.59 | 8 |
| MobileNetV2-0.35-96 | coded-k30-len27 | 99.5 | 4.21 | 8 | 3.58 | 8 |

Measured on the C5 convolutions: 2.78 with the parameters in RAM, 3.52 and 3.59 in flash. Models and states not listed: cheaper only below 1 cycle per MAC, or never.

## Break-even JPEG encoding cost under r4, INT8 setting "measured" (cycles per pixel, smallest over the t_edge band; negative: cheaper at cost 0)

| State | MLPerfTiny-VWW-MobileNetV1-0.25, FP32 | MLPerfTiny-VWW-MobileNetV1-0.25, INT8 | MobileNetV2-0.35-96, FP32 | MobileNetV2-0.35-96, INT8 |
|---|---|---|---|---|
| base | none | 916 (s8) | none | 1152 (s3) |
| k7.5 | none | none | none | 1127 (s3) |
| k30 | 1379 (s4) | 953 (s8) | none | 1187 (s3) |
| k50 | 1380 (s4) | 954 (s8) | none | 1188 (s3) |
| k100 | 1390 (s4) | 958 (s8) | none | 1192 (s3) |
| L2 | 1401 (s8) | 967 (s8) | none | 1200 (s3) |
| L4 | 1408 (s8) | 974 (s8) | none | 1206 (s3) |
| L9 | 1444 (s8) | 1009 (s12) | none | 1239 (s3) |
| 1M | none | none | none | 1233 (s5) |
| len27 | none | none | none | 1221 (s5) |
| tx-8 | none | 927 (s8) | none | 1163 (s3) |
| coded-k30 | none | none | none | -844 (s8) |
| coded-k30-len27 | none | none | none | -857 (s8) |
| 1M-k30 | none | 1017 (s12) | none | 1234 (s5) |

## Not measured, and limits

- Cycles per MAC are measured on the 1 x 5 convolutions of C5 only. MobileNetV2 is mostly 1 x 1 and depthwise convolutions, which may cost a different amount per MAC.
- The energy per cycle of an INT8 head.
- Accuracy on decoded JPEG images, and accuracy of an INT8 head of MobileNetV2.
- The flash limit is the whole 1 MB and the RAM limit the whole 256 KB: the radio stack and the application are not subtracted. Subtracting them can only remove forms that fit.
- MobileNetV2 does not fit because of its 1,000-class layer (1.28 MB of 1.67 MB); a version with few classes could fit.
- Device-only forms that need more time than the period stay comparators, as in r3, and are flagged.
