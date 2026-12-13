import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';

test('OpenAPI points to JSON files at the published docs root',async()=>{
 const spec=JSON.parse(await readFile(new URL('../docs/api/v1/openapi.json',import.meta.url),'utf8'));
 assert.equal(spec.servers[0].url,'https://kavalkala-bit.github.io');
 const expected=['rates.json','geography.json','commercial_quotes.json','commercial_update_log.json','discovery.json'];
 const paths=Object.keys(spec.paths);
 assert.deepEqual(paths,['/MACO-FX/api/v1/openapi.json',...expected.map(x=>'/MACO-FX/'+x),'/MACO-FX/api/v1/agent.openapi.json','/MACO-FX/api/v1/calculation.schema.json']);
 assert.equal(new URL(paths[1],spec.servers[0].url).href,'https://kavalkala-bit.github.io/MACO-FX/rates.json');
 assert.ok((await readFile(new URL('../docs/api/v1/openapi.json',import.meta.url))).length>0);
 for(const path of expected)assert.ok((await readFile(new URL('../docs/'+path,import.meta.url))).length>0,path);
 for(const path of ['agent.openapi.json','calculation.schema.json'])assert.ok((await readFile(new URL('../docs/api/v1/'+path,import.meta.url))).length>0,path);
 assert.ok(Object.keys(spec.paths).every(x=>!x.startsWith('/docs/')));
});

test('quote-date UI keeps observation timestamp in its own field',async()=>{
 const html=await readFile(new URL('../docs/index.html',import.meta.url),'utf8');
 assert.match(html,/quoteDateLabel\(p\.quote_meta/);
 assert.match(html,/Наблюдено: \$\{esc\(p\.quote_meta\?\.\[c\]\?\.fetched_at/);
 assert.doesNotMatch(html,/p\.sourceDate\|\|p\.observed/);
});
