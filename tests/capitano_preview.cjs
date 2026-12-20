// Offline preview. Use the same Core mesh renderer and audio response as pet.js.
const {chromium}=require('playwright');
const {spawn}=require('node:child_process'),{once}=require('node:events');
const fs=require('node:fs'),path=require('node:path');
const clearer=process.env.CAP_CLEAR==='1';
const dir=path.resolve(__dirname,'../../队长工程/精修版'),base=process.argv[2];
async function main(){
 const input=clearer?path.resolve(dir,'../音色对比/新版-休息片刻.wav'):path.resolve(__dirname,'../data/voice/capitano/samples/sample2.wav');
 const wav=fs.readFileSync(input),pcm=new Int16Array(wav.buffer,wav.byteOffset+44,(wav.length-44)/2);
 const rate=wav.readUInt32LE(24),fps=30,pad=1.7,len=pad+pcm.length/rate+2.5;
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--mute-audio','--enable-unsafe-swiftshader','--no-first-run']});
 let enc;
 try{
  const page=await browser.newPage({viewport:{width:900,height:1010},deviceScaleFactor:1.5});
  await page.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort());
  await page.goto(base+'/?pet=1');
  await page.waitForFunction(()=>document.querySelector('#loading').hidden&&model&&params.ids.length===38);
  await page.evaluate(()=>{window.requestAnimationFrame=()=>0});
  await page.waitForTimeout(200);
  console.log('canvas',await page.evaluate(()=>{
   const c=document.createElement('canvas'),w=c.width=innerWidth,h=c.height=innerHeight;
   const ctx=c.getContext('2d',{alpha:false});
   const g=ctx.createRadialGradient(w*.51,h*.36,30,w*.46,h*.3,845);
   g.addColorStop(0,'#526a85');g.addColorStop(.57,'#213751');g.addColorStop(1,'#0d1626');
   clock=0;volume=0;setExpr(0);target.fill(0);follow.fill(0);
   model.position.set(w/2,h*.522);
   model.scale.set(w*.995/rig.width);
   for(let i=0;i<45;i++)model.update(1000/60);
   let rms=0;
   analyser={getFloatTimeDomainData:buf=>buf.fill(rms)};
   samples=new Float32Array(512);
   window.still=([t,phase,energy,dt])=>{
    rms=energy;
    const ease=(from,to)=>.5-.5*Math.cos(Math.PI*Math.max(0,Math.min(1,(t-from)/(to-from))));
    target[0]=-.92*ease(.36,1.35)+.82*ease(1.83,3.38)+1.05*ease(3.8,5.03)-.95*ease(5.42,6.95);
    target[1]=.33*ease(.58,1.48)-.54*ease(2.02,2.97)+.33*ease(3.42,4.91)-.12*ease(5.35,6.62)-.74*ease(7.04,7.6)+.74*ease(7.62,8.45);
    model.update(dt);app.render();
    ctx.fillStyle=g;ctx.fillRect(0,0,w,h);
    ctx.save();ctx.translate(w*.5,h*.386);ctx.scale(1.25,1.25);
    for(const radius of [268,275,405]){
     ctx.strokeStyle='rgba(242,206,146,.29)';ctx.lineWidth=radius===268?1.25:.55;
     ctx.beginPath();ctx.arc(0,0,radius,0,Math.PI*2);ctx.stroke();
    }
    ctx.fillStyle='#e2c297';ctx.rotate(Math.PI/12);
    for(let i=0;i<12;i++){
     ctx.rotate(Math.PI/6);
     ctx.beginPath();ctx.moveTo(0,-284);ctx.lineTo(3,-272);ctx.lineTo(0,-260);ctx.lineTo(-3,-272);ctx.closePath();ctx.fill();
    }
    ctx.restore();
    for(let i=0;i<84;i++){
     const k=.5+.5*Math.cos(7.17*i+t);
     ctx.fillStyle='rgba(214,233,255,'+(.1+.5*k)+')';
     ctx.beginPath();ctx.arc((i*457.2+39*Math.sin(3.96*i)+13*Math.sin(t*.69+i))%w,(i*319.15+t*(5+i%9)+20+156*Math.cos(i*2.17))%h,.4+k*(.35+(i%4)*.32),0,Math.PI*2);ctx.fill();
    }
    ctx.imageSmoothingQuality='high';
    ctx.drawImage(document.querySelector('#stage'),0,0,w,h);
    return c.toDataURL('image/png').split(',')[1];
   };
   return [rig.width,rig.height,model.x,model.y];
  }));
  const ff=path.resolve(__dirname,'../.gpt_sovits/bin/ffmpeg.exe');
  enc=spawn(ff,['-hide_banner','-loglevel','error','-y','-f','image2pipe','-framerate',String(fps),'-vcodec','png','-i','pipe:0','-i',input,'-af','adelay='+Math.round(pad*1000)+':all=1,apad','-c:a','aac','-b:a','144k','-c:v','libx264','-preset','fast','-crf','16','-pix_fmt','yuv420p','-movflags','+faststart','-shortest',path.join(dir,clearer?'备用音色预览.mp4':'队长-精修版预览.mp4')],{windowsHide:true,stdio:['pipe','ignore','inherit']});
  const end=once(enc,'close');
  for(let i=0;i<Math.ceil(len*fps);i++){
   const t=i/fps,from=Math.floor((t-pad)*rate),count=Math.round(rate/fps);
   let ss=0;
   for(let j=from;j<from+count;j++)ss+=((pcm[j]||0)/32768)**2;
   const frame=Buffer.from(await page.evaluate(a=>window.still(a),[t,t/len,Math.sqrt(ss/count),1000/fps]),'base64');
   if(i===3||i===Math.floor(len*fps*.34))fs.writeFileSync(path.join(dir,i===3?'封面.png':'预览帧.png'),frame);
   if(!enc.stdin.write(frame))await once(enc.stdin,'drain');
  }
  enc.stdin.end();
  if((await end)[0])throw Error('encode failed');
  console.log('encoded',len,'sec');
 }finally{
  if(enc&&enc.exitCode===null)enc.kill();
  await browser.close();
 }
}
main().catch(e=>{console.error(e);process.exitCode=1});
