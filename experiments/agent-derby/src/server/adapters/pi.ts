import path from 'node:path';
import type { ToolKind } from '../../shared/types.js';
import { errorKind, tryJson, type AgentAdapter, type AgentEvent, type EventParser } from './types.js';
import { home, locate, readVersion } from './locate.js';

/** Pi CLI JSONL parser. Flags follow `pi --help` on this machine (Pi 1.0.4). */
export class PiParser implements EventParser {
  private sessionId: string | undefined;
  private messageId = 0;
  private currentMessageId: string | undefined;
  private startedTools = new Set<string>();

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
      case 'session':
        this.sessionId = typeof event.id === 'string' ? event.id : undefined;
        return [{ type: 'init', ...(this.sessionId ? { sessionId: this.sessionId } : {}) }];
      case 'turn_start':
        return [{ type: 'turn' }, { type: 'thinking_active' }];
      case 'message_start': {
        const message = object(event.message);
        if (message.role === 'assistant') this.currentMessageId = `pi-message-${++this.messageId}`;
        return [];
      }
      case 'message_update':
        return this.messageUpdate(event);
      case 'message_end':
        return this.messageEnd(event.message);
      case 'tool_execution_start':
        return [this.toolStart(event)];
      case 'tool_execution_end':
        return this.toolEnd(event);
      case 'agent_settled':
        return [{ type: 'result', ok: !event.aborted }];
      case 'agent_end':
        if (event.willRetry) return [];
        return [];
      case 'error': {
        const message = String(event.message ?? event.error ?? 'Pi reported an error');
        return [{ type: 'error', message, kind: errorKind(message) }];
      }
      default:
        return [];
    }
  }

  private messageUpdate(event: Record<string, any>): AgentEvent[] {
    const update = object(event.assistantMessageEvent);
    const delta = typeof update.delta === 'string' ? update.delta : '';
    if (!delta || !this.currentMessageId) return [];
    if (update.type === 'text_delta') return [{ type: 'message', id: this.currentMessageId, text: delta, delta: true }];
    if (update.type === 'thinking_delta') return [{ type: 'thinking', id: this.currentMessageId, text: delta, delta: true }];
    return [];
  }

  private messageEnd(raw: unknown): AgentEvent[] {
    const message = object(raw);
    if (message.role !== 'assistant') return [];
    const id = this.currentMessageId ?? `pi-message-${++this.messageId}`;
    const events: AgentEvent[] = [];
    if (typeof message.model === 'string' && message.model) {
      events.push({ type: 'init', model: message.model, ...(this.sessionId ? { sessionId: this.sessionId } : {}) });
    }
    const text = textContent(message.content);
    if (text) events.push({ type: 'message', id, text });
    const usage = object(message.usage);
    const normalized: Record<string, number> = {};
    addNumber(normalized, 'input', usage.input);
    addNumber(normalized, 'output', usage.output);
    addNumber(normalized, 'cacheRead', usage.cacheRead);
    addNumber(normalized, 'cacheWrite', usage.cacheWrite);
    if (Object.keys(normalized).length) events.push({ type: 'usage', mode: 'add', usage: normalized });
    const cost = object(usage.cost);
    if (typeof cost.total === 'number' && Number.isFinite(cost.total)) events.push({ type: 'cost', usd: cost.total });
    if (message.stopReason === 'error' || message.stopReason === 'aborted') {
      events.push({ type: 'error', message: String(message.errorMessage ?? message.stopReason), kind: 'other' });
    }
    this.currentMessageId = undefined;
    return events;
  }

  private toolStart(event: Record<string, any>): AgentEvent {
    const id = String(event.toolCallId ?? `pi-tool-${this.startedTools.size}`);
    this.startedTools.add(id);
    const name = String(event.toolName ?? 'unknown');
    const args = object(event.args);
    return { type: 'tool_start', id, kind: toolKind(name), name, target: toolTarget(args) };
  }

  private toolEnd(event: Record<string, any>): AgentEvent[] {
    const id = String(event.toolCallId ?? `pi-tool-${this.startedTools.size}`);
    const name = String(event.toolName ?? 'unknown');
    const output = toolOutput(event.result);
    const events: AgentEvent[] = [];
    if (!this.startedTools.has(id)) {
      events.push({ type: 'tool_start', id, kind: toolKind(name), name, target: null, agoMs: typeof event.durationMs === 'number' ? event.durationMs : 0 });
    }
    events.push({ type: 'tool_end', id, ok: !event.isError, ...(output ? { output } : {}) });
    this.startedTools.delete(id);
    return events;
  }
}

function object(value: unknown): Record<string, any> {
  return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, any> : {};
}

function addNumber(target: Record<string, number>, key: string, value: unknown): void {
  if (typeof value === 'number' && Number.isFinite(value)) target[key] = value;
}

function textContent(value: unknown): string {
  if (typeof value === 'string') return value;
  if (!Array.isArray(value)) return '';
  return value.filter((part) => part?.type === 'text' && typeof part.text === 'string').map((part) => part.text).join('');
}

function toolOutput(value: unknown): string | undefined {
  const result = object(value);
  const content = textContent(result.content);
  return content || undefined;
}

function toolKind(name: string): ToolKind {
  const n = name.toLowerCase();
  if (/read|open/.test(n)) return 'read';
  if (/write|edit/.test(n)) return 'edit';
  if (/bash|shell|command|powershell/.test(n)) return 'command';
  if (/grep|find|search|ls/.test(n)) return 'search';
  if (/web|browser|fetch/.test(n)) return 'web';
  if (/plan|todo/.test(n)) return 'plan';
  if (/agent|delegate/.test(n)) return 'agent';
  return 'other';
}

function toolTarget(args: Record<string, unknown>): string | null {
  for (const key of ['command', 'path', 'file_path', 'query', 'url', 'pattern']) {
    if (typeof args[key] === 'string') return args[key] as string;
  }
  return null;
}

function splitModel(value: string): { provider: string | null; model: string } {
  const slash = value.indexOf('/');
  return slash > 0 ? { provider: value.slice(0, slash), model: value.slice(slash + 1) } : { provider: null, model: value };
}

function sessionPath(workspace: string): string {
  return path.join(workspace, '.git', 'agent-derby-pi-session.jsonl');
}

export const piAdapter: AgentAdapter = {
  id: 'pi',
  name: 'Pi',
  vendor: 'Pi',
  kind: 'builtin',
  color: '#f0a15a',
  installCommand: 'npm install -g @earendil-works/pi-coding-agent',
  docsUrl: 'https://pi.dev/',
  models: ['openrouter/openai/gpt-4.1-mini'],
  sandboxNote: 'Runs in Agent Derby’s workspace sandbox; the Pi session stays in the lane Git metadata.',
  async detect() {
    const found = locate('pi', 'AGENT_DERBY_PI_BIN');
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
    const { provider, model } = splitModel(ctx.model);
    const args = [
      '--mode', 'json',
      '--session', sessionPath(ctx.workspace),
      '--no-extensions', '--no-skills', '--no-prompt-templates', '--no-context-files', '--no-mcp',
    ];
    if (provider) args.push('--provider', provider);
    if (model) args.push('--model', model);
    if (ctx.effort) args.push('--thinking', ctx.effort);
    args.push('--print', '--', ctx.prompt);
    return { command: ctx.exe, args };
  },
  resume(ctx) {
    return this.start(ctx);
  },
  createParser() {
    return new PiParser();
  },
};

export { sessionPath, splitModel };
