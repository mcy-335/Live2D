'use strict';
/* 桌宠模式：聊天气泡、语音播放口型、情绪表情、设置面板。
   仅在 index.html?pet=1 时启用；网页版（无该参数）保持原控制台不变。 */
(function(){
 const PET=new URLSearchParams(location.search).get('pet')==='1';
 const $p=id=>document.getElementById(id);
 if(!PET||!$p('pet-ui'))return;

 const API='';
 let chatPlaceholder=$p('pet-input').placeholder;
 const host=window.chrome&&window.chrome.webview;
 let character=null,bubbleTimer=0,petCtx=null,lastHit='',warmMode='auto';
 let voiceEnabled=true,lastWarm=-Infinity,turn=0,pendingVoice=null;

 document.body.classList.add('pet');
 $p('pet-ui').hidden=false;
 document.body.classList.add('clean');

 function post(msg){if(host)host.postMessage(msg)}
 function api(path,options){
  return fetch(API+path,options).then(async r=>{
   let data=null;try{data=await r.json()}catch(e){}
   if(!r.ok)throw new Error((data&&(data.detail||data.error))||('HTTP '+r.status));
   return data;
  });
 }

 /* 透明背景，模型铺满窗口、底部给输入条留位置 */
 layout=function(){
  if(!model||!rig)return;
  const bar=$p('pet-bar');
  const barH=(bar&&!bar.hidden)?bar.offsetHeight+26:76;
  const targetH=Math.max(120,innerHeight-barH-6);
  const targetW=Math.max(120,innerWidth-16);
  let base=Math.min(targetW/rig.width,targetH/rig.height);
  let centerY=(innerHeight-barH)/2;
  if(captain){
   // 阿蕾奇诺的 3:4 画布中，人物约占高度的 92%，衣摆贴近画布底边。
   // 队长原画的透明留白为左右各 27、顶 38、底 12，按可见轮廓等比适配。
   const frameH=Math.min(targetH,targetW*4/3);
   const unit=rig.width/1140,hem=rig.height-12*unit;
   base=Math.min(targetW/(rig.width-54*unit),frameH*.92/(hem-38*unit));
   // 仅对齐默认视图，滚轮缩放仍以鼠标为中心。
   centerY+=frameH/2-(hem-rig.height/2)*base;
  }
  model.scale.set(base*zoom);
  model.position.set(innerWidth/2+pan[0],centerY+pan[1]);
  reportHits(true);
 };
 if(model&&rig)layout();

 function showBubble(text,ms){
  const box=$p('pet-bubble');
  $p('pet-bubble-text').textContent=text;
  box.hidden=false;
  $p('pet-typing').hidden=true;
  clearTimeout(bubbleTimer);
  if(ms>0)bubbleTimer=setTimeout(()=>{box.hidden=true;reportHits(true)},ms);
  reportHits(true);
 }
 function setTyping(on){
  $p('pet-typing').hidden=!on;
  if(on)$p('pet-bubble').hidden=true;
  reportHits(true);
 }

 function applyEmotion(name){
  if(!character)return;
  const map=character.emotions||{};
  const index=Object.prototype.hasOwnProperty.call(map,name)?map[name]:0;
  try{setExpr(index)}catch(e){}
 }

 function prewarm(){
  const now=performance.now();
  if(!voiceEnabled||now-lastWarm<15000)return;
  lastWarm=now;
  api('/api/voice/warm',{method:'POST'}).catch(()=>{lastWarm=-Infinity});
 }
 function stopSpeech(){
  if(pendingVoice){pendingVoice.abort();pendingVoice=null}
 }

 async function readChat(response,receive){
  if(!response.ok){
   const info=await response.json().catch(()=>null);
   throw Error(info?.detail||('HTTP '+response.status));
  }
  const reader=response.body.getReader(),decoder=new TextDecoder();
  let buffer='',complete=false;
  try{
   while(!complete){
    const {done,value}=await reader.read();
    if(done)break;
    buffer+=decoder.decode(value,{stream:true});
    let end;
    while((end=buffer.indexOf('\n'))>=0){
     const line=buffer.slice(0,end);buffer=buffer.slice(end+1);
     if(!line.trim())continue;
     const event=JSON.parse(line);
     if(event.error)throw Error(event.error);
     receive(event);
     if(event.done){complete=true;break}
    }
   }
   if(!complete)throw Error('回复中断');
  }finally{
   if(!complete)await reader.cancel().catch(()=>{});
   reader.releaseLock();
  }
 }

 async function send(){
  if(saving||!activeProvider)return;
  const input=$p('pet-input'),text=input.value.trim();
  if(!text)return;
  const id=++turn;
  stopSpeech();prewarm();
  const controller=new AbortController();
  pendingVoice=controller;
  const current=()=>id===turn&&!controller.signal.aborted;
  const started=performance.now();
  let hint=0,reply='',emotion='',speech=null;
  input.placeholder=chatPlaceholder;input.value='';
  setTyping(true);
  function voiceError(e){
   if(!current())return;
   clearTimeout(hint);
   console.warn('语音暂不可用',e.message);
   input.placeholder='语音暂不可用，可继续聊天';
  }
  if(voiceEnabled){
   // Resume during the user gesture to satisfy WebView/browser autoplay rules.
   try{
    petCtx=petCtx||new (window.AudioContext||window.webkitAudioContext)();
    petCtx.resume().catch(voiceError);
    speech=new PetSpeech(petCtx,controller.signal,pa=>{
     if(!current())return;
     clearTimeout(hint);input.placeholder=chatPlaceholder;
     analyser=pa;samples=new Float32Array(pa.fftSize);volume=0;
     console.info('首段音频已排入播放队列',Math.round(performance.now()-started),'ms');
    },pa=>{
     if(analyser===pa){analyser=samples=null;volume=0}
    },voiceError,lastState?.active_character||'feiyue');
   }catch(e){voiceError(e)}
  }
  try{
   const response=await fetch('/api/chat/stream',{method:'POST',signal:controller.signal,
    headers:{'Content-Type':'application/json'},body:JSON.stringify({
     text,character_id:lastState?.active_character||'feiyue',provider:activeProvider,model:catalog[activeProvider].model})});
   if(response.status===409&&current()&&!input.value)input.value=text;
   await readChat(response,event=>{
    if(!current())return;
    if(event.emotion!==emotion){emotion=event.emotion;applyEmotion(emotion||'neutral')}
    if(event.reply!==reply){reply=event.reply;showBubble(reply,0)}
    if(speech)for(const phrase of event.say){
     if(!hint)hint=setTimeout(()=>{
      if(current()&&!speech.analyser&&!speech.failed)input.placeholder='语音准备中，仍可继续输入…';
     },750);
     speech.enqueue(phrase);
    }
   });
   if(speech)await speech.finish();
   if(current()&&!$p('pet-bubble').hidden&&$p('pet-bubble-text').textContent===reply)
    showBubble(reply,15000);
  }catch(e){
   if(!current())return;
   stopSpeech();input.placeholder=chatPlaceholder;
   showBubble(reply?reply+'\n（回复中断）':'未能收到回复，'+e.message,8000);
  }finally{
   clearTimeout(hint);
   if(id===turn){$p('pet-typing').hidden=true;reportHits(true)}
  }
 }

 for(const event of ['focus','pointerdown','input'])$p('pet-input').addEventListener(event,prewarm);
 $p('pet-input').addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey){e.preventDefault();send()}
 });
 $p('pet-send').addEventListener('click',send);
 const picker=$p('quick-model'),providerBox=$p('set-provider'),modelBox=$p('set-model');
 const platformNames={deepseek:'DeepSeek',qwen:'千问',doubao:'豆包',ollama:'本机'};
 const shortLabels={'deepseek-chat':'DeepSeek','deepseek-flash':'DS Flash','deepseek-v4-pro':'DS Pro',
  'qwen-plus-character':'千问·角色','qwen-flash-character':'千问·轻量','qwen-plus':'千问 Plus',
  'doubao-seed-character-260628':'豆包·角色','doubao-seed-character-251128':'豆包·2511',
  'qwen3.5:4b':'本机·4B'};
 const notes={
  deepseek:'使用 DeepSeek 官方密钥。更换模型可沿用此平台的密钥。',
  qwen:'使用阿里云百炼北京地域的密钥。业务空间 ID 可在百炼控制台查看。',
  doubao:'使用火山方舟北京地域的密钥。也可选自定义模型，填写 ep- 开头的接入点 ID。',
  ollama:'需先启动 Ollama 并准备好本机模型。桌宠只连接本机 11434 端口，推理会占用电脑资源。'
 };
 let catalog={},activeProvider='',activeValue='',saving=false,lastState=null;
 let settingsTicket=0;
 function available(p){return p==='ollama'||catalog[p].api_key_set}
 function optionsFor(p){
  const item=catalog[p],models={...item.models};
  for(const id of [item.custom_model,item.model]){
   if(id&&!Object.hasOwn(models,id))models[id]=id;
  }
  return models;
 }
 function updateModels(state){
  if(!state?.providers?.[state.active_provider])
   throw Error('本地服务版本不匹配，请退出旧版桌宠和网页版后重新启动。');
  lastState=state;
  character=state.character;
  post({type:'character',name:character.name||'桌宠'});
  document.title=(character.name||'桌宠')+'桌宠';
  const title=$p('settings-title');
  if(title.firstChild?.nodeType===Node.TEXT_NODE)title.firstChild.textContent=(character.name||'桌宠')+' · 设置';
  chatPlaceholder='和'+(character.name||'桌宠')+'说点什么…';
  $p('pet-input').placeholder=chatPlaceholder;
  catalog=state.providers;activeProvider=state.active_provider;
  const current=catalog[activeProvider].model;
  activeValue=activeProvider+'|'+current;
  picker.replaceChildren();
  for(const [p,item] of Object.entries(catalog)){
   const group=document.createElement('optgroup');
   group.label=item.name+(available(p)?'':' · 需密钥');
   for(const [id,label] of Object.entries(optionsFor(p)))group.append(new Option(label,p+'|'+id));
   picker.append(group);
  }
  picker.append(new Option('管理模型与密钥…','manage'));
  picker.value=activeValue;
  $p('model-label').textContent=Object.hasOwn(shortLabels,current)?shortLabels[current]:platformNames[activeProvider]+'·自定';
  $p('model-switch').title=catalog[activeProvider].name+' · '+current+'（点击切换）';
  picker.disabled=false;
 }
 function setError(message=''){
  $p('set-error').hidden=!message;
  $p('set-error').textContent=message;
 }
 function refreshShare(){
  $p('share-note').textContent=$p('set-share').checked?
   '每次发消息会提供当前角色在各平台的近期对话。':'仅使用当前角色在此平台的对话。';
 }
 function chooseProvider(p,model){
  const item=catalog[p];
  providerBox.value=p;
  modelBox.replaceChildren();
  for(const [id,label] of Object.entries(optionsFor(p))){
   const option=new Option(label,id);option.title=id;modelBox.append(option);
  }
  modelBox.append(new Option('自定义模型 ID…',''));
  modelBox.value=model||item.model;
  $p('custom-field').hidden=!!modelBox.value;
  $p('set-custom').value=item.custom_model||'';
  $p('set-custom').placeholder=p==='doubao'?'模型名称或 ep- 接入点 ID':item.model;
  $p('set-key').value='';
  $p('key-field').hidden=p==='ollama';
  $p('key-label').textContent=item.name+' API Key';
  $p('set-key').placeholder=item.api_key_set?'已配置，留空保留现有密钥':'仅在本机加密保存';
  $p('workspace-field').hidden=p!=='qwen';
  $p('set-workspace').value=item.workspace_id||'';
  $p('provider-note').textContent=notes[p];
  $p('set-share').checked=item.share_history;
  $p('set-save').textContent=p===activeProvider?'保存设置':'保存并切换';
  refreshShare();setError();
 }
 function closeSettings(){
  ++settingsTicket;
  $p('set-key').value='';
  $p('pet-settings').hidden=true;reportHits(true);
 }
 const settingsBody=document.querySelector('#pet-settings .settings-body');
 const settingsActions=document.querySelector('#pet-settings .pet-actions');
 for(const type of ['input','change'])settingsBody.addEventListener(type,()=>{++settingsTicket});
 function fillSettings(state,p,model){
   if(lastState!==state)updateModels(state);
   providerBox.replaceChildren();
   for(const [id,item] of Object.entries(catalog)){
    providerBox.append(new Option(item.name+(available(id)?'':' · 需密钥'),id));
   }
   chooseProvider(p||activeProvider,model);
   $p('set-character').replaceChildren(...(state.characters||[]).map(c=>new Option(c.name,c.id)));
   $p('set-character').value=state.active_character||'feiyue';
   refreshCharacter();
   $p('set-name').value=character.name||'';
   $p('set-persona').value=character.system_prompt||'';
   $p('set-greeting').value=character.greeting||'';
   $p('set-warm').value=state.gpt_sovits?.warm_mode||'auto';
   $p('persona-details').open=false;
   settingsBody.hidden=settingsActions.hidden=false;
   settingsBody.scrollTop=0;
   reportHits(true);
   if(p&&!available(p))$p('set-key').focus();
 }
 function refreshCharacter(){
  const different=$p('set-character').value!==lastState?.active_character;
  $p('switch-character').disabled=!different;
  $p('set-save').disabled=$p('set-clear').disabled=different;
  $p('role-note').textContent=different?'点击「切换角色」后会重新载入桌宠，未保存的设置会丢失。':'每位角色都有独立的形象、音色、人设和记忆。';
 }
 $p('set-character').onchange=refreshCharacter;
 $p('switch-character').onclick=async()=>{
  const id=$p('set-character').value;
  if(!id||id===lastState?.active_character||saving)return;
  const button=$p('switch-character');button.disabled=true;setError();
  ++turn;stopSpeech();setTyping(false);saving=true;settingsBody.inert=true;
  button.textContent='切换中…';
  try{
   await api('/api/character/select',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({id})});
   location.reload();
  }catch(e){
   saving=false;settingsBody.inert=false;button.textContent='切换角色';refreshCharacter();
   setError('切换未完成，'+e.message);
  }
 };
 async function openSettings(p,model){
  if(saving||!$p('pet-settings').hidden)return;
  endWindowDrag();
  const ticket=++settingsTicket;
  $p('pet-settings').hidden=false;
  settingsBody.hidden=settingsActions.hidden=!lastState;
  setError(lastState?'':'正在读取本机设置…');
  reportHits(true);
  if(lastState)fillSettings(lastState,p,model);
  try{
   const state=await api('/api/character',{signal:AbortSignal.timeout(5000)});
   if(ticket!==settingsTicket)return;
   if(lastState&&lastState.active_character!==state.active_character){location.reload();return}
   if(!lastState||JSON.stringify(state)!==JSON.stringify(lastState))fillSettings(state,p,model);
  }catch(e){
   if(ticket===settingsTicket)setError('未能刷新设置，'+e.message);
  }
 }
 async function persist(settings,fromPanel){
  if(saving)return;
  ++settingsTicket;
  const button=$p('set-save'),label=button.textContent;
  saving=true;picker.disabled=true;button.disabled=true;
  if(fromPanel){
   setError();
   button.textContent='正在保存…';
   settingsBody.inert=true;
   $p('set-clear').disabled=true;
  }
  try{
   const out=await api('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},
    signal:AbortSignal.timeout(9000),body:JSON.stringify({...settings,character_id:lastState?.active_character})});
   updateModels(out);
   if(fromPanel){
    closeSettings();
    const previous=warmMode;
    warmMode=out.gpt_sovits?.warm_mode||'auto';
    if(previous!==warmMode&&warmMode==='auto')prewarm();
   }
   if($p('pet-typing').hidden&&!analyser)
    showBubble('已选用 '+platformNames[activeProvider]+' · '+optionsFor(activeProvider)[catalog[activeProvider].model],2600);
  }catch(e){
   picker.value=activeValue;
   const message=e.name==='TimeoutError'||e.name==='AbortError'
    ?'本机服务未响应，保存结果尚未确认。请稍后重试，若仍无响应请退出桌宠再启动。'
    :e instanceof TypeError?'本机服务连接中断，请重新打开桌宠并核对设置。'
    :(fromPanel?'保存未完成，':'切换未完成，')+e.message;
   if(fromPanel&&!$p('pet-settings').hidden)setError(message);
   else showBubble(message,7000);
  }finally{
   saving=false;picker.disabled=false;button.disabled=false;
   if(fromPanel){
    button.textContent=label;
    settingsBody.inert=false;
    $p('set-clear').disabled=false;
   }
  }
 }
 picker.addEventListener('change',()=>{
  const value=picker.value;
  picker.value=activeValue;
  if(value==='manage')return openSettings();
  if(value===activeValue)return;
  const [p,model]=value.split('|');
  if(!available(p))return openSettings(p,model);
  return persist({provider:p,model},false);
 });
 providerBox.addEventListener('change',()=>chooseProvider(providerBox.value));
 modelBox.addEventListener('change',()=>{
  $p('custom-field').hidden=!!modelBox.value;
  if(!modelBox.value)$p('set-custom').focus();
 });
 $p('set-share').addEventListener('change',refreshShare);
 $p('pet-open-settings').addEventListener('click',()=>openSettings());
 $p('pet-settings-close').addEventListener('click',closeSettings);
 document.addEventListener('keydown',e=>{
  if(e.key==='Escape'&&!$p('pet-settings').hidden)closeSettings();
 });
 $p('set-save').addEventListener('click',()=>{
  const provider=providerBox.value;
  const settings={provider,model:modelBox.value||$p('set-custom').value.trim(),
   warm_mode:$p('set-warm').value,share_history:$p('set-share').checked,
   character:{name:$p('set-name').value.trim()||character.name,
    greeting:$p('set-greeting').value,system_prompt:$p('set-persona').value}};
  if(!settings.model)return setError('请填写模型 ID');
  if(provider==='qwen')settings.workspace_id=$p('set-workspace').value.trim();
  const key=$p('set-key').value.trim();
  if(provider!=='ollama'&&key)settings.api_key=key;
  if(provider!==activeProvider&&!available(provider)&&!settings.api_key)
   return setError('请填写'+catalog[provider].name+'的 API Key');
  return persist(settings,true);
 });
 $p('set-clear').addEventListener('click',async()=>{
  ++turn;stopSpeech();$p('pet-input').placeholder=chatPlaceholder;
  try{await api('/api/clear?character_id='+encodeURIComponent(lastState.active_character||'feiyue'),{method:'POST'});closeSettings();showBubble('当前角色的记忆已清空。',3000)}
  catch(e){setError('清空失败，'+e.message)}
 });

 // Hold the pointer on the canvas, even if a fast drag crosses the chat bar.
 // Screen coordinates stay stable as the native window follows the pointer.
 const stage=$p('stage');
 let press=null;
 stage.addEventListener('pointerdown',e=>{
  if(e.button!==0||!e.isPrimary||press||!$p('pet-settings').hidden)return;
  e.preventDefault();
  press={id:e.pointerId,x:e.screenX,y:e.screenY,scale:host?devicePixelRatio:1,
         pan:[...pan],dx:0,dy:0};
  try{stage.setPointerCapture(e.pointerId)}catch(_){}
  post({type:'drag-start'});
 });
 function moveWindow(e){
  if(!press||press.id!==e.pointerId)return;
  const dx=Math.round((e.screenX-press.x)*press.scale);
  const dy=Math.round((e.screenY-press.y)*press.scale);
  if(dx===press.dx&&dy===press.dy)return;
  press.dx=dx;press.dy=dy;
  if(host)post({type:'drag-move',dx,dy});
  else{pan=[press.pan[0]+dx,press.pan[1]+dy];layout()}
 }
 function endWindowDrag(e){
  if(!press||(e&&e.pointerId!==press.id))return;
  const id=press.id;press=null;
  if(stage.hasPointerCapture(id))stage.releasePointerCapture(id);
  post({type:'drag-end'});
 }
 window.addEventListener('pointermove',e=>{
  if(!press||e.pointerId!==press.id)return;
  if(e.buttons&1)moveWindow(e);else endWindowDrag(e);
 },true);
 window.addEventListener('pointerup',e=>{moveWindow(e);endWindowDrag(e)},true);
 window.addEventListener('pointercancel',endWindowDrag,true);
 stage.addEventListener('lostpointercapture',endWindowDrag);
 window.addEventListener('blur',()=>endWindowDrag());
 stage.addEventListener('contextmenu',e=>{e.preventDefault();endWindowDrag();post({type:'menu'})});
 document.addEventListener('contextmenu',e=>{
  if(e.target.closest&&e.target.closest('#pet-ui,#pet-settings'))return;
  e.preventDefault();
 });

 /* 通知桌面壳哪些区域可交互（用于透明区域点击穿透） */
 function norm(r){return [r.left/innerWidth,r.top/innerHeight,r.width/innerWidth,r.height/innerHeight]}
 function hitRects(){
  const rects=[];
  if(model){
   try{
    const b=model.getBounds();
    rects.push([b.x/innerWidth,b.y/innerHeight,b.width/innerWidth,b.height/innerHeight]);
   }catch(e){}
  }
  for(const id of ['pet-bar','pet-bubble','pet-typing','pet-settings']){
   const el=$p(id);
   if(el&&!el.hidden){
    const r=el.getBoundingClientRect();
    if(r.width>0&&r.height>0)rects.push(norm(r));
   }
  }
  return rects;
 }
 function reportHits(force){
  if(!host)return;
  const rects=hitRects(),msg=JSON.stringify(rects);
  if(!force&&msg===lastHit)return;
  lastHit=msg;post({type:'hit',rects});
 }
 if(host)setInterval(()=>reportHits(false),350);
 window.addEventListener('pagehide',()=>{
  endWindowDrag();++turn;stopSpeech();if(petCtx){petCtx.close();petCtx=null}
 });

 if(host)host.addEventListener('message',e=>{
  let data=e.data;
  try{if(typeof data==='string')data=JSON.parse(data)}catch(err){return}
  if(!data)return;
  if(data.type==='open-settings')openSettings();
  if(data.type==='focus-input'){try{$p('pet-input').focus()}catch(err){}}
 });

 function sleep(ms){return new Promise(r=>setTimeout(r,ms))}
 async function boot(){
  try{
   const state=await initialCharacter;
   updateModels(state);
   voiceEnabled=state.gpt_sovits?.enabled!==false;
   warmMode=state.gpt_sovits?.warm_mode||'auto';
   for(let i=0;i<200;i++){if(typeof model!=='undefined'&&model)break;await sleep(150)}
   if(turn===0)showBubble(character.greeting||'……',12000);
   if(warmMode==='auto'&&model)prewarm();
  }catch(e){
   showBubble('暂时无法连接本地服务，请重新打开「阿蕾奇诺桌宠」。',0);
  }
 }
 boot();
})();
