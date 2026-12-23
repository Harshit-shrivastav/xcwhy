# Contributing

The most useful contribution is a failure signature: a log excerpt, what was
actually wrong, and what fixed it. That is what the rule catalogue is made of.

## Adding a rule

1. Add a `Rule` to `RULES` in `xcwhy/rules.py`. It needs:

   - `id`: `category/short-name`, lowercase, hyphenated.
   - `patterns`: one or more regular expressions, matched with `re.MULTILINE`
     against the whole log. Use a named group for anything worth showing the
     user, such as the missing module or the bundle identifier.
   - `priority`: where it sits in the ranking. Read the priorities around it
     before picking one. A cause that stops the build earlier outranks a cause
     that is a downstream effect.
   - `why` and `fix`: what a maintainer would say to a colleague. Concrete
     commands, not "check your settings".
   - `docs`: a link to Apple's documentation, when one exists.

2. Add a trimmed, anonymised excerpt to `LOGS` in `tests/fixtures.py`, and the
   rule id it should produce to `EXPECTED`. `test_every_rule_has_a_fixture`
   fails if a rule has no sample, and `test_every_fixture_lands_on_its_rule`
   fails if the sample lands somewhere else.

3. Add the rule to the table in `README.md`. The test suite checks the count,
   so a rule without a README row is a broken build.

4. If the new rule outranks an existing one for an existing fixture, that is a
   real decision: say so in the pull request.

## Running the tests

```console
$ python -m unittest discover -s tests -t .
```

That is the whole suite on any operating system. On macOS with Xcode installed,
this also runs the integration tests, which generate a small Swift package, make
it fail for real, and check the diagnosis against the toolchain's own output:

```console
$ python -m unittest tests.test_macos -v
```

## Style

- Python 3.9 or newer, standard library only. The tool has no dependencies and
  should keep none.
- Keep parsing in `xcwhy/parsers.py`, knowledge in `xcwhy/rules.py`, and shelling
  out to Apple's tools in `xcwhy/runner.py`. The first two run on any platform;
  the third is the only part that needs a Mac.
- Fixtures must not contain a real project path, bundle identifier, team
  identifier or credential. Replace them with `com.example.app` and `/Users/dev`.

## Pull requests

One change per pull request. If it changes how a log is diagnosed, include the
log lines that made you do it. Small pull requests get read quickly.
