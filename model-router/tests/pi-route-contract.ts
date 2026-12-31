import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import type { Api, Model } from '@earendil-works/pi-ai';
import type { ExtensionAPI, ExtensionContext } from '@earendil-works/pi-coding-agent';
import { routeVirtualModelRequest, rewriteRoutedPayload, type RouterProviderState } from '../extensions/provider';

const physical = (provider: string, id: string): Model<Api> => ({
  provider, id, name: id, api: 'openai-completions' as Api,
  baseUrl: 'http://127.0.0.1:1/v1', reasoning: false, input: ['text'],
  cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
  contextWindow: 262_144, maxTokens: 4096,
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
  currentConfig: { classifierModel: { model: 'bionic/qwen3.5-2b' }, profiles: { default: profile } },
  currentModelRegistry: registry as RouterProviderState['currentModelRegistry'],
  lastExtensionContext: undefined, selectedProfile: undefined, routerEnabled: false,
  lastDecision: undefined, thinkingByProfile: {}, pinnedTierByProfile: {},
  accumulatedCost: 0, modelCooldowns: new Map(),
});
const ctx = {
  modelRegistry: registry,
  sessionManager: { getBranch: () => [], getSessionId: () => 'phase2-private-test' },
  ui: { setStatus() {}, setWidget() {}, theme: { fg: (_c: string, text: string) => text }, notify() {} },
} as unknown as ExtensionContext;
const actions = {
  persistState() {}, recordDebugDecision() {}, getThinkingOverride() { return undefined; },
  updateStatus() {}, syncPiThinkingLevel() {},
};
const request = (reason: 'user' | 'continuation' | 'retry' | 'direct' = 'user') => ({
  model: physical('router', 'default'), thinkingLevel: 'off' as const, reason,
  messages: [{ role: 'user' as const, content: 'Synthetic Phase 2 test request', timestamp: Date.now() }],
});

export default async function (_pi: ExtensionAPI) {
  if (process.env.PHASE2_TEST_REAL_BIONIC === '1') {
    delete process.env.PHASE2_BIONIC_ENDPOINT;
    const realRequest = {
      ...request(),
      messages: [{ role: 'user' as const, content: 'Implement a Python function that advances a date by N business days while skipping a supplied set of holidays, and add tests for weekends, holidays, and zero.', timestamp: Date.now() }],
    };
    const result = await routeVirtualModelRequest(realRequest, ctx, newState(), actions);
    assert.equal(result.model.provider, 'openai');
    assert.equal(result.model.id, 'gpt-6.1-terra');
    process.stdout.write('PASS: real local Qwen3.5 2B classified the fixed medium task and Pi route selected mocked Terra.\n');
    process.exit(0);
  }
  let label = 'easy';
  let responseModel = 'qwen3.5-2b';
  let delayMs = 0;
  let calls = 0;
  const server = createServer((req, res) => {
    calls++;
    let body = '';
    req.on('data', (chunk) => { body += chunk; });
    req.on('end', () => {
      const parsed = JSON.parse(body) as Record<string, unknown>;
      assert.equal(parsed.model, 'qwen3.5-2b');
      assert.equal(parsed.reasoning, 'off');
      assert.equal(parsed.temperature, 0);
      assert.equal(parsed.stream, false);
      assert.equal(parsed.store, false);
      setTimeout(() => {
        if (res.destroyed) return;
        res.writeHead(200, { 'content-type': 'application/json' });
        res.end(JSON.stringify({ model_instance_id: responseModel, output: [{ type: 'message', content: label }] }));
      }, delayMs);
    });
  });
  await new Promise<void>((resolve) => server.listen(0, '127.0.0.1', resolve));
  const address = server.address();
  if (!address || typeof address === 'string') throw new Error('test server did not bind');
  process.env.PHASE2_BIONIC_ENDPOINT = `http://127.0.0.1:${address.port}/api/v1/chat`;

  try {
    const routerSection = '<model>\nYou are powered by the model Router default (id: default, provider: router).\n</model>';
    const model = { id: 'target', name: 'Target', provider: 'provider-a' };
    const input = { model: 'target', messages: [{ role: 'system', content: `prefix\n${routerSection}` }, { role: 'user', content: routerSection }] };
    const rewritten = rewriteRoutedPayload(input, model) as typeof input;
    assert.match(rewritten.messages[0].content, /Target \(id: target, provider: provider-a\)/);
    assert.equal(rewritten.messages[1].content, routerSection, 'never rewrite user content');
    assert.equal(input.messages[0].content, `prefix\n${routerSection}`, 'do not mutate payload');
    assert.equal((rewriteRoutedPayload({ ...input, model: 'other' }, model) as typeof input).messages[0].content, input.messages[0].content);
    const anthropic = rewriteRoutedPayload({ model: 'target', system: [{ type: 'text', text: routerSection }] }, model) as { system: { text: string }[] };
    assert.match(anthropic.system[0].text, /provider: provider-a/);
    const second = rewriteRoutedPayload({ ...input, model: 'second' }, { id: 'second', name: 'second', provider: 'provider-b' }) as typeof input;
    assert.match(second.messages[0].content, /second \(provider: provider-b\)/, 'retry identity follows the new target');

    for (const [value, provider, id] of [
      ['easy', 'lm-studio', 'meta/muse-glimmer-1.5'],
      ['medium', 'openai', 'gpt-6.1-terra'],
      ['hard', 'openai', 'gpt-6.3-astra'],
    ] as const) {
      label = value;
      const result = await routeVirtualModelRequest(request(), ctx, newState(), actions);
      assert.equal(`${result.model.provider}/${result.model.id}`, `${provider}/${id}`);
    }
    assert.equal(calls, 3, 'one classifier request per automatic turn');

    label = '()';
    let answerLookups = 0;
    const noDispatchRegistry = { ...registry, find() { answerLookups++; return undefined; } };
    const failedState = newState();
    failedState.currentModelRegistry = noDispatchRegistry as RouterProviderState['currentModelRegistry'];
    await assert.rejects(
      routeVirtualModelRequest(request(), { ...ctx, modelRegistry: noDispatchRegistry } as ExtensionContext, failedState, actions),
      /invalid label/i,
    );
    assert.equal(answerLookups, 0, 'classifier failure resolves no answer model');
    assert.equal(calls, 5);

    responseModel = 'unexpected-instance';
    await assert.rejects(
      routeVirtualModelRequest(request(), { ...ctx, modelRegistry: noDispatchRegistry } as ExtensionContext, failedState, actions),
      /wrong model/i,
    );
    assert.equal(answerLookups, 0, 'wrong model response resolves no answer model');
    assert.equal(calls, 6);
    responseModel = 'qwen3.5-2b';

    delayMs = 5_500;
    await assert.rejects(
      routeVirtualModelRequest(request(), { ...ctx, modelRegistry: noDispatchRegistry } as ExtensionContext, failedState, actions),
      /timeout|abort/i,
    );
    assert.equal(answerLookups, 0, 'classifier timeout resolves no answer model');
    assert.equal(calls, 7);
    delayMs = 0;

    const oversized = {
      ...request(),
      messages: [{ role: 'user' as const, content: 'x'.repeat(16_001), timestamp: Date.now() }],
    };
    await assert.rejects(
      routeVirtualModelRequest(oversized, { ...ctx, modelRegistry: noDispatchRegistry } as ExtensionContext, failedState, actions),
      /too large/i,
    );
    assert.equal(answerLookups, 0, 'oversized classifier input resolves no answer model');
    assert.equal(calls, 7, 'oversized request is rejected before Bionic HTTP');

    label = 'medium';
    const continuationState = newState();
    const first = await routeVirtualModelRequest(request(), ctx, continuationState, actions);
    const continued = await routeVirtualModelRequest({
      ...request('continuation'), state: first.state,
      previous: { model: first.model, thinkingLevel: first.thinkingLevel },
      messages: [
        { role: 'user', content: 'Synthetic Phase 2 test request', timestamp: Date.now() },
        { role: 'toolResult', toolName: 'synthetic_tool', toolCallId: 'c1', content: [{ type: 'text', text: 'ok' }], isError: false, timestamp: Date.now() },
      ],
    }, ctx, continuationState, actions);
    assert.equal(continued.model.id, 'gpt-6.1-terra');
    assert.equal(calls, 8, 'tool continuation does not reclassify');

    label = 'easy';
    const retryState = newState();
    const muse = await routeVirtualModelRequest(request(), ctx, retryState, actions);
    const luna = await routeVirtualModelRequest({
      ...request('retry'), state: muse.state,
      previous: { model: muse.model, thinkingLevel: muse.thinkingLevel },
      failed: {
        model: muse.model, thinkingLevel: muse.thinkingLevel,
        message: {
          role: 'assistant', provider: muse.model.provider, model: muse.model.id,
          api: muse.model.api, content: [], timestamp: Date.now(), stopReason: 'error',
          errorMessage: 'mock Muse unavailable',
          usage: { input: 0, output: 0, totalTokens: 0, cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 } },
        } as never,
      },
    }, ctx, retryState, actions);
    assert.equal(muse.model.id, 'meta/muse-glimmer-1.5');
    assert.equal(luna.model.id, 'gpt-6-luna');
    assert.equal(calls, 9, 'Muse retry uses the prior classification without another classifier call');

    const rateLimitState = newState();
    const rateLimitedMuse = await routeVirtualModelRequest(request(), ctx, rateLimitState, actions);
    const noFallback = await routeVirtualModelRequest({
      ...request('retry'), state: rateLimitedMuse.state,
      previous: { model: rateLimitedMuse.model, thinkingLevel: rateLimitedMuse.thinkingLevel },
      failed: {
        model: rateLimitedMuse.model, thinkingLevel: rateLimitedMuse.thinkingLevel,
        message: {
          role: 'assistant', provider: rateLimitedMuse.model.provider, model: rateLimitedMuse.model.id,
          api: rateLimitedMuse.model.api, content: [], timestamp: Date.now(), stopReason: 'error',
          errorMessage: 'HTTP 429 rate limit',
          usage: { input: 0, output: 0, totalTokens: 0, cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0 } },
        } as never,
      },
    }, ctx, rateLimitState, actions);
    assert.equal(noFallback.model.id, 'meta/muse-glimmer-1.5', 'non-unavailability errors do not fall back to Luna');
    assert.equal(calls, 10);

    process.stdout.write('PASS: 3 routes, classifier failures stop, continuations stay sticky, only Muse-unavailable retries use Luna; 10 mock classifier requests.\n');
    process.exit(0);
  } finally {
    delete process.env.PHASE2_BIONIC_ENDPOINT;
    await new Promise<void>((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
  }
}
