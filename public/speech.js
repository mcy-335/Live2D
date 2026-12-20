'use strict';

// The local GPT-SoVITS API emits one 44-byte WAV header (length unknown),
// then signed little-endian mono PCM. Fetch can split anywhere, even in a sample.
async function readSpeechPCM(body, emit){
 const reader=body.getReader();
 const header=new Uint8Array(44);
 const block=new Uint8Array(4096);
 let headerSize=0,used=0,rate=0,played=false;
 function flush(){
  if(!used)return;
  if(used%2)throw Error('语音数据不完整');
  const pcm=new DataView(block.buffer);
  const samples=new Float32Array(used/2);
  for(let i=0;i<samples.length;i++)samples[i]=pcm.getInt16(i*2,true)/32768;
  emit(samples,rate);
  played=true;used=0;
 }
 try{
  while(true){
   const {value,done}=await reader.read();
   if(done)break;
   let pos=0;
   if(headerSize<44){
    pos=Math.min(44-headerSize,value.length);
    header.set(value.subarray(0,pos),headerSize);headerSize+=pos;
    if(headerSize<44)continue;
    const h=new DataView(header.buffer);
    rate=h.getUint32(24,true);
    if(h.getUint32(0)!==0x52494646||h.getUint32(8)!==0x57415645||
       h.getUint32(36)!==0x64617461||h.getUint16(20,true)!==1||
       h.getUint16(22,true)!==1||h.getUint16(34,true)!==16||rate<8000||rate>96000)
     throw Error('语音流格式不支持');
   }
   while(pos<value.length){
    const n=Math.min(value.length-pos,block.length-used);
    block.set(value.subarray(pos,pos+n),used);
    used+=n;pos+=n;
    if(used===block.length)flush();
   }
  }
  flush();
  if(!played)throw Error('没有收到语音');
 }finally{
  await reader.cancel().catch(()=>{});
  reader.releaseLock();
 }
}

// One queue per turn. Synthesis is serial, playback overlaps the next request.
class PetSpeech{
 constructor(ctx,signal,onStart,onEnd,onError,characterId){
  this.characterId=characterId;
  this.ctx=ctx;this.signal=signal;
  this.onStart=onStart;this.onEnd=onEnd;this.onError=onError;
  this.pending=Promise.resolve();this.nodes=new Set();
  this.next=0;this.analyser=null;this.finished=false;this.failed=false;
  signal.addEventListener('abort',()=>{
   for(const src of this.nodes){
    src.onended=null;src.stop();src.disconnect();
   }
   this.nodes.clear();this.finished=true;this.cleanup();
  },{once:true});
 }
 enqueue(phrase){
  this.pending=this.pending.then(async()=>{
   if(this.signal.aborted||this.failed)return;
   try{await this.synth(phrase)}
   catch(e){
    if(!this.signal.aborted){this.failed=true;this.onError(e)}
   }
  });
 }
 async finish(){
  await this.pending;
  this.finished=true;this.cleanup();
 }
 cleanup(){
  if(!this.finished||this.nodes.size||!this.analyser)return;
  this.analyser.disconnect();
  this.onEnd(this.analyser);this.analyser=null;
 }
 schedule(buffer){
  if(this.signal.aborted)return;
  if(!this.analyser){
   this.analyser=this.ctx.createAnalyser();this.analyser.fftSize=1024;
   this.analyser.connect(this.ctx.destination);this.onStart(this.analyser);
  }
  const src=this.ctx.createBufferSource();
  src.buffer=buffer;src.connect(this.analyser);
  src.onended=()=>{src.disconnect();this.nodes.delete(src);this.cleanup()};
  const now=this.ctx.currentTime;
  const at=this.next>now?this.next:now+.045;
  src.start(at);this.nodes.add(src);this.next=at+buffer.duration;
 }
 async synth(text){
  const options={method:'POST',signal:this.signal,headers:{'Content-Type':'application/json'},
                 body:JSON.stringify({text,character_id:this.characterId})};
  let scheduled=false;
  try{
   const r=await fetch('/api/tts/stream',options);
   if(!r.ok)throw Error('语音请求失败 '+r.status);
   await readSpeechPCM(r.body,(samples,rate)=>{
    if(this.signal.aborted)return;
    const buffer=this.ctx.createBuffer(1,samples.length,rate);
    buffer.copyToChannel(samples,0);
    this.schedule(buffer);scheduled=true;
   });
  }catch(e){
   // Never replay a partially spoken phrase.
   if(this.signal.aborted||scheduled)throw e;
   const r=await fetch('/api/tts',options);
   if(!r.ok)throw e;
   const {audio}=await r.json();
   const bytes=Uint8Array.from(atob(audio),c=>c.charCodeAt(0));
   this.schedule(await this.ctx.decodeAudioData(bytes.buffer));
  }
 }
}
