# Contributing to Template Literature Meta-Analysis

## Setup and checks

1. Read the repository [AGENTS.md](AGENTS.md) and [README.md](README.md).
2. [Prepare the standalone environment](STANDALONE.md#validation-commands) with the pinned platform wheel and development dependencies.
3. Run the [local verification commands](docs/verification.md) on your commit and report the results, including any skips.
4. Update [CHANGELOG.md](CHANGELOG.md), docs and tests with each change.

## Review expectations

- Keep documentation links resolvable from the repository tree.
- Preserve existing scientific results and release artifacts unless the change explicitly updates and re-verifies them.
- Do not commit generated caches, build output, secrets or private data.
- Cite and license contributions consistently with [CITATION.cff](CITATION.cff) and [LICENSE](LICENSE).
