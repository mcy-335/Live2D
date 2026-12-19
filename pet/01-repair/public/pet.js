'use strict';
/* 桌宠模式：聊天气泡、语音播放口型、情绪表情、设置面板。
   仅在 index.html?pet=1 时启用；网页版（无该参数）保持原控制台不变。 */
(function(){
 const PET=new URLSearchParams(location.search).get('pet')==='1';
 const $p=id=>document.getElementById(id);
 if(!PET||!$p('pet-ui'))return;

 const API=(location.hostname==='127.0.0.1'&&location.port==='18753')?'':'http://127.0.0.1:18753';
 const host=window.chrome&&window.chrome.webview;
 let character=null,busy=false,bubbleTimer=0,petCtx=null,petSrc=null,lastHit='';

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
 try{bg=4;drawBg()}catch(e){}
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

 async function playAudio(b64,mime){
  if(!b64)return;
  try{
   petCtx=petCtx||new (window.AudioContext||window.webkitAudioContext)();
   await petCtx.resume();
   const bin=atob(b64),bytes=new Uint8Array(bin.length);
   for(let i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);
   const buffer=await petCtx.decodeAudioData(bytes.buffer);
   if(petSrc){try{petSrc.stop()}catch(e){}}
   const src=petCtx.createBufferSource();src.buffer=buffer;
   const pa=petCtx.createAnalyser();pa.fftSize=1024;
   src.connect(pa);pa.connect(petCtx.destination);
   analyser=pa;samples=new Float32Array(1024);volume=0;
   src.onended=()=>{if(analyser===pa){analyser=null;volume=0}};
   src.start();petSrc=src;
  }catch(e){console.error('audio',e)}
 }

 async function send(){
  if(busy)return;
  const input=$p('pet-input'),text=input.value.trim();
  if(!text)return;
  input.value='';busy=true;
  const sendBtn=$p('pet-send');sendBtn.disabled=true;
  setTyping(true);
  try{
   const data=await api('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({text})});
   if(Array.isArray(data.warnings)&&data.warnings.length)console.warn(data.warnings);
   showBubble(data.reply||'……',15000);
   applyEmotion(data.emotion||'neutral');
   if(data.error)console.warn('chat error:',data.error);
   if(data.audio)await playAudio(data.audio,data.mime);
  }catch(e){
   showBubble('连不上后端：'+e.message,6000);
  }finally{
   busy=false;sendBtn.disabled=false;$p('pet-typing').hidden=true;
   reportHits(true);
  }
 }

 $p('pet-input').addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey){e.preventDefault();send()}
 });
 $p('pet-send').addEventListener('click',send);
 $p('pet-open-settings').addEventListener('click',openSettings);
 $p('pet-settings-close').addEventListener('click',()=>{$p('pet-settings').hidden=true;reportHits(true)});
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
   $p('set-key').placeholder=state.api_key_set?'已保存（留空则不修改）':'sk-...（只保存在本机）';
   $p('set-model').value=(state.deepseek&&state.deepseek.model)||'deepseek-chat';
   $p('pet-settings').hidden=false;
   reportHits(true);
  }catch(e){showBubble('连不上后端：'+e.message,6000)}
 }

 async function saveSettings(){
  try{
   const saved=await api('/api/character',{method:'PUT',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({
     name:$p('set-name').value.trim()||'绯月',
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
  const rects=hitRects(),msg=JSON.stringify(rects);
  if(!force&&msg===lastHit)return;
  lastHit=msg;post({type:'hit',rects});
 }
 setInterval(()=>reportHits(false),350);
 window.addEventListener('resize',()=>{reportHits(true)});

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
   for(let i=0;i<200;i++){if(typeof model!=='undefined'&&model)break;await sleep(150)}
   layout();reportHits(true);
   showBubble(character.greeting||'……',12000);
  }catch(e){
   showBubble('桌面后端还没启动……请先运行「启动桌宠.cmd」。',0);
  }
 }
 boot();
})();
