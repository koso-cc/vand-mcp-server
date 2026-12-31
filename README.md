# `@vand-ai/mcp-server` — VAND AI Multimodal MCP Server

Give **Claude Code**, **Cursor**, **Windsurf**, and **Cline** one-key access to **Claude / GPT / Gemini / Grok / DeepSeek** plus **Seedance 2.6 AI Video**, **Nano Banana & Seedream Image**, and **Suno Music** via [VAND AI](https://vand.app) (direct China connectivity, pay-as-you-go CNY billing, zero foreign card required).

> 🎁 **New Developer Trial**: Register with promo code **`CHUHAI-AI`** to claim **¥5.00 free credit** → [https://vand.app/register?promo=CHUHAI-AI](https://vand.app/register?promo=CHUHAI-AI)  
> 💳 **No-Registration Redeem Cards**: Buy ¥20 / ¥98 / ¥288 flat-price balance cards on [chuhai168.net/product/38311](https://chuhai168.net/product/38311)

---

## Zero-Install Remote MCP (`https://vand.app/mcp`)

Connect directly with **no local installation** via Streamable HTTP (`vand_list_models` and `vand_live_benchmark` work immediately without an API key; add `Authorization: Bearer sk-...` to invoke chat, image, video, and music tools):

```bash
# Claude Code (one-liner)
claude mcp add --transport http vand https://vand.app/mcp --header "Authorization: Bearer sk-your-vand-api-key"
```

```json
{
  "mcpServers": {
    "vand-ai": {
      "url": "https://vand.app/mcp",
      "headers": {
        "Authorization": "Bearer sk-your-vand-api-key"
      }
    }
  }
}
```

## Quick Start (`npx` — Local Stdio from GitHub)

Add to your MCP client config (`~/.claude/settings.json`, Cursor `.cursor/mcp.json`, or Windsurf `mcp_config.json`):

```json
{
  "mcpServers": {
    "vand-ai": {
      "command": "npx",
      "args": ["-y", "github:koso-cc/vand-mcp-server"],
      "env": {
        "VAND_API_KEY": "sk-your-vand-api-key",
        "VAND_BASE_URL": "https://text-api.vand.app"
      }
    }
  }
}
```

## Available MCP Tools

| Tool | Description | Auth Required |
| --- | --- | --- |
| `vand_list_models` | Query live VAND AI Model Plaza groups, models & pricing | Optional |
| `vand_chat_consult` | Cross-model reasoning consult (Claude / GPT / Gemini / DeepSeek / Grok) | `VAND_API_KEY` |
| `vand_generate_image` | Generate RGBA/HD images (Nano Banana 3 / Seedream 5.5 / GPT Image) | `VAND_API_KEY` |
| `vand_generate_video` | Create & poll AI video tasks (Seedance 2.6 Flash/Pro, Kling 4.5) | `VAND_API_KEY` |
| `vand_generate_music` | Create & poll Suno BGM/song tracks | `VAND_API_KEY` |

## Live Model Plaza Snapshot (Auto-Synced Daily)

<!-- MODEL_PLAZA_START -->
Last synced: **2026-12-31** · **18** channel groups · **268** live models ([full catalog](https://vand.app/model-plaza)).

| Model ID | Group | Platform | Reference Pricing |
| --- | --- | --- | --- |
| `qwen4-max` | 国模系列 | openai | See Model Plaza |
| `qwen3.8-max-0902` | 国模系列 | openai | See Model Plaza |
| `qwen3.8-max` | 国模系列 | openai | See Model Plaza |
| `qwen3.8-flash` | 国模系列 | openai | See Model Plaza |
| `glm-5.4` | 国模系列 | openai | See Model Plaza |
| `glm-5.3` | 国模系列 | openai | See Model Plaza |
| `glm-5.3-flash` | 国模系列 | openai | See Model Plaza |
| `glm-5.2` | 国模系列 | openai | See Model Plaza |
| `glm-5.1` | 国模系列 | openai | See Model Plaza |
| `kimi-k3.1-pro` | 国模系列 | openai | See Model Plaza |
| `kimi-k3` | 国模系列 | openai | See Model Plaza |
| `kimi-k2.8` | 国模系列 | openai | See Model Plaza |
| `kimi-k2.7-code` | 国模系列 | openai | See Model Plaza |
| `minimax-m4` | 国模系列 | openai | See Model Plaza |
| `minimax-m3.1-flash` | 国模系列 | openai | See Model Plaza |
| `minimax-m3` | 国模系列 | openai | See Model Plaza |
| `minimax-m2.7` | 国模系列 | openai | See Model Plaza |
| `mimo-v2.6-pro` | 国模系列 | openai | See Model Plaza |
| `mimo-v2.6-flash` | 国模系列 | openai | See Model Plaza |
| `mimo-v2.5-pro` | 国模系列 | openai | See Model Plaza |
<!-- MODEL_PLAZA_END -->

## Try Online on Glama

Browse `@vand-ai/mcp-server` tools, inspect its quality score, and test it directly online using [MCP Inspector](https://glama.ai/mcp/inspector) via our [Glama MCP Server Listing](https://glama.ai/mcp/servers/koso-cc/vand-mcp-server):

[![VAND AI MCP server](https://glama.ai/mcp/servers/koso-cc/vand-mcp-server/badge)](https://glama.ai/mcp/servers/koso-cc/vand-mcp-server)

## Guides & Desktop Studio

- Claude Code Direct Setup: https://vand.app/guides/claude-code
- Codex CLI / Cursor / Gemini CLI: https://vand.app/guides
- V& Code Desktop AI Video Studio: https://vand.app/download
- Live Model Plaza & Pricing: https://vand.app/model-plaza

## License

MIT
