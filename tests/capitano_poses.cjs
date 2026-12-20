// Contact sheets of real Cubism frames for the original and refined desktop rigs.
const {chromium}=require('playwright'),path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const base=process.argv[2],dir=path.resolve(__dirname,'../../队长工程/精修版');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true,args:['--mute-audio','--enable-unsafe-swiftshader','--no-first-run']});
 try{
  const series=[];
  for(const old of [true,false]){
   const page=await browser.newPage({viewport:{width:920,height:1080},deviceScaleFactor:1.25});
   page.on('pageerror',e=>console.error(e.message));
   await page.route('**/*',async r=>{
    const url=new URL(r.request().url());
    if(url.origin!==base)return r.abort();
    if(old&&url.pathname==='/api/character'){
     const response=await r.fetch(),state=await response.json();
     state.model_url='/characters/capitano/Capitano.model3.json';
     return r.fulfill({json:state});
    }
    return r.continue();
   });
   await page.goto(base+'/?pet=1');
   await page.waitForFunction(()=>document.querySelector('#loading').hidden&&!!model);
   await page.evaluate(()=>{window.requestAnimationFrame=()=>0});
   await page.waitForTimeout(100);
   const data=await page.evaluate(()=>{
    model.scale.set(900/rig.width);
    model.position.set(460,545);
    const stage=document.querySelector('#stage'),frames=[];
    const c=document.createElement('canvas');c.width=stage.width;c.height=stage.height;
    const ctx=c.getContext('2d',{willReadFrequently:true});
    const holes=[];
    const shots=[[0,0,0],[-1,.28,0],[1,-.35,0],[1,1,4],[-1,-1,2],[1,-.6,7],[-1,1,5]];
    for(const [x,y,e] of shots){
     setExpr(e);target[0]=x;target[1]=y;clock=0;
     for(let i=0;i<100;i++)model.update(1000/60);
     app.render();
     ctx.clearRect(0,0,c.width,c.height);ctx.drawImage(stage,0,0);
     const data=ctx.getImageData(0,0,c.width,c.height).data;
     // Check for unexpected transparency inside the coat and across the neck.
     let total=0,first=[];
     for(let j=0;j<c.height;j++){
      const v=j/c.height;if(v<.25||v>.94)continue;
      const edge=v>.48?.295:.045;
      for(let i=Math.ceil(c.width*(.5-edge));i<c.width*(.5+edge);i++)
       if(data[(j*c.width+i)*4+3]<96){total++;if(first.length===0)first=[i,j]}
     }
     holes.push([total,first]);
     frames.push(c.toDataURL());
    }
    return {frames,holes,count:raw.drawables.ids.length,vertices:Array.from(raw.drawables.vertexCounts).reduce((a,b)=>a+b,0)};
   });
   console.log({old,count:data.count,vertices:data.vertices,holes:JSON.stringify(data.holes)});
   assert.equal(data.count,old?9:25);
   if(!old)assert(data.holes.every(([count])=>!count),'Gap in the neck or tunic');
   series.push(data.frames);
   await page.close();
  }
  const page=await browser.newPage({viewport:{width:1200,height:778},deviceScaleFactor:1.25});
  for(const [file,names,frames,crop] of [
   ['正面精修对比',['初版','精修版'],[series[0][0],series[1][0]],false],
   ['转头精修对比',['初版','精修版'],[series[0][2],series[1][2]],false],
   ['头盔转向',['左转','正面','右转'],[series[1][1],series[1][0],series[1][2]],true],
   ['极限姿态',['抬首','垂首','侧首'],series[1].slice(3,6),true]
  ]){
   const height=crop?560:778;
   await page.setViewportSize({width:1200,height});
   await page.setContent('<!doctype html><meta charset="utf-8"><style>body{margin:0;font:600 20px "Microsoft YaHei UI",sans-serif;display:flex;background:#e2e7ef;color:#233958}section{position:relative;flex:1;text-align:center;overflow:hidden;height:100vh;background:radial-gradient(ellipse at 50% 38%,white,#ced8e5)}section+section{border-left:1px solid #b3c1d0}img{position:absolute;top:52px;left:50%;transform:translateX(-50%)}span{display:block;margin:24px 0 0}</style>');
   await page.evaluate(async({frames,names,crop})=>{
    for(let i=0;i<frames.length;i++){
     const cell=document.body.appendChild(document.createElement('section'));
     cell.appendChild(document.createElement('span')).textContent=names[i];
     const img=cell.appendChild(new Image());
     img.width=crop?1090:595;img.src=frames[i];await img.decode();
    }
   },{frames,names,crop});
   await page.screenshot({path:path.join(dir,file+'.png')});
  }
 } finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
