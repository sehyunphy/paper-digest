# Reading list · 2026-12-26

[Manage keywords](../keywords.md)

## 1. Did That Step Matter? Placebo-Controlled Discovery of Pivotal Steps in Language Model Reasoning

Placebo identifies pivotal reasoning steps for selective test-time search by comparing answers from original and alternative steps with an unbiased kernel discrepancy, placebo relabeling for exact p-values, and Benjamini–Hochberg selection. With Qwen2.5-7B on four benchmarks it reaches 79.9% average accuracy versus 79.0% for plug-in scores, with 7% fewer tokens and fewer false positives. It offers a statistically grounded way to allocate test-time compute in LLM reasoning.

[Abstract](https://arxiv.org/abs/2612.38375) · [PDF](https://arxiv.org/pdf/2612.38375)

[Translate to Korean](2612.38375.md)

## 2. Triage: Multiple-Fault Diagnosis for Repairing Verifier-Guided LLM Reasoning

Triage treats repair of verifier-rejected reasoning as multiple-fault diagnosis, using a noisy-OR verifier model to choose which steps and dependents to retract, with parameters learned from search logs without step labels. With Qwen2.5-7B on five tasks it reaches 81.6% average accuracy, 1.0 point above single-fault Bayesian repair with 6.8% fewer tokens, and admissible repair rules are proven safe, complete and terminating. The gains on traces with several faulty steps are relevant to efficient verifier-guided reasoning.

[Abstract](https://arxiv.org/abs/2612.38362) · [PDF](https://arxiv.org/pdf/2612.38362)

[Translate to Korean](2612.38362.md)

## 3. Stabilization of a Dissipative Cat Qubit from Ultrastrong Light-Matter Coupling

The authors show theoretically that a two-level system ultrastrongly coupled to a storage mode and a buffer mode can mediate the two-to-one photon exchange of a dissipative cat qubit through virtual excitations, requiring only a weak resonant buffer drive and no pump, with induced nonlinearities derived in closed form. When the longitudinal-to-transverse coupling ratio is near the exchange-maximizing value, the bit-flip time grows exponentially with photon number until limited by rare real excitations of the two-level system, exceeding two hours with ten photons at 50 mK for a storage quality factor of 5×10⁶ and two-level dephasing times as short as 0.5 μs. This platform-independent scheme presents ultrastrong light-matter coupling as a resource for hardware-efficient bosonic qubits, relevant to cavity quantum engineering.

[Abstract](https://arxiv.org/abs/2612.37820) · [PDF](https://arxiv.org/pdf/2612.37820)

[Translate to Korean](2612.37820.md)

## 4. Loop or Ask? Where Decision Models Should Spend Extra Compute

This study compares three ways of giving decision models more compute (layer looping, decomposition into single-fact lookups, and token-based reasoning) on exact-answer decision families and ALFWorld. Loops mainly improve fact reading, decompositions move the combination step into code, and generated reasoning best handles long chains at much higher latency. The results offer practical guidance on where to spend test-time compute.

[Abstract](https://arxiv.org/abs/2612.40766) · [PDF](https://arxiv.org/pdf/2612.40766)

[Translate to Korean](2612.40766.md)

## 5. Bias-Optimal Neural Universal Search With Large Language Models

BONUS adapts Universal Search to code-writing LLMs, using incrementally growing programs to steer chain-of-thought through deepening depth-first search with efficient backtracking. It is near-bias-optimal and outperforms standard decoding with the same model and token budget on code generation and puzzle tasks. It provides a theoretically grounded approach to allocating test-time compute.

[Abstract](https://arxiv.org/abs/2612.37003) · [PDF](https://arxiv.org/pdf/2612.37003)

[Translate to Korean](2612.37003.md)

## 6. Recognizing Recurring LLM Reasoning Mistakes up to Equivalence and Repairing Them with Certificates

Cognate generalizes learned reasoning-mistake schemas using e-graph equivalence matching, computer-algebra repair templates, certified cross-family interpretations and a certified algebraic fragment, all provably sound. With Qwen2.5-7B on six certified streams it reaches 83.8% average accuracy, 2.4 points above learned entailment matching with 19.8% fewer tokens, and recognizes 82.4% of recurring mistakes versus 51.3% for syntactic matching. It links symbolic methods to reusable error correction in LLM reasoning.

[Abstract](https://arxiv.org/abs/2612.38348) · [PDF](https://arxiv.org/pdf/2612.38348)

[Translate to Korean](2612.38348.md)

## 7. Break the Chain, Gain a Margin: A Theory of Multi-Step Reasoning in LLMs

Using a graph-based theory, the paper shows that language models can internally identify long reasoning chains but that their margin for distinguishing true from false links shrinks as chains lengthen. It motivates PHyRR, an RL framework combining planning with hypergraph retrieval and reasoning, which confirms the predicted margin behavior and outperforms baselines on four QA benchmarks. The work gives a theoretical rationale for decomposing multi-step reasoning into shorter segments.

[Abstract](https://arxiv.org/abs/2612.36729) · [PDF](https://arxiv.org/pdf/2612.36729)

[Translate to Korean](2612.36729.md)

## 8. Looping Can Improve LLM Self-Assessment

This study examines self-assessment in looped LLMs, comparing greater recurrent depth with more explicit reasoning across six knowledge- and reasoning-intensive benchmarks. Looped models remain overconfident, but added recurrence improves accuracy and lowers confidence mainly on wrong answers, generally improving calibration and discrimination, whereas longer explicit reasoning can raise confidence on both right and wrong answers. The findings suggest recurrence is generally a more cost-effective use of test-time compute for trustworthy self-assessment.

[Abstract](https://arxiv.org/abs/2612.36998) · [PDF](https://arxiv.org/pdf/2612.36998)

[Translate to Korean](2612.36998.md)