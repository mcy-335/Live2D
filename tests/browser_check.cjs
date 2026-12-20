// Run through browser_fixture.py with Playwright installed. No external requests.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
const base=process.argv[2];
async function check(){
 const browser=await chromium.launch({channel:'msedge',headless:true,
  args:['--mute-audio','--enable-unsafe-swiftshader','--no-first-run']});
 try{
  const page=await browser.newPage({viewport:{width:460,height:640}});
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
  // The browser has no desktop host, so drag the model within the canvas.
  const position=()=>page.evaluate(()=>[model.x,model.y]);
  const start=await position();
  await page.mouse.move(230,250);
  await page.mouse.down();
  await page.mouse.move(275,280,{steps:6});
  await page.mouse.up();
  await page.mouse.move(305,310);
  assert.deepEqual(await position(),[start[0]+45,start[1]+30]);
  await page.mouse.move(275,280);
  await page.mouse.down();
  await page.mouse.move(230,250);
  await page.mouse.up();
  assert.deepEqual(await position(),start);
  await page.waitForSelector('#quick-model:enabled');
  // Hold a settings refresh open. The cached form must appear straight away.
  let resume;
  const holding=new Promise(resolve=>{resume=resolve});
  await page.route('**/api/character',async route=>{
   await holding;
   await route.continue();
  },{times:1});
  const refresh=page.waitForResponse('**/api/character');
  await page.click('#pet-open-settings');
  await page.waitForSelector('#pet-settings',{timeout:2500});
  assert.equal(await page.inputValue('#set-provider'),'deepseek');
  await page.keyboard.press('Escape');
  resume();
  await refresh;
  assert(await page.locator('#pet-settings').isHidden());
  await page.route('**/api/character',route=>route.fulfill({status:503,json:{detail:'offline'}}),{times:1});
  await page.click('#pet-open-settings');
  await page.waitForSelector('#set-error');
  assert.match(await page.innerText('#set-error'),/offline/);
  await page.click('#pet-settings-close');
  console.log('PASS: browser drag, release, delayed and unavailable settings, reopen');
  const choose=async id=>{
   await page.selectOption('#quick-model',id);
   await page.waitForFunction(x=>document.querySelector('#quick-model').value===x,id);
  };
  assert.equal(await page.inputValue('#quick-model'),'deepseek|deepseek-chat');
  await page.selectOption('#quick-model','qwen|qwen-plus-character');
  await page.waitForSelector('#pet-settings');
  assert.equal(await page.inputValue('#set-provider'),'qwen');
  assert.equal(await page.inputValue('#set-model'),'qwen-plus-character');
  if(process.env.PET_PREVIEW)
   await page.screenshot({path:process.env.PET_PREVIEW});
  await page.click('#set-save');
  await page.waitForSelector('#set-error');
  await page.fill('#set-key','not-a-real-key');
  await page.selectOption('#set-provider','doubao');
  assert.equal(await page.inputValue('#set-key'),'');
  await page.selectOption('#set-provider','qwen');
  await page.fill('#set-key','test-only-qwen');
  await page.fill('#set-workspace','ws-test');
  await page.check('#set-share');
  // Leave the first save unanswered. A timeout must unlock the form without
  // losing the unsaved entry, even if the local service never sends headers.
  let stalled;
  await page.route('**/api/settings',route=>{stalled=route},{times:1});
  await page.click('#set-save');
  await page.waitForSelector('#set-save:disabled');
  assert.equal(await page.innerText('#set-save'),'正在保存…');
  await page.waitForSelector('#set-error',{timeout:13000});
  assert.match(await page.innerText('#set-error'),/未响应/);
  assert.equal(await page.inputValue('#set-key'),'test-only-qwen');
  assert(await page.isEnabled('#set-save'));
  assert(await page.isEnabled('#quick-model'));
  await stalled.abort().catch(()=>{});
  console.log('PASS: save timeout leaves form editable and retryable');
  await page.click('#set-save');
  await page.waitForSelector('#pet-settings',{state:'hidden'});
  assert.equal(await page.inputValue('#quick-model'),'qwen|qwen-plus-character');
  await choose('qwen|qwen-flash-character');
  await page.selectOption('#quick-model','doubao|doubao-seed-character-260628');
  await page.waitForSelector('#pet-settings');
  assert.equal(await page.isChecked('#set-share'),false);
  await page.fill('#set-key','test-only-ark');
  await page.selectOption('#set-model','');
  await page.fill('#set-custom','ep-test-chat');
  await page.click('#set-save');
  await page.waitForSelector('#pet-settings',{state:'hidden'});
  await choose('doubao|doubao-seed-character-260628');
  await choose('doubao|ep-test-chat');
  await choose('ollama|qwen3.5:4b');
  await choose('qwen|qwen-plus-character');
  await page.click('#pet-open-settings');
  await page.waitForSelector('#pet-settings');
  assert.equal(await page.inputValue('#set-key'),'');
  assert.equal(await page.inputValue('#set-workspace'),'ws-test');
  assert.equal(await page.isChecked('#set-share'),true);
  await page.click('#pet-settings-close');
  await choose('deepseek|deepseek-chat');
  await page.setViewportSize({width:340,height:480});
  await page.click('#pet-open-settings');
  await page.waitForSelector('#pet-settings');
  await page.selectOption('#set-provider','qwen');
  await page.selectOption('#set-model','');
  await page.click('#persona-details summary');
  assert(await page.locator('#set-save').isVisible());
  const bounds=await page.locator('#set-save').boundingBox();
  assert(bounds.x+bounds.width<=340&&bounds.y+bounds.height<=480);
  assert(await page.locator('#pet-input').evaluate(el=>el.offsetWidth>90));
  await page.click('#pet-settings-close');
  await page.setViewportSize({width:460,height:640});
  await page.waitForFunction(()=>innerWidth===460&&model.x===innerWidth/2);
  assert.deepEqual(errors,[]);
  console.log('PASS: four providers, switching, separate keys, workspace, custom id, memory toggle');
  if(process.env.PET_MODELS_ONLY){
   const after=await position();
   await page.fill('#pet-input','next');
   await page.press('#pet-input','Enter');
   await page.waitForFunction(()=>document.getElementById('pet-bubble-text').textContent==='收到，已经停下了。');
   assert.deepEqual(await position(),after);
   assert.deepEqual(errors,[]);
   console.log('PASS: mock chat after drag and settings');
   return;
  }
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
