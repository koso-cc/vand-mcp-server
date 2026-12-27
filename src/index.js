import fs from 'node:fs/promises';
import path from 'node:path';
import readline from 'node:readline';

const SERVER_INFO = {
  name: '@vand-ai/mcp-server',
  version: '1.0.0',
};

const PROTOCOL_VERSION = '2024-11-05';
const DEFAULT_TEXT_BASE_URL = (process.env.VAND_BASE_URL || 'https://text-api.vand.app').replace(/\/+$/, '');
const DEFAULT_MEDIA_BASE_URL = (process.env.VAND_MEDIA_BASE_URL || DEFAULT_TEXT_BASE_URL).replace(/\/+$/, '');
const MODEL_PLAZA_URL = (process.env.VAND_MODEL_PLAZA_URL || 'https://vand.app/api/v1/model-plaza').trim();

const TRIAL_HINT = [
  'VAND_API_KEY is not set.',
  '1) Get ¥5.00 free trial credit (no foreign card required): https://vand.app/register?promo=CHUHAI-AI',
  '2) Or buy a no-registration ¥20/¥98/¥288 balance redeem card: https://chuhai168.net/product/38311',
  '3) Set VAND_API_KEY="sk-..." in your MCP client env config.',
].join('\n');

export const TOOLS = [
  {
    name: 'vand_list_models',
    description:
      'Fetch live available models, channel groups, and pay-as-you-go pricing from VAND AI Model Plaza (works without an API key).',
    inputSchema: {
      type: 'object',
      properties: {
        query: {
          type: 'string',
          description: 'Optional case-insensitive filter keyword (e.g. claude, gpt, gemini, seedance, flux, suno).',
        },
        limit: {
          type: 'integer',
          description: 'Max models to return (default 25, max 100).',
          minimum: 1,
          maximum: 100,
        },
      },
    },
  },
  {
    name: 'vand_chat_consult',
    description:
      'Call any text/reasoning LLM via VAND AI OpenAI-compatible gateway (Claude, GPT, Gemini, Grok, DeepSeek). Requires VAND_API_KEY.',
    inputSchema: {
      type: 'object',
      required: ['prompt'],
      properties: {
        model: {
          type: 'string',
          description: 'Model ID from vand_list_models (e.g. claude-sonnet-4-5, gpt-5, deepseek-chat).',
        },
        prompt: {
          type: 'string',
          description: 'User prompt to send to the model.',
        },
        system: {
          type: 'string',
          description: 'Optional system instruction.',
        },
        temperature: {
          type: 'number',
          description: 'Sampling temperature (0 to 2).',
        },
      },
    },
  },
  {
    name: 'vand_generate_image',
    description:
      'Generate images via VAND AI multimodal gateway (gemini-nano-banana-3, doubao-seedream-5-5, gpt-image-2.6-sunburst). Requires VAND_API_KEY.',
    inputSchema: {
      type: 'object',
      required: ['prompt'],
      properties: {
        prompt: { type: 'string', description: 'Image generation prompt.' },
        model: {
          type: 'string',
          description: 'Image model ID (default: doubao-seedream-5-5).',
        },
        size: {
          type: 'string',
          description: 'Image dimensions or aspect ratio (e.g. 1024x1024, 1024x1792, 16:9).',
        },
        outputPath: {
          type: 'string',
          description: 'Optional local file path to save the generated image when base64 or URL is returned.',
        },
      },
    },
  },
  {
    name: 'vand_generate_video',
    description:
      'Create or poll AI video generation tasks via VAND AI (Seedance 2.6 / Kling 4.5). Requires VAND_API_KEY.',
    inputSchema: {
      type: 'object',
      required: ['action'],
      properties: {
        action: {
          type: 'string',
          enum: ['create', 'poll'],
          description: '"create" starts a new video job; "poll" checks status of an existing taskId.',
        },
        prompt: { type: 'string', description: 'Video scene prompt (required when action="create").' },
        model: {
          type: 'string',
          description: 'Video model ID (default: dreamina-seedance-2.6-flash).',
        },
        aspectRatio: { type: 'string', description: 'Aspect ratio such as 9:16 or 16:9 (default: 9:16).' },
        duration: { type: 'integer', description: 'Clip duration in seconds (default: 5).' },
        resolution: { type: 'string', enum: ['480p', '720p', '1080p'], description: 'Video resolution.' },
        taskId: { type: 'string', description: 'Task ID to poll (required when action="poll").' },
      },
    },
  },
  {
    name: 'vand_generate_music',
    description:
      'Create or poll AI music/BGM generation via VAND AI (Suno-compatible endpoint). Requires VAND_API_KEY.',
    inputSchema: {
      type: 'object',
      required: ['action'],
      properties: {
        action: { type: 'string', enum: ['create', 'poll'] },
        prompt: { type: 'string', description: 'Music style, mood, or lyrics prompt (when action="create").' },
        model: { type: 'string', description: 'Music model ID (default: suno-v4.5).' },
        instrumental: { type: 'boolean', description: 'True for instrumental BGM without vocals.' },
        taskId: { type: 'string', description: 'Task ID to poll (when action="poll").' },
      },
    },
  },
];

function getApiKey() {
  return (process.env.VAND_API_KEY || '').trim();
}

async function fetchJson(url, options = {}) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), options.timeoutMs || 30000);
  try {
    const resp = await fetch(url, { ...options, signal: controller.signal });
    const text = await resp.text();
    let parsed = null;
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = { raw: text.slice(0, 1000) };
    }
    if (!resp.ok) {
      throw new Error(`HTTP ${resp.status} from ${url}: ${text.slice(0, 400)}`);
    }
    return parsed;
  } finally {
    clearTimeout(timeout);
  }
}

export async function handleListModels(args = {}) {
  const data = await fetchJson(MODEL_PLAZA_URL, {
    headers: { 'User-Agent': 'vand-mcp-server/1.0' },
    timeoutMs: 15000,
  });
  const payload = data?.data || data || {};
  const groups = Array.isArray(payload.groups) ? payload.groups : [];
  const rawModels = Array.isArray(payload.models) ? payload.models : [];

  const q = String(args.query || '').trim().toLowerCase();
  const limit = Math.max(1, Math.min(100, Number(args.limit || 25)));

  const flattened = [];
  if (rawModels.length > 0) {
    for (const m of rawModels) {
      flattened.push({
        id: m.id || m.model || m.name || '',
        group: m.group_name || m.group || '',
        provider: m.provider || m.platform || '',
        input_price: m.input_price ?? m.input_price_per_m ?? null,
        output_price: m.output_price ?? m.output_price_per_m ?? null,
        per_call_price: m.per_call_price ?? m.price ?? null,
      });
    }
  } else {
    for (const g of groups) {
      const gName = g.name || g.title || g.slug || '';
      const gModels = Array.isArray(g.models) ? g.models : [];
      for (const m of gModels) {
        flattened.push({
          id: typeof m === 'string' ? m : (m.id || m.model || m.name || ''),
          group: gName,
          provider: typeof m === 'object' ? (m.provider || g.platform || '') : (g.platform || ''),
          input_price: typeof m === 'object' ? (m.input_price ?? null) : null,
          output_price: typeof m === 'object' ? (m.output_price ?? null) : null,
          per_call_price: typeof m === 'object' ? (m.per_call_price ?? m.price ?? null) : null,
        });
      }
    }
  }

  const filtered = q
    ? flattened.filter((m) => `${m.id} ${m.group} ${m.provider}`.toLowerCase().includes(q))
    : flattened;

  return {
    source: MODEL_PLAZA_URL,
    total_groups: groups.length,
    total_models: flattened.length,
    matched_models: filtered.length,
    api_key_configured: Boolean(getApiKey()),
    trial_promo: {
      code: 'CHUHAI-AI',
      bonus_cny: 5,
      register_url: 'https://vand.app/register?promo=CHUHAI-AI',
      redeem_card_url: 'https://chuhai168.net/product/38311',
    },
    models: filtered.slice(0, limit),
  };
}

async function handleChatConsult(args = {}) {
  const apiKey = getApiKey();
  if (!apiKey) return { error: 'missing_api_key', hint: TRIAL_HINT };
  const messages = [];
  if (args.system) messages.push({ role: 'system', content: String(args.system) });
  messages.push({ role: 'user', content: String(args.prompt || '') });
  const body = {
    model: String(args.model || process.env.VAND_DEFAULT_CHAT_MODEL || 'claude-sonnet-4-5'),
    messages,
  };
  if (typeof args.temperature === 'number') body.temperature = args.temperature;
  const res = await fetchJson(`${DEFAULT_TEXT_BASE_URL}/v1/chat/completions`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${apiKey}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
    timeoutMs: 90000,
  });
  return {
    model: res.model || body.model,
    content: res.choices?.[0]?.message?.content || '',
    usage: res.usage || null,
  };
}

async function handleGenerateImage(args = {}) {
  const apiKey = getApiKey();
  if (!apiKey) return { error: 'missing_api_key', hint: TRIAL_HINT };
  const body = {
    model: String(args.model || 'doubao-seedream-5-5'),
    prompt: String(args.prompt || ''),
    size: String(args.size || '1024x1024'),
  };
  const res = await fetchJson(`${DEFAULT_MEDIA_BASE_URL}/v1/images/generations`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${apiKey}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
    timeoutMs: 120000,
  });
  const first = Array.isArray(res.data) ? res.data[0] : null;
  let savedTo = null;
  if (args.outputPath && first) {
    const resolved = path.resolve(String(args.outputPath));
    await fs.mkdir(path.dirname(resolved), { recursive: true });
    if (first.b64_json) {
      await fs.writeFile(resolved, Buffer.from(first.b64_json, 'base64'));
      savedTo = resolved;
    } else if (first.url) {
      const imgResp = await fetch(first.url);
      if (imgResp.ok) {
        await fs.writeFile(resolved, Buffer.from(await imgResp.arrayBuffer()));
        savedTo = resolved;
      }
    }
  }
  return {
    model: body.model,
    saved_to: savedTo,
    url: first?.url || null,
    has_b64: Boolean(first?.b64_json),
  };
}

async function handleGenerateVideo(args = {}) {
  const apiKey = getApiKey();
  if (!apiKey) return { error: 'missing_api_key', hint: TRIAL_HINT };
  if (args.action === 'poll') {
    if (!args.taskId) throw new Error('taskId is required when action="poll"');
    return await fetchJson(`${DEFAULT_MEDIA_BASE_URL}/v1/videos/${encodeURIComponent(String(args.taskId))}`, {
      headers: { Authorization: `Bearer ${apiKey}` },
      timeoutMs: 30000,
    });
  }
  if (!args.prompt) throw new Error('prompt is required when action="create"');
  const body = {
    model: String(args.model || 'dreamina-seedance-2.6-flash'),
    prompt: String(args.prompt),
    aspect_ratio: String(args.aspectRatio || '9:16'),
    duration: Number(args.duration || 5),
    resolution: String(args.resolution || '720p'),
  };
  return await fetchJson(`${DEFAULT_MEDIA_BASE_URL}/v1/videos`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${apiKey}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(body),
    timeoutMs: 60000,
  });
}

async function handleGenerateMusic(args = {}) {
  const apiKey = getApiKey();
  if (!apiKey) return { error: 'missing_api_key', hint: TRIAL_HINT };
  if (args.action === 'poll') {
    if (!args.taskId) throw new Error('taskId is required when action="poll"');
    return await fetchJson(`${DEFAULT_MEDIA_BASE_URL}/v1/audio/music/${encodeURIComponent(String(args.taskId))}`, {
      headers: { Authorization: `Bearer ${apiKey}` },
      timeoutMs: 30000,
    });
  }
  if (!args.prompt) throw new Error('prompt is required when action="create"');
  return await fetchJson(`${DEFAULT_MEDIA_BASE_URL}/v1/audio/music`, {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${apiKey}`,
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({
      model: String(args.model || 'suno-v4.5'),
      prompt: String(args.prompt),
      instrumental: Boolean(args.instrumental),
    }),
    timeoutMs: 60000,
  });
}

export async function handleRpcMessage(msg) {
  if (!msg || typeof msg !== 'object') return null;
  const { id, method, params } = msg;

  if (method === 'notifications/initialized') return null;
  if (method === 'ping') return { jsonrpc: '2.0', id, result: {} };
  if (method === 'initialize') {
    return {
      jsonrpc: '2.0',
      id,
      result: {
        protocolVersion: PROTOCOL_VERSION,
        capabilities: { tools: {} },
        serverInfo: SERVER_INFO,
      },
    };
  }
  if (method === 'tools/list') {
    return { jsonrpc: '2.0', id, result: { tools: TOOLS } };
  }
  if (method === 'tools/call') {
    const name = params?.name;
    const args = params?.arguments || {};
    try {
      let result;
      if (name === 'vand_list_models') result = await handleListModels(args);
      else if (name === 'vand_chat_consult') result = await handleChatConsult(args);
      else if (name === 'vand_generate_image') result = await handleGenerateImage(args);
      else if (name === 'vand_generate_video') result = await handleGenerateVideo(args);
      else if (name === 'vand_generate_music') result = await handleGenerateMusic(args);
      else {
        return {
          jsonrpc: '2.0',
          id,
          error: { code: -32601, message: `Unknown tool: ${name}` },
        };
      }
      return {
        jsonrpc: '2.0',
        id,
        result: {
          content: [{ type: 'text', text: JSON.stringify(result, null, 2) }],
        },
      };
    } catch (err) {
      return {
        jsonrpc: '2.0',
        id,
        result: {
          isError: true,
          content: [{ type: 'text', text: `Error executing ${name}: ${err?.message || String(err)}` }],
        },
      };
    }
  }

  if (id === undefined) return null;
  return {
    jsonrpc: '2.0',
    id,
    error: { code: -32601, message: `Method not found: ${method}` },
  };
}

export function startStdioServer() {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  rl.on('line', async (line) => {
    const trimmed = line.trim();
    if (!trimmed) return;
    let msg;
    try {
      msg = JSON.parse(trimmed);
    } catch {
      process.stdout.write(
        JSON.stringify({ jsonrpc: '2.0', id: null, error: { code: -32700, message: 'Parse error' } }) + '\n',
      );
      return;
    }
    const resp = await handleRpcMessage(msg);
    if (resp) {
      process.stdout.write(JSON.stringify(resp) + '\n');
    }
  });
}
