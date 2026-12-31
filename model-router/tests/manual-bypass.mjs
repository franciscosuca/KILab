import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { createServer } from 'node:http';
import { mkdtemp, mkdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const answerModel = 'gpt-6.1-terra';
let answerCalls = 0;
let classifierCalls = 0;
const answerServer = createServer((req, res) => {
  answerCalls++;
  let body = '';
  req.on('data', (chunk) => { body += chunk; });
  req.on('end', () => {
    const request = JSON.parse(body);
    assert.equal(request.model, answerModel);
    res.writeHead(200, { 'content-type': 'text/event-stream', 'cache-control': 'no-cache' });
    const created = Math.floor(Date.now() / 1000);
    res.write(`data: ${JSON.stringify({ id: 'mock-chat', object: 'chat.completion.chunk', created, model: answerModel, choices: [{ index: 0, delta: { role: 'assistant', content: 'MOCK ANSWER' }, finish_reason: null }] })}\n\n`);
    res.write(`data: ${JSON.stringify({ id: 'mock-chat', object: 'chat.completion.chunk', created, model: answerModel, choices: [{ index: 0, delta: {}, finish_reason: 'stop' }] })}\n\n`);
    res.end('data: [DONE]\n\n');
  });
});
const classifierServer = createServer((_req, res) => {
  classifierCalls++;
  res.writeHead(500, { 'content-type': 'application/json' });
  res.end(JSON.stringify({ error: 'classifier should not be called for a physical selection' }));
});

const listen = (server) => new Promise((resolve, reject) => {
  server.once('error', reject);
  server.listen(0, '127.0.0.1', () => resolve(server.address().port));
});
const close = (server) => new Promise((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
const agentDir = await mkdtemp(join(tmpdir(), 'pi-phase2-manual-'));
let answerPort;
let classifierPort;
try {
  answerPort = await listen(answerServer);
  classifierPort = await listen(classifierServer);
  await mkdir(join(agentDir, 'extensions'), { recursive: true });
  await writeFile(join(agentDir, 'settings.json'), JSON.stringify({ quietStartup: true }), 'utf8');
  await writeFile(join(agentDir, 'models.json'), JSON.stringify({
    providers: {
      openai: {
        baseUrl: `http://127.0.0.1:${answerPort}/v1`,
        api: 'openai-completions',
        apiKey: 'offline-mock',
        models: [{ id: answerModel, name: 'Mock Terra', reasoning: false, input: ['text'], contextWindow: 262144, maxTokens: 1024 }],
      },
    },
  }), 'utf8');
  await writeFile(join(agentDir, 'model-router.json'), JSON.stringify({
    classifierModel: { model: 'bionic/qwen3.5-2b' },
    profiles: {
      default: {
        low: { model: 'lm-studio/meta/muse-glimmer-1.5', contextWindow: 262144 },
        medium: { model: `openai/${answerModel}`, contextWindow: 262144 },
        high: { model: 'openai/gpt-6.3-astra', contextWindow: 262144 },
      },
    },
  }), 'utf8');

  const pi = process.env.PI_BIN || 'pi';
  const router = new URL('../extensions/index.ts', import.meta.url).pathname;
  const args = [
    '--agent-dir', agentDir,
    '--no-session',
    '--no-context-files',
    '--no-extensions',
    '--extension', router,
    '--no-mcp',
    '--no-tools',
    '--model', `openai/${answerModel}`,
    '--print', 'synthetic manual-selection bypass check',
  ];
  const child = spawn(pi, args, {
    env: { ...process.env, PHASE2_BIONIC_ENDPOINT: `http://127.0.0.1:${classifierPort}/api/v1/chat` },
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let stdout = '';
  let stderr = '';
  child.stdout.setEncoding('utf8').on('data', (chunk) => { stdout += chunk; });
  child.stderr.setEncoding('utf8').on('data', (chunk) => { stderr += chunk; });
  const code = await new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('close', resolve);
  });
  assert.equal(code, 0, `Pi failed: ${stderr}`);
  assert.match(stdout, /MOCK ANSWER/);
  assert.equal(answerCalls, 1, 'Pi called the selected physical mock provider exactly once');
  assert.equal(classifierCalls, 0, 'physical model selection made zero classifier requests');
  process.stdout.write('PASS: isolated Pi physical model selection returned the mock answer; one answer-provider call and zero classifier calls.\n');
} finally {
  if (answerServer.listening) await close(answerServer);
  if (classifierServer.listening) await close(classifierServer);
  await rm(agentDir, { recursive: true, force: true });
}
