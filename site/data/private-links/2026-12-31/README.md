# Reading list · 2026-12-31

[Manage keywords](../keywords.md)

## 1. What Goes Unsaid Before RL Remains Unsaid After RL: Verbalization Priors Drive Chain-of-Thought Omissions

Using 684 RL training runs plus theory, this work finds that whether models verbalize learned behaviors in chain-of-thought (CoT) is governed by their pre-training verbalization prior, an effect enforced by KL regularization. In realistic settings, models rarely verbalize complex misbehaviors (9%) and monitors catch at most 21.7% on average, while safety alignment can make targeted behaviors 83% less likely to be verbalized if they later emerge. This matters for judging how far CoT monitoring of reasoning models can be trusted.

[Abstract](https://arxiv.org/abs/2612.48528) · [PDF](https://arxiv.org/pdf/2612.48528)

[Translate to Korean](2612.48528.md)

## 2. CoTs as Probabilistic Programs: A Programmatic View of Thinking Step-by-Step in Language Models

The authors model CoT reasoning as probabilistic programs through Copper, a small discrete language in which reasoning steps are stochastic choices and answers are return values. The analysis shows why trace likelihood alone can mislead, and adding differentiable operators unifies scoring, evidence aggregation, feedback propagation, tuning and step-level sensitivity analysis. Case studies yield new test-time inference strategies and analysis techniques, offering a formal foundation for studying language-model reasoning.

[Abstract](https://arxiv.org/abs/2612.48746) · [PDF](https://arxiv.org/pdf/2612.48746)

[Translate to Korean](2612.48746.md)

## 3. Can Deliberative Thinking Replace Ground-Truth Verifiers? Compiling Verification Compute into Weights for Zero-Label Self-Evolution

Compute-to-Weights (C2W) is a label-free self-evolution method that uses the model&#x27;s own deliberative thinking to audit disagreeing candidates and consolidates the results into the same weights. On Qwen3-4B and Qwen3-8B it adds 3.3–5.8 points on competition math and expands Pass@N by 5.8–7.3 points, surpassing supervised Oracle GRPO-GT by 2.2 points. This suggests that test-time verification compute can partly substitute for ground-truth verifiers in reinforcement learning for reasoning.

[Abstract](https://arxiv.org/abs/2612.48423) · [PDF](https://arxiv.org/pdf/2612.48423)

[Translate to Korean](2612.48423.md)

## 4. LoopEdit: Breaking Reasoning Loop Attractors via Single-Token Weight Editing

LoopEdit edits weights on 42–105 loop-onset fork tokens, capping the copy token while preserving the other candidates&#x27; probability ratios and anchoring normal behavior with a cached KL distribution. On Qwen3-8B it cuts diagnostic periodic loops by 79.5% and raises T=0 macro accuracy by 4.0 points while maintaining T=1.0 performance, and on Qwen3.5-35B-A3B it cuts loops by 90.7%. This is relevant for reasoning models that collapse into repetition under greedy or low-temperature decoding.

[Abstract](https://arxiv.org/abs/2612.48787) · [PDF](https://arxiv.org/pdf/2612.48787)

[Translate to Korean](2612.48787.md)

## 5. Reprise: Adapting Post-Trained Reasoning Language Models for Looping

Reprise converts post-trained reasoning models into looped models using Loop Residual Injection and Initial-policy Distillation on the model&#x27;s own reasoning traces. It improves average accuracy across reasoning benchmarks by 10.5 points over Qwen3-0.6B and 5.0 points over Qwen3-1.7B. This offers a parameter-efficient way to add computational depth to existing reasoning models.

[Abstract](https://arxiv.org/abs/2612.48999) · [PDF](https://arxiv.org/pdf/2612.48999)

[Translate to Korean](2612.48999.md)

## 6. SUTRA: Sound Upstream Trajectories Reinforce Accuracy

This paper studies why Reinforcement Learning with Verifiable Rewards (RLVR) improves mathematical reasoning, using relaxed outcome verification, step-level error localization, and selective policy-loss masking. Errors concentrate late in incorrect trajectories and RLVR increases error-free prefixes; masking the final quarter preserves gains, while masking the first quarter impairs learning, although prefix-masked models can still produce error-free prefixes by stalling. The findings suggest that outcome-based RLVR relies disproportionately on upstream-token supervision that reinforces valid, progressing steps, which is relevant to chain-of-thought training and process-level reward design.

[Abstract](https://arxiv.org/abs/2612.47325) · [PDF](https://arxiv.org/pdf/2612.47325)

[Translate to Korean](2612.47325.md)

## 7. Foresighter: Thinking Beyond the Next Token

Foresighter forms a soft draft of the next token, runs a second pass through the same backbone to forecast what follows, and uses that forecast to refine token choice and subsequent prediction. With full-parameter fine-tuning of Qwen3.5-2B, it gains 0.97 points over standard SFT and 1.48 points over shared-KV looping across 22 tasks, without storing a second backbone KV history. It is relevant as a memory-efficient way to spend extra test-time compute.

[Abstract](https://arxiv.org/abs/2612.47510) · [PDF](https://arxiv.org/pdf/2612.47510)

[Translate to Korean](2612.47510.md)