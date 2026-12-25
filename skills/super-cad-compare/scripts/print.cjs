// Copyright (c) 2026 Huang Yingqi (Key) - SuperCAD
// SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
// Non-commercial use only. See LICENSE and NOTICE.md for terms.
// Render the local report produced by publish.py, without remote resources.
const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
async function render() {
  const [source, target, channel] = process.argv.slice(2);
  if (!target || path.extname(target).toLowerCase() !== '.pdf') throw Error('node print.cjs report.html report.pdf [chrome|msedge]');
  if (fs.existsSync(target)) throw Error('输出已存在，请使用新路径');
  const bundled = path.join(require('node:os').homedir(),'.cache','codex-runtimes','codex-primary-runtime','dependencies','node');
  const {chromium} = require(require.resolve('playwright',{paths:[__dirname,bundled,process.cwd()]}));
  const browser = await chromium.launch({headless:true,channel});
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e=>errors.push(e.message));
    const url = pathToFileURL(path.resolve(source)).href;
    await page.route('**/*', route=>route.request().url()===url ? route.continue() : route.abort());
    await page.goto(url);
    await page.emulateMedia({media:'print'});
    const size = await page.evaluate(async()=>{
      const report = JSON.parse(document.querySelector('#bundle').textContent);
      const images = [...document.querySelectorAll('main img')];
      await Promise.all(images.map(im=>im.decode()));
      await document.fonts.ready;
      if(images.length!==report.plates+report.examples.length || document.querySelectorAll('article').length!==report.plates ||
        document.querySelectorAll('#index a').length!==report.items.length || document.querySelectorAll('article[hidden]').length ||
        [...document.querySelectorAll('a')].some(a=>!document.getElementById(a.hash.slice(1)))) throw Error('目录、图像、跳转或图证数量不符');
      return [report.items.length,report.plates];
    });
    if(errors.length)throw Error(errors.join(' / '));
    const pdf = await page.pdf({preferCSSPageSize:true,printBackground:true,displayHeaderFooter:true,headerTemplate:'<span></span>',
       footerTemplate:'<div style="width:97%;font-size:10px;text-align:right;color:#52697b"><span class="pageNumber"></span> / <span class="totalPages"></span></div>'});
    fs.writeFileSync(target,pdf,{flag:'wx'});
    console.log(size[0]+' 项 / '+size[1]+' 组图证');
  } finally { await browser.close(); }
}
render().catch(e=>{console.error(e.message);process.exitCode=1});
