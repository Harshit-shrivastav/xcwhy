# xcwhy

Your Xcode build failed and the log is four thousand lines long. `xcwhy` reads it and
prints the one thing that broke, why it broke, and what to do about it.

[![ci](https://github.com/Harshit-shrivastav/xcwhy/actions/workflows/ci.yml/badge.svg)](https://github.com/Harshit-shrivastav/xcwhy/actions/workflows/ci.yml)

## The problem

`xcodebuild` does not print a summary when it fails. It prints the compile line for
every file, then the first error, then a hundred more that only exist because of the
first one, then `** BUILD FAILED **`. The line that matters is somewhere in the middle,
and it is often not the line the linker complained about.

`xcwhy` reads the log, matches it against a catalogue of known failure signatures, and
ranks what it finds. A project file that will not parse outranks a compiler error. A
compiler error outranks the generic fallback that matches any line containing `error:`.
You get the root cause, the evidence lines with their numbers in the log, and the fix.

It is a single Python package with no dependencies, and it reads a log the same way
whether it is on a Mac, a Linux CI runner or a laptop that has never seen Xcode.

## Install

```console
$ pip install git+https://github.com/Harshit-shrivastav/xcwhy.git
```

Or from a clone, if you want to work on it:

```console
$ git clone https://github.com/Harshit-shrivastav/xcwhy.git
$ cd xcwhy
$ pip install .
```

Python 3.9 or newer. Nothing else.

## Use

Run the build through it. Everything after `--` goes to `xcodebuild`, the output is
written to `xcodebuild.log` as it goes, and the diagnosis is printed at the end:

```console
$ xcwhy run -- -workspace App.xcworkspace -scheme App -destination 'generic/platform=iOS Simulator'
```

Diagnose a log you already have, on any operating system:

```console
$ xcwhy log build.log
xcwhy 0.1.0  build.log

BUILD FAILED
  7 lines, 1 error, 0 warnings

Root cause  linker/undefined-symbols
  The linker could not find a symbol
  arch=arm64

  Why
    Something the code calls has no implementation at link time: a framework that is
    imported but not linked, a file that is not a member of the target, or a symbol that
    only exists in a newer SDK than the deployment target allows.

  Evidence
    line 2  Undefined symbols for architecture arm64:
    line 3  "_OBJC_CLASS_$_StoreKitHelper", referenced from:
    line 4  objc-class-ref in Checkout.o

  Fix
    1. Read the symbol name in the log: it usually names the class, function or framework
       that is missing
    2. Add the framework to the target's link phase, or the missing source file to the
       target's Compile Sources
    3. For a symbol guarded by an availability check, raise the deployment target or wrap
       the call

  Docs
    https://developer.apple.com/documentation/xcode/configuring-a-multiplatform-app-target
```

`--json` gives the same thing as an object, for a CI step that wants to annotate a
pull request or fail on a specific rule:

```console
$ xcwhy log build.log --json | jq -r '.root_cause.id'
linker/undefined-symbols
```

The catalogue itself is queryable, which is the fastest way to see what the tool will
and will not recognise:

```console
$ xcwhy rules
$ xcwhy explain linker/undefined-symbols
```

## Exit codes

| Code | Meaning |
| ---- | ------- |
| `0` | the log shows no failed build |
| `1` | the log shows a failed build |
| `2` | xcwhy could not run: bad arguments, missing file, or no Apple toolchain |

## Requirements

- Python 3.9 or newer, on any platform, for `log`, `rules` and `explain`. These are
  pure text handling.
- macOS with Xcode installed for `run` and `xcresult`, because they call `xcodebuild`
  and `xcrun`. Without them the command stops with a clear message instead of guessing.

## What it knows

24 rules in this release:

| Rule | What it means |
| ---- | ------------- |
| `project/damaged-project` | Xcode could not parse the project or workspace |
| `toolchain/xcode-license` | The Xcode license has not been accepted on this machine |
| `toolchain/xcode-not-selected` | xcodebuild is pointed at the command line tools, not at Xcode |
| `signing/no-provisioning-profile` | No provisioning profile matches the bundle identifier |
| `signing/missing-certificate` | No signing identity or certificate on this machine |
| `signing/entitlement-mismatch` | The entitlements file asks for something the profile does not allow |
| `packages/unresolved-dependency` | Swift Package dependencies could not be resolved |
| `swift/missing-module` | A module the code imports is not available to the target |
| `linker/architecture-mismatch` | A binary was built for a different platform or architecture |
| `linker/undefined-symbols` | The linker could not find a symbol |
| `linker/duplicate-symbols` | The same symbol is defined twice |
| `linker/framework-not-found` | A framework or library could not be found at link time |
| `packages/cocoapods-out-of-sync` | The Pods sandbox is out of sync with the Podfile |
| `build/multiple-commands-produce` | Two build steps write the same output file |
| `build/missing-input-file` | A build input file is missing from the checkout |
| `build/deployment-target-range` | The deployment target is outside the range this SDK supports |
| `scripts/sandbox-write-denied` | A Run Script phase tried to write outside the build sandbox |
| `scripts/phase-script-failed` | A Run Script build phase exited with an error |
| `simulator/destination-not-found` | No available destination matches what was asked for |
| `simulator/runtime-missing` | The simulator runtime is missing or will not boot |
| `swift/swift-version-mismatch` | A module was compiled with a different Swift version |
| `build/no-scheme` | The project has no scheme with that name |
| `swift/compile-error` | The Swift compiler rejected a source file |
| `build/generic-error` | xcodebuild reported an error with no signature xcwhy recognises |

## How the ranking works

Every rule carries a priority. The highest matching rule becomes the root cause and the
rest are listed under "Also matched". The ordering follows the build: something that
stops Xcode before it compiles anything (a damaged project file, an unaccepted licence,
a toolchain pointing at the command line tools) outranks something that stops it during
signing, which outranks the linker, which outranks a compiler error, which outranks the
fallback. When two rules could both be the cause, the more specific one wins, which is
why a `no such module` line is reported as a missing module rather than as a compiler
error.

## Tests

```console
$ python -m unittest discover -s tests -t .
```

The suite runs on Linux, macOS and Windows. It covers the parsers, the rule catalogue,
and the command line, including a fake `xcodebuild` that fails so the `run` path is
exercised without a Mac.

On macOS the suite also does the real thing: `tests/test_macos.py` generates a Swift
package with a type error, builds it with the installed toolchain, and checks that the
failure is diagnosed from the compiler's own output. Where the Xcode in use can build a
package by scheme, it also produces an `.xcresult` bundle and reads it back through
`xcresulttool`.

Continuous integration runs the unit suite on Linux and Windows with Python 3.12 and
3.13, runs it again on the declared floor of Python 3.9 in a container where the package
is installed with pip and the `xcwhy` console script is exercised, and on a macOS runner
with the real Xcode it runs the unit suite and then the integration suite, which builds a
Swift package that fails and reads the `.xcresult` it leaves behind. The workflow is
`.github/workflows/ci.yml` and the badge at the top of this file is its result.

## Limits

- It explains, it does not fix. Nothing in the project is edited for you.
- A failure that is not in the catalogue gets the first error line and an invitation to
  send the log, not a guess.
- Reading an `.xcresult` goes through `xcresulttool`. It asks for the bundle's own build
  log first, which is the same text `xcwhy log` handles, and only falls back to the JSON
  object tree for older Xcode versions. Apple does change that tool between releases, so
  a future Xcode can still break it, and the error says which routes it tried.
- The output is English only.

## Contributing

A new failure signature is the most useful contribution: a log excerpt, what was
actually wrong, and what fixed it. `CONTRIBUTING.md` has the steps, and the issue
templates ask for exactly that.

## License

MIT. See `LICENSE`.
