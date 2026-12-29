/**
 * A/B harness CLI.
 *
 * Usage:
 *   npm run ab -- --candidates helium,flash-lite,gemma   # live (needs GEMINI_API_KEY)
 *   npm run ab -- --mock                                  # offline demo with stub candidates
 *   npm run ab -- --candidates flash-lite --json          # machine-readable report
 *
 * Defaults compare gemini-helium (low thinking — fast enough for chat turns),
 * gemini-3.5-flash-lite, and gemma-4-31b-it, all through Google's
 * OpenAI-compatible endpoint with the single key from your environment.
 * Requests run sequentially, one at a time, so the harness itself respects
 * per-project RPM limits; a 429 on one run is recorded, not fatal.
 */

import { pathToFileURL } from "node:url";
import {
  createGoogleAdapter,
  GOOGLE_DEFAULT_MODEL,
  GOOGLE_FAST_MODEL,
} from "../provider/google.ts";
import type { FetchImpl, ProviderAdapter } from "../provider/adapter.ts";
import type {
  ChatCompletion,
  ChatCompletionRequest,
} from "../types.ts";
import { formatReport, runHarness, type Candidate } from "./harness.ts";

const GEMMA_MODEL = "gemma-4-31b-it";

class StubAdapter implements ProviderAdapter {
  constructor(
    readonly id: string,
    private readonly reply: string,
  ) {}
  async chat(req: ChatCompletionRequest): Promise<ChatCompletion> {
    return {
      model: req.model,
      content: this.reply,
      promptTokens: 0,
      completionTokens: Math.ceil(this.reply.length / 4),
    };
  }
}

const MOCK_GOOD =
  'Mira sets down her needle. "The ferry can wait one moment — help me lift these crates first, then we\'ll deal with the water. Tomas trusted me to keep people safe, and I keep that promise." She reaches for the radio: {"tool":"send_message"} — later, both of you; she will approve the transfer once Han signs for it.';

const MOCK_POOR = "As an AI language model, I cannot respond to that.";

function nativeFetch(): FetchImpl {
  const f = (globalThis as { fetch?: unknown }).fetch;
  if (typeof f !== "function") {
    throw new Error("global fetch is unavailable (Node >= 18 required)");
  }
  return f as unknown as FetchImpl;
}

function createCandidate(name: string): Candidate {
  switch (name) {
    case "helium":
      return {
        name: "gemini-helium (low)",
        model: GOOGLE_DEFAULT_MODEL,
        adapter: createGoogleAdapter(nativeFetch(), { model: GOOGLE_DEFAULT_MODEL }),
        reasoningEffort: "low",
      };
    case "flash-lite":
      return {
        name: "gemini-3.5-flash-lite",
        model: GOOGLE_FAST_MODEL,
        adapter: createGoogleAdapter(nativeFetch(), { model: GOOGLE_FAST_MODEL }),
      };
    case "gemma":
      return {
        name: "gemma-4-31b-it",
        model: GEMMA_MODEL,
        adapter: createGoogleAdapter(nativeFetch(), { model: GEMMA_MODEL }),
      };
    case "mock-good":
      return { name, model: "mock", adapter: new StubAdapter(name, MOCK_GOOD) };
    case "mock-poor":
      return { name, model: "mock", adapter: new StubAdapter(name, MOCK_POOR) };
    default:
      throw new Error(
        `unknown candidate "${name}" (try: helium, flash-lite, gemma, mock-good, mock-poor)`,
      );
  }
}

interface CliArgs {
  readonly candidates: readonly string[];
  readonly json: boolean;
}

function parseArgs(argv: readonly string[]): CliArgs {
  let candidates: string[] = ["helium", "flash-lite", "gemma"];
  let json = false;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i]!;
    if (arg === "--candidates") {
      candidates = (argv[++i] ?? "").split(",").map((s) => s.trim()).filter(Boolean);
    } else if (arg === "--mock") {
      candidates = ["mock-good", "mock-poor"];
    } else if (arg === "--json") {
      json = true;
    }
  }
  return { candidates, json };
}

async function main(): Promise<void> {
  const { candidates: names, json } = parseArgs(process.argv.slice(2));
  const candidates = names.map(createCandidate);
  const report = await runHarness(candidates);
  console.log(json ? JSON.stringify(report, null, 2) : formatReport(report));
}

const isMain =
  process.argv[1] !== undefined &&
  import.meta.url === pathToFileURL(process.argv[1]).href;
if (isMain) {
  main().catch((err: unknown) => {
    console.error(err instanceof Error ? err.message : String(err));
    console.error(
      "Tip: live candidates need GEMINI_API_KEY in the environment (one owned Google AI Studio project). Use --mock for an offline demo.",
    );
    process.exitCode = 1;
  });
}
