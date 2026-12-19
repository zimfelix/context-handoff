import assert from "node:assert/strict";
import { test } from "node:test";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { loadConfig, registerContextGuard, thresholds } from "../extensions/context-guard.js";

type Handler = (event: unknown, ctx: ExtensionContext) => unknown;
type Injected = { message: { customType: string; content: string; display: boolean } } | undefined;

function setup(env: NodeJS.ProcessEnv = {}) {
  const handlers = new Map<string, Handler>();
  const pi = {
    on(event: string, handler: unknown) {
      handlers.set(event, handler as Handler);
      return () => {};
    },
  } as unknown as Pick<ExtensionAPI, "on">;
  registerContextGuard(pi, loadConfig(env));
  const notices: string[] = [];
  let usage: { tokens: number | null; contextWindow: number; percent: number | null } | undefined;
  const ctx = {
    hasUI: true,
    ui: { notify: (text: string) => notices.push(text) },
    getContextUsage: () => usage,
    sessionManager: { getSessionFile: () => "/sessions/chat.jsonl" },
  } as unknown as ExtensionContext;
  return {
    notices,
    prompt(tokens: number | null, contextWindow = 400_000): Injected {
      usage = { tokens, contextWindow, percent: null };
      return handlers.get("before_agent_start")!({ type: "before_agent_start" }, ctx) as Injected;
    },
    newSession() {
      handlers.get("session_start")!({ type: "session_start" }, ctx);
    },
  };
}

test("below the warning threshold nothing is injected", () => {
  const guard = setup();
  assert.equal(guard.prompt(150_000), undefined);
  assert.deepEqual(guard.notices, []);
});

test("warning is injected once, hidden, with the session file, plus one notice", () => {
  const guard = setup();
  const first = guard.prompt(210_000);
  assert.equal(first?.message.display, false);
  assert.match(first!.message.content, /210k tokens/);
  assert.match(first!.message.content, /\/sessions\/chat\.jsonl/);
  assert.equal(guard.prompt(220_000), undefined);
  assert.equal(guard.notices.length, 1);
});

test("alert is injected on every prompt, notice only on the level change", () => {
  const guard = setup();
  assert.match(guard.prompt(260_000)!.message.content, /Write the handoff first.*word for word/);
  assert.match(guard.prompt(270_000)!.message.content, /Write the handoff first/);
  assert.equal(guard.notices.length, 1);
});

test("unknown usage after a compaction and a new session both reset the warning", () => {
  const guard = setup();
  guard.prompt(210_000);
  assert.equal(guard.prompt(null), undefined);
  assert.ok(guard.prompt(205_000));
  guard.newSession();
  assert.ok(guard.prompt(205_000));
});

test("small context windows lower the thresholds, large ones keep them", () => {
  const config = loadConfig({});
  assert.deepEqual(thresholds(config, 200_000), { warn: 100_000, alert: 125_000 });
  assert.deepEqual(thresholds(config, 1_000_000), { warn: 200_000, alert: 250_000 });
  assert.deepEqual(thresholds(config, undefined), { warn: 200_000, alert: 250_000 });
  assert.match(setup().prompt(110_000, 200_000)!.message.content, /warning threshold 100k/);
});

test("environment overrides the thresholds and ignores junk", () => {
  const config = loadConfig({ HANDOFF_WARN_TOKENS: "50000", HANDOFF_ALERT_TOKENS: "-1" });
  assert.deepEqual([config.warnTokens, config.alertTokens], [50_000, 250_000]);
});

test("a failing context never blocks the prompt", () => {
  const handlers = new Map<string, Handler>();
  const pi = { on: (e: string, h: unknown) => handlers.set(e, h as Handler) } as unknown as Pick<ExtensionAPI, "on">;
  registerContextGuard(pi, loadConfig({}));
  const broken = { getContextUsage: () => { throw new Error("boom"); } } as unknown as ExtensionContext;
  const warn = console.warn;
  console.warn = () => {};
  try {
    assert.equal(handlers.get("before_agent_start")!({}, broken), undefined);
  } finally {
    console.warn = warn;
  }
});
