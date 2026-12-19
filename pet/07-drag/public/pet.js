'use strict';
/* 桌宠模式：聊天气泡、语音播放口型、情绪表情、设置面板。
   仅在 index.html?pet=1 时启用；网页版（无该参数）保持原控制台不变。 */
(function(){
 const PET=new URLSearchParams(location.search).get('pet')==='1';
 const $p=id=>document.getElementById(id);
 if(!PET||!$p('pet-ui'))return;

 const API='';
 const chatPlaceholder=$p('pet-input').placeholder;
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
  const base=Math.min(targetW/rig.width,targetH/rig.height);
  model.scale.set(base*zoom);
  model.position.set(innerWidth/2+pan[0],(innerHeight-barH)/2+pan[1]);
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
    },voiceError);
   }catch(e){voiceError(e)}
  }
  try{
   const response=await fetch('/api/chat/stream',{method:'POST',signal:controller.signal,
    headers:{'Content-Type':'application/json'},body:JSON.stringify({
     text,provider:activeProvider,model:catalog[activeProvider].model})});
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
 let catalog={},activeProvider='',activeValue='',saving=false;
 function available(p){return p==='ollama'||catalog[p].api_key_set}
 function optionsFor(p){
  const item=catalog[p],models={...item.models};
  for(const id of [item.custom_model,item.model]){
   if(id&&!Object.hasOwn(models,id))models[id]=id;
  }
  return models;
 }
 function updateModels(state){
  character=state.character;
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
   '每次发送消息会一并提供各平台最近的对话内容。':'仅使用当前平台的对话。所有模型共用同一人设和音色。';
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
  $p('set-key').value='';
  $p('pet-settings').hidden=true;reportHits(true);
 }
 async function openSettings(p,model){
  if(saving)return;
  try{
   const state=await api('/api/character');
   updateModels(state);
   providerBox.replaceChildren();
   for(const [id,item] of Object.entries(catalog)){
    providerBox.append(new Option(item.name+(available(id)?'':' · 需密钥'),id));
   }
   chooseProvider(p||activeProvider,model);
   $p('set-name').value=character.name||'';
   $p('set-persona').value=character.system_prompt||'';
   $p('set-greeting').value=character.greeting||'';
   $p('set-warm').value=state.gpt_sovits?.warm_mode||'auto';
   $p('persona-details').open=false;
   $p('pet-settings').hidden=false;
   document.querySelector('.settings-body').scrollTop=0;
   reportHits(true);
   if(p&&!available(p))$p('set-key').focus();
  }catch(e){showBubble('设置加载失败，'+e.message,6000)}
 }
 async function persist(settings,fromPanel){
  if(saving)return;
  saving=true;picker.disabled=true;$p('set-save').disabled=true;
  try{
   const out=await api('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(settings)});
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
   if(fromPanel)setError('保存失败，'+e.message);
   else showBubble('切换失败，'+e.message,5000);
  }finally{
   saving=false;picker.disabled=false;$p('set-save').disabled=false;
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
   character:{name:$p('set-name').value.trim()||'阿蕾奇诺',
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
  try{await api('/api/clear',{method:'POST'});closeSettings();showBubble('记忆已清空。',3000)}
  catch(e){setError('清空失败，'+e.message)}
 });

 /* 窗口拖动交给桌面壳处理 */
 $p('stage').addEventListener('pointerdown',e=>{
  if(e.button===0)post({type:'drag'});
 });
 $p('stage').addEventListener('contextmenu',e=>e.preventDefault());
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
  ++turn;stopSpeech();if(petCtx){petCtx.close();petCtx=null}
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
   const state=await api('/api/character');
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
