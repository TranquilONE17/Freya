# Preview review notes

## Origin

Selected modules and synthetic tests were taken from a checksum-matched R86 development snapshot. The preview uses a flat Python package layout, adjusts the default control-store root to that layout and includes a standalone example with its own integration test. The demo always supplies temporary storage. Empty package markers simplify discovery. This repository starts with independent history and contains no upstream remotes.

## Boundaries

- The single local principal in the example is suitable for a disposable demonstration. Multi-user enrollment and real device authentication are outside its scope.
- Recovery, capacity and release review modules rely on the caller to supply trustworthy authority and evidence. The examples do not authorize real machines.
- Large catalogs can make per-segment cleanup expensive. Audit verification currently reads the event history into memory. Benchmark these paths against representative workloads before scaling up.
- Test results describe this subset. They do not establish readiness of the full Windows build.

## Sharing checklist

1. Review source provenance, copyright and attribution before public release. No license grant is implied. Keep this preview separate from private development history.
2. Review every staged path, including documentation, CI and commit metadata. Run an independent secret scan on the complete history before publishing. Keep credentials, personal context, transcripts, device identifiers, media, runtime stores and machine settings outside Git.
3. Run the demo and full suite from a clean clone. Investigate failures and record skipped cases. Use only synthetic fixtures in issues or patches.
4. For a future full release, stage reviewed files from the final tested build in isolation. Reconcile dependencies and licenses, verify recovery and platform behavior, and obtain release approval before tagging.

The repository test checks staged paths, file modes and case collisions in a Git checkout. It skips the index check in source archives. Review file contents separately for sensitive information.

## Offline migration from the R86 Windows archive

The selected source files matched the SHA-256 values in the archive manifest. This checks consistency with that archive. The active Windows checkout has not been compared.

- Studio includes the Clip recipe, local directory checks, snapshot storage and video output verification. The tests use temporary folders, simulated decoders and synthetic invalid credentials. No desktop launcher, rendering backend or provider credentials are included. Storyboard text is readable on disk. Use fictional prompts only.
- Mobile includes the synthetic credit ledger and preview shape. Transport and send functions are excluded. These checks cannot enforce billing on a live provider.
- Mesh estimates accept supplied MiB figures. They do not discover, reserve or authorize workers.
- Integration still requires current desktop and phone host sources, audit and task lifecycle dependencies, mesh membership and admission code, and hardware tests. Reconcile against one consistent source revision before connecting those components.
