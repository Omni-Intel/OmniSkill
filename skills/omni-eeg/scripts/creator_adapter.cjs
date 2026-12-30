'use strict';
// Fixed Skill wrapper. Only actual JSON input is sent to the authors' function.
const {pathToFileURL} = require('node:url');
const fs = require('node:fs');
(async () => {
  if (process.argv.length !== 4) throw Error('Invalid adapter invocation');
  console.log = console.info = (...args) => console.error(...args);
  const input = JSON.parse(fs.readFileSync(0,'utf8'));
  const mod = await import(pathToFileURL(process.argv[2]).href);
  const name=process.argv[3];
  const fn=mod[name] ?? mod.default?.[name];
  if(typeof fn!=='function') throw Error('Missing declared evaluator');
  const actual=await fn(input);
  const out=JSON.stringify(actual,(_,v)=>{
    if(typeof v==='number' && !Number.isFinite(v)) throw Error('Non-finite output');
    if(typeof v==='undefined' || typeof v==='function' || typeof v==='symbol') throw Error('Non-JSON output');
    return v;
  });
  if(typeof out!=='string') throw Error('No JSON output');
  process.stdout.write(out);
})().catch(e=>{console.error(String(e));process.exitCode=2;});
