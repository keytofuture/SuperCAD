// Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Non-commercial use only. See LICENSE and NOTICE.md for terms.
// Offline conversion for subsequent checks. Resolve dependencies from the supplied installation.
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import fs from 'node:fs'
const [source,target,root]=process.argv.slice(2)
if(!root)throw Error('read_plan.mjs source.dwg target.json module-parent')
const pkg=resolve(root,'node_modules/@mlightcad/libredwg-web')
const modulePath=resolve(pkg,JSON.parse(fs.readFileSync(resolve(pkg,'package.json'),'utf8')).exports['.'].import)
const {Dwg_File_Type, LibreDwg}=await import(pathToFileURL(modulePath).href)
const lib=await LibreDwg.create(resolve(root,'node_modules/@mlightcad/libredwg-web/wasm').replaceAll('\\','/')+'/')
const bytes=fs.readFileSync(source)
const db=lib.convert(lib.dwg_read_data(bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),Dwg_File_Type.DWG))
if(!db?.entities?.length)throw Error('No model entities. Verify the source and decoder.')
fs.writeFileSync(target,JSON.stringify(db,(_,v)=>typeof v==='bigint'?v.toString():v),{flag:'wx'})
console.log('Decoded top-level records',db.entities.length,'Check visibility, proxies and clipping independently.')

