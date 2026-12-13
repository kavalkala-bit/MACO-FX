import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import bot,{calculateApi} from '../worker/index.mjs';

const rates=JSON.parse(fs.readFileSync(new URL('../docs/rates.json',import.meta.url),'utf8'));
const geography=JSON.parse(fs.readFileSync(new URL('../docs/geography.json',import.meta.url),'utf8'));
const input={amount:25000,from_currency:'RUB',to_currency:'RSD',start:'RU:tver:cash',end:'RS:novi-sad:cash'};

test('MACO Agent calculation is stateless, validates inputs and never implies movement',()=>{
 const result=calculateApi(input,rates,geography,Date.parse('2026-12-13T00:00:00Z'));
 assert.equal(result.schema,'maco-fx.calculation.v1');assert.equal(result.as_of,rates.as_of);assert.ok(Array.isArray(result.results));
 assert.throws(()=>calculateApi({...input,allow_border_crossing:'yes'},rates,geography),/invalid option/);
 assert.throws(()=>calculateApi({...input,secret:'x'},rates,geography),/invalid fields/);
});

test('Worker calculate endpoint only reads published snapshot and rejects bad request',async()=>{
 const original=globalThis.fetch;let requested=[];
 globalThis.fetch=async url=>{requested.push(String(url));return String(url).endsWith('rates.json')?Response.json(rates):Response.json(geography)};
 try{
  const ok=await bot.fetch(new Request('https://worker.example/api/v1/calculate',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(input)}),{FX_APP_URL:'https://kavalkala-bit.github.io/MACO-FX/'});
  assert.equal(ok.status,200);assert.equal((await ok.json()).schema,'maco-fx.calculation.v1');assert.equal(requested.length,2);
  const bad=await bot.fetch(new Request('https://worker.example/api/v1/calculate',{method:'POST',body:'{}'}),{FX_APP_URL:'https://kavalkala-bit.github.io/MACO-FX/'});assert.equal(bad.status,400);
 }finally{globalThis.fetch=original}
});
