import { readFileSync } from "node:fs";
import type { ExtensionAPI, ExtensionContext } from "@earendil-works/pi-coding-agent";

/**
 * Pi counterpart of hooks/context_guard.py: before every prompt it checks the context size and,
 * from the warning threshold on, asks the model to offer a handoff; from the alert threshold on,
 * to write it before new substantial work. Same thresholds and texts (guard.json). No model call,
 * no network; any error stays silent so the prompt always goes through.
 */

export interface GuardConfig {
  warnTokens: number;
  alertTokens: number;
  warnShareOfWindow: number;
  alertShareOfWindow: number;
  warnText: string;
  alertText: string;
  warnNotice: string;
  alertNotice: string;
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): GuardConfig {
  const config = JSON.parse(readFileSync(new URL("../guard.json", import.meta.url), "utf8")) as GuardConfig;
  for (const [key, name] of [["warnTokens", "HANDOFF_WARN_TOKENS"], ["alertTokens", "HANDOFF_ALERT_TOKENS"]] as const) {
    const value = env[name] ?? "";
    if (/^\d+$/.test(value) && Number(value) > 0) config[key] = Number(value);
  }
  return config;
}

/** Absolute thresholds, lowered for models whose context window is too small to ever reach them. */
export function thresholds(config: GuardConfig, contextWindow?: number): { warn: number; alert: number } {
  const window = contextWindow && contextWindow > 0 ? contextWindow : Infinity;
  return {
    warn: Math.min(config.warnTokens, Math.round(window * config.warnShareOfWindow)),
    alert: Math.min(config.alertTokens, Math.round(window * config.alertShareOfWindow)),
  };
}

function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (match, key: string) => (key in values ? String(values[key]) : match));
}

export function registerContextGuard(pi: Pick<ExtensionAPI, "on">, config: GuardConfig = loadConfig()): void {
  let previous = 0; // level of the last prompt in this session: 0 none, 1 warn, 2 alert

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
      const { warn, alert } = thresholds(config, usage.contextWindow);
      const level = usage.tokens >= alert ? 2 : usage.tokens >= warn ? 1 : 0;
      const before = previous;
      previous = level;
      if (level === 0 || (level === 1 && before >= 1)) return; // warning once, alert every prompt
      const values = {
        tokens: Math.round(usage.tokens / 1000),
        warn: Math.floor(warn / 1000),
        alert: Math.floor(alert / 1000),
        transcript: ctx.sessionManager.getSessionFile() ?? "not saved (in-memory session)",
      };
      if (level !== before && ctx.hasUI) {
        ctx.ui.notify(fill(level === 2 ? config.alertNotice : config.warnNotice, values), "warning");
      }
      return {
        message: {
          customType: "context-guard",
          content: fill(level === 2 ? config.alertText : config.warnText, values),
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
