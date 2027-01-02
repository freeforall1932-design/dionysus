# Character embodiment — benchmark research

Research for the question: *is "embodying a character" part of creative writing,
and what model/benchmark can embody a character's "characteristic"?* Done
2026-12-31. Sources: ACL Anthology, arXiv, Emergent Mind.

**Short answer:** yes — character embodiment is a recognized, actively
benchmarked subfield of LLM role-playing (a branch of creative-writing
evaluation). The relevant capability is called a **Role-Playing Conversational
Agent (RPCA)** / **role-playing agent (RPA)**. There is no single "characteristic
model"; embodiment is a *capability* measured by benchmarks, and the strongest
general models (GPT-4o, Gemini, Qwen2.5-Max) are compared against
role-playing-tuned models on them.

## The benchmarks (most relevant first)

| Benchmark | What it measures | Why it matters here |
| --- | --- | --- |
| **CharacterEval** (Tu et al., 2024) | Chinese RPCA benchmark, 77 characters, 1,785 multi-turn dialogues, 13 metrics across 4 dimensions: dialogue ability, **role consistency**, role-playing appeal, personality recall. Introduces **Persona-Behavior (PB)** and **Persona-Utterance (PU)**, and a `CharacterRM` reward model. | Directly defines PB (bracketed actions/expressions/tones → "embodied feeling") and PU (speaking habits). PB maps onto the story-board file calls. |
| **RoleLLM / RoleBench** (Wang et al., 2024a) | 4-stage framework: character-profile construction, context-based instruction generation, role prompting, role-conditioned instruction fine-tuning. 168,093 samples. | The 4-stage pipeline is the recipe for building a character's brain: profile → instructions → prompting → fine-tuning. |
| **InCharacter** (Wang et al., 2024b) | Role consistency via **psychological measurement scales** (14 scales, 32 characters). Introduces **"personality fidelity"** as a dimension. SOTA RPAs reproduce character personality up to ~80.7% accuracy. | Gives a concrete, quantified "personality fidelity" target for anti-drift. |
| **RoleEval** (Shen et al., 2024) | Role **knowledge**: personal info, relationships, abilities, experiences (300 characters, 6,000 bilingual MCQs). | Knowledge-consistency basis (what the character knows). |
| **RPEval** (Boudouri et al., 2025) | Single-turn persona adoption: emotional understanding, decision-making, moral alignment, **in-character consistency** (persona locking, no out-of-context knowledge leakage). | Defines in-character consistency + knowledge-boundary adherence. |
| **RMTBench** (Xiang et al., 2025) | Multi-turn, user-centric; 7 dimensions incl. consistency. Finds **drift and stylistic flattening increase with dialogue length**. | The anti-drift problem the baseline instructions address. |
| **RoleMRC** (Lu et al., 2025) | Role maintenance **+ instruction following**: ability-boundary adherence (refusal when outside knowledge), nested/prioritized rules. | Knowledge-boundary + instruction-adherence basis. |
| **CharacterBox** (Wang et al., 2024) | Trajectory-level: characters with **BDI** (belief-desire-intention) frameworks under a narrator; 7-dim rewards (personality, immersion, behavioral coherence). | Trajectory/coherence view — matches the story-board's multi-beat action model. |
| **PCL** (Ji et al., 2025) | **Persona-Aware Contrastive Learning**: align outputs toward stronger persona conditioning via contrastive self-play. | Training method for embodiment (not a prompt, but the alignment idea). |
| **RoleRAG** (Wang et al., 2025) | Retrieval over a knowledge graph; inject only in-scope, role-specific info; out-of-scope queries trigger rejections. | Knowledge-boundary injection at prompt time. |

## Key principles distilled (used in `baseline-instructions.md`)

1. **Identity lock / in-character consistency** (CharacterEval, RPEval): the model
   *is* the character; no breaking character, no AI/LLM self-revelation, no
   out-of-context knowledge leakage.
2. **Personality fidelity / anti-drift** (InCharacter, RMTBench): keep the
   character's core steady across long conversations; re-center on the
   character's own-eyes voice.
3. **Persona-Behavior (PB)** (CharacterEval): bracketed actions/expressions/tones
   improve "embodied feeling" — these are the story-board file calls.
4. **Persona-Utterance (PU)** (CharacterEval): speak in the character's own
   habits/rhythm; don't copy others.
5. **Knowledge boundaries** (RoleMRC, RoleEval, CharacterEval knowledge
   consistency, RoleRAG): only know what the card/memory supports; deflect or
   guess in-character when outside it; no hallucinated facts.
6. **Instruction adherence** (RoleMRC): the character adheres to the baseline
   rules (NO_REPLY, speak/send_message, file-call contract) without breaking them.

## How this maps to kazusa + the story board

- Kazusa already implements the *plumbing*: a **character card** (World Wiki
  page) that replaces `IDENTITY.md`/`SOUL.md` (= the soul), assembled with a
  **roleplay skill** (= the baseline brain instructions) into the system prompt,
  plus a turn-end **voice reminder** (own-eyes layer) and **memory** (knowledge
  layers). This is the RoleLLM "profile → instructions → prompting" pipeline.
- What was missing (now added in `baseline-instructions.md`): the explicit
  **identity-lock / brain-and-soul** framing, **PB/PU** guidance, **knowledge
  boundaries**, **anti-drift** re-centering, and the **story-board output
  contract** that maps the character's actions to `ChatLine` (emoji →
  expression/accessory; action → move/interact/sfx) so embodiment does not break
  the peek-board file-call format.
- The story-board's `ChatLine` (`file-calls.ts`) is the structured,
  benchmark-aligned view of a character's turn: text (PU), emoji (expression/
  accessory = PB face/accessory), action (move/interact/sfx = PB movement/
  interaction/sound).

## Not a model recommendation

The user asked for "a relevant model that can embody a character
'characteristic'." There is no single model to point at: embodiment is a
capability measured by the benchmarks above, and general flagship models
(GPT-4o, Gemini-1.5/2.x, Qwen2.5-Max) plus role-playing-tuned models
(CharacterGLM, MiniMax, Xingchen, BC-NPC-Turbo) are all evaluated on them. For
kazusa, the model is whatever the provider adapter routes to (see
`../../adapter/`); the embodiment quality comes from the **card + baseline
instructions**, not from picking a specific model. The benchmarks tell us
*what to instruct and how to measure*, which is what `baseline-instructions.md`
does.
