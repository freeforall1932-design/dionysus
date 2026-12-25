# research — dated surveys and assessments

Each page answers one question on one day, states what was verified and what
was not, and is listed in `index.json` with `read_when`/`skip_when` so an agent
can skip it. Pages are not updated in place; a new question gets a new dated
page. Executed artefacts that back a page (patches, measurements, scripts) live
in a sibling folder named after the page's topic.

| Page | Question | Artefacts |
|---|---|---|
| `research/modding-engines-2026-10-14.md` | which modding/reverse-engineering repositories apply to the owner's game projects, and is there a SUGAR playbook anywhere | none here (survey; the REA experiment it motivated was migrated to `freeforall1932-design/shotgun-king-anew`) |
| `research/skills-repo-and-unified-2026-10-14.md` | does `universal-agent-context` compose with skills-repo's `unified` register; is skills-repo worth growing into a catalog; where should skills live | `research/skills-repo-compat/` — tested `compile.py` patch, re-run commands, measured sizes and hashes |
| `research/harness-skill-support-2026-10-14.md` | which coding-agent harnesses load real skill directories, which read files by path, which are paste-only — with the repository file and commit each fact was read from | none (feeds the profiles in the drop-in bundle) |
| `research/kazusa-town-2026-12-24.md` | what Kazusa/provider code is reusable, which upstream is current, and which parts of a 500-agent free-tier plan are safe or feasible | none (dated audit; no live provider or Colab verification) |
| `research/kazusa-local-first-authority-2026-12-24.md` | which upstream/downstream revisions matter, and whether central, distributed-inference, or consensus authority fits a local-first Kazusa prototype | none (dated comparison; redraw migration evidence and repository cleanup recorded) |
| `research/kazusa-implementation-feasibility-2026-12-24.md` | what is reusable on Kazusa, what needs a new overlay, and whether the proposed local/free-tier targets are feasible | none (static feasibility check; Node/dependency and live-runtime gates recorded) |
| `research/free-provider-integrations-2026-12-24.md` | which Gemini, OpenRouter, NVIDIA/NIM, and other provider integrations are actually present in Dionysus, pinned Kazusa, or linked Odysseus; how the awesome-freellm-apis catalog differs; what official public limits exist; and which account-specific quotas remain unresolved | mocked-only validation with fake credentials; no live provider/quota calls, real keys, Colab run, or large-scale feasibility test |
| `research/cloud-video-llm-gateway-handoff-2026-12-25.md` | which cloud carries the video-enhancement work and the LLM gateway: Colab vs Kaggle free-tier comparison, Oracle Cloud Always Free A1 specs, the multi-account IP separation rule, the hard constraints and rejected paths that must not be re-proposed, and the next-agent refinement backlog | dated survey only; no Colab/Kaggle run, no Oracle deploy, no live quota check. Staged companions live in `projects/real-video-enhancer/` and `projects/litellm-gateway/` |
| `research/repo-benefit-audit-2026-12-25.md` | which of the 62 repositories under `freeforall1932-design` needs or can benefit from the three Drive markdowns, judged from each repository's own source and commit authorship rather than from its name | dated survey only; no branch was pushed to any repository except `dionysus` (token scope), no repository was run, and no Colab/Kaggle/Oracle/provider was exercised. The two prepared patches live in `projects/litellm-gateway/odysseus/` and `projects/real-video-enhancer/koboldcpp/` |
