# End Journey paired evaluation

Use one fresh checkout and agent session per task, trial and arm. These are
benchmark prompts for future runs. The template contains no measurements.

| Arm | Agent access |
| --- | --- |
| `baseline` | Plain agent with ordinary repository, shell and Godot access. Disable the experimental instructions, validator and MCP tools. |
| `with_harness` | Same access plus the experiment's `AGENTS.md`, validator and MCP tools. Record their versions, command and enabled tools with the run logs. |

Revision `40f8d00` includes individual Godot checks in `game/tools/`. It does
not supply the experimental instructions, a central validator or an MCP
configuration. Provision these for the second arm before collecting results.
Both arms can use the existing project checks.

1. Pin the game revision, Godot 4.6 build, model, time and retry budgets.
   Use the same seed or fixture where applicable and alternate which arm runs
   first. Import assets before timing with `godot --headless --path game --import`.
   Use a fresh user profile per run, especially for save tests. On Linux set
   `XDG_DATA_HOME` to an empty per-run directory.
2. Give each arm the same entry from `tasks.yaml`, including its checks.
   Review each submission against every pass and fail condition. Any failed
   requirement, new parser error or broken affected scene fails the attempt.
   For visual checks use a rendered window and capture matching viewports.
   For example, test save recovery from the repository root with
   `godot --headless --path game --script res://tools/save_continue_stamina_checks.gd`.
3. Stop at first success or the agreed budget. On failure give both arms the
   same form of feedback listing failed checks. Keep timeouts in the dataset
   with `pass_at_1=0` and `manual_fix_required=1` if unresolved. Count distinct
   validator errors seen by the agent separately from evaluator findings.
   A baseline zero reflects lack of validator access and says nothing about
   code quality.
4. Copy the template once, then fill all seven numbers per completed run
   using the field definitions in `scorecard_schema.json`. Use 0 or 1 for flags.
   For repetitions add both rows with a new positive trial number.

```sh
cp evals/results.template.csv evals/results.csv
# After entering results
python3 evals/summarize.py > evals/comparison.md
```

The standard-library script also accepts an explicit CSV path. It ignores
untouched rows, rejects partial scores and duplicate runs, and warns on
stderr about unpaired results. Each matched task and trial counts once.
Flags are percentages of runs. Other metrics are arithmetic means per run.
Use equal trial counts per task for an equally weighted comparison.
