import assert from "node:assert/strict";
import { test } from "node:test";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { limit, loadConfig, registerContextGuard } from "../extensions/context-guard.js";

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

test("below the limit nothing is injected, there is no earlier offer", () => {
  const guard = setup();
  assert.equal(guard.prompt(150_000), undefined);
  assert.equal(guard.prompt(240_000), undefined);
  assert.deepEqual(guard.notices, []);
});

test("alert is hidden and carries tokens and the session file", () => {
  const first = setup().prompt(260_000);
  assert.equal(first?.message.display, false);
  assert.match(first!.message.content, /260k tokens/);
  assert.match(first!.message.content, /\/sessions\/chat\.jsonl/);
});

test("alert is injected on every prompt, notice only on the level change", () => {
  const guard = setup();
  assert.match(guard.prompt(260_000)!.message.content, /Write the handoff first.*word for word/);
  assert.match(guard.prompt(270_000)!.message.content, /Write the handoff first/);
  assert.equal(guard.notices.length, 1);
});

test("unknown usage after a compaction and a new session both reset the notice", () => {
  const guard = setup();
  guard.prompt(260_000);
  assert.equal(guard.prompt(null), undefined);
  assert.ok(guard.prompt(255_000));
  guard.newSession();
  assert.ok(guard.prompt(255_000));
  assert.equal(guard.notices.length, 3);
});

test("the limit is a share of any window, without cap", () => {
  const config = loadConfig({});
  assert.equal(limit(config, 200_000), 125_000);
  assert.equal(limit(config, 1_000_000), 625_000);
  assert.equal(limit(config, undefined), 250_000);
  assert.equal(setup().prompt(400_000, 1_000_000), undefined); // a 1M model is not stopped at 250k
  assert.match(setup().prompt(630_000, 1_000_000)!.message.content, /above the 625k limit/);
  assert.match(setup().prompt(130_000, 200_000)!.message.content, /above the 125k limit/);
});

test("environment overrides the limit and ignores junk", () => {
  assert.equal(limit(loadConfig({ HANDOFF_ALERT_TOKENS: "300000" }), 1_000_000), 300_000);
  assert.equal(loadConfig({ HANDOFF_ALERT_TOKENS: "-1" }).fixedTokens, undefined);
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
