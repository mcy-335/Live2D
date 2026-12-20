'use strict';
// Secondary motion for the nine meshes exported by 队长工程/pack.cjs.
// Always start from this frame's Cubism result. Never mutate the Core buffers.
function createCapitanoDriver(core,drawables,ppu){
 const meshes=new Map(),clamp01=x=>Math.max(0,Math.min(1,x));
 const weight=x=>{x=clamp01(x);return x*x*(3-2*x)};
 const read=core.getDrawableVertexPositions.bind(core);
 const simulation={locks:[0,0],coat:[0,0],ruff:[0,0],chain:[0,0],cadence:[0,0]};
 let emphasis=0,prevX=0,elapsed=0;
 function integrate(s,goal,frequency,damping,dt){
  const n=Math.ceil(dt*120)||1,h=dt/n;
  for(let i=0;i<n;i++){
   s[1]+=(frequency*frequency*(goal-s[0])-2*damping*frequency*s[1])*h;
   s[0]+=s[1]*h;
  }
  return s[0];
 }
 for(let i=0;i<drawables.ids.length;i++){
  const name=drawables.ids[i];
  const kind=({ArtMeshFrontHairL:'lock',ArtMeshFrontHairR:'lock',
   ArtMeshTopwear:'ruff',ArtMeshTopwear2:'ruff',ArtMeshTopwear3:'coat',
   ArtMeshTopwear4:'coat',ArtMeshLayer:'chain',ArtMeshFace:'visor'})[name];
  if(kind)meshes.set(i,{kind,sign:/R$|[24]$/.test(name)?-1:1,vertices:new Float32Array(read(i).length)});
 }
 core.getDrawableVertexPositions=i=>meshes.get(i)?.ready?meshes.get(i).vertices:read(i);
 function pose(p,dt,t,volume,speaking){
  emphasis+=(clamp01(volume*1.8)-emphasis)*(1-Math.exp(-dt*6));
  elapsed=speaking?elapsed+dt:0;
  const note=integrate(simulation.cadence,emphasis,12,.85,dt);
  p.ParamAngleY+=note*(-3.6+1.4*Math.cos(elapsed*5.1));
  p.ParamAngleZ+=note*1.6*Math.sin(elapsed*3.2);
  p.ParamBodyLean+=note*1.5;
  p.ParamBodyAngleY+=note*.9;
  p.ParamAngleX+=1.3*Math.sin(t*.59);
  p.ParamAngleY+=.9*Math.sin(t*1.36-.6);
  p.ParamAngleZ-=p.ParamAngleX*.095;
  p.ParamBodyAngleZ-=p.ParamAngleX*.038;
  p.ParamBreath=.5+.45*Math.sin(t*1.36)+.05*note;
 }
 function step(dt,t,turn,tilt,breath,manual){
  const x=turn/20;
  const speed=Math.max(-4,Math.min(4,(x-prevX)/Math.max(dt,.001)));prevX=x;
  const hair=integrate(simulation.locks,-.8*x-.45*speed+.09*Math.sin(t*1.56),7,.61,dt);
  const cloth=integrate(simulation.coat,-.3*x-.22*speed+.16*Math.sin(t*1.04),4,.78,dt);
  const ruff=integrate(simulation.ruff,breath-.5+simulation.cadence[0]*.65,10,.65,dt);
  const gold=integrate(simulation.chain,-.52*speed-.12*x,9,.42,dt);
  for(const [i,m] of meshes){
   const v=read(i),o=m.vertices;
   if(!m.uv){
    let lo=Infinity,hi=-Infinity,l=Infinity,r=-Infinity;
    for(let j=0;j<v.length;j+=2){l=Math.min(l,v[j]);r=Math.max(r,v[j]);lo=Math.min(lo,v[j+1]);hi=Math.max(hi,v[j+1])}
    m.uv=new Float32Array(v.length);
    for(let j=0;j<v.length;j+=2){
     m.uv[j]=(v[j]-l)/Math.max(.001,r-l);
     m.uv[j+1]=(hi-v[j+1])/Math.max(.001,hi-lo);
    }
   }
   o.set(v);m.ready=true;
   if(manual)continue;
   for(let j=0;j<v.length;j+=2){
    const u=m.uv[j],d=m.uv[j+1],s=m.sign,outer=s>0?u:1-u;
    let dx=0,dy=0;
    if(m.kind==='lock'){
     const w=weight((d-.12)/.88);
     dx=w*(hair*19+Math.sin(t*1.8+s)*1.8+tilt*.9);
     dy=w*(2.5*hair*hair+1.1*s*hair);
    }else if(m.kind==='coat'){
     const w=weight((d-.32)/.68)*weight(outer*1.4);
     dx=w*(cloth*21+s*(breath-.5)*3.2);
     dy=w*(1.2*cloth*s);
    }else if(m.kind==='ruff'){
     // The roots and lower seam remain attached to the shoulder.
     const w=weight((.6-d)*1.75)*weight(outer*2.2);
     dx=s*w*ruff*4;dy=w*ruff*7;
    }else if(m.kind==='chain'){
     const w=Math.pow(Math.sin(u*Math.PI*2),2)*weight((d-.26)*14)*weight((.54-d)*15);
     dx=w*gold*4;dy=w*(ruff*2+gold*s);
    }else if(m.kind==='visor'){
     // Central metal ridge projects forward of the hinged cheek guards.
     const depth=Math.sin(Math.PI*u)*weight(d*3)*weight((1-d)*3);
     dx=depth*x*9;dy=depth*tilt*.2;
    }
    o[j]+=dx/ppu;o[j+1]+=dy/ppu;
   }
  }
 }
 return {pose,step};
}
