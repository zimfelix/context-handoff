import { readFileSync } from "node:fs";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";

/**
 * Pi counterpart of hooks/context_guard.py: before every prompt it checks the context size and,
 * from the limit on, asks the model to write a handoff before new substantial work. Same limit
 * and texts (guard.json). No model call,
 * no network; any error stays silent so the prompt always goes through.
 */

export interface GuardConfig {
  alertShareOfWindow: number;
  defaultWindow: number;
  fixedTokens?: number;
  alertText: string;
  alertNotice: string;
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): GuardConfig {
  const config = JSON.parse(readFileSync(new URL("../guard.json", import.meta.url), "utf8")) as GuardConfig;
  const value = env.HANDOFF_ALERT_TOKENS ?? "";
  if (/^\d+$/.test(value) && Number(value) > 0) config.fixedTokens = Number(value);
  return config;
}

/** Share of the model's context window, no absolute cap; a fixed limit never exceeds it. */
export function limit(config: GuardConfig, contextWindow?: number): number {
  const window = contextWindow && contextWindow > 0 ? contextWindow : config.defaultWindow;
  const share = Math.round(window * config.alertShareOfWindow);
  return config.fixedTokens ? Math.min(config.fixedTokens, share) : share;
}

function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => (key in values ? String(values[key]) : match));
}

export function registerContextGuard(pi: Pick<ExtensionAPI, "on">, config: GuardConfig = loadConfig()): void {
  let previous = 0; // level of the last prompt in this session: 0 below, 1 above the limit

  pi.on("session_start", () => {
    previous = 0;
  });

  pi.on("before_agent_start", (_event, ctx: ExtensionContext) => {
    try {
      const usage = ctx.getContextUsage();
      if (!usage || usage.tokens == null) {
        previous = 0; // unknown right after a compaction: start over
        return;
      }
      const alert = limit(config, usage.contextWindow);
      const level = usage.tokens >= alert ? 1 : 0;
      const before = previous;
      previous = level;
      if (level === 0) return;
      const values = {
        tokens: Math.round(usage.tokens / 1000),
        alert: Math.floor(alert / 1000),
        transcript: ctx.sessionManager.getSessionFile() ?? "not saved (in-memory session)",
      };
      if (level !== before && ctx.hasUI) {
        ctx.ui.notify(fill(config.alertNotice, values), "warning");
      }
      return {
        message: {
          customType: "context-guard",
          content: fill(config.alertText, values),
          display: false,
        },
      };
    } catch (error) {
      console.warn("[context-guard] skipped:", error);
      return;
    }
  });
}

export default function (pi: ExtensionAPI): void {
  registerContextGuard(pi);
}
