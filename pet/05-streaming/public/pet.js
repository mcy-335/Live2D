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
 let character=null,busy=false,bubbleTimer=0,petCtx=null,petSrc=null,lastHit='';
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
  if(petSrc){try{petSrc.stop()}catch(e){} petSrc=null}
 }
 async function playAudio(b64,id){
  if(!b64||id!==turn)return;
  try{
   petCtx=petCtx||new (window.AudioContext||window.webkitAudioContext)();
   await petCtx.resume();
   const bin=atob(b64),bytes=new Uint8Array(bin.length);
   for(let i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);
   const buffer=await petCtx.decodeAudioData(bytes.buffer);
   if(id!==turn)return;
   const src=petCtx.createBufferSource();src.buffer=buffer;
   const pa=petCtx.createAnalyser();pa.fftSize=1024;
   src.connect(pa);pa.connect(petCtx.destination);
   analyser=pa;samples=new Float32Array(1024);volume=0;
   src.onended=()=>{
    src.disconnect();pa.disconnect();
    if(petSrc===src)petSrc=null;
    if(analyser===pa){analyser=samples=null;volume=0}
   };
   src.start();petSrc=src;
  }catch(e){console.error('audio',e);throw e}
 }

 async function speakReply(data,id){
  const controller=new AbortController();
  pendingVoice=controller;
  const input=$p('pet-input');
  const hint=setTimeout(()=>{if(id===turn)input.placeholder='语音准备中，仍可继续输入…'},750);
  try{
   const speech=data.voice_pending?await api('/api/tts',{
    method:'POST',signal:controller.signal,headers:{'Content-Type':'application/json'},
    body:JSON.stringify({text:data.reply})
   }):data;
   if(id!==turn)return;
   await playAudio(speech.audio,id);
  }catch(e){
   if(e.name!=='AbortError'&&id===turn){
    console.warn('语音暂不可用',e.message);
    input.placeholder='语音暂不可用，可继续聊天';
   }
  }finally{
   clearTimeout(hint);
   if(pendingVoice===controller){
    pendingVoice=null;
    if(input.placeholder.startsWith('语音准备中'))input.placeholder=chatPlaceholder;
    if(!$p('pet-bubble').hidden&&$p('pet-bubble-text').textContent===data.reply)
     showBubble(data.reply,15000);
   }
  }
 }

 async function send(){
  if(busy)return;
  const input=$p('pet-input'),text=input.value.trim();
  if(!text)return;
  prewarm();
  const id=++turn;
  stopSpeech();
  input.placeholder=chatPlaceholder;
  input.value='';busy=true;
  const sendBtn=$p('pet-send');sendBtn.disabled=true;
  setTyping(true);
  try{
   const data=await api('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({text,defer_voice:true})});
   if(Array.isArray(data.warnings)&&data.warnings.length)console.warn(data.warnings);
   showBubble(data.reply||'……',data.voice_pending?0:15000);
   applyEmotion(data.emotion||'neutral');
   if(data.error)console.warn('chat error:',data.error);
   if(data.audio||data.voice_pending)speakReply(data,id);
  }catch(e){
   showBubble('连不上后端：'+e.message,6000);
  }finally{
   busy=false;sendBtn.disabled=false;$p('pet-typing').hidden=true;
   reportHits(true);
  }
 }

 for(const event of ['focus','pointerdown','input'])$p('pet-input').addEventListener(event,prewarm);
 $p('pet-input').addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey){e.preventDefault();send()}
 });
 $p('pet-send').addEventListener('click',send);
 $p('pet-open-settings').addEventListener('click',openSettings);
 $p('pet-settings-close').addEventListener('click',()=>{$p('set-key').value='';$p('pet-settings').hidden=true;reportHits(true)});
 $p('set-save').addEventListener('click',saveSettings);
 $p('set-clear').addEventListener('click',async()=>{
  try{await api('/api/clear',{method:'POST'});showBubble('记忆已清空。',3000)}
  catch(e){showBubble('清空失败：'+e.message,4000)}
 });

 async function openSettings(){
  try{
   const state=await api('/api/character');
   character=state.character;
   const c=character;
   $p('set-name').value=c.name||'';
   $p('set-persona').value=c.system_prompt||'';
   $p('set-greeting').value=c.greeting||'';
   $p('set-key').value='';
   $p('set-key').placeholder=state.api_key_set?'已配置，留空保留原密钥':'由 Windows 在本机加密保存';
   $p('set-model').value=(state.deepseek&&state.deepseek.model)||'deepseek-chat';
   $p('pet-settings').hidden=false;
   reportHits(true);
  }catch(e){showBubble('连不上后端：'+e.message,6000)}
 }

 async function saveSettings(){
  try{
   const saved=await api('/api/character',{method:'PUT',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({
     name:$p('set-name').value.trim()||'阿蕾奇诺',
     greeting:$p('set-greeting').value,
     system_prompt:$p('set-persona').value
    })
   });
   const settings={model:$p('set-model').value.trim()||'deepseek-chat'};
   const key=$p('set-key').value.trim();
   if(key)settings.api_key=key;
   const out=await api('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify(settings)});
   character=out.character||saved.character;
   $p('set-key').value='';
   $p('pet-settings').hidden=true;
   showBubble('设置已保存。',2500);
   reportHits(true);
  }catch(e){showBubble('保存失败：'+e.message,6000)}
 }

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
   character=state.character;
   voiceEnabled=state.gpt_sovits?.enabled!==false;
   for(let i=0;i<200;i++){if(typeof model!=='undefined'&&model)break;await sleep(150)}
   if(turn===0)showBubble(character.greeting||'……',12000);
  }catch(e){
   showBubble('暂时无法连接本地服务，请重新打开「阿蕾奇诺桌宠」。',0);
  }
 }
 boot();
})();
