import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const binPath = path.resolve(__dirname, '../bin/vand-mcp.js');

const child = spawn(process.execPath, [binPath], { stdio: ['pipe', 'pipe', 'inherit'] });

const responses = [];
let buf = '';
child.stdout.on('data', (chunk) => {
  buf += chunk.toString('utf-8');
  for (;;) {
    const idx = buf.indexOf('\n');
    if (idx === -1) break;
    const line = buf.slice(0, idx).trim();
    buf = buf.slice(idx + 1);
    if (line) responses.push(JSON.parse(line));
  }
});

function send(obj) {
  child.stdin.write(JSON.stringify(obj) + '\n');
}

send({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'self-test', version: '1.0' } } });
send({ jsonrpc: '2.0', method: 'notifications/initialized' });
send({ jsonrpc: '2.0', id: 2, method: 'tools/list' });
send({ jsonrpc: '2.0', id: 3, method: 'tools/call', params: { name: 'vand_list_models', arguments: { limit: 5 } } });

const deadline = Date.now() + 20000;
while (responses.length < 3 && Date.now() < deadline) {
  await new Promise((r) => setTimeout(r, 100));
}
child.kill();

assert.equal(responses.length, 3, `Expected 3 JSON-RPC responses, got ${responses.length}`);
assert.equal(responses[0].result.serverInfo.name, '@vand-ai/mcp-server');
assert.equal(responses[1].result.tools.length, 5);
const plaza = JSON.parse(responses[2].result.content[0].text);
assert.ok(plaza.total_models > 0, 'Expected live models from vand.app/api/v1/model-plaza');
assert.equal(plaza.trial_promo.code, 'CHUHAI-AI');
console.log(`SELF_TEST_PASS: tools=5 live_groups=${plaza.total_groups} live_models=${plaza.total_models}`);
