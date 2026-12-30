# Reading list · 2026-12-30

[Manage keywords](../keywords.md)

## 1. InStep: Inline Non-intrusive Step Token for Error Prediction

InStep is a lightweight probe (0.31M trained parameters) that adds two trained tokens per step so a frozen LLM can judge each reasoning step as soon as it is written. On the ReProbe benchmark it averages 0.652 PR-AUC versus 0.604 for ReProbe and, at test time, selects answers as well as the strongest 7B PRM in a fraction of the time, making it directly relevant to efficient process reward modeling.

[Abstract](https://arxiv.org/abs/2612.46940) · [PDF](https://arxiv.org/pdf/2612.46940)

[Translate to Korean](2612.46940.md)

## 2. Token-Efficient Reasoning in Large Language Models: Understanding, Methods, and Evaluation

This survey reviews single-trajectory methods that maintain or improve reasoning accuracy with fewer output tokens, covering causes of inefficiency and both explicit and implicit (latent) reasoning approaches. It also summarizes metrics, reported accuracy–length trade-offs, multimodal extensions, and open evaluation problems, offering a map of efficient chain-of-thought research.

[Abstract](https://arxiv.org/abs/2612.46268) · [PDF](https://arxiv.org/pdf/2612.46268)

[Translate to Korean](2612.46268.md)

## 3. Understanding and Predicting Majority Voting Scaling Dynamics: A Probabilistic Perspective

The authors study majority voting across models, prompts, sampling settings, and benchmarks, and explain through a probabilistic framework why the best configuration can change with sample budget and why accuracy can be non-monotonic. Their DirIP method forecasts large-scale voting performance from a small pilot run, reducing mean absolute error from 0.713 to 0.390 percentage points versus the strongest baseline, which is useful for planning test-time compute.

[Abstract](https://arxiv.org/abs/2612.46804) · [PDF](https://arxiv.org/pdf/2612.46804)

[Translate to Korean](2612.46804.md)

## 4. Statistical Mechanics of Guided Reasoning

This work shows that in autoregressive and diffusion language models, success rate can sharply rise, drop, and then gradually recover as a correct hint lengthens, and explains this with a teacher–student Hopfield spin-glass model solved by the replica method. The theory also suggests post-training on questions with repeated identical wrong answers, an advantage that carried over to related new problems in all three tested models, linking statistical physics to LLM reasoning.

[Abstract](https://arxiv.org/abs/2612.45656) · [PDF](https://arxiv.org/pdf/2612.45656)

[Translate to Korean](2612.45656.md)

## 5. What Models Leave Behind: Building Richer CoT Traces from Answers and Actions

RECAST obtains structured, verifiable process supervision from black-box language models through Socratic planning elicitation and evidence-grounded execution reconstruction. It reports 98.86% accuracy in execution fact recovery, 19.32 percentage points above direct retelling, with potential use in reasoning distillation and transfer of agentic capabilities.

[Abstract](https://arxiv.org/abs/2612.46337) · [PDF](https://arxiv.org/pdf/2612.46337)

[Translate to Korean](2612.46337.md)

## 6. When Faster Tokens Slow Down Reasoning: Exact-Decode Early Stopping Beyond Per-Token Approximation

The authors derive a formula linking step-level approximation errors to chain length and accuracy, showing that sparse attention or quantization can lengthen reasoning enough to erase per-token speedups. Their ContraStop method keeps intermediate decoding exact, tests stopping decisions against a competing answer, and reinvests freed KV memory into larger batches, sharply cutting tokens and truncations while preserving accuracy across five benchmarks and four models.

[Abstract](https://arxiv.org/abs/2612.46492) · [PDF](https://arxiv.org/pdf/2612.46492)

[Translate to Korean](2612.46492.md)

## 7. Reflection-Conditioned Teacher-Student Test-Time Reinforcement Learning

RCTS adapts LLMs at test time without labels by using reflection-conditioned teacher rollouts from the same policy to softly score query-only student answers, then applying KL-anchored GRPO only to the tokens that diverge most from the teacher distribution. It consistently improves on frozen models in math reasoning and knowledge-intensive QA and is competitive with label-free baselines, which is relevant to reliable test-time reasoning adaptation.

[Abstract](https://arxiv.org/abs/2612.46050) · [PDF](https://arxiv.org/pdf/2612.46050)

[Translate to Korean](2612.46050.md)

## 8. Does Looping Really Reduce Chain-of-Thought Length in Reasoning LLMs?

Across six open-weight models under identical long-CoT supervised fine-tuning, the study compares weight-tied looped Transformers with untied counterparts to isolate the effect of parameter reuse. With per-token compute matched, reuse alone gave no accuracy gain or CoT reduction; the benefits came from compute scaling, so looping mainly serves as a memory-efficient way to add test-time computation.

[Abstract](https://arxiv.org/abs/2612.45939) · [PDF](https://arxiv.org/pdf/2612.45939)

[Translate to Korean](2612.45939.md)

## 9. Thermally robust and fragile surface states in the magnetic Weyl semimetal Co3Sn2S2

Using angle-resolved photoemission spectroscopy (ARPES) compared with density functional theory (DFT), the authors study termination-dependent surface states near the K points of the magnetic Weyl semimetal Co₃Sn₂S₂, identifying three states (SS1–SS3) that resemble those predicted for the S, Sn and Co terminations. SS2 is more robust than SS3 against changes caused by thermal cycling and doping, possibly because the Sn- and Co-terminated surfaces have different surface potentials. The results bear on Fermi-arc stability across surface terminations and are relevant to ARPES studies of topological quantum materials.

[Abstract](https://arxiv.org/abs/2612.46342) · [PDF](https://arxiv.org/pdf/2612.46342)

[Translate to Korean](2612.46342.md)