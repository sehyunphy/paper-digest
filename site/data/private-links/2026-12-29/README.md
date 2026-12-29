# Reading list · 2026-12-29

[Manage keywords](../keywords.md)

## 1. When Confidence Short-Circuits Exploration: Breaking the Homogenization Trap with Tree Search in Adaptive LLM Test-Time Scaling

CoRe-Search is a training-free tree-search framework that uses a less collapsed reference LLM (parallel prefill or black-box probe) to trigger exploration, forks short opening pivots beside the original policy, and protects new branches from early pruning. It addresses the “homogenization trap,” in which a wrong but dominant strategy looks as confident as a deterministic step, and improves accuracy over single-policy gates and uniform expansion while saving tokens and API calls relative to unselective forking and exhaustive search. This is relevant to adaptive test-time compute, although gains from stronger-model prefixes for weaker solvers are bounded.

[Abstract](https://arxiv.org/abs/2612.44885) · [PDF](https://arxiv.org/pdf/2612.44885)

[Translate to Korean](2612.44885.md)

## 2. Polaritonic Many-Body Scars in an Interacting Fermion Lattice

The authors identify exact polaritonic many-body scars in an interacting 2D fermion lattice coupled to a single cavity mode, where band dispersions aligned by a cavity-momentum shift cause destructive interference that cancels doublon–holon creation and embeds an exact Tavis–Cummings sector in a chaotic spectrum. Photon injection into the filled valence band selectively excites this sector and produces coherent revivals, and the subspace remains closed under coherent driving and cavity loss at exact matching, with strong on-site repulsion limiting leakage under band-mass mismatch. Resonant pumping selects nonthermal dark and bright steady states with suppressed charge-current fluctuations, and switching off the drive releases stored dark-state excitations as a delayed flash, which is relevant to cavity control of coherence in correlated materials.

[Abstract](https://arxiv.org/abs/2612.42009) · [PDF](https://arxiv.org/pdf/2612.42009)

[Translate to Korean](2612.42009.md)

## 3. Understanding Unfaithful CoT through the Think-Say Gap

Counterfactual analysis reveals a “think-say gap” between a model’s internal answer preferences and the support given by its chain-of-thought. A detector based on this gap achieves a mean F1 of 0.836 versus 0.780 for the best LLM judge, and reinforcement learning for think-say agreement cuts undisclosed hint-following on Qwen3-14B from 24.8% to 13.4%. This is relevant to monitoring and training for faithful reasoning.

[Abstract](https://arxiv.org/abs/2612.42162) · [PDF](https://arxiv.org/pdf/2612.42162)

[Translate to Korean](2612.42162.md)

## 4. CAPS: Taming Failure Tails in RLVR Without Rewarding Surrender

CAPS is a bounded, zero-sum length-shaping operator for RL with verifiable rewards that uses a capped minimum-KL projection, letting target probability leave failed rollouts but never move into them, together with a scale-invariant budget controller. On six math benchmarks with 1.5B and 7B R1-distilled models, it cuts tokens by 53% and reaches 58.2% accuracy at 1.5B while matching the 7B base at 68.5%. It offers a way to shorten long failed reasoning without rewarding surrender, with under 0.1% advantage-computation overhead.

[Abstract](https://arxiv.org/abs/2612.43236) · [PDF](https://arxiv.org/pdf/2612.43236)

[Translate to Korean](2612.43236.md)

## 5. HAREES: Harness Optimization for On-Device Reasoning Models

HAREES treats latency as a shared budget for a frozen small reasoning model and uses classifiers on hidden states to decide such things as whether and how long to think. It matches full-thinking accuracy 2.8 times faster on average, compared with at most 1.4 times for the evaluated prior methods, and is 6–8 points more accurate than them at equal mean latency. This is relevant to efficient test-time reasoning on consumer hardware.

[Abstract](https://arxiv.org/abs/2612.45020) · [PDF](https://arxiv.org/pdf/2612.45020)

[Translate to Korean](2612.45020.md)

## 6. Showing the Reasoning Hinders Correction: What a Language Model Should See When It Retries

The study varies what open-weight models see when retrying math, multiple-choice and logic problems after a verifier rejects an answer. Reasoning models fix 27% of wrong attempts when shown only the final response and verdict, but 8% when prior reasoning is added, although that reasoning helps preserve correct answers that were wrongly rejected. Because most rejections by the tested verifiers are right, the authors recommend leaving reasoning out of retry prompts.

[Abstract](https://arxiv.org/abs/2612.44839) · [PDF](https://arxiv.org/pdf/2612.44839)

[Translate to Korean](2612.44839.md)

## 7. Adaptive Diversity-Based Allocation for Reasoning

This work allocates reasoning paths across prompts in proportion to reasoning diversity, using multi-armed-bandit ideas and Neyman allocation on reasoning embeddings to estimate and optimize it adaptively. Across 10 reasoning problems and two LLMs, it gives more paths to prompts requiring more diverse reasoning, as measured by common diversity metrics. It is relevant to multi-chain test-time compute allocation; the abstract reports no accuracy gains.

[Abstract](https://arxiv.org/abs/2612.43063) · [PDF](https://arxiv.org/pdf/2612.43063)

[Translate to Korean](2612.43063.md)

## 8. Same Math, Different Paths? How Training Data Shapes Reasoning

This work studies how the domain source of supervised fine-tuning (SFT) data affects later RL gains in a target math domain, using two-stage SFT and GRPO experiments on field-atomic datasets and analyzing reasoning traces with ThinkARM&#x27;s eight behavior categories. Cross-domain SFT can outperform domain-aligned SFT after GRPO, and the reasoning transitions linked to correct answers vary with domain capability and training composition. This suggests reasoning behaviors can guide data selection at different post-training stages, which is relevant to understanding how LLM chain-of-thought reasoning is shaped.

[Abstract](https://arxiv.org/abs/2612.41943) · [PDF](https://arxiv.org/pdf/2612.41943)

[Translate to Korean](2612.41943.md)