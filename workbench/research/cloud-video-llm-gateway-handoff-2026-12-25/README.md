# Travelling constraints — the consolidated handoff report

The report itself is the sibling file `cloud-video-llm-gateway-handoff-2026-12-25.md`
in the parent folder — a dated decision record, which is why it lives in `research/`
and not in an application repository. This folder holds the part of it that has to
travel with the other two changes.

| File | What it is |
|---|---|
| `drop-in/constraints/CONSTRAINTS.md` | section 0's hard constraints and rejected architectures, section 3's ban triggers, and a table mapping **each constraint to the drop-in that implements it** |
| `drop-in/constraints/REFERENCES.md` | the lookup half — Colab vs Kaggle limits, Oracle Always Free specs, the model deprecation watch, the upstream Colab repository inventory, the verified URL table |
| `drop-in/APPLY.md` | why this file proposes no repository change, and how to use the constraints alongside the other two changes |
| `drop-in/MANIFEST.sha256` | a sha256 for both extracts |

## Why there is no patch here

The handoff report is a **record of decisions and rejections**, not a procedure. Its
value decays with age if it lives in a repository that changes; as a dated research page
it stays citable. So the report stays here, and what leaves this folder is only the
content that has to travel: the hard constraints, the rejected paths, the account
rules, and the reference tables.

## The two changes that consume it

| Prepared change | Folder | Implements |
|---|---|---|
| `odysseus-fork-but-api-dev` | `workbench/projects/litellm-gateway/Oracle A1 LiteLLM + Redis + Postgres Configuration (v2)/` | account separation, provider fallback, off-VM backups, image pinning, active model slugs |
| `koboldcpp` | `workbench/projects/real-video-enhancer/REAL-Video-Enhancer Colab & Kaggle Execution Plan/` | cloud-only video compute, the Colab-commercial / Kaggle-personal split |

The constraint → drop-in mapping table in `drop-in/constraints/CONSTRAINTS.md` is the
authoritative list; it was checked against both prepared changes.

## Not verified here

These are the report's own claims, dated 25 December 2026. The model deprecation
status, the OCI specs, the Kaggle queue behaviour and the tracker links all need
re-checking before anyone relies on them.
