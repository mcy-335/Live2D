// Run through browser_fixture.py with Playwright installed. No external requests.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base=process.argv[2];
async function check(){
 const browser=await chromium.launch({channel:'msedge',headless:true,
  args:['--mute-audio','--enable-unsafe-swiftshader','--no-first-run']});
 try{
  const page=await browser.newPage({viewport:{width:460,height:680}});
  const errors=[],spoken=[];
  page.on('pageerror',e=>{errors.push(e.message);console.error(e.message)});
  page.on('console',m=>{if(m.text().includes('音频')||m.type()==='error')console.log(m.text().slice(0,120))});
  await page.route('**/*',route=>{
   const req=route.request(),url=req.url();
   if(new URL(url).origin!==base)return route.abort();
   if(url.endsWith('/api/tts/stream'))spoken.push(req.postDataJSON().text);
   if(url.endsWith('/api/tts'))errors.push('unexpected fallback');
   return route.continue();
  });
  await page.goto(base+'/?pet=1');
  await page.waitForFunction(()=>document.getElementById('loading').hidden,null,{timeout:60000});
  assert.equal(await page.evaluate(()=>params.ids.length),48);
  console.log('Live2D ready');
  const deadline=Date.now()+160000;
  while(true){
   const status=await page.request.get(base+'/api/_test/ready');
   assert.equal(status.status(),200);
   if((await status.json()).ready)break;
   assert(Date.now()<deadline,'voice warmup timed out');
   await page.waitForTimeout(500);
  }
  console.log('Voice ready');
  const input=page.locator('#pet-input');
  const send=async text=>{await input.fill(text);await input.press('Enter')};
  await send('start');
  await page.waitForFunction(()=>expression===6&&volume>.025&&analyser!==null);
  const bubble=page.locator('#pet-bubble-text');
  assert.equal(await bubble.textContent(),'今天辛苦了。');
  console.log('Lip sync and expression before final sentence');
  await page.request.get(base+'/api/_test/ready?resume=true');
  await page.waitForFunction(()=>analyser===null&&volume===0);
  assert.equal(await bubble.textContent(),'今天辛苦了。剩下的事情，明天再处理吧。');
  await send('stop');
  await page.waitForFunction(()=>expression===5&&volume>.025);
  await send('next');
  await page.waitForFunction(()=>expression===0&&volume>.025);
  await page.waitForFunction(()=>analyser===null&&volume===0);
  await page.waitForTimeout(3500);
  assert.equal(await bubble.textContent(),'收到，已经停下了。');
  assert.deepEqual(spoken,['今天辛苦了。','剩下的事情，明天再处理吧。','先听我说。','收到，已经停下了。']);
  await page.click('#pet-open-settings');
  await page.selectOption('#set-warm','on_demand');
  await page.click('#set-save');
  await page.waitForSelector('#pet-settings',{state:'hidden'});
  await page.click('#pet-open-settings');
  assert.equal(await page.inputValue('#set-warm'),'on_demand');
  assert.deepEqual(errors,[]);
  console.log('PASS: streamed audio, interruption, cleanup, warm mode');
 }finally{await browser.close()}
}
check().catch(e=>{console.error(e);process.exitCode=1});
