'use strict';
const fs=require('node:fs'),assert=require('node:assert/strict'),w={};
new Function('window',fs.readFileSync('docs/adaptive.js','utf8'))(w);
new Function('window',fs.readFileSync('docs/long-form.js','utf8'))(w);
const L=w.AuralunaLong,A=w.AuralunaAdaptive,rate=32000,frames=24*rate;
const source={rate,frames,ch:1,duration:24,async get(i,n){return [Float32Array.from({length:n},(_,j)=>{const t=(i+j)/rate,f=[220,277,330,392][Math.floor(t/2)%4],amp=Math.floor(t/2)%2?.13:.055;return amp*Math.sin(2*Math.PI*f*t)+.009*Math.sin(2*Math.PI*50*t)+.006*Math.sin(2*Math.PI*100*t)})]}};
(async()=>{const r=await A.enhance(source,{peak:-3,level:-23,compactOnly:true,tone:{enabled:true},vibration:{enabled:true}},L.process,L.readWav,()=>{},()=>{},true);assert.equal(r.file,null);assert.equal(r.frames,frames);assert(r.adaptiveReport.retained.passed);const a=await r.pcmSource.get(0,8192),b=await r.pcmSource.get(0,8192);assert.deepEqual(a,b);assert(r.exported.peak<=-2.99);console.log('PASS: verified repeatable compact PCM without WAV storage');await r.remove()})().catch(e=>{console.error(e);process.exitCode=1});