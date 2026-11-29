| Cấu hình | Mục tiêu | α_t | macro-F1 | Π (CI95) | Kẻ tấn công mạnh nhất (Π) | Π_k10 | Kẻ tấn công mạnh nhất (Π_k10) | Π_k10 liên tiếp / rải rác | Dựng lại NRMSE / Pearson | Đạt trên DS1 |
|---|---|---|---|---|---|---|---|---|---|---|
| S2 + ρ2 (R2) | 99 % | 0,0705 | 0,5679 | 0,067 (0,061–0,072) | B_composite_adaptive s8 | 0,005 | clean rho0 attacker at s8; rải rác, đa số | 0,034 / 0,005 | 0,057 / 0,998 | Không |
| S2 + ρ2 (R2) | 98 % | 0,2190 | 0,5601 | 0,070 (0,064–0,076) | B_composite_adaptive s8 | 0,003 | B_composite_adaptive s9 (noisy-trained); rải rác, đa số | 0,035 / 0,003 | 0,098 / 0,995 | Không |
| S2 + ρ2 (R2) | 97 % | 0,3260 | 0,5575 | 0,072 (0,066–0,077) | B_composite_adaptive s8 | 0,006 | B_composite_adaptive s9 (noisy-trained); rải rác, đa số | 0,031 / 0,006 | 0,125 / 0,991 | Không |
| S2 + ρ2 (R2) | 95 % | 0,4114 | 0,5433 | 0,074 (0,068–0,080) | B_composite_adaptive s8 | 0,006 | B_composite_adaptive s9 (noisy-trained); rải rác, đa số | 0,033 / 0,006 | 0,143 / 0,989 | Không |
| S0c + nhiễu (C0c) | 99 % | 0,0353 | 0,5631 | 0,070 (0,065–0,076) | B_composite_adaptive s8 | 0,006 | B_composite_adaptive s8 (noisy-trained); rải rác, đa số | 0,034 / 0,006 | 0,191 / 0,980 | Không |
| S0c + nhiễu (C0c) | 98 % | 0,0628 | 0,5571 | 0,074 (0,068–0,081) | B_composite_adaptive s8 | 0,005 | B_composite_adaptive s8 (noisy-trained); rải rác, đa số | 0,036 / 0,005 | 0,207 / 0,976 | Không |
| S0c + nhiễu (C0c) | 97 % | 0,0775 | 0,5512 | 0,078 (0,072–0,085) | B_composite_adaptive s8 | 0,005 | B_composite_adaptive s8 (noisy-trained); rải rác, đa số | 0,036 / 0,005 | 0,217 / 0,974 | Không |
| S0c + nhiễu (C0c) | 95 % | 0,0912 | 0,5420 | 0,075 (0,069–0,081) | B_composite_adaptive s8 | 0,004 | B_composite_adaptive s8 (noisy-trained); rải rác, đa số | 0,037 / 0,004 | 0,226 / 0,972 | Không |

Mốc macro-F1 0,5398; Π_min = 0,5. Không nhiễu (phần b, ρ0): Π(s2) = 0,068, Π(S0c) = 0,075.

| Kết quả tại macro-F1 ≥ 0,5398 (bảng quyết định, Hướng xử lý ASI bản 3 mục 2) | Đúng trên DS1 |
|---|---|
| Chỉ S2 + ρ2 đạt Π ≥ 0,5 theo nhịp và khi gộp 10 nhịp | Không |
| S0c + nhiễu đạt cùng hai điều kiện | Không |
| Không cấu hình nào đạt | Có |
