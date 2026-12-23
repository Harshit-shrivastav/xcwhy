"""The failure signatures xcwhy knows.

Each rule is a small piece of maintainer knowledge: what the log says, why it
happens, and what to do about it. Rules are matched against the whole log, so a
signature can span several lines.

Priority decides which finding is reported as the root cause. A project file
that will not parse or a missing toolchain stops everything downstream, so it
outranks a compiler error; a compiler error outranks the generic fallback that
matches any line containing ``error:``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .parsers import normalize


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    category: str
    priority: int
    patterns: Tuple[str, ...]
    why: str
    fix: Tuple[str, ...]
    docs: str = ""
    context: int = 0


RULES: Tuple[Rule, ...] = (
    Rule(
        id="project/damaged-project",
        title="Xcode could not parse the project or workspace",
        category="project",
        priority=96,
        patterns=(
            r"The project .{0,80}is damaged and cannot be opened",
            r"cannot be opened because it is in a future Xcode project file format",
            r"(?:project|workspace) .{0,120}(?:damaged|could not be parsed)",
            r"project\.pbxproj:\d+:.*(?:error|unexpected)",
        ),
        why=(
            "Xcode stopped before building anything because it cannot read the project file. "
            "This is almost always a bad merge or a tool that rewrote project.pbxproj and left it "
            "inconsistent: unresolved conflict markers, an object referenced but never defined, "
            "or two entries sharing the same 24-character identifier."
        ),
        fix=(
            "Look for merge markers in the project file: grep -n '<<<<<<<' *.xcodeproj/project.pbxproj",
            "If the last commit is good, restore it: git checkout HEAD -- *.xcodeproj",
            "Otherwise open the file in Xcode and let it repair, or diff it against the last commit to find the broken object",
            "Add a .gitattributes rule so the file is merged by hand next time: *.pbxproj -merge",
        ),
        docs="https://developer.apple.com/documentation/xcode",
    ),
    Rule(
        id="toolchain/xcode-license",
        title="The Xcode license has not been accepted on this machine",
        category="toolchain",
        priority=94,
        patterns=(
            r"You have not agreed to the Xcode license",
            r"agreeing to the Xcode license agreements",
        ),
        why=(
            "Every command line tool that ships with Xcode refuses to run until the licence is "
            "accepted for the installed Xcode. Fresh machines and freshly updated CI images hit this "
            "before the first build."
        ),
        fix=(
            "Accept the licence: sudo xcodebuild -license accept",
            "On CI, run that as a step before the build",
            "If it still refuses, open Xcode once so it can finish its first-run install",
        ),
        docs="https://developer.apple.com/documentation/xcode/installing-additional-required-components",
    ),
    Rule(
        id="toolchain/xcode-not-selected",
        title="xcodebuild is pointed at the command line tools, not at Xcode",
        category="toolchain",
        priority=94,
        patterns=(
            r"xcode-select: error: tool 'xcodebuild' requires Xcode, but active developer directory",
            r"active developer path .{0,120}does not exist",
            r"xcode-select: error: invalid developer directory",
        ),
        why=(
            "The active developer directory is the Command Line Tools package, which has compilers but "
            "no xcodebuild, SDKs or simulators. Installing Xcode does not switch it on its own."
        ),
        fix=(
            "Point the tools at Xcode: sudo xcode-select -s /Applications/Xcode.app/Contents/Developer",
            "Check what is selected now: xcode-select -p",
            "If several Xcodes are installed, select the one you mean, then run xcodebuild -version to confirm",
        ),
        docs="https://developer.apple.com/documentation/xcode/installing-the-command-line-tools",
    ),
    Rule(
        id="signing/no-provisioning-profile",
        title="No provisioning profile matches the bundle identifier",
        category="signing",
        priority=90,
        patterns=(
            r"No profiles for '(?P<bundle>[^']+)' were found",
            r"does not have a provisioning profile",
            r"requires a provisioning profile",
            r"could not find any .{0,40}provisioning profiles matching '(?P<bundle2>[^']+)'",
        ),
        why=(
            "Signing needs a profile that names this exact bundle identifier and a certificate on this "
            "machine. Either the identifier changed, the profile was never created for it, or automatic "
            "signing is off and the profile was not installed."
        ),
        fix=(
            "Let Xcode create and fetch the profile: add -allowProvisioningUpdates to the xcodebuild call",
            "Or sign in to the account in Xcode under Settings > Accounts and enable automatic signing on the target",
            "On CI, install the profile and certificate into a temporary keychain first, then pass -exportOptionsPlist for archives",
            "If the identifier is new, create the App ID in the developer portal before signing",
        ),
        docs="https://developer.apple.com/documentation/xcode/distributing-your-app-for-beta-testing-and-releases",
    ),
    Rule(
        id="signing/missing-certificate",
        title="No signing identity or certificate on this machine",
        category="signing",
        priority=89,
        patterns=(
            r"No signing certificate \"(?P<kind>[^\"]+)\" found",
            r"unable to find a valid signing identity",
            r"no identity found",
            r"Code Signing Error: .{0,60}certificate",
        ),
        why=(
            "The certificate the profile expects is not in the login keychain, so codesign has nothing to "
            "sign with. On CI this usually means the certificate was never imported, or was imported but "
            "its private key is missing."
        ),
        fix=(
            "Check what is installed: security find-identity -v -p codesigning",
            "Import the .p12 (certificate plus private key) into a temporary keychain on CI, then unlock it before building",
            "If the certificate expired, issue a new one in the developer portal and update the profile",
        ),
        docs="https://developer.apple.com/support/certificates/",
    ),
    Rule(
        id="signing/entitlement-mismatch",
        title="The entitlements file asks for something the profile does not allow",
        category="signing",
        priority=88,
        patterns=(
            r"Provisioning profile \"[^\"]+\" doesn't include the (?P<entitlement>[A-Za-z0-9. -]+?) entitlement",
            r"doesn't match the entitlements file's value for the (?P<entitlement2>[A-Za-z0-9. -]+?) entitlement",
            r"entitlement .{0,60} is not supported by the provisioning profile",
        ),
        why=(
            "The entitlements file (capabilities such as push, app groups or associated domains) and the "
            "provisioning profile disagree. The profile has to be regenerated after a capability is enabled, "
            "and every value has to match exactly."
        ),
        fix=(
            "Regenerate the provisioning profile in the developer portal so it includes the capability",
            "Make sure the entitlements file is the one the target actually uses: check CODE_SIGN_ENTITLEMENTS",
            "For push and app groups the identifier has to be enabled on the App ID too",
        ),
        docs="https://developer.apple.com/documentation/xcode/capabilities",
    ),
    Rule(
        id="packages/unresolved-dependency",
        title="Swift Package dependencies could not be resolved",
        category="packages",
        priority=85,
        patterns=(
            r"because no versions of .{0,80} match the requirement",
            r"Dependencies could not be resolved",
            r"Unable to resolve package dependency",
            r"error: failed downloading .{0,120}(?:timed out|404|403)",
        ),
        why=(
            "Swift Package Manager could not produce a version graph that satisfies every requirement, or "
            "could not download a dependency. Two packages asking for incompatible ranges, a private "
            "package without credentials, or a network failure all land here."
        ),
        fix=(
            "Read the first line of the resolution error: it names the package and the conflicting requirement",
            "Clear the resolved state and try again: rm -rf ~/Library/Developer/Xcode/DerivedData/*/SourcePackages && xcodebuild -resolvePackageDependencies",
            "For a private package, make sure the CI has an SSH key or token that can read it",
        ),
        docs="https://developer.apple.com/documentation/xcode/adding-package-dependencies-to-your-app",
    ),
    Rule(
        id="swift/missing-module",
        title="A module the code imports is not available to the target",
        category="swift",
        priority=84,
        patterns=(
            r"no such module '(?P<module>[^']+)'",
            r"cannot find module '(?P<module2>[^']+)'",
        ),
        why=(
            "The import is there but the module is not visible to this target. Either the package or "
            "framework is not linked to the target, it was added to a different target, or the build "
            "order has not built it yet."
        ),
        fix=(
            "Check the target's Frameworks, Libraries and Embedded Content list for the module",
            "For a Swift package, confirm the product is added to the target, not only to the project",
            "Clean the build folder once: xcodebuild clean build",
        ),
        docs="https://developer.apple.com/documentation/xcode/adding-package-dependencies-to-your-app",
    ),
    Rule(
        id="linker/architecture-mismatch",
        title="A binary was built for a different platform or architecture",
        category="linker",
        priority=82,
        patterns=(
            r"building for (?P<target>[^,\n]+), but linking in object file built for (?P<built>[^,\n]+), file",
            r"building for [^,\n]+, but the linked framework '[^']+' was built for",
            r"have the same architectures .{0,40} and are not",
        ),
        why=(
            "A prebuilt framework or object file was compiled for another platform or slice than the one "
            "being built. The common version is a framework built for a device being linked into a "
            "simulator build, or an Intel slice on an Apple Silicon machine."
        ),
        fix=(
            "Use a framework that ships a slice for the platform you are building, or build it from source for that platform",
            "Exclude the wrong architecture if the framework supports only one: set EXCLUDED_ARCHS[sdk=iphonesimulator*] for that slice",
            "Check with: lipo -info path/to/Framework.framework/Framework",
        ),
        docs="https://developer.apple.com/documentation/xcode/building-a-universal-binary-framework",
    ),
    Rule(
        id="linker/undefined-symbols",
        title="The linker could not find a symbol",
        category="linker",
        priority=80,
        patterns=(
            r"Undefined symbols for architecture (?P<arch>\w+)",
            r"ld: symbol\(s\) not found for architecture (?P<arch2>\w+)",
            r"linker command failed with exit code",
        ),
        why=(
            "Something the code calls has no implementation at link time: a framework that is imported but "
            "not linked, a file that is not a member of the target, or a symbol that only exists in a "
            "newer SDK than the deployment target allows."
        ),
        fix=(
            "Read the symbol name in the log: it usually names the class, function or framework that is missing",
            "Add the framework to the target's link phase, or the missing source file to the target's Compile Sources",
            "For a symbol guarded by an availability check, raise the deployment target or wrap the call",
        ),
        docs="https://developer.apple.com/documentation/xcode/configuring-a-multiplatform-app-target",
        context=2,
    ),
    Rule(
        id="linker/duplicate-symbols",
        title="The same symbol is defined twice",
        category="linker",
        priority=82,
        patterns=(
            r"duplicate symbol [_'\"]?(?P<symbol>[^'\"\n]+)",
            r"ld: (?P<count>\d+) duplicate symbols? for architecture",
        ),
        why=(
            "Two objects define the same symbol. Usually one file is a member of two targets, a source file "
            "was added twice to Compile Sources, or a static library already contains a file that is also "
            "compiled directly."
        ),
        fix=(
            "The log names both objects; find which target each belongs to",
            "Remove the duplicate from Compile Sources in the target's Build Phases",
            "If a vendored library duplicates a file you also compile, drop one of the two",
        ),
        docs="https://developer.apple.com/documentation/xcode",
        context=1,
    ),
    Rule(
        id="linker/framework-not-found",
        title="A framework or library could not be found at link time",
        category="linker",
        priority=81,
        patterns=(
            r"ld: framework not found (?P<framework>\S+)",
            r"ld: library not found for -(?P<library>\S+)",
        ),
        why=(
            "The link step was told to link something that is not on the search path. The framework is "
            "missing from the checkout, was never added to the project, or the path it lives in is not in "
            "FRAMEWORK_SEARCH_PATHS."
        ),
        fix=(
            "Confirm the framework exists in the checkout and in the target's link phase",
            "Add its directory to FRAMEWORK_SEARCH_PATHS (quote the path if it contains spaces)",
            "If it comes from a package or pod, re-run the dependency install step",
        ),
        docs="https://developer.apple.com/documentation/xcode",
    ),
    Rule(
        id="packages/cocoapods-out-of-sync",
        title="The Pods sandbox is out of sync with the Podfile",
        category="packages",
        priority=77,
        patterns=(
            r"The sandbox is not in sync with the Podfile\.lock",
            r"diff: /Podfile\.lock: No such file or directory",
            r"error: .{0,40}\[CP\] .{0,80}not found",
        ),
        why=(
            "The Podfile changed but pod install has not been run since, so the generated Pods project does "
            "not match what the workspace expects. Checked-out Pods are also often missing on CI."
        ),
        fix=(
            "Run: pod install (then build the .xcworkspace, not the .xcodeproj)",
            "On CI, run pod install before the build and cache the Pods directory",
            "If the lock file is committed and correct, delete Pods/ and run pod install again",
        ),
        docs="https://guides.cocoapods.org/using/using-cocoapods.html",
    ),
    Rule(
        id="build/multiple-commands-produce",
        title="Two build steps write the same output file",
        category="build",
        priority=74,
        patterns=(
            r"Multiple commands produce (?P<output>.+)$",
            r"duplicate output file",
        ),
        why=(
            "Two build phases or two targets both claim the same output. The usual cause is an Info.plist "
            "listed in Copy Bundle Resources, a file added to two targets, or two asset catalogues with the "
            "same name."
        ),
        fix=(
            "The log names the output path; find both producers in the target's Build Phases",
            "Remove Info.plist from Copy Bundle Resources if it is there",
            "With the new build system, also check that a folder reference and a group do not both include the same file",
        ),
        docs="https://developer.apple.com/documentation/xcode",
    ),
    Rule(
        id="build/missing-input-file",
        title="A build input file is missing from the checkout",
        category="build",
        priority=73,
        patterns=(
            r"Build input file cannot be found: '(?P<path>[^']+)'",
            r"Build input file cannot be found",
            r"error: no such file or directory: '(?P<path2>[^']+)'",
        ),
        why=(
            "The project references a file that is not on disk. It was deleted or renamed without updating "
            "the project, it is excluded by .gitignore, or the checkout is missing a submodule or a "
            "generated file."
        ),
        fix=(
            "The log gives the path; check whether the file exists and whether git tracks it: git ls-files <path>",
            "If it is generated, run the generator before the build",
            "If it was renamed, fix the reference in Xcode or remove the stale file reference",
        ),
        docs="https://developer.apple.com/documentation/xcode",
    ),
    Rule(
        id="build/deployment-target-range",
        title="The deployment target is outside the range this SDK supports",
        category="build",
        priority=72,
        patterns=(
            r"deployment target '(?P<variable>[A-Z_]+)' is set to (?P<current>[0-9.]+), but the range of supported deployment target versions is (?P<minimum>[0-9.]+) to (?P<maximum>[0-9.]+)",
            r"The iOS deployment target .{0,20}is set to .{0,20}but the range of supported",
        ),
        why=(
            "The SDK that ships with this Xcode no longer supports the deployment target in the project. "
            "After an Xcode update the minimum supported version moves up, so an old target starts failing "
            "even though nothing in the code changed."
        ),
        fix=(
            "Raise the deployment target to at least the minimum the log names, in the target's build settings",
            "Do it in the project file rather than per-scheme, so CI and local builds agree",
            "If you must support the older OS, build with an older Xcode instead",
        ),
        docs="https://developer.apple.com/documentation/xcode/build-settings-reference",
    ),
    Rule(
        id="scripts/sandbox-write-denied",
        title="A Run Script phase tried to write outside the build sandbox",
        category="scripts",
        priority=71,
        patterns=(
            r"Sandbox: (?P<process>\S+?)\(\d+\) deny\(1\) (?P<operation>\w+)",
            r"a sandbox violation",
            r"deny file-write-create",
        ),
        why=(
            "User script sandboxing is on (ENABLE_USER_SCRIPT_SANDBOXING) and a Run Script phase writes to a "
            "path outside its declared inputs and outputs. Scripts that touch the source tree or the home "
            "directory fail this way."
        ),
        fix=(
            "Declare the script's outputs in the Run Script phase so the sandbox allows the write",
            "Or turn user script sandboxing off for that target: ENABLE_USER_SCRIPT_SANDBOXING = NO",
            "Prefer writing into $DERIVED_FILE_DIR or $TARGET_BUILD_DIR rather than the source tree",
        ),
        docs="https://developer.apple.com/documentation/xcode/build-settings-reference",
    ),
    Rule(
        id="scripts/phase-script-failed",
        title="A Run Script build phase exited with an error",
        category="scripts",
        priority=70,
        patterns=(
            r"Command PhaseScriptExecution failed with a nonzero exit code",
            r"Command PhaseScriptExecution failed",
        ),
        why=(
            "One of the shell scripts in the target's Build Phases returned non-zero. xcodebuild reports the "
            "phase, and the script's own error output is a few lines above it in the log."
        ),
        fix=(
            "Read the lines above the failure: they are the script's own output",
            "Run the same script by hand in the build directory to see it fail on its own",
            "Check that the tools it calls are installed on this machine and on CI, and that paths are quoted",
        ),
        docs="https://developer.apple.com/documentation/xcode/running-custom-scripts-during-a-build",
    ),
    Rule(
        id="simulator/destination-not-found",
        title="No available destination matches what was asked for",
        category="simulator",
        priority=69,
        patterns=(
            r"Unable to find a destination matching the provided destination specifier",
            r"xcodebuild: error: Unable to find a destination",
            r"available destinations for the \"[^\"]+\" scheme",
        ),
        why=(
            "The destination string names a device, OS version or platform that is not installed on this "
            "machine. CI images change their simulator list between runner versions, so a pinned name stops "
            "matching."
        ),
        fix=(
            "List what actually exists: xcodebuild -showdestinations -scheme <scheme>",
            "Prefer a generic destination for building: -destination 'generic/platform=iOS Simulator'",
            "If you need a named simulator, install the runtime first: xcrun simctl list runtimes",
        ),
        docs="https://developer.apple.com/documentation/xcode/running-tests-and-interacting-with-your-app-in-the-ios-simulator",
    ),
    Rule(
        id="simulator/runtime-missing",
        title="The simulator runtime is missing or will not boot",
        category="simulator",
        priority=68,
        patterns=(
            r"Unable to boot the Simulator",
            r"iOS (?P<version>[0-9.]+) is not installed",
            r"Failed to boot .{0,40}simulator",
        ),
        why=(
            "The simulator runtime this build targets is not installed, or it cannot start. Fresh CI images "
            "often have the SDK but not the runtime, and headless machines can fail to boot one."
        ),
        fix=(
            "Install the runtime: xcodebuild -downloadPlatform iOS",
            "List what is installed: xcrun simctl list runtimes",
            "If it is installed but will not boot, shut everything down and retry: xcrun simctl shutdown all",
        ),
        docs="https://developer.apple.com/documentation/xcode/installing-additional-simulator-runtimes",
    ),
    Rule(
        id="swift/swift-version-mismatch",
        title="A module was compiled with a different Swift version",
        category="swift",
        priority=66,
        patterns=(
            r"Module compiled with Swift (?P<built>[0-9.]+) cannot be imported by the Swift (?P<compiler>[0-9.]+) compiler",
            r"module .{0,60} was created by a different version of the compiler",
        ),
        why=(
            "A prebuilt module or a cached build product was produced by another Swift compiler. Mixing "
            "Xcode versions between local and CI, or keeping DerivedData across an Xcode upgrade, causes it."
        ),
        fix=(
            "Clean the build folder and the module cache: xcodebuild clean && rm -rf ~/Library/Developer/Xcode/DerivedData",
            "Rebuild the dependency with the same Xcode you are building with",
            "Pin the Xcode version on CI with xcode-select so it matches what you build locally",
        ),
        docs="https://developer.apple.com/documentation/xcode/swift-packages",
    ),
    Rule(
        id="build/no-scheme",
        title="The project has no scheme with that name",
        category="build",
        priority=64,
        patterns=(
            r"does not contain a scheme named \"(?P<scheme>[^\"]+)\"",
            r"xcodebuild: error: The workspace .{0,80} does not contain a scheme named",
            r"scheme .{0,60} is not currently configured for the build action",
        ),
        why=(
            "Schemes are usually generated by Xcode and are not always committed, so a fresh checkout has "
            "none. The name also has to match exactly."
        ),
        fix=(
            "List the schemes that exist: xcodebuild -list",
            "If the project has none, let Xcode create them, or generate them in CI with a tool such as xcodegen or tuist",
            "Commit the shared schemes under xcshareddata/xcschemes so CI sees them",
        ),
        docs="https://developer.apple.com/documentation/xcode",
    ),
    Rule(
        id="swift/compile-error",
        title="The Swift compiler rejected a source file",
        category="swift",
        priority=40,
        patterns=(
            r"^(?P<file>[^\s:][^:\n]*\.swift):(?P<line>\d+):(?:(?P<column>\d+):)? error: (?P<message>.+)$",
            r"^(?P<file2>[^\s:][^:\n]*\.(?:m|mm|h|c|cpp|hpp)):(?P<line2>\d+):(?:(?P<column2>\d+):)? error: (?P<message2>.+)$",
        ),
        why=(
            "This is an ordinary compiler diagnostic: the code does not type-check. It is reported here with "
            "the file and line so you do not have to scroll for it, and the message above it in the log is "
            "the one to fix first, because later errors are often knock-on effects."
        ),
        fix=(
            "Fix the first diagnostic in the log, not the last: later ones usually disappear with it",
            "If the message names a type mismatch, check the inferred type of the expression on that line",
            "Rebuild after each fix; the compiler stops at the first file that fails to type-check",
        ),
        docs="https://developer.apple.com/documentation/swift",
    ),
    Rule(
        id="build/generic-error",
        title="xcodebuild reported an error with no signature xcwhy recognises",
        category="build",
        priority=10,
        patterns=(
            r"^\s*(?:fatal )?error: (?P<message>.+)$",
            r"^xcodebuild: error: (?P<message2>.+)$",
        ),
        why=(
            "The build failed and the log contains an error line, but it does not match any signature in "
            "this release. The first error line is shown as evidence, and that is usually enough to see "
            "where to look."
        ),
        fix=(
            "Read the first error line in the log, above the cascading ones",
            "If it is a signature worth remembering, open an issue with the log excerpt and it can become a rule",
            "Add --json to get the parsed errors as structured output for your CI",
        ),
        docs="https://github.com/Harshit-shrivastav/xcwhy/issues",
    ),
)


_COMPILED: Dict[str, List["re.Pattern[str]"]] = {
    rule.id: [re.compile(pattern, re.MULTILINE) for pattern in rule.patterns] for rule in RULES
}

RULES_BY_ID: Dict[str, Rule] = {rule.id: rule for rule in RULES}


@dataclass(frozen=True)
class Match:
    rule: Rule
    lineno: int
    text: str
    details: Dict[str, str] = field(default_factory=dict)


def _first_line(text: str, start: int, end: int, limit: int = 400) -> str:
    line_start = text.rfind("\n", 0, start) + 1
    line_end = text.find("\n", end)
    if line_end == -1:
        line_end = len(text)
    chunk = text[line_start:line_end].strip()
    if not chunk:
        chunk = text[start:end].strip()
    return chunk[:limit]


def find_matches(text: str, per_rule: int = 3) -> List[Match]:
    """Return matches for every rule that fires, at most ``per_rule`` each."""
    normalised = normalize(text)
    lines = normalised.splitlines()
    matches: List[Match] = []
    for rule in RULES:
        hits = 0
        for pattern in _COMPILED[rule.id]:
            for found in pattern.finditer(normalised):
                lineno = normalised.count("\n", 0, found.start()) + 1
                details = {key: value for key, value in found.groupdict().items() if value}
                matches.append(
                    Match(
                        rule=rule,
                        lineno=lineno,
                        text=_first_line(normalised, found.start(), found.end()),
                        details=details,
                    )
                )
                if rule.context:
                    for offset in range(1, rule.context + 1):
                        index = lineno - 1 + offset
                        if 0 <= index < len(lines) and lines[index].strip():
                            matches.append(
                                Match(rule=rule, lineno=lineno + offset, text=lines[index].strip()[:400])
                            )
                hits += 1
                if hits >= per_rule:
                    break
            if hits:
                break
    return matches


def rule(rule_id: str) -> Optional[Rule]:
    return RULES_BY_ID.get(rule_id)
