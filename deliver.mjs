/* Run the official SparkACEHarness structured executor, with a narrow file allowlist. */
import { readFile,writeFile,copyFile,mkdir,lstat,realpath } from 'node:fs/promises'
import { constants } from 'node:fs'
import path from 'node:path'
import { createHash } from 'node:crypto'
import { execFileSync } from 'node:child_process'
import { fileURLToPath, pathToFileURL } from 'node:url'
const base=path.dirname(fileURLToPath(import.meta.url))
const first=process.argv[4]==='--first'
if(process.argv.length>4 && (!first||process.argv.length>5))throw Error('Optional argument: --first')
const skillDirectory=first?path.join(base,'evaluation/first-version'):path.join(base,'skill')
const viewDirectory=first?path.join(base,'docs/before'):base
const engine=path.resolve(process.env.SPARK_ACE_ROOT || path.join(base,'../spark-ace-harness'))
const revision='241b2d51e9c5c8c6a12287e90ab6e1eddf0f18a6'
const git=(...argv)=>execFileSync('git',['-C',engine,...argv],{encoding:'utf8',windowsHide:true}).trim()
if(git('rev-parse','HEAD')!==revision || git('status','--porcelain','--untracked-files=no','--','packages/core/src/skills','resources/python')) throw Error('See README for the pinned, unmodified SparkACEHarness executor.')
const {StructuredSkillExecutor}=await import(pathToFileURL(path.join(engine,'packages/core/src/skills/structured-executor.js')))
const executor=new StructuredSkillExecutor({directory:path.join(engine,'resources/python')})
const python=execFileSync(process.env.PYTHON||'python',['-I','-c','import sys, jsonschema;print(sys.executable)'],{encoding:'utf8',windowsHide:true}).trim()
if(!process.argv[2] || !process.argv[3]) throw Error('node deliver.mjs <local inference folder> <new review folder>')
const raw=await realpath(process.argv[2])
const dest=path.resolve(process.argv[3])
await mkdir(dest,{recursive:false})
const directory=await realpath(dest)
const parameters={orders:'orders.json',notes:'notes.json',raw:'raw.json',view:'view.html',review:'review.json',table:'review.csv',page:'review.html',draft:'requests.txt'}
const inputs=Object.values(parameters).slice(0,4)
const outputs=Object.values(parameters).slice(4)
for (const input of inputs){
  const from=path.join(input==='view.html'?viewDirectory:raw,input)
  const info=await lstat(from)
  if(!info.isFile()||info.size>20_000_000)throw Error('Input must be a regular file under 20 MB')
  await copyFile(from,path.join(directory,input),constants.COPYFILE_EXCL)
}
const allowed=[]
const runtime={python,environment:{PATH:process.env.PATH,SystemRoot:process.env.SystemRoot,LANG:'C.UTF-8',TMP:process.env.TMP,TEMP:process.env.TEMP,HOME:directory,USERPROFILE:directory},
  skill:{id:'boxdelta',executor:'operations.json'},operation:'reconcile',baseDirectory:skillDirectory,
  directory,parameters,signal:AbortSignal.timeout(90000),
  authorize:async({tool,targets})=>{
    const mask=tool==='read'?inputs:tool==='write'?outputs:[]
    if(!mask.length||targets.some(f=>!mask.some(m=>path.join(directory,m)===path.resolve(f))))throw Error('Unauthorized operation')
    if(tool==='write' && (targets.length!==outputs.length||new Set(targets).size!==outputs.length))throw Error('Output list differs')
    allowed.push({tool,files:targets.map(x=>path.basename(x))})
  }}
const sha=async p=>createHash('sha256').update(await readFile(p)).digest('hex')
const t=performance.now()
const {result,receipt}=await executor.execute(runtime)
const duration=Number(((performance.now()-t)/1000).toFixed(3))
if(!receipt||receipt.mutations.length||receipt.outputs.length!==4||receipt.inputs.length!==4)throw Error('Missing evidence')
for(const item of [...receipt.inputs,...receipt.outputs]) if(item.sha256!==await sha(item.path))throw Error('File changed after execution')
const clean=items=>items.map(item=>({file:path.basename(item.path),sha256:item.sha256}))
const proof={implementation:'SparkACEHarness / StructuredSkillExecutor.execute',commit:revision,version:receipt.version,
  operation:receipt.operation,parameters:receipt.parameters,authorizations:allowed,
  inputs:clean(receipt.inputs),outputs:clean(receipt.outputs),executor:clean(receipt.executor),
  mutations:receipt.mutations,node:process.version,seconds:duration,
  summary:{counts:result.counts,review_fen:result.review_fen,receipt_count:result.receipt_count,line_count:result.line_count}}
await writeFile(path.join(directory,'receipt.json'),JSON.stringify(proof,null,2),{flag:'wx'})
console.log(JSON.stringify({harness:proof.implementation,seconds:duration,...proof.summary,verifiedOutputs:proof.outputs.map(x=>x.file)}))
