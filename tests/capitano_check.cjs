const {chromium}=require('playwright'),assert=require('node:assert/strict'),path=require('path');
const base=process.argv[2],output=path.resolve(__dirname,'../../队长工程');
async function test(){
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--mute-audio','--enable-unsafe-swiftshader','--no-first-run']});
 try{
 const page=await browser.newPage({viewport:{width:522,height:705}});
 const errors=[];
 page.on('pageerror',e=>{errors.push(e.message);console.error(e.stack)});
 page.on('console',m=>{if(m.type()==='error')console.log(m.text().slice(0,250))});
 page.on('response',r=>{if(r.status()>=400)console.log(r.url(),r.status())});
 await page.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort());
 await page.goto(base+'/?pet=1');
 const ready=async id=>page.waitForFunction(id=>document.querySelector('#loading').hidden&&!!model&&document.querySelector('#quick-model:enabled')&&params.ids.length===id,id,{timeout:30000});
 await ready(38);
 const snap=async file=>page.screenshot({path:path.join(output,file+'.png'),omitBackground:true});
 console.log(await page.evaluate(()=>[raw.drawables.ids,Array.from(raw.drawables.renderOrders),Object.fromEntries(params.ids.slice(0,9).map((k,i)=>[k,[params.minimumValues[i],params.maximumValues[i]]]))]));
 await snap('desktop');
 await page.evaluate(()=>{document.querySelector('#pet-bubble').hidden=true});
 const positions=[];
 for(const [name,x,y,expr] of [['front',0,0,0],['left',-1,.65,2],['right',1,-.65,7]]){
  await page.evaluate(([x,y,e])=>{setExpr(e);target[0]=x;target[1]=y},[x,y,expr]);
  await page.waitForFunction(x=>Math.abs(follow[0]-x)<.02,x);
  await page.waitForTimeout(400);
  await snap(name);
  positions.push(await page.evaluate(()=>{
   if(!Array.from(params.values).every(Number.isFinite))throw Error('non-finite value');
   for(let i=0;i<raw.drawables.ids.length;i++)if(!rig.coreModel.getDrawableVertices(i).every(Number.isFinite))throw Error('mesh '+i);
   return Array.from(rig.coreModel.getDrawableVertices(raw.drawables.ids.indexOf('ArtMeshFace'))).slice(0,2)
  }));
 }
 console.log('head poses',positions);assert(Math.abs(positions[1][0]-positions[2][0])>.002);
 const motion=await page.evaluate(()=>{
  setExpr(0);target.fill(0);follow.fill(0);
  const pitch=()=>params.values[params.ids.indexOf('ParamAngleY')];
  const center=()=>{for(let i=0;i<90;i++)animate(1/60)};
  clock=0;center();const silent=pitch();
  analyser={getFloatTimeDomainData:data=>data.fill(.16)};samples=new Float32Array(512);
  clock=0;center();const talking=pitch();
  analyser=null;samples=null;volume=0;
  for(let i=0;i<8;i++){setExpr(i);animate(.016);if(!params.values.every(Number.isFinite))throw Error('expression '+i)}
  setExpr(0);
  return {silent,talking};
 });
 console.log(motion);assert(motion.silent-motion.talking>1);
 const sizes=[{width:460,height:640},{width:368,height:512},{width:522,height:705}];
 const frames={};
 for(const [id,n] of [['feiyue',48],['capitano',38]]){
  await page.click('#pet-open-settings');
  await page.waitForSelector('#set-character');
  await page.selectOption('#set-character',id);
  if(id==='capitano')await snap('switch');
  await Promise.all([page.waitForEvent('load'),page.click('#switch-character')]);
  await ready(n);
  console.log('loaded',id,await page.inputValue('#quick-model'));
  frames[id]=[];
  for(const size of sizes){
   await page.setViewportSize(size);
   const bounds=await page.evaluate(()=>{
    // Compare opaque artwork, not the differently padded Cubism canvases.
    app.renderer.resize(innerWidth,innerHeight);
    zoom=1;pan=[0,0];layout();setExpr(0);target.fill(0);follow.fill(0);clock=0;
    const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true});
    const w=canvas.width=innerWidth,h=canvas.height=innerHeight;
    function measure(){
     model.update(1000/60);app.render();
     ctx.clearRect(0,0,w,h);ctx.drawImage(document.querySelector('#stage'),0,0,w,h);
     const pixels=ctx.getImageData(0,0,w,h).data;
     let top=h,bottom=-1,left=w,right=-1;
     for(let i=3;i<pixels.length;i+=4)if(pixels[i]>42){
      const x=(i>>2)%w,y=Math.floor((i>>2)/w);
      top=Math.min(top,y);bottom=Math.max(bottom,y);
      left=Math.min(left,x);right=Math.max(right,x);
     }
     if(bottom<top||top<=0||left<=0||right>=w-1||bottom>=document.querySelector('#pet-bar').getBoundingClientRect().top)
      throw Error('Blank or clipped pet at '+w+'x'+h);
     return {height:bottom-top+1,bottom};
    }
    for(let j=0;j<60;j++)model.update(1000/60);
    const neutral=measure();
    if(captain){
     for(let i=0;i<8;i++){
      setExpr(i);target[0]=i%2?1:-1;target[1]=i%4<2?1:-1;
      for(let j=0;j<40;j++)if(j%10===4)measure();else model.update(1000/60);
     }
     setExpr(0);target.fill(0);
    }
    return neutral;
   });
   frames[id].push(bounds);
  }
 }
 console.log('Visible model bounds',frames);
 for(const i of sizes.keys()){
  assert(Math.abs(frames.feiyue[i].height-frames.capitano[i].height)<=5);
  assert(Math.abs(frames.feiyue[i].bottom-frames.capitano[i].bottom)<=2);
 }
 assert.deepEqual(errors,[]);
 } finally{await browser.close()}
}
test().catch(e=>{console.error(e);process.exitCode=1});
