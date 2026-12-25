// Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Non-commercial use only. See LICENSE and NOTICE.md for terms.
// Print a single internal proof without viewer, network, native plotter or shell open.
const fs = require('node:fs'), path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium} = require('playwright');
async function printProof(dir, executablePath) {
  const url=pathToFileURL(path.join(dir,'print.html')).href;
  const browser=await chromium.launch({headless:true,executablePath});
  try {
    const page=await browser.newPage({serviceWorkers:'block'});
    await page.route('**/*',r=>r.request().url()===url?r.continue():r.abort());
    await page.emulateMedia({media:'print'});
    await page.goto(url);
    const manifest=await page.evaluate(async()=>{
      await document.fonts.ready;
      const pages=[...document.querySelectorAll('#paper .page')];
      if(!pages.length)throw Error('missing pages');
      const ids=[...document.querySelectorAll('[id]')].map(e=>e.id);
      if(new Set(ids).size!==ids.length) throw Error('duplicate anchors');
      for(const link of document.links){
        const target=document.getElementById(link.hash.slice(1));
        const n=Number(link.dataset.page);
        if(!target || pages.indexOf(target.closest('.page'))+1!==n)throw Error('link '+link.textContent);
        const label=link.querySelector('b') || link.closest('.minirow')?.lastElementChild;
        if(label && Number(label.innerText)!==n)throw Error('wrong page '+link.textContent);
      }
      for(const [i,p] of pages.entries()){
        const bottom=p.querySelector('.bottom').getBoundingClientRect().top;
        const body=p.querySelector('.printbody');
        if(!body.innerText.trim())throw Error('blank page '+(i+1));
        const bounds=p.getBoundingClientRect();
        for(const el of [body,...body.querySelectorAll('*:not(svg *)'),p.querySelector('.top')]){
          const r=el.getBoundingClientRect();
          if(r.bottom>bottom+0.5||r.right>bounds.right||r.left<bounds.left||el.clientWidth && el.scrollWidth>el.clientWidth+2)
            throw Error('overflow '+(i+1)+' '+el.tagName+' '+el.className);
        }
        for(const s of p.querySelectorAll('.scene')){
          for(const name of ['.graphic svg','.position svg']){
            const v=s.querySelector(name);
            if(!v || v.getBBox().width<=0 || v.getBBox().height<=0 || !v.getBoundingClientRect().width)throw Error('blank view '+(i+1));
            for(const e of v.querySelectorAll('path,rect,polygon,circle,ellipse,polyline')){
              if(getComputedStyle(e).fill!=='none')throw Error('filled shape '+(i+1));
            }
          }
        }
      }
      const kinds=pages.map(p=>p.dataset.kind);
      const indices=k=>kinds.flatMap((kind,i)=>kind===k?[i+1]:[]);
      const quick=indices('priority'),toc=indices('contents'),appendix=indices('appendix');
      if(kinds[0]!=='cover'||kinds[1]!=='summary'||![1,2].includes(quick.length)||quick[0]!==3||
         ![1,2].includes(toc.length)||toc[0]!==3+quick.length||toc.at(-1)!==2+quick.length+toc.length||
         !appendix.length||appendix[0]+appendix.length-1!==pages.length)throw Error('bad report order');
      const catalog=[...document.querySelectorAll('.tocline')];
      const idx=catalog.filter(a=>Number(a.dataset.page)>=appendix[0]);
      if(idx.length!==1||Number(idx[0].dataset.page)!==appendix[0]||!idx[0].textContent.includes('CAD 圈注坐标索引'))throw Error('appendix must have one entry');
      const counts={A:0,B:0,C:0},high=[];
      let prev='';
      for(const i of indices('issue')){
        const p=pages[i-1],code=p.dataset.code,g=code[0];
        if(!(g in counts)||g<prev||code!==g+String(++counts[g]).padStart(2,'0')||
          !p.querySelector('h2').innerText.startsWith(code))throw Error('severity sequence '+code);
        prev=g;
        if(g==='A')high.push(i);
        if([...p.querySelectorAll('.info h4')].map(x=>x.textContent).join('|')!=='图面问题|规范或交圈影响|修改建议')throw Error('missing issue sections');
      }
      const fast=[...document.querySelectorAll('a.quick')].map(a=>Number(a.dataset.page));
      if(JSON.stringify(high)!==JSON.stringify(fast))throw Error('A summary incomplete');
      const visited=new Set([1]);
      for(const n of visited)for(const a of pages[n-1].querySelectorAll('a'))visited.add(Number(a.dataset.page));
      if(visited.size!==pages.length)throw Error('unreachable page');

      return pages.map(p=>({kind:p.dataset.kind,appendix:p.dataset.kind==="appendix",title:p.querySelector('h2').innerText,scene:!!p.querySelector('.scene'),
          anchors:[...p.querySelectorAll('a')].map(a=>a.hash.slice(1)),
          links:[...p.querySelectorAll('a')].map(a=>Number(a.dataset.page))}));
    });
    const copy=await page.evaluate(()=>[...document.querySelectorAll('#paper .page:not([data-kind="appendix"])')].map(p=>p.innerText+'\n'+[...p.querySelectorAll('svg text')].map(t=>t.textContent).join(' ')));
    const gate=require('node:child_process').spawnSync(process.env.PYTHON || 'python',
      ['-B','-X','utf8',path.join(__dirname,'report_text.py')],{input:JSON.stringify(copy),encoding:'utf8',windowsHide:true});
    if(gate.status!==0)throw Error(gate.stderr||String(gate.error||'preflight failed'));

    const bytes=await page.pdf({preferCSSPageSize:true,printBackground:true,displayHeaderFooter:false});
    fs.writeFileSync(path.join(dir,'review.pdf'),bytes,{flag:'wx'});
    fs.writeFileSync(path.join(dir,'layout.json'),JSON.stringify(manifest),{flag:'wx'});
    console.log(JSON.stringify({pages:manifest.length,bytes:bytes.length}));
  } finally {await browser.close();}
}
printProof(process.argv[2],process.argv[3]).catch(e=>{console.error(e.message);process.exitCode=1;});
