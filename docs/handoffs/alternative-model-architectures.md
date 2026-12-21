# Freya — alternative local model architecture research
Owner approved 20 December 2026; deferred implementation and benchmarking, not a current release blocker.

Read [master handoff](freya-master-build.md), [Academy](academy-unsloth.md) and [mesh](peer-compute-mesh.md). Reconcile with existing model registry/router, provider, task journal, resource manager and Academy; no new scheduler or identity. Preserve current verified models and roadmap weights. Do not interrupt ongoing build. Queue for later isolated research after core acceptance and resource readiness.

Primary candidate: https://arxiv.org/abs/2406.02528 and https://github.com/ridgerchu/matmulfreellm ; test published 370M, 1.3B and 2.7B checkpoints if obtainable and licenses verified. The 13B memory/latency experiment uses randomly initialized weights, not a trained 13B model. No extrapolation of quality, speed or tenfold capacity. Separately evaluate Microsoft BitNet, Mamba/Mamba-2, RWKV, HGRN/HGRN2, hybrid recurrent/attention models and neuromorphic research (hardware-specific, no purchase). Select actual supported checkpoints and pin source, weights, tokenizer, kernels and runtime; no blind remote code execution.

ALT-01 inventory existing models/hardware and reproducible baselines; verify licenses, checksums and dependency isolation.
ALT-02 optional disabled-by-default provider contract, local inference smoke tests, unavailable/unsupported hardware and cancellation paths.
ALT-03 matched existing model baselines: closest parameter size, quantization, task, prompt, context, batch and hardware; also compare best current practical Freya model. Report unmatched comparisons explicitly.
ALT-04 measure prefill/decode speed, TTFT, peak RAM/VRAM, context scaling, throughput, quality, power/energy if measured, cold/warm load and failures; repeat and record versions and samples.
ALT-05 held-out Freya tasks: routing, structured output, summarization, long-context retrieval, coding, grounded answers and abstention; validate results independently and avoid leakage; no action authority from model output.
ALT-06 evaluate actual CPU capability on enrolled HP and GPU on authorized workstation; separately measure peer task dispatch vs single-model splitting; no implicit pooled VRAM.
ALT-07 Academy training compatibility and export/rollback pilot only if supported; Unsloth compatibility not assumed.
ALT-08 route only where quality floor and resource advantage proven; fallback to existing local models, no silent cloud escalation, fail closed for privileged tasks, preserve original models.
ALT-09 regression, restart, isolation, cancellation, privacy and rollback tests; distinguish mocked vs physical evidence. Report candidate rejected/deferred/verified with evidence; no production promotion without approval.

No paid APIs, cloud/private data uploads, unapproved installations, large downloads without storage/resource check, or production changes. Record in work/ACCEPTANCE.md as deferred research; continue current build first.