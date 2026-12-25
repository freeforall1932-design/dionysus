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

## The retention decision — kept, not deleted

**No application repository owns this report, and that is deliberate.** The survey of
all 62 `freeforall1932-design` repositories found no home for it:

- It is not a *procedure* — there is nothing to run, deploy or test in it.
- Its content **spans** three destinations: the LiteLLM gateway (Odysseus), the
  video runbook (KoboldCpp) and the account/platform rules that constrain both.
- Its two halves are already owned: the *procedure* halves went to
  `odysseus-fork-but-api-dev` and `koboldcpp`; only the *context* is left.
- A report that is owned by nobody is exactly what should not be deleted. It is the
  only place that records **why** a path was rejected, so a future agent does not
  re-propose local-GPU encoding, a GitHub-Actions encoding target, or a
  datacenter VPN/rotating-IP proxy.

So: **retained**, as dated cross-repository provenance and travelling constraints —
not as a pending task, and not as a third application change. Keeping it costs one
file; deleting it would lose the rejection history that keeps the other two honest.

### Section 5 — the consolidated backlog is now fully represented

The report's section 5 ("Refinement Backlog for Next Agent") carries four items.
Each is now traceable into a prepared drop-in, so nothing is lost by keeping the
report:

| Section 5 item | Where it lives now |
|---|---|
| 1. Verify the `cosign` signature and the active OpenAI/Gemini slugs | `odysseus-fork-but-api-dev` → `WORKLIST.md` **F1** |
| 2. Add an `asyncio`/Redis worker queue upstream of LiteLLM, with backoff, jitter and Batch API dispatch | `odysseus-fork-but-api-dev` → `WORKLIST.md` **F3** |
| 3. Test the RVE runbook's Cell 2 (`requirements.txt` and `--help`) in Colab PAYG or Kaggle | `koboldcpp` → `real-video-enhancer/BACKLOG.md` **V-0**, and the **CP-0** gate in `PLAN.md` |
| 4. Set up daily off-VM `pg_dump` backups | `odysseus-fork-but-api-dev` → `WORKLIST.md` **F2** |

The report therefore remains the single index for *why* those items exist, and the
two drop-ins remain the place where they get done.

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
