import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { handleListModels } from '../src/index.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const readmePath = path.resolve(__dirname, '../README.md');

const data = await handleListModels({ limit: 30 });
const now = new Date().toISOString().slice(0, 10);

const rows = data.models.slice(0, 20).map((m) => {
  const price = m.per_call_price != null
    ? `¥${m.per_call_price}/call`
    : (m.input_price != null ? `in:${m.input_price} / out:${m.output_price ?? '-'}` : 'See Model Plaza');
  return `| \`${m.id}\` | ${m.group || '-'} | ${m.provider || '-'} | ${price} |`;
});

const block = [
  '<!-- MODEL_PLAZA_START -->',
  `Last synced: **${now}** · **${data.total_groups}** channel groups · **${data.total_models}** live models ([full catalog](https://vand.app/model-plaza)).`,
  '',
  '| Model ID | Group | Platform | Reference Pricing |',
  '| --- | --- | --- | --- |',
  ...rows,
  '<!-- MODEL_PLAZA_END -->',
].join('\n');

const current = await fs.readFile(readmePath, 'utf-8');
const updated = current.replace(/<!-- MODEL_PLAZA_START -->[\s\S]*?<!-- MODEL_PLAZA_END -->/, block);
await fs.writeFile(readmePath, updated, 'utf-8');
console.log(`SYNCED_README: groups=${data.total_groups} models=${data.total_models}`);
