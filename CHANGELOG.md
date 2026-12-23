# Changelog

All notable changes to this project are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-23

First release.

### Added

- `xcwhy run`, which runs `xcodebuild`, tees the output to a log, and diagnoses it.
- `xcwhy log`, which diagnoses a saved log file or standard input on any operating system.
- `xcwhy xcresult`, which reads the build log out of an `.xcresult` bundle through
  `xcresulttool` and diagnoses it, falling back to the JSON object tree on older Xcode versions.
- `xcwhy rules` and `xcwhy explain`, for the catalogue itself.
- 24 failure signatures across project, toolchain, signing, packages, Swift, linker, build
  phases, scripts and simulator failures, each with a reason, a fix and a docs link.
- `--json` output for every diagnosing command, and stable exit codes for CI.
- Run Script phase failures report the script's own output, not just the phase name.

[0.1.0]: https://github.com/Harshit-shrivastav/xcwhy/releases/tag/v0.1.0
