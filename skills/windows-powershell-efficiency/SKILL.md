---
name: windows-powershell-efficiency
description: Use when executing shell, filesystem, repository, testing, build, or diagnostic operations in native Windows PowerShell. Enforces targeted queries, bounded output, literal paths, stable tool selection, and diagnosis before retry. Do not use for answer-only Windows questions that require no shell operation.
---

# Windows PowerShell Efficiency

Operate efficiently and predictably in native Windows PowerShell. Spend tool calls and context on the task, not on shell discovery, output filtering, or avoidable quoting failures.

This skill governs command execution technique. It does not grant permission to modify files, install packages, restart services, delete data, change configuration, or perform any other mutation. Follow the user's authorization, repository instructions, and higher-priority safety rules.

## Operating priorities

Optimize commands in this order:

1. Correctness and preservation of user work.
2. A precise answer to the current question.
3. Minimum scope and bounded output.
4. Native Windows compatibility.
5. Minimum retries and shell complexity.

Prefer a simple, explicit command over a clever one-liner.

## Minimize elapsed time and repeated work

- Batch independent shell queries and reads into one call or parallel tool calls when dependencies permit. For many authorized hosts, collect the necessary status fields in one bounded in-memory command per host and query independent hosts concurrently. Avoid a separate remote invocation for every scalar value. Keep host identity, each task's status, timeout and error distinct; sequence dependent mutations and checks on the same target.
- Use the existing interpreter, environment, indexed search and native tools that actually finish the task fastest. Use FFF, `rg` or Git for indexed text/path queries when suitable. Do not make PowerShell itself perform a large parse, scan or aggregation if an available native program or a short in-memory Python routine does it more directly. Avoid repeated startup of shells or interpreters inside a loop; amortize it across the work.
- Reuse established command paths and the current task's immutable inputs/verified receipts. Parse a metadata file once when several fields are needed, and compute compact summaries close to the data source. In live polling, read only the changed or outstanding results and bounded log suffixes; never retransfer or reparse every unchanged large result at every check. Revalidate if the file changes or at the required acceptance gate.
- For large collections, prefer a single-pass enumeration and accumulation, native filters before object pipelines, and a list or direct stream instead of repeated array `+=`. Avoid outputting full arrays or JSON when counts, extrema, selected rows and errors answer the question. Serialize once at the necessary boundary.
- Use `Measure-Command`, a stopwatch or existing wall-clock receipts to compare substantial competing approaches when performance is uncertain. Optimize actual completion time including shell startup, network round trips, parse/serialize, disk work and verification. Avoid profiling trivial operations as an extra ritual.

## Establish environment facts once

Probe only facts that are required and not already known. During the task, retain a working map of:

- PowerShell version;
- current directory and repository root;
- available commands;
- selected Python or project runtime;
- known target paths;
- relevant working-tree state;
- previous command failures and confirmed causes.

Do not repeat an established probe unless there is concrete evidence that the environment, directory, interpreter, or tool availability changed.

Before the first invocation of any access-sensitive native tool such as `ssh`, `scp`, `sftp`, or a package manager—and again after any permission, sandbox, or `PATH` change—resolve it with `Get-Command <name> -All` and record `Source` plus `CommandType`. If the selected command is an unexpected `.bat`, `.cmd`, `.ps1`, deny stub, shim, or wrapper, the native operation is **not executed**: do not run it, do not accept its exit code, and do not report success. When the operation is authorized, select the intended native `.exe` from the resolved candidates or a verified system path, invoke that exact path, and verify the expected side effect. A zero exit code from a wrapper never proves that a transfer, remote command, install, or build occurred.

When a concise initial probe is needed, use the recipe in [references/command-recipes.md](references/command-recipes.md).

## Query before exploring

Escalate investigation gradually:

1. Operate directly on a known path.
2. Search expected source or test directories.
3. Use repository-wide indexed search with task-relevant exclusions.
4. Use narrowly filtered filesystem recursion.
5. Search outside the repository only for a concrete reason.

Do not begin with an unbounded recursive listing or a whole-drive search. Prefer `git ls-files` or `rg --files` when available. Search known source directories before the repository root.

Exclude large generated or dependency directories only when they are irrelevant to the task. Do not blanket-exclude `.github`, configuration directories, logs, outputs, or editor settings when the request concerns them.

## Bound terminal output

Before every command, identify the exact question it should answer. If no precise question exists, do not run it.

Filter at the source and request only the fields, lines, files, tests, or diff sections needed for the next decision. Exploratory output should normally stay below roughly 120 lines unless the content itself is evidence the task requires.

For a live or remotely written progress log, bound the read by **bytes**, not only by lines. Do not use `Get-Content -Tail` when the producer may refresh one logical line with carriage returns (`\r`) instead of newlines: PowerShell can treat the whole file as one line, allocate memory for the entire stream, and keep running remotely after the SSH client times out. Read a fixed-size suffix with `FileStream.Seek`, share the file with the writer, and decode its actual encoding. If a remote diagnostic times out, check for its exact orphaned process before retrying. See [references/command-recipes.md](references/command-recipes.md) and [references/error-playbook.md](references/error-playbook.md).

Prefer compact modes such as `git status --short`, targeted diffs, selected object properties, and limited file ranges. Avoid formatting commands by default, but use `Format-List` or another final formatter when it is necessary to prevent property truncation or ambiguity.

Remember that `Select-Object -First` limits emitted output but may not prevent an upstream recursive provider from traversing broadly. Reduce the input scope with a known directory, filename filter, depth, or indexed search whenever scan cost matters.

## Use native PowerShell deliberately

Treat PowerShell as the active shell. Do not assume Bash commands or syntax, and do not switch to WSL, Git Bash, `cmd.exe`, or another shell unless the user requests it or the project toolchain genuinely requires it.

Use Windows paths as Windows paths:

- use `-LiteralPath` for known filesystem targets;
- use `Join-Path` to construct paths;
- use `Resolve-Path -LiteralPath` when canonical identity matters;
- quote paths containing spaces;
- avoid unnecessary `/mnt/c/...` or `/c/...` conversions.

Do not compress PowerShell syntax by deleting token-separating whitespace. Cmdlet names, variables, keywords, and arguments must remain distinct: write `Join-Path -Path $root -ChildPath 'logs'` and `foreach ($item in $items)`, never `Join-Path$root'logs'` or `foreach ($item in$items)`. The compact forms can be parsed as different command or keyword tokens and waste a retry.

`-LiteralPath` deliberately treats `*`, `?`, and brackets literally; it never expands a wildcard. Use it for known paths. When an operation intentionally needs selected children, first resolve and validate the parent, then use that cmdlet's wildcard-aware `-Path`, for example `Compress-Archive -Path (Join-Path $sourceRoot '*')`. Set `$ErrorActionPreference = 'Stop'` or the command's `-ErrorAction Stop` when a missing input must prevent later success reporting.

Windows PowerShell 5.1's filesystem provider can still fail on an existing path near or beyond the legacy `MAX_PATH` boundary. If `New-Item -ItemType HardLink` reports a missing partial path for a verified same-volume NTFS source, call `CreateHardLinkW` with absolute `\\?\`-prefixed source and destination paths; count files and bytes while linking instead of recursively re-enumerating the long-path staging tree. For authorized cleanup of that exact staging tree, first apply the containment checks in the destructive-operation boundary, then use `[IO.Directory]::Delete('\\?\' + $resolvedPath, $true)` in the same PowerShell process if `Remove-Item -Recurse` hits the same provider limit. Do not switch to `cmd.exe`, broaden the deletion target, or misclassify this provider failure as a missing source.

When combining cmdlet calls with Boolean operators, wrap each invocation in parentheses: `if ((Test-Path -LiteralPath $first) -or (Test-Path -LiteralPath $second))`. Without the parentheses, Windows PowerShell can bind `-or` and the second `-LiteralPath` as arguments to the first cmdlet, report that `LiteralPath` was specified more than once, and then continue if the error is non-terminating.

Do not assume `&&` unless PowerShell 7 has already been confirmed. For native executables, inspect their output and `$LASTEXITCODE` before deciding whether another command is needed.

In Windows PowerShell, do not pipe a language-level `foreach (...) { ... }` statement directly into another command. Assign its results to a variable first, or wrap the statement in an explicit collecting expression, then pipe the collected result.

Treat `[ordered]@{}` as an `OrderedDictionary`, not as a `[pscustomobject]`. Do not assume `Measure-Object -Property` will read dictionary keys as object properties in Windows PowerShell 5.1. Accumulate numeric totals explicitly while constructing rows, or emit `[pscustomobject]` rows first. For status receipts, initialize failure, perform every fallible calculation, set success last, and force failure again in `catch`; never emit `PASS` together with an error. See [references/command-recipes.md](references/command-recipes.md) for the exact pattern.

When counting properties on JSON-derived objects, never use `$object.PSObject.Properties.Count` directly in Windows PowerShell 5.1. Member enumeration can return one `Count` value per property and expand thousands of values into output. Materialize the property collection first with `@($object.PSObject.Properties).Count`.

Use `rg`, Git, Python, test runners, and project-specific tools for work they perform more reliably than a custom PowerShell pipeline.

## Avoid quoting and script-generation traps

Avoid large nested expressions that combine PowerShell, JSON, regex, Python, backslashes, variables, and multiple quote layers.

For short one-off multiline input, prefer a literal PowerShell here-string piped to the resolved executable, or an in-memory command/standard input. Keep lightweight temporary scripts in memory when practical. Create a durable script only when the logic is reusable, the tooling requires a file, or the approved background launcher needs it. Keep necessary temporary files in one task-specific location and remove only those files after verification. Do not create mystery helper files merely to escape a difficult one-liner.

When a command develops multiple escaping layers, simplify its structure before retrying it.

Respect the Windows command-line length limit. Do not nest a substantial script inside another `EncodedCommand` or a long `-Command` string. If Windows reports `The command line is too long` / `命令行太长`, stage the script as a small `.ps1` file, verify the exact file, and invoke it with `-File`; do not retry with another quoting variation.

Do not assume a process launched with `Start-Process` through Windows OpenSSH will survive after the SSH session closes. OpenSSH may reclaim descendants with its session job object. For an authorized operation that must outlive SSH, use a narrowly scoped Scheduled Task or another environment-owned persistent launcher, then disconnect and verify that the task and its real child process remain active. Keep stdout/stderr bounded and record the exact task, script, target, and exit state.

In an expandable string, delimit a variable when the following character can be parsed as part of its name or scope. In particular, write `"${path}:$message"`, not `"$path:$message"`; the latter is a parser error because PowerShell treats the colon as variable-scope syntax.

## Diagnose before retrying

A failed command is evidence. Read the error, classify the failure, form one concrete hypothesis, and make one targeted correction that tests that hypothesis.

Do not rotate randomly among PowerShell, Bash, `cmd.exe`, absolute paths, alternative interpreters, or repeated directory scans. A new retry must correspond to a new, explainable hypothesis.

Use [references/error-playbook.md](references/error-playbook.md) when a failure is not immediately clear or when the first targeted correction does not resolve it.

Stop and report the issue when progress requires new authorization, a material scope change, an unavailable external dependency, or repeated attempts that no longer provide new information.

## Edit and validate proportionally

When modifications are authorized, prefer the dedicated patch or structured edit tool. Do not rewrite an entire file for a small change, and do not use broad `Get-Content | Set-Content` replacement pipelines for nontrivial edits because they can alter encoding, line endings, or unintended matches.

Preserve existing user changes and inspect only the relevant diff. Verify progressively:

1. syntax or static check;
2. directly affected test or deterministic reproduction;
3. affected module tests;
4. broader test group;
5. full suite only when justified.

Do not rerun an expensive command merely because its exit state was not read carefully. Narrow subsequent execution to the failing component whenever possible.

## Destructive-operation boundary

This skill never expands authorization for deletion, overwrite, restart, service control, dependency installation, or configuration changes.

Before an authorized destructive filesystem action:

1. resolve the exact literal target;
2. verify that it is inside the intended parent directory;
3. reject drive roots, user-profile roots, workspace roots, and repository roots as recursive targets;
4. avoid unresolved variables, globs, command substitutions, and string-built deletion commands;
5. keep discovery and deletion in one PowerShell context instead of passing computed paths to another shell.

If target identity or scope is uncertain, stop and ask rather than guessing.

## Reference routing

- Read [references/command-recipes.md](references/command-recipes.md) when exact PowerShell patterns are needed for probing, searching, reading, Git inspection, runtime selection, or progressive tests.
- Read [references/error-playbook.md](references/error-playbook.md) when classifying a failure, choosing a targeted diagnostic, or deciding whether another retry is justified.

Do not load either reference when the core rules already answer the task.

## Final self-check

Before finishing a tool-driven task, confirm:

- each command answered a specific question;
- known facts were not repeatedly rediscovered;
- search and output remained appropriately bounded;
- failures were diagnosed rather than blindly retried;
- the selected shell, paths, interpreter, and exit codes were unambiguous;
- any authorized changes were narrowly verified.
