# Drop-in for the consolidated handoff report — the travelling constraints

Built 2026-12-25 from `Consolidated Agent Handoff Report (v2).md` (Google Drive file
`1XCHuGF5dq-SU___E4VxFzjRKQx4DngcK`, 13,360 bytes).

## This one proposes no repository change

Unlike the other two drop-ins, this folder does **not** patch a target repository, and
that is deliberate. The handoff report is a **dated decision record**, not a procedure:
its value is as the record of what was decided and what was rejected, so it belongs in
a dated research page (the sibling file `cloud-video-llm-gateway-handoff-2026-12-25.md`),
not in the application repositories. Putting it in a repository would age it badly.

What it *does* carry is content that must travel with the other two changes: the hard
constraints, the rejected architectures, the account rules, the deprecation watch and
the reference URLs. Those are extracted here so that:

1. the rule "do not re-propose a rejected path" survives the session that read it, and
2. every constraint can be traced to the change that implements it.

## What is in here

| File | What it is |
|---|---|
| `constraints/CONSTRAINTS.md` | section 0's hard constraints and rejected architectures, section 3's ban triggers, and a table mapping **each constraint to the drop-in that implements it** |
| `constraints/REFERENCES.md` | the lookup half — Colab vs Kaggle limits, Oracle Always Free specs, the model deprecation watch, the upstream Colab repository inventory, and the verified URL table |

`MANIFEST.sha256` hashes both files.

## Apply

There is nothing to apply to a repository. To use these in a session, read them
alongside whichever change is being worked on:

- `workbench/projects/litellm-gateway/Oracle A1 LiteLLM + Redis + Postgres Configuration (v2)/`
  → the gateway drop-in implements the account-separation, provider-fallback,
  backup and pinning rules.
- `workbench/projects/real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan/`
  → the video drop-in implements the cloud-only rule and the two-account split.

## Verified before shipping

- Both extracts are traceable to the source report: the constraints file to sections 0
  and 3.1, the references file to sections 1–4. Nothing was added that the report does
  not say.
- The constraint → drop-in mapping table was checked against the two prepared changes:
  every rule listed there appears in the destination file it names.

## Not done here

- **Nothing was re-verified.** These are the report's own claims, dated 25 December
  2026. The vendor-side facts inside them — model deprecation status, OCI specs,
  Kaggle queue behaviour, the tracker links — need re-checking before anyone relies
  on them.
- **No section of the report was dropped in the extract** except its narrative
  framing; the refinement backlog (section 5) stays in the report itself.
