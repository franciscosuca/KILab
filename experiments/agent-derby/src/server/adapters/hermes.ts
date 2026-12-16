import path from 'node:path';
import type { ToolKind } from '../../shared/types.js';
import { errorKind, tryJson, type AgentAdapter, type AgentEvent, type EventParser, type StartContext } from './types.js';
import { home, locate, readVersion } from './locate.js';

/**
 * Hermes CLI. Uses `chat --format stream-json` for structured output and native
 * session IDs. Flags checked against Hermes Agent v1.0.2 on this machine.
 * `--ignore-user-config` and `--ignore-rules` disable personal customizations;
 * pass a provider/model explicitly for reproducible runs.
 */
export class HermesParser implements EventParser {
  parse(line: string, stream: 'stdout' | 'stderr'): AgentEvent[] {
    const event = tryJson(line);
    if (!event) {
      if (!line.trim()) return [];
      if (stream === 'stderr') {
        const kind = errorKind(line);
        if (kind !== 'other') return [{ type: 'error', message: line.trim(), kind }];
      }
      return [{ type: 'raw', text: line }];
    }

    switch (event.type) {
      case 'system':
        if (event.subtype === 'init') {
          return [{
            type: 'init',
            ...(typeof event.model === 'string' && event.model ? { model: event.model } : {}),
            ...(typeof event.session_id === 'string' && event.session_id ? { sessionId: event.session_id } : {}),
          }];
        }
        return [];
      case 'text':
        return typeof event.text === 'string' && event.text ? [{ type: 'message', text: event.text, delta: true }] : [];
      case 'tool_use': {
        const name = String(event.name ?? 'unknown');
        const input = event.input && typeof event.input === 'object' ? event.input as Record<string, unknown> : {};
        return [{
          type: 'tool_start',
          id: String(event.tool_call_id ?? `${name}-${Date.now()}`),
          kind: toolKind(name),
          name,
          target: toolTarget(input),
        }];
      }
      case 'tool_result': {
        const name = String(event.name ?? 'unknown');
        return [{
          type: 'tool_end',
          id: String(event.tool_call_id ?? `${name}-${Date.now()}`),
          ok: !event.is_error,
          ...(typeof event.output === 'string' ? { output: event.output } : {}),
          ...(typeof event.exit_code === 'number' ? { exitCode: event.exit_code } : {}),
        }];
      }
      case 'result': {
        const tokens = event.tokens && typeof event.tokens === 'object' ? event.tokens as Record<string, unknown> : {};
        const usage: AgentEvent[] = [];
        const values: Record<string, number> = {};
        addNumber(values, 'input', tokens.input);
        addNumber(values, 'output', tokens.output);
        addNumber(values, 'cacheRead', tokens.cache_read);
        addNumber(values, 'cacheWrite', tokens.cache_write);
        addNumber(values, 'reasoning', tokens.reasoning);
        if (Object.keys(values).length) usage.push({ type: 'usage', mode: 'add', usage: values });
        const failed = Number(event.exit_code) !== 0 || Boolean(event.error);
        return [
          ...usage,
          ...(typeof event.session_id === 'string' && event.session_id ? [{ type: 'init' as const, sessionId: event.session_id }] : []),
          { type: 'result', ok: !failed, ...(typeof event.text === 'string' ? { text: event.text } : {}), ...(event.error ? { error: String(event.error) } : {}) },
        ];
      }
      default:
        return [];
    }
  }
}

function addNumber(target: Record<string, number>, key: string, value: unknown): void {
  if (typeof value === 'number' && Number.isFinite(value)) target[key] = value;
}

function toolKind(name: string): ToolKind {
  const n = name.toLowerCase();
  if (/read|open|cat/.test(n)) return 'read';
  if (/write|edit|patch|file/.test(n)) return 'edit';
  if (/terminal|shell|command|bash/.test(n)) return 'command';
  if (/search|grep|find|glob/.test(n)) return 'search';
  if (/web|browser|fetch/.test(n)) return 'web';
  if (/plan|todo/.test(n)) return 'plan';
  if (/delegate|agent/.test(n)) return 'agent';
  return 'other';
}

function toolTarget(input: Record<string, unknown>): string | null {
  for (const key of ['command', 'path', 'file_path', 'query', 'url', 'pattern']) {
    if (typeof input[key] === 'string') return input[key] as string;
  }
  return null;
}

function splitModel(value: string): { provider: string | null; model: string } {
  const slash = value.indexOf('/');
  return slash > 0 ? { provider: value.slice(0, slash), model: value.slice(slash + 1) } : { provider: null, model: value };
}

function hermesHome(): string {
  return process.env.HERMES_HOME || home('.hermes');
}


function command(ctx: StartContext, sessionId?: string) {
  const selected = splitModel(ctx.model);
  const args = [
    'chat',
    '--query-file', '-',
    '--format', 'stream-json',
    '--in', ctx.workspace,
    '--no-restore-cwd',
    '--source', 'tool',
    '--ignore-user-config',
    '--ignore-rules',
  ];
  if (selected.provider) args.push('--provider', selected.provider);
  if (selected.model) args.push('--model', selected.model);
  if (ctx.effort) args.push('--reasoning', ctx.effort);
  if (sessionId) args.push('--resume', sessionId);
  return { command: ctx.exe, args, stdin: ctx.prompt };
}

export const hermesAdapter: AgentAdapter = {
  id: 'hermes',
  name: 'Hermes CLI',
  vendor: 'Nous Research',
  kind: 'builtin',
  color: '#b28cff',
  installCommand: 'https://hermes-agent.nousresearch.com/docs/',
  docsUrl: 'https://hermes-agent.nousresearch.com/docs/',
  models: ['openrouter/openai/gpt-4.1-mini'],
  sandboxNote: 'Runs in Agent Derby’s workspace sandbox; Hermes state writes are limited to its session database and logs.',
  efforts: ['minimal', 'low', 'medium', 'high', 'xhigh', 'max'],
  async detect() {
    const found = locate('hermes', 'AGENT_DERBY_HERMES_BIN');
    if (!found) return { installed: false, version: null, path: null, origin: null, auth: 'unknown', authDetail: null };
    return {
      installed: true,
      version: await readVersion(found.path),
      path: found.path,
      origin: found.origin,
      auth: 'unknown',
      authDetail: 'Sign-in depends on the selected provider and is checked when the run starts.',
    };
  },
  start(ctx) {
    return command(ctx);
  },
  resume(ctx) {
    return command(ctx, ctx.sessionId);
  },
  createParser() {
    return new HermesParser();
  },
  writablePaths() {
    const root = hermesHome();
    return [
      path.join(root, 'state.db'),
      path.join(root, 'state.db-wal'),
      path.join(root, 'state.db-shm'),
      path.join(root, 'state.db-journal'),
      path.join(root, 'logs'),
    ];
  },
};

export { splitModel };
