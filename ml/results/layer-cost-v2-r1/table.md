| Model | Splits | Total MACs | Weights (B, INT8) | Input sent (B) | Smallest inner tensor (B) | Device-only fits 256 KB RAM / 1 MB flash (FP32) | Headline baseline | Winning splits vs raw | Winning splits vs headline | Of those, head fits 256 KB (FP32 / INT8) |
|---|---|---|---|---|---|---|---|---|---|---|
| C5 | 11 | 5,258,016 | 109,653 | 362 | 96 | yes / yes | s0c_mean | none | none | none / none |
| MLPerfTiny-KWS-DSCNN | 12 | 2,656,768 | 22,604 | 492 | 66 | yes / yes | raw | none | none | none / none |
| MLPerfTiny-VWW-MobileNetV1-0.25 | 30 | 7,489,664 | 210,850 | 27,654 | 258 | yes / yes | jpeg75_mean | 1, 2, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18 | none | none / none |
| MLPerfTiny-IC-ResNet8 | 7 | 32,562,192 | 203,746 | 3,078 | 106 | no / yes | raw | none | none | none / none |
| MLPerfTiny-AD-FC-AE | 11 | 264,192 | 265,864 | 642 | 10 | yes / no | raw | 1 | 1 | 1 / 1 |
| MobileNetV2-0.35-96 | 22 | 11,934,128 | 1,670,088 | 27,654 | 616 | no / no | jpeg75_mean | 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 20 | none | none / none |
| Hannun2019-ECG-ResNet34 | 19 | 1,595,618,560 | 10,464,300 | 5,890 | 6,400 | no / no | raw | none | none | none / none |

| Model | Baseline | Payload (B) | Winning splits | Winning combinations | Of those, extrapolated above 5,824 B | Splits that win only with extrapolation |
|---|---|---|---|---|---|---|
| C5 | raw | 362 | 0 | 0 | 0 | 0 |
| C5 | s0c_mean | 38 | 0 | 0 | 0 | 0 |
| C5 | s0c_p95 | 43 | 0 | 0 | 0 | 0 |
| MLPerfTiny-VWW-MobileNetV1-0.25 | raw | 27,654 | 16 | 56 | 56 | 16 |
| MLPerfTiny-VWW-MobileNetV1-0.25 | png_mean | 18,602 | 11 | 30 | 30 | 11 |
| MLPerfTiny-VWW-MobileNetV1-0.25 | png_p95 | 23,439 | 12 | 40 | 40 | 12 |
| MLPerfTiny-VWW-MobileNetV1-0.25 | jpeg75_mean | 2,547 | 0 | 0 | 0 | 0 |
| MLPerfTiny-VWW-MobileNetV1-0.25 | jpeg75_p95 | 3,443 | 0 | 0 | 0 | 0 |
| MLPerfTiny-VWW-MobileNetV1-0.25 | jpeg90_mean | 3,985 | 0 | 0 | 0 | 0 |
| MLPerfTiny-VWW-MobileNetV1-0.25 | jpeg90_p95 | 5,284 | 0 | 0 | 0 | 0 |
| MLPerfTiny-AD-FC-AE | raw | 642 | 1 | 2 | 0 | 0 |
| MobileNetV2-0.35-96 | raw | 27,654 | 18 | 84 | 84 | 18 |
| MobileNetV2-0.35-96 | png_mean | 18,602 | 16 | 54 | 54 | 16 |
| MobileNetV2-0.35-96 | png_p95 | 23,439 | 16 | 70 | 70 | 16 |
| MobileNetV2-0.35-96 | jpeg75_mean | 2,547 | 0 | 0 | 0 | 0 |
| MobileNetV2-0.35-96 | jpeg75_p95 | 3,443 | 0 | 0 | 0 | 0 |
| MobileNetV2-0.35-96 | jpeg90_mean | 3,985 | 0 | 0 | 0 | 0 |
| MobileNetV2-0.35-96 | jpeg90_p95 | 5,284 | 0 | 0 | 0 | 0 |

| C5 split | Bytes | Measured E_cycle (uJ) | Projected (uJ) | Error (%) | Leave-one-out projected (uJ) | Leave-one-out error (%) |
|---|---|---|---|---|---|---|
| 0 | 362 | 299.5 | 286.9 | -4.2 | 351.5 | +17.4 |
| 1 | 5792 | 1891.6 | 1840.2 | -2.7 | 1879.6 | -0.6 |
| 2 | 2912 | 1705.9 | 1642.8 | -3.7 | 1636.2 | -4.1 |
| 3 | 5824 | 3053.3 | 2987.9 | -2.1 | 2948.5 | -3.4 |
| 4 | 2944 | 3284.7 | 3295.2 | +0.3 | 3317.2 | +1.0 |
| 5 | 4416 | 4458.9 | 4525.7 | +1.5 | 4532.4 | +1.6 |
| 6 | 2256 | 5133.7 | 5201.3 | +1.3 | 5195.3 | +1.2 |
| 7 | 3008 | 6253.7 | 6255.3 | +0.0 | 6205.0 | -0.8 |
| 8 | 1536 | 7059.4 | 6937.9 | -1.7 | 6891.9 | -2.4 |
| 9 | 96 | 6738.1 | 6548.5 | -2.8 | 6548.4 | -2.8 |
| 10 | 0 | 6545.7 | 6362.2 | -2.8 | 6362.2 | -2.8 |
