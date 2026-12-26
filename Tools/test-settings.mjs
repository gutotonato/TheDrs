import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
// Load the browser module without requiring a package.json type change on Node 20.
const source=readFileSync(new URL('../Server/Menu/options.js',import.meta.url));
const {actions,bindings,defaults,groups,validated,factor,presets}=await import('data:text/javascript;base64,'+source.toString('base64'));

test('os valores padrão e os presets passam pela validação de armazenamento',()=>{
 for(const [i,group] of groups.entries()){
   const restored=validated(i,defaults);
   for(const {key} of group)assert.equal(restored[key],defaults[key],key);
 }
 for(const p of presets)assert.deepEqual(validated(1,p),p);
});
test('a importação rejeita cores e tamanhos inválidos e ignora propriedades extras',()=>{
 assert.deepEqual(validated(4,{color:'<html>',angle:500,radius:NaN,other:true,dot:false}),{dot:false});
});
test('cada ação possui um vínculo inicial sem colisões e um espaço secundário',()=>{
 const keys=bindings().flat().filter(Boolean);
 assert.equal(new Set(keys).size,keys.length);
 assert.ok(bindings().every(pair=>pair.length===2&&pair[0]));
 const cs=readFileSync(new URL('../Assets/Scripts/HumanoidSandbox.Settings.cs',import.meta.url),'utf8');
 assert.equal(cs.match(/enum DrsKey\s*{([^}]+)}/)[1].split(',').length,actions.length);
});
test('hipfire, ADS individual, sniper e habilidade não duplicam fatores',()=>{
 const p={...defaults,hip:3,ads:.5,mult:.8,globalZoom:2,z3:.25,sniper:.5,ability:.5};
 assert.equal(factor(p,false,17,false,3),3);
 assert.equal(factor(p,true,1,false,3),.8);
 assert.equal(factor({...p,individual:true},true,17,true,3),.025);
});
