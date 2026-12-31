# Working with Claude Code

This discipline emerged from many months of human-and-Claude-Code collaboration. A few patterns are worth calling out specifically because they're load-bearing to how the discipline survives long sessions.

## What Claude Code does well with this convention

- **Reading the architecture map before suggesting changes.** Once `CLAUDE.md` points at `docs/architecture/README.md`, Claude starts there, reads the area doc for what the code does now, and follows its links to the decisions behind it. Decisions become guard rails that prevent re-litigating settled questions.
- **Updating plan docs in place.** "Mark WS-P1.1.b as shipped in commit `<sha>`" is a low-friction request that produces a clean diff.
- **Writing handoffs at session end.** When asked, Claude produces a handoff that follows the template. The discipline of "what's in flight, what's blocked" is a natural fit for end-of-session reflection.
- **Folding handoffs at session start.** "Resume from `docs/handoffs/foo-handoff.md`" can be combined with "and migrate any resolved items into the plan doc, then delete the handoff if everything's resolved."

## What Claude Code needs explicit help with

- **Skill toolkit defaults.** Various Claude Code skill toolkits (the `create_handoff` family) default to YAML under `thoughts/shared/handoffs/` with database indexing. These overrides need to be in `CLAUDE.md` so Claude picks the project convention over the skill default. The starter snippet handles this.
- **Knowing when *not* to write a handoff.** Without a hint, Claude tends to write one at every session end. The CLAUDE.md snippet says "skip the handoff if the session ended at a clean stopping point."
- **Distinguishing decision-worthy from commit-message-worthy.** Without a hint, Claude tends to write decision records for trivial choices. The CLAUDE.md snippet includes the test: *would someone six months from now wonder why this was chosen?*
- **Leaving decision records alone.** Claude's instinct when the code moves is to "update the docs", which means editing the decision. The snippet says to edit the area doc instead and write a new record if the *why* changed.
- **Moving files.** Claude will happily `git mv` a finished plan and leave a trail of broken links. The snippet tells it to use `doctool.py archive`, which repoints them.

## The CLAUDE.md snippet

The full text is in [`starter/CLAUDE.md.snippet`](https://github.com/robtaylor/claude-project-discipline/blob/main/starter/CLAUDE.md.snippet) in this repo. Append it verbatim to your project's `CLAUDE.md`.

The snippet covers:

1. Where each kind of doc lives.
2. The immutable-decision rule, the rule that a plan is updated in the same change as the work it tracks, and the `doctool.py` commands.
3. The smell tests (handoff overflow, current state in decisions, plans in the wrong place, plan stagnation, plan statuses that have drifted).
4. Override notes for the YAML/database default of various skill toolkits.
5. A pointer to `docs/prose-style.md` and back to this repo for the long-form discipline.

## Handoffs across compaction

In a long session, Claude Code compacts the conversation into a summary, and the summary can drop detail. That's a session boundary in all but name, so the same tool helps: write the handoff before compaction, reread it after. The starter ships an optional hook that asks Claude to do both, and the session carries on throughout.

- **Before compaction**, the hook asks for the handoff when it estimates that 50K tokens or fewer are left. It asks once per compaction cycle, including in the middle of a long turn. Claude skips it if no work is in progress.
- **After compaction**, manual `/compact` included, the hook names the handoffs this session wrote. It tells Claude to reread the one for its thread, check the summary against the repo, and search the transcript for anything still missing.

The handoff follows the normal rules. A thread still has at most one, and it's folded and deleted at resolution.

### Installing the hook

Install it in `~/.claude`, where it covers every project. Status lines are personal, and a project-level one would replace each teammate's own.

```sh
# from this repo's root
mkdir -p ~/.claude/hooks ~/.claude/rules
cp starter/home/.claude/hooks/compaction-handoff.py ~/.claude/hooks/
cp starter/home/.claude/rules/compaction-handoff.md ~/.claude/rules/
```

Then merge this into `~/.claude/settings.json`, keeping any hooks you already have:

```json
{{#include ../starter/home/.claude/settings.compaction-handoff.json}}
```

Hooks don't receive context usage, but the status line does, which is why the settings include one. If you already have a status line, keep it and have your script pass its input on:

```sh
input=$(cat)
printf '%s' "$input" | uv run ~/.claude/hooks/compaction-handoff.py save-usage >/dev/null
```

The rule file matters. The hook's messages can appear next to an unrelated tool result, and without the rule Claude sometimes ignores them as injected text.

### Limits

- The point where auto-compaction triggers is measured, not documented. If a later Claude Code version moves it, adjust `COMPACTION_RESERVE` in the script.
- The saved count lags a little behind the real one, so a run of very large tool results can reach compaction before the handoff is written. Raise `HANDOFF_HEADROOM` if that happens often.
- With an auto-compact window near the 100K minimum, the request can come as soon as the session starts.
- Sessions without a status line, such as `claude -p`, get no request.
- The hook records files that end in `handoff.md` or sit directly in a `handoffs/` directory, when Claude writes them with its file tools. The message after compaction doesn't name any others.

## Useful one-shot prompts

A few prompts that work well with this convention:

**At session start (resuming work):** run `/resume_handoff {topic}` if you installed the starter's skill, or:
> Read `docs/handoffs/{topic}-handoff.md`. Run its verification command and confirm the result matches, then proceed with the next-up item.

**At session end (work in progress, partial state):**
> Write a handoff at `docs/handoffs/{topic}-handoff.md`. Use the template at `docs/handoffs/_template.md`. Goal: `{X}`. Open follow-ups: `{list}`. Critical context: `{gotchas}`.

**At session end (work fully resolved):**
> Migrate the contents of `docs/handoffs/{topic}-handoff.md` into `docs/plans/{plan}.md`, the `{area}` area doc, and a new decision record if one is needed, then `git rm` the handoff. Run `doctool.py lint`. Combine into a single commit.

**Mid-session (decision point):**
> Before we decide on `{X}` vs `{Y}`, run `uv run docs/scripts/doctool.py new decision "{title}"` and draft it proposing `{X}`. Status: Proposed. Open the Context with what the code does today.

**Mid-session (validating an assumption):**
> Run `uv run docs/scripts/doctool.py new spike "{topic}"` and write it up with the question `{Q}`, a time-box of 2 days, and a decision matrix for the three plausible outcomes. Status: Open.

**After a plan's exit criteria are met:**
> Set `docs/plans/{plan}.md` to `Implemented ({date})`, archive it with `uv run docs/scripts/doctool.py archive docs/plans/{plan}.md`, move its row under Completed in the index, and run lint.

## Anti-patterns to watch for

Claude has a few biases that this discipline mostly resists, but watch for:

- **Reaching for handoffs as the universal output format.** A handoff is for ephemeral working memory. If Claude proposes writing a "handoff" that contains `Why we chose X over Y`, redirect to a decision record.
- **Reproducing plan content inside decisions.** "Decision 0007 — Roadmap for the Q3 work" is a plan doc, not a decision. Redirect.
- **Present-tensing a decision.** "The scheduler batches 1024 edges" in a decision record will be wrong the day someone changes the batch size. That sentence belongs in the area doc.
- **Mixing decision and rationale into commit messages.** Commit messages should reference the decision, not embed it. "Per Decision 0006, …" is the right shape.

## Pairing this with other Claude Code conventions

Nothing here conflicts with the broader Claude Code conventions you might already use:

- **CLAUDE.md as the primary instructions file.** Yes — this discipline lives in `CLAUDE.md`.
- **Memory systems** (the `~/.claude/memory/` user-memory pattern). Memory and decision records cover different things: memory is *cross-project, about the user and their preferences*; decisions are *project-specific, about the code and its design*. They don't compete.
- **Skill toolkits.** The starter's `resume_handoff` skill follows the convention. For others, see "Skill toolkit defaults" above.
