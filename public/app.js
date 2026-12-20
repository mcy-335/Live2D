'use strict';
const PET=new URLSearchParams(location.search).get('pet')==='1';
const $=id=>document.getElementById(id), clamp=(v,l=0,h=1)=>Math.max(l,Math.min(v,h));
const icons=()=>lucide.createIcons();
function buttons(el,labels,onClick){
 el.replaceChildren(...labels.map((text,i)=>{
  const b=document.createElement('button');b.textContent=text;b.onclick=()=>onClick(i);return b;
 }));
}
function select(el,index){Array.from(el.children).forEach((b,i)=>{b.classList.toggle('active',i===index);b.setAttribute('aria-pressed',i===index)})}
let toastTimer;
function notify(text){$('toast').textContent=text;$('toast').hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').hidden=true,2500)}
icons();
let mode=0,tab=0,group=1,expression=0,vowel=-1,clock=0,demo=0;
let app,model,params,raw,rig,physics,expressions,motions,defs,desc,refresh=[],zoom=1,pan=[0,0],drag=null;
const target=[0,0],follow=[0,0],manual={},hidden=new Set(),strength=[],outGroups=new Map();
let physicsOutputs=[],smoothing=[];
let genericRig=false,captain=null;
const initialCharacter=fetch('/api/character',{cache:'no-store'}).then(r=>{
 if(!r.ok)throw Error('无法读取角色配置');return r.json();
});
const groups=['全部','头部','身体','眼睛','眉毛','嘴部','头发'];
const titles={AngleX:'左右转头',AngleY:'抬头低头',AngleZ:'头部侧倾',Proportion:'头身比例',BodyAngleX:'身体左右',BodyAngleY:'身体俯仰',BodyAngleZ:'身体侧倾',BodyLean:'身体前后倾',Breath:'呼吸',SleeveSway:'双袖摆动',EyeLOpen:'左眼开合',EyeROpen:'右眼开合',EyeBallX:'视线左右',EyeBallY:'视线上下',EyeBallForm:'果冻眼',BrowLY:'左眉高度',BrowRY:'右眉高度',MouthOpenY:'嘴巴开合',MouthForm:'嘴型',ClosedSmile:'闭嘴微笑',LipForm:'唇角表情',LipMotion:'轻口型'};
const layerNames=['微笑嘴线','左眼原虹膜','右眼原虹膜','马尾','后发','内搭','外套与双袖','领口','脸底','画面左眉','画面右眉','黑色侧发','前发','中性嘴线','颈部补色','画面左眼线','画面右眼线','画面左眼白','画面右眼白','画面左闭眼线','画面右闭眼线','画面左红叉虹膜','画面右红叉虹膜','张嘴与上牙'];
const layers=[12,11,4,3,9,10,15,16,17,18,19,20,21,22,13,0,23,8,14,7,6,5];
const vowels=[[.83,.18,.72],[.19,.79,.25],[.22,-.7,.46],[.42,.57,.58],[.57,-.9,.79]];
const exprLabels=['默认','欣喜','低落','生气','惊讶','凝视','微笑','眨单眼'];
function setMode(next){
 if(mode===2&&next!==2)stopCamera();
 if(mode!==3&&next===3&&params){
  for(const id of ['ParamAngleX','ParamAngleY','ParamAngleZ','ParamBodyAngleX','ParamBodyAngleY','ParamBodyAngleZ','ParamBreath','ParamEyeBallX','ParamEyeBallY']){
   manual[id]=params.values[params.ids.indexOf(id)];
  }
 }
 mode=next;select($('modes'),mode);demo=0;
 if(mode!==3)for(const id in manual)delete manual[id];
 if(mode===2&&!stream){document.body.classList.remove('clean');$('left').scrollTop=$('left').scrollHeight;notify('点击「开启摄像头」开始本地面捕')}
}
function setExpr(i){
 expression=i;select($('expressions'),i);
 for(const id in manual)if(/^Param(Mouth|Lip|Brow|Closed|Eye[LR]Open)/.test(id))delete manual[id];
 vowel=-1;select($('vowels'),-1);
}
function setVowel(i){vowel=vowel===i?-1:i;select($('vowels'),vowel);for(const id in manual)if(/^Param(Mouth|Lip|Closed)/.test(id))delete manual[id]}
function slider(title,min,max,read,write,reset){
 const row=document.createElement('div');row.className='row';
 row.innerHTML='<div class="line"><span></span><output></output></div><input type="range">';
 row.querySelector('span').textContent=title;
 const input=row.lastChild,out=row.querySelector('output');
 Object.assign(input,{min,max,step:max>1?.1:.01});input.setAttribute('aria-label',title);
 let previous;
 const sync=()=>{
  const val=clamp(read(),min,max),display=Number(val.toFixed(max>1?1:2));
  if(display===previous)return;previous=display;
  input.value=display;input.style.setProperty('--pct',100*(val-min)/(max-min)+'%');out.value=max>1?display:display.toFixed(2);
 };
 input.oninput=()=>{write(+input.value);previous=null;sync()};
 input.ondblclick=()=>{reset();previous=null;sync()};
 refresh.push(sync);sync();$('rows').append(row);
}
function toggle(name,checked,fn){
 const label=document.createElement('label'),input=document.createElement('input');
 label.append(name,input);input.type='checkbox';input.checked=checked;input.onchange=()=>fn(input.checked);$('rows').append(label);
}
function renderPanel(){
 if(!params)return;
 select($('tabs'),tab);$('rows').replaceChildren();$('filters').replaceChildren();refresh=[];
 $('hint').textContent=['双击滑杆恢复默认值','开关控制图层可见性','双击恢复原始物理强度'][tab];
 $('reset').title=['重置所有参数','显示全部图层','重置物理强度'][tab];
 if(tab===0){
  buttons($('filters'),groups,i=>{group=i;renderPanel()});select($('filters'),group);
  const all=Object.keys(titles).map(k=>'Param'+k).concat(params.ids.filter(k=>!k.startsWith('Param')));
  for(const id of all){
   const key=id.replace(/^Param/,''),i=params.ids.indexOf(id);
   const cat=!id.startsWith('Param')?6:/^(Angle|Proportion)/.test(key)?1:/^(Body|Breath|Sleeve)/.test(key)?2:key.startsWith('Eye')?3:key.startsWith('Brow')?4:5;
   if(i<0||group&&cat!==group)continue;
   const change=v=>{if(mode!==3)setMode(3);manual[id]=v};
   slider(titles[key]||desc[id],params.minimumValues[i],params.maximumValues[i],()=>manual[id]??params.values[i],change,()=>change(defs[id]));
  }
 }else if(tab===1){
  const ids=genericRig?Array.from(raw.drawables.ids,(_,i)=>i):layers;
  for(const i of ids)toggle(genericRig?(captain?.labels?.[i]||raw.drawables.ids[i]):layerNames[i],!hidden.has(i),v=>v?hidden.delete(i):hidden.add(i));
 }else{
  (physics.Meta?.PhysicsDictionary||[]).forEach(({Name},i)=>slider(Name.replace('头发弹跳 ','弹跳 · ').replace('头发 ','摆动 · ').replace(/([发尾])\d/,'$1'),0,1.5,()=>strength[i],v=>strength[i]=v,()=>strength[i]=1));
 }
 $('rows').scrollTop=0;
}
$('reset').onclick=()=>{
 if(!tab){for(const id in manual)delete manual[id];setExpr(0)}
 else if(tab===1)hidden.clear();else strength.fill(1);
 renderPanel();
};
Array.from($('modes').children).forEach((b,i)=>b.onclick=()=>setMode(i));
Array.from($('tabs').children).forEach((b,i)=>b.onclick=()=>{tab=i;renderPanel()});
buttons($('expressions'),exprLabels,setExpr);buttons($('vowels'),[...'AIUEO'],setVowel);setExpr(0);
function layout(){
 if(!model)return;
 const y=document.querySelector('header').getBoundingClientRect().bottom;
 const avail=innerHeight-y;
 const w=innerWidth>740?innerWidth-2*($('right').offsetWidth||parseFloat(getComputedStyle($('right')).width))-innerWidth*.05:innerWidth*.97;
 const h=Math.min(avail*1.055,w/.75);
 model.scale.set(h/rig.height*zoom);
 const offset=innerWidth<=740&&!document.body.classList.contains('clean')?innerHeight*.13:0;
 model.position.set(innerWidth/2+pan[0],y+avail*.5+h*.025+pan[1]-offset);
 $('scale').textContent=Math.round(zoom*100)+'%';
}
function setZoom(z,x=innerWidth/2,y=innerHeight/2){
 const n=clamp(z,.35,3.8);
 if(model){pan[0]+=(x-model.x)*(1-n/zoom);pan[1]+=(y-model.y)*(1-n/zoom)}
 zoom=n;layout();
}
$('plus').onclick=()=>setZoom(zoom*1.12);$('minus').onclick=()=>setZoom(zoom/1.12);
$('fit').onclick=()=>{pan=[0,0];zoom=1;layout()};
$('stage').onwheel=e=>{e.preventDefault();setZoom(zoom*Math.exp(-e.deltaY*.001),e.clientX,e.clientY)};
$('stage').onpointerdown=e=>{if(PET)return;drag=[e.clientX-pan[0],e.clientY-pan[1]];$('stage').setPointerCapture(e.pointerId)};
$('stage').onlostpointercapture=()=>drag=null;
window.onpointermove=e=>{
 if(drag){pan=[e.clientX-drag[0],e.clientY-drag[1]];layout();return}
 if(!model)return;
 target[0]=clamp((e.clientX-model.x)/(innerWidth*.39),-1,1);
 target[1]=clamp((model.y-model.height*.24-e.clientY)/(innerHeight*.52),-1,1);
};
document.documentElement.onpointerleave=()=>target.fill(0);
$('panels').onclick=()=>{const clean=document.body.classList.toggle('clean');$('panels').title=(clean?'显示':'收起')+'侧栏 (H)'};
new MutationObserver(layout).observe(document.body,{attributes:true,attributeFilter:['class']});
if(innerWidth<=740)$('panels').click();
window.onkeydown=e=>{if(PET)return;if(e.key.toLowerCase()==='h')$('panels').click();if(e.key==='Escape'){$('pop').hidden=true;document.body.classList.remove('clean')}};
let bg=PET?4:0,photo=null;
const colors=['#d2e7df','#f2e6dd','#dce3f6','#20ba56','transparent'];
function drawBg(){
 if(PET){
  if(!$('back').hidden)$('back').hidden=true;
  document.body.classList.add('transparent');
  return;
 }
 const c=$('back'),ctx=c.getContext('2d'),ratio=Math.min(2,devicePixelRatio);
 c.width=Math.round(innerWidth*ratio);c.height=Math.round(innerHeight*ratio);
 const w=c.width,h=c.height;
 document.body.classList.toggle('transparent',bg===4);
 if(bg===4){ctx.clearRect(0,0,w,h);return}
 if(bg===5){const s=Math.max(w/photo.width,h/photo.height);ctx.drawImage(photo,(w-s*photo.width)/2,(h-s*photo.height)/2,s*photo.width,s*photo.height);return}
 const grad=ctx.createRadialGradient(w*.5,h*.46,0,w*.5,h*.46,Math.hypot(w,h)*.55);
 const dark=document.documentElement.classList.contains('dark');
 grad.addColorStop(0,bg===3?colors[3]:dark?['#29453d','#46312c','#33374f'][bg]:'#fbfaf3');
 grad.addColorStop(1,dark&&bg!==3?['#0b1b17','#211614','#141729'][bg]:colors[bg]);
 ctx.fillStyle=grad;ctx.fillRect(0,0,w,h);
}
buttons($('swatches'),colors.map(()=>''),i=>{bg=i;select($('swatches'),i);drawBg();$('pop').hidden=true});
Array.from($('swatches').children).forEach((b,i)=>{b.title=['薄荷','暖杏','雾蓝','绿幕','透明'][i];b.style.background=i===4?'repeating-conic-gradient(#bbb 0 25%,white 0 50%) 0/12px 12px':colors[i]});
select($('swatches'),0);drawBg();
$('scene').onclick=()=>$('pop').hidden=!$('pop').hidden;
document.addEventListener('pointerdown',e=>{if(!e.target.closest('#scene,#pop'))$('pop').hidden=true});
$('upload').onclick=()=>$('file').click();
$('file').onchange=async e=>{
 const f=e.target.files[0];if(!f)return;
 try{const img=await createImageBitmap(f);photo?.close();photo=img;bg=5;drawBg();select($('swatches'),-1);$('pop').hidden=true}
 catch{notify('图片无法打开，请选择 PNG、JPG 或 WebP')}e.target.value='';
};
$('theme').onclick=()=>{const dark=document.documentElement.classList.toggle('dark');$('theme').innerHTML='<i data-lucide="'+(dark?'sun':'moon')+'"></i>';icons();drawBg()};
window.onresize=()=>{app?.renderer.resize(innerWidth,innerHeight);layout();drawBg()};
$('snap').onclick=()=>{
 if(!model)return;
 const c=document.createElement('canvas'),ctx=c.getContext('2d');c.width=$('back').width;c.height=$('back').height;
 ctx.drawImage($('back'),0,0);app.render();ctx.drawImage($('stage'),0,0,c.width,c.height);
 c.toBlob(b=>{if(!b)return notify('截图失败');const a=document.createElement('a');a.href=URL.createObjectURL(b);a.download=document.title+'-'+Date.now()+'.png';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),10000);notify('已生成舞台截图')});
};
let stream=null,detector=null,camRequest=0,face={},lastFrame=-1,lastScan=0;
let audio=null,microphone=null,analyser=null,samples=null,volume=0;
function stopCamera(){
 camRequest++;stream?.getTracks().forEach(t=>t.stop());stream=null;face={};
 $('video').srcObject=null;$('preview').hidden=true;$('status').textContent='未开启';
 $('camera').lastChild.textContent='开启摄像头';$('camera').disabled=false;
}
$('privacy').onchange=()=>{$('video').style.visibility=$('privacy').checked?'hidden':'visible';$('dots').hidden=!$('privacy').checked};
$('privacy').onchange();
async function loadFace(){
 const {FilesetResolver,FaceLandmarker}=await import('./vendor/vision_bundle.mjs');
 return FaceLandmarker.createFromOptions(await FilesetResolver.forVisionTasks('/vendor/wasm'),{
  baseOptions:{modelAssetPath:'/vendor/face_landmarker.task',delegate:'CPU'},
  runningMode:'VIDEO',numFaces:1,outputFaceBlendshapes:true,outputFacialTransformationMatrixes:true
 });
}
$('camera').onclick=async()=>{
 if(stream){stopCamera();setMode(0);return}
 mode=2;select($('modes'),2);const id=++camRequest;for(const id in manual)delete manual[id];
 $('status').textContent='准备中';$('camera').disabled=true;
 try{
  const next=await navigator.mediaDevices.getUserMedia({video:{width:{ideal:640},height:{ideal:480},facingMode:'user'},audio:false});
  if(id!==camRequest){next.getTracks().forEach(t=>t.stop());return}
  stream=next;$('video').srcObject=stream;stream.getVideoTracks()[0].onended=()=>{if(id===camRequest)setMode(0)};
  await $('video').play();
  detector??=await loadFace();
  if(id!==camRequest)return;
  $('preview').hidden=false;$('camera').disabled=false;$('camera').lastChild.textContent='关闭摄像头';
  $('left').scrollTop=$('left').scrollHeight;
 }catch(e){
  if(id!==camRequest)return;
  console.error(e);setMode(0);
  notify(e.name==='NotAllowedError'?'摄像头权限未授予':e.name==='NotFoundError'?'未找到摄像头':'无法启动面捕，请检查设备和本地模型');
 }
};
function scan(now){
 const v=$('video');
 if(!stream||!detector||v.readyState<2||v.currentTime===lastFrame||now-lastScan<45)return;
 lastFrame=v.currentTime;lastScan=now;
 let data;
 try{data=detector.detectForVideo(v,now)}catch(e){console.error(e);setMode(0);notify('面捕已停止，请重新开启');return}
 const points=data.faceLandmarks[0],ctx=$('dots').getContext('2d');
 ctx.clearRect(0,0,320,240);
 $('status').textContent=points?'跟踪中':'未检测到人脸';
 if(!points){face={};return}
 if($('privacy').checked){ctx.fillStyle='#a3edce';for(const pt of points)ctx.fillRect(pt.x*320,pt.y*240,1.6,1.6)}
 const m=data.facialTransformationMatrixes[0].data;
 const b=Object.fromEntries(data.faceBlendshapes[0].categories.map(x=>[x.categoryName,x.score]));
 const x=clamp(-Math.atan2(m[8],m[10])*57,-25,25),y=clamp(-Math.asin(clamp(m[9],-1,1))*57,-20,20);
 const blink=s=>clamp(1.08-s*1.65);
 face={ParamAngleX:x,ParamAngleY:y,ParamAngleZ:clamp(-Math.atan2(m[1],m[0])*57,-23,23),ParamBodyAngleX:x*.18,
 ParamEyeLOpen:blink(b.eyeBlinkLeft),ParamEyeROpen:blink(b.eyeBlinkRight),
 ParamEyeBallX:clamp((b.eyeLookInLeft-b.eyeLookOutLeft+b.eyeLookOutRight-b.eyeLookInRight)*.8,-.8,.8),
 ParamEyeBallY:clamp((b.eyeLookUpLeft+b.eyeLookUpRight-b.eyeLookDownLeft-b.eyeLookDownRight)*.7,-.65,.65),
 ParamBrowLY:clamp(b.browOuterUpLeft-b.browDownLeft,-.6,.6),ParamBrowRY:clamp(b.browOuterUpRight-b.browDownRight,-.6,.6),
 ParamMouthOpenY:clamp((b.jawOpen-.025)*1.85),ParamLipForm:clamp((b.mouthSmileLeft+b.mouthSmileRight)*.7-b.mouthPucker,-1,1)};
}
function stopMic(){
 microphone?.getTracks().forEach(t=>t.stop());microphone=null;
 audio?.close();audio=analyser=null;volume=0;$('mic').checked=false;
}
$('mic').onchange=async()=>{
 if(!$('mic').checked)return stopMic();
 $('mic').disabled=true;
 try{
  audio=new AudioContext();await audio.resume();
  microphone=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true},video:false});
  microphone.getAudioTracks()[0].onended=stopMic;
  analyser=audio.createAnalyser();analyser.fftSize=1024;samples=new Float32Array(1024);
  audio.createMediaStreamSource(microphone).connect(analyser);
  vowel=-1;select($('vowels'),-1);delete manual.ParamMouthOpenY;
 }catch(err){console.error(err.name,err.message);stopMic();notify('未能开启麦克风，请检查设备和权限')}
 finally{$('mic').disabled=false}
};
window.addEventListener('pagehide',()=>{stopCamera();stopMic();detector?.close();detector=null});
function sample(motion,t,p){
 for(const {Id,Segments:s} of motion.Curves){
  if(s.length<4){p[Id]=s[1];continue}
  let i=3;
  while(i+3<s.length&&t>s[i])i+=3;
  const f=clamp((t-s[i-3])/Math.max(.00001,s[i]-s[i-3]));
  p[Id]=s[i-2]+(s[i+1]-s[i-2])*f;
 }
}
function animate(dt){
 if(genericRig){
  const t=clock+=dt,p={...defs};
  const put=(id,v)=>{if(Object.hasOwn(p,id))p[id]=v};
  follow[0]+=(target[0]-follow[0])*(1-Math.exp(-dt*6));
  follow[1]+=(target[1]-follow[1])*(1-Math.exp(-dt*6));
  put('ParamAngleX',follow[0]*18);put('ParamAngleY',follow[1]*12);
  put('ParamAngleZ',Math.sin(t*1.3)*1.2);put('ParamBodyAngleX',follow[0]*3);
  put('ParamEyeBallX',follow[0]*.7);put('ParamEyeBallY',follow[1]*.6);
  put('ParamBreath',(Math.sin(t*2)+1)/2);
  if(captain&&mode===1){
   demo=(demo+dt)%17.1;
   const n=demo<9.6?0:demo<11.35?1:demo<13.9?2:3;
   sample(motions[n],demo-[0,9.6,11.35,13.9][n],p);
  }else if(mode===2)Object.assign(p,face);
  else if(mode===3)Object.assign(p,defs);
  const blink=Math.min(1,Math.abs((t%4.7)-4.45)*12);
  if(expression>0&&expressions[expression-1]){
   for(const {Id,Value,Blend} of expressions[expression-1].Parameters||[]){
    if(Object.hasOwn(p,Id))p[Id]=Blend==='Add'?p[Id]+Value:Blend==='Multiply'?p[Id]*Value:Value;
   }
  }
  for(const id of ['ParamEyeLOpen','ParamEyeROpen'])if(Object.hasOwn(p,id))p[id]*=blink;
  if(analyser){
   analyser.getFloatTimeDomainData(samples);
   let sum=0;for(const f of samples)sum+=f*f;
   const level=clamp((Math.sqrt(sum/samples.length)-.013)*8);
   volume+=(level-volume)*(1-Math.exp(-dt*(level>volume?26:11)));
   put('ParamMouthOpenY',volume);
  }
  if(captain&&mode!==1&&mode!==3)captain.pose(p,dt,t,analyser?volume:(face?.ParamMouthOpenY||0),!!analyser||mode===2);
  Object.assign(p,manual);
  for(let i=0;i<params.ids.length;i++){
   const val=clamp(p[params.ids[i]],params.minimumValues[i],params.maximumValues[i]);
   params.values[i]+=(val-params.values[i])*(1-Math.exp(-dt*25));
  }
  if(rig.physics){
   rig.physics.evaluate(rig.coreModel,dt);
   for(const [,g,i] of physicsOutputs)if(i>=0)params.values[i]=clamp(params.values[i]*strength[g],params.minimumValues[i],params.maximumValues[i]);
  }
  rig.coreModel.update();
  if(captain)captain.step(dt,t,p.ParamAngleX,p.ParamAngleZ,p.ParamBreath,mode===3);
  return;
 }
 const t=clock+=dt,p={...defs};
 if(mode===1){
  demo=(demo+dt)%17.6;
  const n=demo<7.2?1:demo<11.2?2:0;
  sample(motions[n],demo-[11.2,0,7.2][n],p);
 }else if(mode!==3){
  sample(motions[0],t%6.4,p);
  if(mode===0){
   for(let i=0;i<2;i++)follow[i]+=(target[i]-follow[i])*(1-Math.exp(-dt*6));
   const [x,y]=follow;
   p.ParamAngleX=x*18;p.ParamAngleY=y*12;p.ParamAngleZ+=-x*2.6;
   p.ParamBodyAngleX+=x*3.5;p.ParamBodyAngleY=y*1.7;p.ParamBodyAngleZ=-x*1.2;
   p.ParamEyeBallX=target[0]*.73;p.ParamEyeBallY=target[1]*.58;
  }else Object.assign(p,face);
 }
 if(expression===7)p.ParamEyeLOpen=0;
 else if(expression){
  for(const {Id,Value,Blend} of expressions[expression-1].Parameters){
   p[Id]=Blend==='Multiply'||Id.endsWith('EyeLOpen')||Id.endsWith('EyeROpen')?p[Id]*Value:Blend==='Add'?p[Id]+Value:Value;
  }
  if(expression<4){p.ParamLipForm=p.ParamMouthForm*.7;if(expression===1)p.ParamClosedSmile=.8}
 }
 if(analyser){
  analyser.getFloatTimeDomainData(samples);
  let sum=0;for(const f of samples)sum+=f*f;
  const level=clamp((Math.sqrt(sum/samples.length)-.013)*8);
  volume+=(level-volume)*(1-Math.exp(-dt*(level>volume?26:11)));p.ParamMouthOpenY=volume;
 }
 if(vowel>=0){
  const [a,b,c]=vowels[vowel];Object.assign(p,{ParamMouthOpenY:a,ParamMouthForm:b,ParamLipForm:b,ParamLipMotion:c,ParamClosedSmile:0});
 }
 Object.assign(p,manual);
 if(mode!==3)p.ParamEyeBallY*=clamp(Math.max(p.ParamEyeLOpen,p.ParamEyeROpen)/.4);
 const blend=[1,1-Math.exp(-dt*78),1-Math.exp(-dt*19),1-Math.exp(-dt*13)];
 for(let i=0;i<params.ids.length;i++){
  const id=params.ids[i],val=clamp(p[id],params.minimumValues[i],params.maximumValues[i]);
  const f=mode===3||mode===1?1:blend[smoothing[i]];
  params.values[i]+=(val-params.values[i])*f;
 }
 if(mode!==3&&rig.physics){
  rig.physics.evaluate(rig.coreModel,dt);
  for(const [id,g,i] of physicsOutputs){
   const val=params.values[i]*strength[g];
   params.values[i]=Number.isFinite(val)?clamp(val,params.minimumValues[i],params.maximumValues[i]):defs[id];
  }
 }
 rig.coreModel.update();
}
async function init(){
 const state=await initialCharacter;
 const name=state.character?.name||'桌宠';
 document.title=name+(PET?'桌宠':' Studio');
 $('stage').setAttribute('aria-label',name+' Live2D 舞台');
 document.querySelector('header h1').firstChild.textContent=name+' ';
 $('loading').textContent='正在载入'+name+'…';
 const modelUrl=state.model_url||'/model/model.model3.json';
 genericRig=modelUrl!=='/model/model.model3.json';
 const fetchModel=async file=>{const r=await fetch(new URL(file,new URL(modelUrl,location.href)));if(!r.ok)throw Error(file);return r.json()};
 const settings=await fetchModel(modelUrl);
 settings.url=modelUrl;
 const refs=settings.FileReferences;
 if(genericRig)buttons($('expressions'),['默认',...(refs.Expressions||[]).map(e=>e.Name||e.File)],setExpr);
 PIXI.utils.skipHello();
 app=new PIXI.Application({view:$('stage'),width:innerWidth,height:innerHeight,autoStart:false,backgroundAlpha:0,resolution:Math.min(2,devicePixelRatio),antialias:false});
 const [loaded,cdi,physicsData,exprData,motionData]=await Promise.all([
  PIXI.live2d.Live2DModel.from(settings,{autoInteract:false,autoUpdate:false,motionPreload:'NONE'}),
  refs.DisplayInfo?fetchModel(refs.DisplayInfo):Promise.resolve({Parameters:[]}),
  refs.Physics?fetchModel(refs.Physics):Promise.resolve({PhysicsSettings:[]}),
  Promise.all((refs.Expressions||[]).map(e=>fetchModel(e.File))),
  Promise.all(Object.values(refs.Motions||{}).filter(a=>a.length).map(a=>fetchModel(a[0].File)))
 ]);
 model=loaded;physics=physicsData;expressions=exprData;motions=motionData;
 desc=Object.fromEntries(cdi.Parameters.map(e=>[e.Id,e.Name]));
 physics.PhysicsSettings.forEach((s,i)=>{strength.push(1);s.Output.forEach(o=>outGroups.set(o.Destination.Id,i))});
 rig=model.internalModel;raw=rig.coreModel._model;params=raw.parameters;
 if(state.active_character==='capitano'){
  captain=settings.CapitanoRig
   ?createCapitanoRelief(rig.coreModel,raw.drawables,rig.pixelsPerUnit,settings.CapitanoRig)
   :createCapitanoDriver(rig.coreModel,raw.drawables,rig.pixelsPerUnit);
  $('vowels').hidden=true;
 }
 physicsOutputs=Array.from(outGroups,([id,g])=>[id,g,params.ids.indexOf(id)]);
 if(!genericRig&&(!rig.physics||physicsOutputs.some(([, ,i])=>i<0)))throw Error('物理参数映射不完整');
 smoothing=params.ids.map(id=>outGroups.has(id)?0:id.endsWith('Open')?1:id.includes('EyeBall')?2:3);
 defs=Object.fromEntries(params.ids.map((id,i)=>[id,params.defaultValues[i]]));
 const opacity=rig.coreModel.getDrawableOpacity.bind(rig.coreModel);
 rig.coreModel.getDrawableOpacity=i=>hidden.has(i)?0:opacity(i);
 rig.update=ms=>animate(ms*.001);
 model.anchor.set(.5);app.stage.addChild(model);
 captain?.attach?.(app.stage,model);
 layout();if(!PET)renderPanel();
 let last=performance.now(),tick=last,drawTime=0,frames=0;
 function frame(now){
  const dt=clamp(now-last,1,80);last=now;
  if(mode===2)scan(now);
  model.update(dt);app.render();
  if(!PET){
   frames++;
   if(now-drawTime>48){refresh.forEach(fn=>fn());drawTime=now}
   if(now-tick>=650){$('fps').textContent=Math.round(1000*frames/(now-tick))+' FPS';frames=0;tick=now}
  }
  requestAnimationFrame(frame);
 }
 frame(last);$('loading').hidden=true;
}
init().catch(e=>{console.error(e);$('loading').textContent='模型加载失败，请使用启动脚本并检查浏览器 WebGL。'});


