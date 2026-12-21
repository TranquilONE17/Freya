# Freya
**A local-first assistant · Offline engineering preview**

Can an assistant show the original words behind a claim, then stop showing them when access changes? This preview demonstrates that workflow with a synthetic workshop transcript, a real SQLite catalog and Freya’s permission broker.

## Run it locally

Use Python 3.12 with SQLite FTS5 from the repository root. The demo and tests use the standard library. No account, API key, model download, GPU or microphone is needed.

```sh
python -B -m freya
python -B -m unittest discover -s tests
```

Use `python3` or `py -3.12` if appropriate for your system. The demo creates a temporary database and cleans it up on exit.

```text
Before permission: denied
Workshop lesson [00:12–00:15]  Check the bearing width twice.
After revocation: denied
Audit verified: 4 events
```

Each denial records one decision. The allowed call records dispatch and outcome. The quotation is validated against the catalog revision and the live permission before display. The local audit chain checks consistency within the demonstration. It does not establish independent custody of the log.

## Explore the code

| Start here | What to look for |
| --- | --- |
| [Demo](freya/__main__.py) | Follow one request through a temporary grant and revocation. |
| [Core](freya/core) | Capability registry, policy, audit events and streamed output handling. |
| [Media](freya/media) | Verify timestamps and verbatim evidence against a source revision. |
| [Studio](freya/image) | Save offline scene recipes and verify video output using simulated decoders in tests. |
| [Mobile](freya/mobile) | Rehearse reservations against a synthetic budget without a network transport. |
| [Memory](freya/memory) | Review deletion records, interrupted writes and partition outcomes. |
| [Tasks](freya/tasks) | Track worker reservations, receipts and Linux process handback. |
| [Storage](freya/storage) | Read bounded pages and review release evidence. |
| [Academy](freya/academy) and [engineering](freya/engineering) | Compare synthetic candidates and review changes without live training. |
| [Tests](tests) | Inspect synthetic data, cancellation, recovery and negative cases. |

## Scope and status

This is a curated subset of the R86 source snapshot with a new demo. Some modules implement experimental review protocols. The Windows desktop, mobile host, newer playlist pipeline, live AI providers, private data and model weights are outside this preview. It is not a complete assistant distribution or a production deployment.

The reference environment is Linux with Python 3.12. Platform-specific tests may skip elsewhere. Some tests launch disposable child processes. Use an isolated working copy without sensitive files. See [review notes](REVIEW.md) for limitations and sharing guidance.

No open-source license has been selected. Contact the repository owner before reuse or redistribution.
