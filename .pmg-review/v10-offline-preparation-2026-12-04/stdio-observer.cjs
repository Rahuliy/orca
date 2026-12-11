'use strict'
// Inactive entrypoint: only the independently reviewed Python supervisor selects it.
const {start,CHILD}=require('./stdio-step.cjs')
const cp=require('node:child_process')
const record=value => {process.stdout.write(JSON.stringify(value)+'\n');return true}
record({step:'S40-await-durable-parent',argv:[process.execPath,'-e',CHILD]})
const guard=setTimeout(() => {record({step:'S41-no-parent-ack',hold:true});process.exit(79)}, 1500)
process.stdin.once('data', data => {
  clearTimeout(guard)
  if(data.toString()!=='GO\n') {record({step:'S41-invalid-parent-ack',hold:true});process.exitCode=79;return}
  start({spawn:cp.spawn,clock:{set:setTimeout,clear:clearTimeout},record,
    executable:process.execPath,cwd:process.cwd(),env:process.env})
  process.stdin.pause()
})
