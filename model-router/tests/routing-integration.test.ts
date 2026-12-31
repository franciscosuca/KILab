import { afterAll, beforeAll, beforeEach, describe, expect, test } from 'bun:test';
import type { Api, Model } from '@earendil-works/pi-ai';
import type { ExtensionContext } from '@earendil-works/pi-coding-agent';
import { routeVirtualModelRequest, type RouterProviderState } from '../extensions/provider';

let server: ReturnType<typeof Bun.serve>;
let label = 'easy';
let classifierCalls = 0;
let classifierRequests: Record<string, unknown>[] = [];

beforeAll(() => {
  server = Bun.serve({
    port: 0,
    async fetch(request) {
      classifierCalls++;
      const body = await request.json() as Record<string, unknown>;
      classifierRequests.push(body);
      return Response.json({
        model_instance_id: 'qwen3.5-2b',
        output: [{ type: 'message', content: label }],
      });
    },
  });
  process.env.PHASE2_BIONIC_ENDPOINT = `http://127.0.0.1:${server.port}/api/v1/chat`;
});

afterAll(() => {
  delete process.env.PHASE2_BIONIC_ENDPOINT;
  server?.stop(true);
});

const physical = (provider: string, id: string): Model<Api> => ({
  provider,
  id,
  name: id,
  api: 'openai-completions' as Api,
  baseUrl: 'http://127.0.0.1:1/v1',
  reasoning: false,
  input: ['text'],
  cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
  contextWindow: 262_144,
  maxTokens: 4096,
});

const models = {
  muse: physical('lm-studio', 'meta/muse-glimmer-1.5'),
  terra: physical('openai', 'gpt-6.1-terra'),
  astra: physical('openai', 'gpt-6.3-astra'),
  luna: physical('openai', 'gpt-6-luna'),
};

const registry = {
  find(provider: string, id: string) {
    return Object.values(models).find((model) => model.provider === provider && model.id === id);
  },
  hasConfiguredAuth() { return true; },
};

const profile = {
  low: { model: 'lm-studio/meta/muse-glimmer-1.5', fallbacks: ['openai/gpt-6-luna'] },
  medium: { model: 'openai/gpt-6.1-terra' },
  high: { model: 'openai/gpt-6.3-astra' },
};

const newState = (): RouterProviderState<ExtensionContext> => ({
  lastRegisteredModels: '',
  currentConfig: {
    classifierModel: { model: 'bionic/qwen3.5-2b' },
    profiles: { default: profile },
  },
  currentModelRegistry: registry as RouterProviderState['currentModelRegistry'],
  lastExtensionContext: undefined,
  selectedProfile: undefined,
  routerEnabled: false,
  lastDecision: undefined,
  thinkingByProfile: {},
  pinnedTierByProfile: {},
  accumulatedCost: 0,
  modelCooldowns: new Map(),
});

const ctx = {
  modelRegistry: registry,
  sessionManager: { getBranch: () => [], getSessionId: () => 'phase2-test' },
  ui: { setStatus() {}, setWidget() {}, theme: { fg: (_color: string, text: string) => text }, notify() {} },
} as unknown as ExtensionContext;

const actions = {
  persistState() {},
  recordDebugDecision() {},
  getThinkingOverride() { return undefined; },
  updateStatus() {},
  syncPiThinkingLevel() {},
};

const request = (reason: 'user' | 'continuation' | 'retry' | 'direct' = 'user') => ({
  model: physical('router', 'default'),
  thinkingLevel: 'off' as const,
  reason,
  messages: [{ role: 'user' as const, content: 'synthetic task', timestamp: Date.now() }],
});

describe('router virtual-model integration', () => {
  beforeEach(() => {
    classifierCalls = 0;
    classifierRequests = [];
  });

  test.each([
    ['easy', 'lm-studio', 'meta/muse-glimmer-1.5'],
    ['medium', 'openai', 'gpt-6.1-terra'],
    ['hard', 'openai', 'gpt-6.3-astra'],
  ] as const)('classifies %s and selects the configured model', async (value, provider, id) => {
    label = value;
    const result = await routeVirtualModelRequest(request(), ctx, newState(), actions);
    expect(result.model.provider).toBe(provider);
    expect(result.model.id).toBe(id);
    expect(classifierCalls).toBe(1);
    expect(classifierRequests[0]).toMatchObject({
      model: 'qwen3.5-2b',
      reasoning: 'off',
      temperature: 0,
      stream: false,
      store: false,
    });
  });

  test('classifier failure rejects before resolving or dispatching an answer model', async () => {
    label = '()';
    let targetLookups = 0;
    const noDispatchRegistry = {
      ...registry,
      find() { targetLookups++; return undefined; },
    };
    const state = newState();
    state.currentModelRegistry = noDispatchRegistry as RouterProviderState['currentModelRegistry'];
    await expect(routeVirtualModelRequest(request(), { ...ctx, modelRegistry: noDispatchRegistry } as ExtensionContext, state, actions))
      .rejects.toThrow('invalid label');
    expect(classifierCalls).toBe(2);
    expect(targetLookups).toBe(0);
  });

  test.each(['who are you?', 'what model are you running?'])('routes %s to the configured low model', async (question) => {
    label = 'easy';
    const result = await routeVirtualModelRequest({
      ...request(), messages: [{ role: 'user', content: question, timestamp: Date.now() }],
    }, ctx, newState(), actions);
    expect(result.model.provider).toBe('lm-studio');
    expect(result.model.id).toBe('meta/muse-glimmer-1.5');
    expect(String(classifierRequests[0].input)).toContain(JSON.stringify(question));
  });

  test('tool continuation preserves the selected model and does not reclassify', async () => {
    label = 'medium';
    const state = newState();
    const first = await routeVirtualModelRequest(request(), ctx, state, actions);
    const continued = await routeVirtualModelRequest({
      ...request('continuation'),
      state: first.state,
      previous: { model: first.model, thinkingLevel: first.thinkingLevel },
      messages: [
        { role: 'user', content: 'synthetic task', timestamp: Date.now() },
        { role: 'toolResult', toolName: 'test_tool', toolCallId: 'c1', content: [{ type: 'text', text: 'ok' }], isError: false, timestamp: Date.now() },
      ],
    }, ctx, state, actions);
    expect(first.model.id).toBe('gpt-6.1-terra');
    expect(continued.model.id).toBe('gpt-6.1-terra');
    expect(classifierCalls).toBe(1);
  });

  test('only an unavailable Muse target moves the retry to configured Luna', async () => {
    label = 'easy';
    const state = newState();
    const first = await routeVirtualModelRequest(request(), ctx, state, actions);
    const retry = await routeVirtualModelRequest({
      ...request('retry'),
      state: first.state,
      previous: { model: first.model, thinkingLevel: first.thinkingLevel },
      failed: {
        model: first.model,
        thinkingLevel: first.thinkingLevel,
        message: {
          role: 'assistant', provider: first.model.provider, model: first.model.id,
          api: first.model.api, content: [], timestamp: Date.now(), stopReason: 'error',
          errorMessage: 'mock Muse unavailable', usage: { input: 0, output: 0, totalTokens: 0, cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 } },
        } as never,
      },
    }, ctx, state, actions);
    expect(first.model.id).toBe('meta/muse-glimmer-1.5');
    expect(retry.model.id).toBe('gpt-6-luna');
    expect(classifierCalls).toBe(1);
  });
});
