"""Build log samples used by the tests.

These are trimmed, anonymised excerpts that follow the shapes xcodebuild and the
Apple toolchain actually print. They are here so the rule engine can be tested
on Linux, macOS and Windows without a Mac, and so a new rule can be written
against a realistic sample instead of a guess.
"""

LOGS = {
    # project / toolchain
    "damaged_project": """\
note: Building targets in dependency order
xcodebuild: error: The project 'App' is damaged and cannot be opened due to a parse error. Examine the project file for invalid edits or unresolved source control conflicts.
""",
    "xcode_license": """\
xcodebuild: error: You have not agreed to the Xcode license agreements. You must agree to both license agreements below in order to use Xcode.
""",
    "xcode_not_selected": """\
xcode-select: error: tool 'xcodebuild' requires Xcode, but active developer directory '/Library/Developer/CommandLineTools' is a command line tools instance
""",
    # signing
    "signing_profile": """\
note: Using new build system
error: No profiles for 'com.example.app' were found: Xcode couldn't find any iOS App Development provisioning profiles matching 'com.example.app'. Automatic signing is disabled and unable to generate a profile. To enable automatic signing, pass -allowProvisioningUpdates to xcodebuild.
** BUILD FAILED **
""",
    "signing_certificate": """\
error: No signing certificate "iOS Development" found: No "iOS Development" signing certificate matching team ID "ABCDE12345" with a private key was found.
** BUILD FAILED **
""",
    "signing_entitlement": """\
error: Provisioning profile "iOS Team Provisioning Profile: com.example.app" doesn't include the aps-environment entitlement.
** BUILD FAILED **
""",
    # packages
    "package_resolution": """\
Fetching from https://github.com/Alamofire/Alamofire.git
error: Dependencies could not be resolved because no versions of 'alamofire' match the requirement 5.10.0..<6.0.0 and root depends on 'alamofire' 5.9.0..<6.0.0.
** BUILD FAILED **
""",
    "cocoapods_out_of_sync": """\
error: The sandbox is not in sync with the Podfile.lock. Run 'pod install' or update your CocoaPods installation.
** BUILD FAILED **
""",
    # swift
    "missing_module": """\
CompileSwift normal arm64 /Users/dev/App/Sources/AppDelegate.swift
/Users/dev/App/Sources/AppDelegate.swift:3:8: error: no such module 'Alamofire'
** BUILD FAILED **
""",
    "swift_version_mismatch": """\
error: Module compiled with Swift 5.9.2 cannot be imported by the Swift 6.0.2 compiler: /Users/dev/App/Build/Foo.swiftmodule
** BUILD FAILED **
""",
    "swift_compile_error": """\
CompileSwiftSources normal arm64 com.apple.xcode.tools.swift.compiler
/Users/dev/App/Models/Entry.swift:42:31: error: cannot convert value of type 'String' to specified type 'Int'
/Users/dev/App/Models/Entry.swift:44:9: error: value of optional type 'Int?' must be unwrapped
** BUILD FAILED **
""",
    # linker
    "undefined_symbols": """\
Ld /Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Products/Debug-iphonesimulator/App.app/App normal
Undefined symbols for architecture arm64:
  "_OBJC_CLASS_$_StoreKitHelper", referenced from:
      objc-class-ref in Checkout.o
ld: symbol(s) not found for architecture arm64
clang: error: linker command failed with exit code 1 (use -v to see invocation)
** BUILD FAILED **
""",
    "duplicate_symbols": """\
Ld /Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Products/Debug-iphonesimulator/App.app/App normal
duplicate symbol '_OBJC_CLASS_$_Formatter' in:
    /Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Intermediates.noindex/App.build/Formatter.o
    /Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Intermediates.noindex/Legacy.build/Formatter.o
ld: 2 duplicate symbols for architecture arm64
clang: error: linker command failed with exit code 1 (use -v to see invocation)
** BUILD FAILED **
""",
    "architecture_mismatch": """\
Ld /Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Products/Debug-iphonesimulator/App.app/App normal
ld: building for iOS Simulator, but linking in object file built for iOS, file '/Users/dev/App/Frameworks/Foo.framework/Foo' for architecture arm64
clang: error: linker command failed with exit code 1 (use -v to see invocation)
** BUILD FAILED **
""",
    "framework_not_found": """\
Ld /Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Products/Debug-iphonesimulator/App.app/App normal
ld: framework not found Pods_App
clang: error: linker command failed with exit code 1 (use -v to see invocation)
** BUILD FAILED **
""",
    # build phases
    "multiple_commands": """\
error: Multiple commands produce '/Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Products/Debug-iphonesimulator/App.app/Info.plist':
** BUILD FAILED **
""",
    "missing_input_file": """\
error: Build input file cannot be found: '/Users/dev/App/Assets.xcassets'. Did you forget to create this file, or did you move it outside of the project?
** BUILD FAILED **
""",
    "deployment_target": """\
error: The iOS deployment target 'IPHONEOS_DEPLOYMENT_TARGET' is set to 11.0, but the range of supported deployment target versions is 12.0 to 18.0.99.
** BUILD FAILED **
""",
    "sandbox_denied": """\
    PhaseScriptExecution Copy\\ Frameworks /Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Intermediates.noindex/App.build/Debug-iphonesimulator/App.build/Script-1A2B3C.sh
    Sandbox: bash(4821) deny(1) file-write-create /Users/dev/App/App.app/Frameworks
Command PhaseScriptExecution failed with a nonzero exit code
** BUILD FAILED **
""",
    "phase_script_failed": """\
    PhaseScriptExecution SwiftLint /Users/dev/Library/Developer/Xcode/DerivedData/App-abc/Build/Intermediates.noindex/App.build/Debug-iphonesimulator/App.build/Script-9F8E7D.sh
    warning: Running SwiftLint
    Linting Swift files in current working directory
    Source/Detail.swift:18:1: warning: Line Length Violation
    Done linting! Found 1 violation, 0 serious in 24 files.
    command exited with status 2
Command PhaseScriptExecution failed with a nonzero exit code
** BUILD FAILED **
""",
    # simulator
    "destination_not_found": """\
xcodebuild: error: Unable to find a destination matching the provided destination specifier:
		{ platform:iOS Simulator, id:dvtdevice-DVTiOSDeviceSimulatorPlaceholder-iphonesimulator:placeholder, OS:17.0, name:iPhone 15 }

	Available destinations for the "App" scheme:
		{ platform:iOS Simulator, id:1A2B, OS:18.2, name:iPhone 16 }
""",
    "runtime_missing": """\
xcodebuild: error: Unable to boot the Simulator.
	Failure reason: The iOS 17.0 simulator runtime is not installed.
	iOS 17.0 is not installed.
""",
    "no_scheme": """\
xcodebuild: error: The project named "App" does not contain a scheme named "AppTests".
""",
    # fallback
    "generic_error": """\
error: unable to attach DB: error: accessing build database "/Users/dev/Library/Developer/Xcode/DerivedData/App-abc/build/XCBuildData/build.db": database is locked Possibly there is a rogue build process operating on the build directory.
** BUILD FAILED **
""",
    # not a failure
    "success": """\
CompileSwift normal arm64 /Users/dev/App/App.swift
/Users/dev/App/App.swift:12:9: warning: variable 'unused' was never used; consider replacing with '_' or removing it
** BUILD SUCCEEDED **
""",
    "truncated": """\
CompileSwift normal arm64 /Users/dev/App/App.swift
/Users/dev/App/App.swift:7:15: error: use of unresolved identifier 'store'
""",
}

EXPECTED = {
    "damaged_project": "project/damaged-project",
    "xcode_license": "toolchain/xcode-license",
    "xcode_not_selected": "toolchain/xcode-not-selected",
    "signing_profile": "signing/no-provisioning-profile",
    "signing_certificate": "signing/missing-certificate",
    "signing_entitlement": "signing/entitlement-mismatch",
    "package_resolution": "packages/unresolved-dependency",
    "cocoapods_out_of_sync": "packages/cocoapods-out-of-sync",
    "missing_module": "swift/missing-module",
    "swift_version_mismatch": "swift/swift-version-mismatch",
    "swift_compile_error": "swift/compile-error",
    "undefined_symbols": "linker/undefined-symbols",
    "duplicate_symbols": "linker/duplicate-symbols",
    "architecture_mismatch": "linker/architecture-mismatch",
    "framework_not_found": "linker/framework-not-found",
    "multiple_commands": "build/multiple-commands-produce",
    "missing_input_file": "build/missing-input-file",
    "deployment_target": "build/deployment-target-range",
    "sandbox_denied": "scripts/sandbox-write-denied",
    "phase_script_failed": "scripts/phase-script-failed",
    "destination_not_found": "simulator/destination-not-found",
    "runtime_missing": "simulator/runtime-missing",
    "no_scheme": "build/no-scheme",
    "generic_error": "build/generic-error",
}

COLOURED = (
    "\x1b[31merror: No profiles for 'com.example.app' were found\x1b[0m\r\n"
    "\x1b[1;33m** BUILD FAILED **\x1b[0m\r\n"
)

XCRESULT_SAMPLE = {
    "_type": {"_name": "ActionResult"},
    "issues": {
        "errorSummaries": {
            "_values": [
                {
                    "issueType": "Error",
                    "message": "No profiles for 'com.example.app' were found",
                    "documentLocationInCreatingWorkspace": {
                        "_type": {"_name": "DocumentLocation"},
                        "url": "file:///Users/dev/App.xcodeproj",
                    },
                }
            ]
        },
        "warningSummaries": {
            "_values": [
                {"issueType": "Warning", "message": "variable 'unused' was never used"}
            ]
        },
    },
}
