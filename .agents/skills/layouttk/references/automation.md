# Run layouttk from a script

## Get a JSON report for one command

```sh
layouttk --format json extract chip.oas waveguide.gds --top TOP --layer 67/20
```

Read `schema_version`, `status`, and `report` together with the exit code. A successful write reports its path in `report.file`. For a failed operation, inspect `report.code` and `report.message`, then read stderr for diagnostics. For `verify`, `equal` exits 0 and `different` exits 1 with comparison details. An `error` means the comparison could not be completed. The bare conversion preflight object is still available through `check --json`.

## Run and verify an offline batch

Copy [sample.json](../assets/sample.json) and [batch.jsonl](../assets/batch.jsonl) into an empty working directory. The batch creates an OASIS file, extracts the waveguide layer to GDSII, then verifies the result against that layer in the source.

```sh
layouttk batch batch.jsonl > results.jsonl
```

Expect exit code 0 and three result rows in order. Requests `create` and `extract` return `ok` with `chip.oas` and `waveguide.gds` in `report.file`. Request `verify` returns `equal` with both `report.geometry_equal` and `report.stored_equal` set to `true`. The verification covers layer `67/20` under `TOP`.

Paths resolve relative to the working directory. Put the arguments in `args`, with each filename as one string and no executable name. To pass inline JSON, use `-` in the command's input position and add the JSON value as `input`. Use `layouttk batch -` to read requests from stdin. Each result has a one-based source `line` and copies the request's optional `id`.

By default, a failure or verification difference stops the batch and gives it exit code 1. With `--keep-going`, later requests run and the exit code still reports the failure. Earlier successful writes are available in either case. Each request line is limited to 1 MiB including its newline. Pass longer inputs by filename. Run `layouttk batch --help` for the installed version's rules.
