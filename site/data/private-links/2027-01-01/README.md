# Reading list · 2027-01-01

[Manage keywords](../keywords.md)

## 1. BB-GRPO: An Uncentered Brevity Bonus for Chain-of-Thought Compression

BB-GRPO adds a non-centered, non-negative brevity bonus to correct traces, scaled by how much shorter each is than the longest correct trace in its group, and computes both bonus and policy loss on reasoning tokens only. With Qwen3.5-4B and LoRA under an 8,192-token budget, two runs raised MATH-500 accuracy from 50.0% to 91.6–93.2% and cut median reasoning length from 7,475 to 508–534 tokens, offering a way to compress chain-of-thought without the late-training degradation seen in some baselines.

[Abstract](https://arxiv.org/abs/2612.50540) · [PDF](https://arxiv.org/pdf/2612.50540)

[Translate to Korean](2612.50540.md)

## 2. On the fate of the anomalous edge modes in cavity quantum materials with many fermions

The authors study whether the anomalous zone-boundary edge states of Floquet topological systems survive in the quantum cavity analogue, using two one-dimensional models and extending the gap-closing argument to graphene in a chiral cavity. The correspondence holds for a single particle, but with many fermions Pauli blocking and the cavity vacuum cut-off close the topological polariton gap, hiding the edge states from linear transport, although the cavity boson spectral function still reveals them in finite 1D samples. This marks an important limit on treating cavity engineering as the quantum counterpart of Floquet engineering.

[Abstract](https://arxiv.org/abs/2612.50585) · [PDF](https://arxiv.org/pdf/2612.50585)

[Translate to Korean](2612.50585.md)

## 3. Supervise What You Certify: Stop-Harm Prediction for Early Stopping in Reasoning Models

StopHarm trains a lightweight predictor from paired early-stopping and full-reasoning outcomes to directly predict &quot;stop harm&quot; (stopping gives a wrong answer where full reasoning would be correct), then applies a certified threshold that bounds the accuracy drop by α with confidence 1−δ under i.i.d. sampling. Across three reasoning models and five benchmarks, it cut generated tokens by 25.4–38.3% with average accuracy drops of 0.27–0.73 points and 1.71–1.77× single-request speedups.

[Abstract](https://arxiv.org/abs/2612.50663) · [PDF](https://arxiv.org/pdf/2612.50663)

[Translate to Korean](2612.50663.md)

## 4. PAREX: Gold-Free Answer-Preserving Early Exit for Reasoning Models

PAREX is a gold-label-free early-exit framework that keeps base-model weights frozen and trains a compact trajectory predictor online to estimate disagreement with the endpoint answer, using completed traces, proxy labels and a log-threshold controller. Across diverse reasoning models and benchmarks, it substantially reduced serving computation while keeping strong accuracy, low endpoint disagreement and tighter cross-workload stability than fixed-cutoff baselines.

[Abstract](https://arxiv.org/abs/2612.50363) · [PDF](https://arxiv.org/pdf/2612.50363)

[Translate to Korean](2612.50363.md)

## 5. Backstop First: Empirical Failure Modes of Reasoning-DoS Defenses and the Role of Deterministic Caps

This study evaluates defenses against Reasoning Denial-of-Service attacks on three open-weight reasoning models and proposes applying a deterministic thinking cap with a reserved answer budget first, adding heuristic monitors inside it only for efficiency. Standalone monitors still allowed severe budget exhaustion, whereas capping eliminated full-budget exhaustion by construction and cut zero-probe static-batch latency by up to 2.13×, at the cost of some accuracy on attacked hard prompts.

[Abstract](https://arxiv.org/abs/2612.50211) · [PDF](https://arxiv.org/pdf/2612.50211)

[Translate to Korean](2612.50211.md)

## 6. Quantifying Prompt-Induced Structural Uncertainty in LLM Reasoning with Markov Models: A Case Study in Clinical Depression Detection

The authors describe generated rationale traces as Markov transitions between semantic categories to measure prompt-induced structural variability, comparing Direct Instruction, Structured Reasoning and Chain-of-Thought on the DAIC-WOZ clinical interview dataset. Direct Instruction gave shorter, more concentrated trajectories and Chain-of-Thought longer, more diverse ones, providing an auditing tool that does not by itself establish faithfulness, reliability or clinical validity.

[Abstract](https://arxiv.org/abs/2612.49431) · [PDF](https://arxiv.org/pdf/2612.49431)

[Translate to Korean](2612.49431.md)

## 7. Forecasting Short-Budget Reasoning Accuracy: Grid Artifacts, Extrapolation Limits, and Readout Sensitivity

Using 48,000 thinking outputs from two Qwen checkpoints, this study tests how well curves fitted to short token budgets forecast accuracy at longer ones, finding that sigmoids beat flat tails on MATH and logit fits have the lowest mean error on GSM8K. Measured accuracy also depends strongly on readout: forcing an answer at a 4096 cap adds 33.5–65.0 points, and changing sandbox self-test handling on MBPP reverses the sign of a budget gain, which matters for test-time compute evaluation.

[Abstract](https://arxiv.org/abs/2612.50924) · [PDF](https://arxiv.org/pdf/2612.50924)

[Translate to Korean](2612.50924.md)

## 8. Scaffolding Compression, Not Latent Composition: Controlled GRPO Token Squeezing on a Variable-Loop Transformer

Using controlled length-penalized GRPO on a 26.4B variable-loop MoE transformer with directed pointer-chasing tasks, the study finds that the squeezed 3-loop model uses 30–37% fewer tokens than the squeezed 1-loop model while keeping 95.8–100% accuracy under a 320-token cap. Transcripts and linear probes indicate that the extra loops compress verbal scaffolding (~5 vs. ~9 tokens/hop) rather than composing hops latently, and wall-clock latency remains worse than the 1-loop model (6.73 s vs. 4.35 s). This is relevant to test-time compute design, showing that shorter chain-of-thought does not by itself imply that reasoning has moved into hidden computation.

[Abstract](https://arxiv.org/abs/2612.51096) · [PDF](https://arxiv.org/pdf/2612.51096)

[Translate to Korean](2612.51096.md)