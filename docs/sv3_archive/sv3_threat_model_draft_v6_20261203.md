# Bản nháp threat model, bản 6 (Section III), gửi SV1 review

Ngày 03/12/2026. Người lập: SV3. Nhánh `dev/ml-sv3`.

**Trạng thái:** bản nháp, chờ SV1 đọc lại. Bản này thay bản 5 ([`sv3_threat_model_draft_v5_20261130.md`](sv3_threat_model_draft_v5_20261130.md), giữ nguyên); SV1 đã nhận bản 5 ngày 01/12. Bản này chỉ sửa hai chỗ để khớp protocol G5 v2 nháp 3 (`dev/device-sv1` `bb3dada`, §4 và §18), theo tin 03/12 của SV1 (`ml/provenance/m1-sv1-evidence-20261203/tra_loi_Ky_Anh_gop_y_G5_I3_va_bang_chi_phi_v2_20261203.txt`, SHA `064deca9…`, mục A1 và C6). Các thay đổi của bản 5 trở về trước ghi ở đầu các file đó.

Section III-C này chỉ dành cho bài tạp chí. Bài hội nghị ICISN 2027 không có phần riêng tư.

**Về số liệu:** như bản 5.
- Chỗ ghi `[DS1]` là số trên DS1: phần a, b, d (receipt `e3996a01…`) và phần c (receipt `2e571b70…`).
  - Phần a, b, d chỉ là số phát triển; số của bài lấy từ lượt DS2.
  - Phần c (nhánh R) chỉ có trên DS1 và vào bài như kết quả âm, theo quyết định ngày 28/11 của SV1.
- Chỗ ghi `[DS2]` là số của lượt DS2 riêng tư (tuần 14), chỉ gồm phần a, b, d.
- Chỗ ghi `[ΔΠ DS2−DS1 ở ρ0]` là hiệu Π(ρ0) giữa DS2 và DS1 cho từng s, khai trong plan của lượt DS2 riêng tư trước khi mở DS2, chỉ dùng trong mục Limitations.
- Thân bài vẫn chưa ghi số nào.

## Những gì đổi so với bản 5

| Mục | Bản 5 | Bản này | Theo |
|---|---|---|---|
| Công thức ràng buộc dữ liệu | Mẫu số $T$, chỉ số $t$ chạy trên mọi nhịp | Mẫu số $N_{\mathrm{srv}}$: số nhịp được phục vụ trong lượt chạy (xử lý tại chỗ hoặc gửi đi), đúng như protocol G5 v2 nháp 3 §4. Nhịp đến lúc thiết bị đã hết pin không được tính | Tin 03/12 mục A1 |
| Kênh thời gian | Không nhắc | Thêm điểm 3 "Timing" sau công thức và một dòng ở Limitations: ràng buộc chỉ đếm nội dung gửi đi, không che thời điểm. Edge biết thời điểm đến, tức khoảng RR, của các nhịp được gửi. Kẻ tấn công của nhóm không dùng RR, nên Π báo ra vẫn là cận trên | Tin 03/12 mục C6; protocol §18 |

---

## III. Threat Model and Privacy Evaluation

**System and assets.** A wearable device (nRF52840) classifies each heartbeat of a single-lead ECG with a 1D-CNN. For every beat the controller chooses an action: a split point and a BLE radio state.
- The standard full-offload action is S0c. The device reduces the normalized 360-sample beat to 46 bin averages, quantizes them to INT8 with one FP16 scale and Rice-codes the successive differences. On DS1 validation the payload is 36.4 B on average (9,523 beats; p95 41 B, max 44 B), body including the first value and the $k$ byte, plus the 2 B FP16 scale; the value for the evaluation set is `[DS2]`. The edge decodes the values, interpolates them back to 360 samples and runs the whole model.
- At an intermediate split $1\le s\le 9$ the device sends the INT8 activation $z_s$ with per-channel FP16 scales.
- At $s=10$ it classifies the beat locally and sends nothing to the edge.

The assets are (i) the clinical content of every beat that leaves the device and (ii) the identity of the patient behind the beats.

**Adversary.** We consider an honest-but-curious edge server (KV260). It runs the agreed protocol but keeps every tensor it receives, and it tries to reconstruct the ECG and to re-identify the patient. It observes exactly the transmitted payload. It knows:
- the architecture and all model weights, since it runs the tail;
- the quantization and the S0c codec;
- any protection mechanism together with its parameters, and it can draw fresh samples from the noise distribution at no cost;
- labelled auxiliary beats of the same patients.

Because the edge holds every operation after $s$, it can compute from $z_s$ the activation $z_{s'}$ of any deeper split $s'>s$ and the logits, and from an S0c payload the interpolated beat and everything after it. Our attacks exploit this explicitly.

Eavesdroppers on the radio link are handled by BLE LE Secure Connections (AES-CCM in nRF52840 hardware), which is enabled for every method, so privacy is defined against the edge only. Physical and side-channel access, data poisoning and an actively malicious edge are out of scope.

`[chờ SMP tuần 14–15]`

**What re-identification means here.** The edge already knows which device is sending, so learning "which device" is not the threat. The threat is linking a patient's beats to an identity known from another dataset or session, for instance a recording the adversary holds from elsewhere.

We measure this with closed-set re-identification of $N$ patients: the attacker is trained on the first part of each record and tested on the last part of the same record. Both parts come from one recording session, so identity is confounded with session features such as electrode placement and posture, and the task is easier than cross-session linking. MIT-BIH has one session per patient and cannot separate the two effects. The in-session advantage reported below is therefore an upper bound on the cross-session linking advantage.

**Attacks.**
- *Reconstruction.* A1 is a decoder trained with mean squared error to map the observed tensor back to the 360-sample beat. For S0c we report both the training-free edge interpolation and a trained refiner, whichever is better on attacker validation.
- *Re-identification of a single beat.* B is a classifier that predicts the patient from one observed beat, trained with three seeds. Per-beat log-probabilities are kept.
  - *B-naive* is trained on the tensors observed for the evaluated action.
  - *B-composite* uses the edge's ability to run the frozen layers. From the tensor observed at the source (for S0c, the interpolated beat) it computes the re-quantized tensor of a deeper split $s'$, including the FP32 logits at $s'=10$, and applies the attacker trained at $s'$.
  - *B-adaptive* applies to noise-based protection. It knows the mechanism and its parameters and is trained on noise drawn fresh in every epoch. Its composite form trains the deeper-split attacker on the same noisy pipeline, recomputed every epoch.
- *Re-identification from $k$ beats.* The edge sees many beats of the same patient. For $k$ beats we use three aggregators: a majority vote over the per-beat predictions, the sum of the per-beat log-probabilities, and the element-wise mean of the $k$ dequantized observed tensors fed to the attacker. The mean reduces independent per-beat noise by a factor $k$ in variance. Beats are taken either as consecutive blocks or as random draws within a patient.
- The privacy level of an action is set by the strongest of these attackers.

**Privacy metric.** Let $\mathrm{bacc}$ be the balanced accuracy of B on held-out beats, i.e. the mean per-patient recall. Balanced accuracy is used because beat counts differ between patients. We define

$$\mathrm{Adv}_B=\operatorname{clip}_{[0,1]}\frac{\mathrm{bacc}_B-1/N}{1-1/N},\qquad \Pi=1-\max_{B}\mathrm{Adv}_B,$$

where $\mathrm{Adv}_B$ is the mean over the three attacker seeds and the maximum runs over the attack variants available for the action.
- $\Pi=1$ means the strongest attacker does no better than chance; $\Pi=0$ means it re-identifies every beat.
- $\Pi_k$ is defined in the same way on blocks or draws of $k$ beats, with the maximum also taken over the three aggregators. We report $\Pi_k$ for $k\in\{2,5,10,20,50,100\}$ separately for consecutive blocks and for random draws, each with its own interval; at $k=1$ we report the per-beat $\Pi$ over all test beats. The decision value is $\Pi_{10}$, taken over the worse of the two ways of choosing beats.
- The threshold $\Pi_{\min}=0.5$ was fixed before any measurement; we also report a sweep $\Pi_{\min}\in\{0,0.1,\dots,0.9\}$.
- Reconstruction quality (NRMSE, Pearson correlation, R-peak error) is reported separately and is not folded into $\Pi$.
- At $s=10$ nothing leaves the device, so $\Pi(10)=1$ by construction. In particular, the per-beat class scores of a locally processed beat are not sent to the edge, since the scores alone re-identify the patient ($\Pi_{\text{logits}}=$ `[DS2]`). Delivery of diagnoses to the clinician is outside the edge's view and outside this work. The attack on the logits only bounds the privacy of actions that let the edge compute them.

**Reading $\Pi$ as a bound.** Every reported $\Pi$ is an upper bound on the true in-session privacy level, because a stronger attacker can only lower it. The two bounds point in opposite directions:
- with respect to attacker strength, measured $\Pi$ can only overstate in-session privacy;
- with respect to the session confound, in-session $\Pi$ understates cross-session privacy.

We therefore state our negative result for the in-session closed-set task. A conclusion of the form "no offloading action reaches $\Pi_{\min}$" is robust to attacker strength. It does not claim that cross-session linking would succeed equally well.

**Composite bound for one model.** When every split point shares one checkpoint, the edge that receives $z_s$ can reproduce $z_{s'}$ for every $s'>s$, up to the quantization error at $s$. Hence $\Pi(s)\lesssim\min_{s'\ge s}\Pi(s')$. In particular, sending the uncompressed beat (362 B) cannot be more private than sending any intermediate activation, up to quantization.

For S0c the same argument holds only up to the information removed by the reduction to 46 values, so we do not assume the bound. We measure it with the composite attack from the interpolated beat.

Without the composite attack, shallow splits would look more private only because a single-beat classifier on the raw signal is a weaker attacker. We report the composite-based $\Pi$. Measured values: `[DS1]`, `[DS2]`.

**Leakage budget used by the controller.** No offloading action hides identity `[DS2]`; a noise-based defense at the first splits was evaluated and did not qualify (Section VI). The data budget therefore does not keep $\Pi$ above $\Pi_{\min}$ for every beat. It is a long-term minimum on the fraction of beats that are processed entirely on the device:

$$\frac{1}{N_{\mathrm{srv}}}\sum_{n=1}^{N_{\mathrm{srv}}}\mathbb{1}\left[a_n\ \text{sends data}\right]\le 1-p,$$

where $N_{\mathrm{srv}}$ is the number of beats served in a run (processed on the device or offloaded), $a_n$ is the action for the $n$-th served beat and $p$ is the required local fraction. Three points define what it protects:

1. *Asset.* The constraint limits how much clinical content leaves the device, following data minimization for medical data. It is a count of offloaded beats, not a weighted sum: $\Pi$ and reconstruction quality are reported for each action but are not used as weights.
2. *Identity.* The constraint does not hide identity. A few beats suffice to re-identify a patient: $\Pi_k$ versus the number $k$ of beats the edge sees per patient, consecutive or scattered, is reported in `[DS1]`, `[DS2]`. Identity is protected only if a whole session stays on the device, or by a session-level policy, which is outside this work.
3. *Timing.* The constraint counts what is sent, not when. The edge sees the arrival time of every offloaded beat and therefore the RR intervals between offloaded beats, which carry rhythm information. This timing channel is not hidden.

Its energy and $N_{\mathrm{ok}}$ price as a function of $p$ are evaluated in Section VI.

**Protection mechanisms considered.**
- *NoPeek* (distance-correlation training, $\rho_1$) is reported as a result. It does not raise $\Pi$ at any evaluated split, so it is not part of the action set.
- *Additive noise* was evaluated and did not qualify. Route R adds per-channel Gaussian noise to $z_2$ before quantization, with standard deviation $\alpha\sigma_c$. The control C0c adds Gaussian noise to the 46 reduced values of S0c before quantization and Rice coding; it is the cheaper device-side alternative. The classifier is frozen.
  - For each configuration, $\alpha$ was set on DS1 validation to reach 99, 98, 97 and 95 % of the unprotected macro-F1, and the two configurations were compared at equal macro-F1.
  - The rule fixed before the run selects a configuration only if, at macro-F1 $\ge 0.95$ of the unprotected model, both the per-beat $\Pi$ and $\Pi_{10}$ reach $\Pi_{\min}$ against adaptive, composite and clean attackers, with $\Pi_{10}$ taken over all three aggregators and both ways of choosing beats.
  - No configuration qualified at any of the eight points: $\Pi$ stayed close to its value without noise `[DS1]`. No noisy action is therefore part of the action set. Because the outcome was negative, this evaluation was not repeated on DS2 (see Limitations).
  - Result: `[DS1 privacy-utility curves]`.
- *Encryption of the application payload* ($P_1$) does not change what the edge sees, so it has no effect on $\Pi$ against this adversary. It is not part of the action set.

**Evaluation protocol.**
- Identities are MIT-BIH DS2 patients, excluding record 202, which belongs to the same person as 201 in DS1 ($N=21$). None of them was seen in training. The noise-based defense is the exception: it was evaluated on the 22 DS1 patients only.
- In every record, beats whose R peak lies within 30 s of the record midpoint are discarded. Earlier beats train the attacker (the last 20 % of them for its validation), and later beats are used for testing.
- 95 % confidence intervals use a within-patient block bootstrap: 2000 resamples, blocks of 10 consecutive test beats, identity set fixed. For $k$-beat draws we report the 2.5 and 97.5 percentiles over the draws.
- DS2 is opened twice, each time once: a quality round for the classifier and a privacy round for the attacks. DS2 is never used to choose any parameter.
- Development runs on DS1 patients, who were seen during training, served only for development and as an early warning and are not reported as results. The one exception is the evaluation of the noise-based defense, which is reported on DS1 as a negative result.

**Limitations.**
- The cohort is small ($N=21$) and has one session per patient, so in-session and cross-session re-identification cannot be separated.
- Re-identification is easy on this task, which partly explains the low $\Pi$ of every offloading action.
- Sex and age inference is not evaluated.
- The INT8 logits produced by the edge accelerator are not attacked separately; the FP32 logits stand for them. Omitting a variant can only leave $\Pi$ higher, so the reported values remain upper bounds.
- The composite attack is defined only when all splits share one model.
- The data budget does not hide when beats are offloaded: the edge learns the RR intervals of the offloaded beats. Our attackers use only the transmitted tensors, not these intervals; an attacker that also used them could only be stronger, so the reported $\Pi$ remain upper bounds.
- The noise-based defense was evaluated on DS1 only. These 22 patients were seen when the classifier was trained, so the negative result is not confirmed on unseen patients. For the actions without noise, $\Pi$ on the unseen DS2 patients differs from $\Pi$ on DS1 by `[ΔΠ DS2−DS1 ở ρ0]`.
- Noise-based protection was evaluated with the classifier frozen, without noise-aware fine-tuning. Since no noisy configuration qualified, the stronger reconstruction attack planned for a selected configuration (a decoder with a discriminator that knows the noise) was not run.
- The adaptive attackers stop early on their validation split, so some saw fewer fresh noise draws than others. An attacker that saw fewer draws can only be weaker, so the reported $\Pi$ are upper bounds. With $\Pi$ far below $\Pi_{\min}$ `[DS1]`, the negative result does not depend on this.

---

## Ghi chú cho SV1 (không đưa vào bài)

- Số byte S0c trong "System and assets" viết đúng nguồn SV1 đưa ngày 27/11, khớp `results/week11/device/analysis/compression-20261120/codec_results.json` trên main (`s0_rice_46`: 36,44 B, p95 41 B). Số chính thức để `[DS2]`, lấy từ lượt DS2 chất lượng.
- Câu chuyển sang Section IV (Châu viết): "The controller enforces the constraint of Section III through a virtual queue." SV1 đã nhận câu này ngày 28/11 (mục 4). Section III không còn câu này.
- $N_{\mathrm{ok}}$ giữ đúng tên trong tin 27/11; định nghĩa nằm ở Section VI.
- Kết quả phần c trên DS1 (receipt `2e571b70…`, bảng H9 ở `docs/sv3_archive/sv3_m1_route_r_h9_decision_20261129.md`): không cấu hình R2 hay C0c nào đạt. SV1 đóng nhánh R ngày 28/11, nên câu mở đầu "Leakage budget" và mục "Protection mechanisms" giờ viết thành kết quả.
- Câu hạn chế "phần c chỉ có trên DS1": SV1 nhận câu đã soạn (tin 29/11 mục 3b). Vế `[ΔΠ DS2−DS1 ở ρ0]` lấy từ một bảng phụ: hiệu Π(ρ0) giữa DS2 và DS1 cho từng s, tính từ kết quả phần a, b, d có sẵn trên hai tập, không chạy gì thêm. Bảng này phải được khai trong plan của lượt DS2 riêng tư trước khi mở DS2, và chỉ dùng trong mục Limitations.
- Số Section: SV1 chốt Section VI ngày 29/11 (mục 3a). Khi có `main.tex`, mọi chỗ trỏ tới mục khác chuyển sang `\ref{}`.
- Câu LE Secure Connections chỉ đúng sau khi ghép đôi SMP chạy được và SV1 đo xong chi phí mã hóa (tuần 14–15). Nếu SMP không làm được, câu đổi thành: "Eavesdroppers on the radio link are out of scope: link-layer encryption is assumed, so privacy is defined against the edge only." Câu thứ hai của đoạn giữ nguyên.
- Đường cong Π_k (phần d, ρ0) chỉ để thảo luận, không phải luật quyết định. Bài dùng nó làm bằng chứng cho ý "không che danh tính". Bảng tách theo hai cách chọn nhịp ở `docs/sv3_archive/sv3_m1_attack_v3_ds1_results_v2_20261129.md`, mục 3.
- Bản 6 (03/12): công thức dùng $N_{\mathrm{srv}}$ như protocol G5 v2 nháp 3 §4; điểm 3 "Timing" và dòng Limitations tương ứng §18 của protocol ("Y chỉ đếm nội dung, không che kênh thời gian").
