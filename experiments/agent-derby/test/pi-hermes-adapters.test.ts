import { describe, expect, it } from 'vitest';
import type { AgentEvent, EventParser, StartContext } from '../src/server/adapters/types.js';
import { hermesAdapter, HermesParser } from '../src/server/adapters/hermes.js';
import { piAdapter, PiParser } from '../src/server/adapters/pi.js';

const context = (overrides: Partial<StartContext> = {}): StartContext => ({
  exe: '/usr/local/bin/agent',
  prompt: 'Create result.txt with the word ready.',
  workspace: '/tmp/agent-workspace',
  model: 'openrouter/openai/gpt-4.1-mini',
  options: {},
  effort: '',
  ...overrides,
});

const parse = (parser: EventParser, records: unknown[], stream: 'stdout' | 'stderr' = 'stdout'): AgentEvent[] =>
  records.flatMap((record) => parser.parse(typeof record === 'string' ? record : JSON.stringify(record), stream));

const of = <T extends AgentEvent['type']>(events: AgentEvent[], type: T) =>
  events.filter((event): event is Extract<AgentEvent, { type: T }> => event.type === type);

describe('Pi adapter', () => {
  it('starts a JSON session in the lane workspace with the shared prompt', () => {
    const spec = piAdapter.start(context());
    expect(spec.command).toBe('/usr/local/bin/agent');
    expect(spec.args).toContain('--mode');
    expect(spec.args).toContain('json');
    expect(spec.args).toContain('--provider');
    expect(spec.args).toContain('openrouter');
    expect(spec.args).toContain('--model');
    expect(spec.args).toContain('openai/gpt-4.1-mini');
    expect(spec.args).toContain('/tmp/agent-workspace/.git/agent-derby-pi-session.jsonl');
    expect(spec.args.at(-1)).toBe(context().prompt);
    expect(spec.args).toContain('--no-mcp');
    expect(spec.args).toContain('--no-skills');
  });

  it('reads session, tool, model, token, cache, cost, and result events', () => {
    const usage = { input: 100, output: 20, cacheRead: 30, cacheWrite: 5, totalTokens: 155, cost: { total: 0.02 } };
    const events = parse(new PiParser(), [
      { type: 'session', id: 'pi-session-1' },
      { type: 'tool_execution_start', toolCallId: 'call-1', toolName: 'bash', args: { command: 'pwd' } },
      { type: 'tool_execution_end', toolCallId: 'call-1', toolName: 'bash', isError: false, result: { content: [{ type: 'text', text: '/tmp' }] } },
      { type: 'message_end', message: { role: 'assistant', model: 'openai/gpt-4.1-mini', content: [{ type: 'text', text: 'Done.' }], usage } },
      { type: 'agent_settled', aborted: false },
    ]);
    expect(of(events, 'init')[0]).toMatchObject({ sessionId: 'pi-session-1' });
    expect(of(events, 'tool_start')[0]).toMatchObject({ id: 'call-1', kind: 'command', name: 'bash', target: 'pwd' });
    expect(of(events, 'tool_end')[0]).toMatchObject({ id: 'call-1', ok: true, output: '/tmp' });
    expect(of(events, 'message')[0]).toMatchObject({ text: 'Done.' });
    expect(of(events, 'usage')[0]).toMatchObject({ mode: 'add', usage: { input: 100, output: 20, cacheRead: 30, cacheWrite: 5 } });
    expect(of(events, 'cost')[0]).toMatchObject({ usd: 0.02 });
    expect(of(events, 'result')[0]).toMatchObject({ ok: true });
  });
});

describe('Hermes adapter', () => {
  it('starts isolated stream-json mode with the shared prompt on stdin', () => {
    const spec = hermesAdapter.start(context());
    expect(spec.command).toBe('/usr/local/bin/agent');
    expect(spec.args).toContain('stream-json');
    expect(spec.args).toContain('--query-file');
    expect(spec.args).toContain('-');
    expect(spec.args).toContain('--provider');
    expect(spec.args).toContain('openrouter');
    expect(spec.args).toContain('--model');
    expect(spec.args).toContain('openai/gpt-4.1-mini');
    expect(spec.stdin).toBe(context().prompt);
    expect(spec.args).toContain('--ignore-rules');
    expect(spec.args).toContain('--ignore-user-config');
  });

  it('resumes the same session and streams the follow-up through stdin', () => {
    const followup = 'Add a second line.';
    const spec = hermesAdapter.resume!({ ...context({ prompt: followup }), sessionId: 'hermes-session-1' });
    expect(spec.args).toContain('--resume');
    expect(spec.args).toContain('hermes-session-1');
    expect(spec.stdin).toBe(followup);
  });

  it('reads Hermes session, tools, text, usage, and result events', () => {
    const events = parse(new HermesParser(), [
      { type: 'system', subtype: 'init', model: 'openai/gpt-4.1-mini', session_id: 'hermes-session-1' },
      { type: 'tool_use', tool_call_id: 'call-1', name: 'terminal', input: { command: 'pwd' } },
      { type: 'tool_result', tool_call_id: 'call-1', name: 'terminal', output: '/tmp', duration_ms: 10, is_error: false },
      { type: 'text', text: 'Done.' },
      { type: 'result', session_id: 'hermes-session-1', exit_code: 0, text: 'Done.', tokens: { input: 100, output: 20, cache_read: 30, cache_write: 5 } },
    ]);
    expect(of(events, 'init')[0]).toMatchObject({ model: 'openai/gpt-4.1-mini', sessionId: 'hermes-session-1' });
    expect(of(events, 'tool_start')[0]).toMatchObject({ id: 'call-1', kind: 'command', name: 'terminal', target: 'pwd' });
    expect(of(events, 'tool_end')[0]).toMatchObject({ id: 'call-1', ok: true, output: '/tmp' });
    expect(of(events, 'message').map((event) => event.text).join('')).toBe('Done.');
    expect(of(events, 'usage')[0]).toMatchObject({ mode: 'add', usage: { input: 100, output: 20, cacheRead: 30, cacheWrite: 5 } });
    expect(of(events, 'result')[0]).toMatchObject({ ok: true, text: 'Done.' });
  });
});
