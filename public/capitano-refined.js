'use strict';
// Model-space articulation for the layered export. Units here match the 1140 × 1312
// layout sheet. The art, UVs, indices, draw order and body rig come from Cubism.
function createCapitanoRelief(core,drawables,ppu,profile){
 const pixels=ppu/profile.units;
 const c=core._model.canvasinfo,ox=c.CanvasOriginX/profile.units,oy=c.CanvasOriginY/profile.units;
 const rad=Math.PI/180,clip=(v,l,h)=>Math.max(l,Math.min(h,v));
 const ease=v=>{v=clip(v,0,1);return v*v*(3-2*v)};
 const read=core.getDrawableVertexPositions.bind(core);
 const params=core._model.parameters;
 const ids=Object.fromEntries(params.ids.map((id,i)=>[id,i]));
 const value=id=>params.values[ids['Param'+id]]||0;
 const ridge=(x,y)=>147-.34*Math.abs(x-570)-26*ease((y-252)/88);
 core.update();
 const lookup={},byIndex=drawables.ids.map((name,index)=>{
  const {id,label,box}=profile.parts[name];
  const rest=read(index).slice(),output=rest.slice();
  const [x0,y0,x1,y1]=box;
  const side=id.endsWith('L')?-1:1;
  const meta=new Float32Array(rest.length*3);
  const head=['shell','templeL','templeR','crest'].includes(id);
  for(let j=0;j<rest.length;j+=2){
   const x=ox+rest[j]*pixels,y=oy-rest[j+1]*pixels;
   const u=clip((x-x0)/(x1-x0),0,1),v=clip((y-y0)/(y1-y0),0,1);
   const k=j*3;
   meta[k]=x;meta[k+1]=y;meta[k+2]=u;meta[k+3]=v;
   if(head){
    if(id.startsWith('temple')){
     // Seat the outer ring on the curved gold ear guard.
     const pin=ease(((side<0?1-u:u)-.55)/.39);
     meta[k]+=side*6*pin;meta[k+1]-=19*pin;
    }
    // Project the convex shell, inset chin plate and folded gold ridge separately.
    const a=Math.abs(meta[k]-570);
    const shell=111-80*Math.pow(Math.min(1.08,a/141),2);
    // Each horn lies on a plane. Only its base merges into the curved skull.
    const hornDepth=116-.64*a+.12*(y-160);
    const z=id==='crest'?ridge(x,y):
      shell+(hornDepth-shell)*ease((199-y)/47)-22*ease((y-329)/67);
    meta[k+4]=z+(id.startsWith('temple')?9:0);
    meta[k+5]=Math.sin(u*Math.PI)**2;
   }else if(id==='capeL'||id==='capeR'){
    meta[k+4]=ease((y-635)/665)*ease((Math.abs(x-570)-346)/170);
   }else if(id.startsWith('chain')){
    meta[k+4]=Math.sin(Math.PI*u)**2;
   }
  }
  return lookup[id]={id,label,index,rest,output,meta,side,head};
 });
 core.getDrawableVertexPositions=i=>byIndex[i]?.output??read(i);
 // Specular response on the bevels. Positions use the original crest atlas.
 // The highlights follow the 3D projection, with no time-based flashing.
 let metal,actor;
 function attach(stage,model){
  actor=model;
  metal=stage.addChild(new PIXI.Graphics());
 }
 const facets=[
  [-.18,.11,0xfff7df,[1117,96,1116,145,1059,324,1041,320]],
  [.23,.09,0xfff4d5,[1129,98,1205,318,1187,323,1130,149]],
  [-.04,.06,0xfff6d1,[892,448,1010,383,1010,399,930,438]],
  [.09,.07,0xfff9df,[1236,386,1354,447,1314,437,1236,401]],
  [.16,.085,0xe4edff,[977,603,1004,537,1082,491,1032,559]],
  [-.22,.09,0xe4edff,[1165,492,1239,537,1272,606,1212,561]],
  [.025,.058,0xfffbef,[1099,489,1106,497,1081,554,1076,554]],
  [-.11,.085,0xffebbc,[1155,511,1174,567,1146,629,1165,566]]
 ].map(([axis,width,color,coords])=>{
  const points=[];
  for(let j=0;j<coords.length;j+=2){
   const x=451+(coords[j]-834)*238/576,y=35+(coords[j+1]-28)*305/752;
   points.push([x-570,y-266,ridge(x,y)]);
  }
  return {axis,width,color,points};
 });
 // Measure the Cubism collar motion at the neck joint, without relying on mesh order.
 const collar=lookup.tunic;
 let neck=0,dist=Infinity;
 for(let j=0;j<collar.rest.length;j+=2){
  const d=Math.hypot(collar.meta[j*3]-570,collar.meta[j*3+1]-450);
  if(d<dist){dist=d;neck=j}
 }
 const springs={};
 function spring(key,target,freq,damping,dt){
  const s=springs[key]??=[0,0],n=Math.max(1,Math.ceil(dt*144)),h=dt/n;
  for(let i=0;i<n;i++){
   s[1]+=h*(freq*freq*(target-s[0])-2*damping*freq*s[1]);s[0]+=s[1]*h;
  }
  return s[0];
 }
 let prev=0,prevY=0,syllable=0,elapsed=0;
 function pose(p,dt,t,volume,speaking){
  elapsed=speaking?elapsed+dt:0;
  const signal=clip(volume*1.7,0,1);
  syllable+=(signal-syllable)*(1-Math.exp(-dt*(signal>syllable?10:4.7)));
  const note=spring('voice',syllable,13,.87,dt);
  p.ParamAngleY+=note*(-3.9+1.32*Math.cos(elapsed*4.45));
  p.ParamAngleZ+=note*1.15*Math.sin(elapsed*2.8);
  p.ParamBodyLean+=note*1.23;
  p.ParamBodyAngleY+=note*.86;
  p.ParamAngleX+=1.55*Math.sin(t*.61)+.38*Math.sin(t*1.47);
  p.ParamAngleY+=.9*Math.sin(t*1.36-.6);
  p.ParamAngleZ-=p.ParamAngleX*.098;
  p.ParamBodyAngleZ-=p.ParamAngleX*.037;
  p.ParamBreath=.5+.446*Math.sin(t*1.36)+.045*note;
 }
 function step(dt,t,_turn,_tilt,_breath,manual){
  const yaw=clip(value('AngleX'),-32,32)*rad*.93;
  const pitch=clip(value('AngleY'),-24,24)*rad*.77;
  const roll=-value('AngleZ')*rad*.8;
  const sx=Math.sin(yaw),cx=Math.cos(yaw),sy=Math.sin(pitch),cy=Math.cos(pitch);
  const sr=Math.sin(roll),cr=Math.cos(roll);
  const anchor=read(collar.index);
  const dx=(anchor[neck]-collar.rest[neck])*pixels,dy=(collar.rest[neck+1]-anchor[neck+1])*pixels;
  if(metal){
   metal.clear();
   metal.position.copyFrom(actor.position);
   metal.scale.set(actor.scale.x*profile.units);
   if(!manual&&core.getDrawableOpacity(lookup.crest.index)>.9){
    for(const {axis,width,color,points} of facets){
     const intensity=Math.exp(-(((yaw+pitch*.34-roll*.4-axis)/width)**2));
     if(intensity<.025)continue;
     const xy=[];
     for(const [X,Y,Z] of points){
      const xx=X*cx+Z*sx,zz=Z*cx-X*sx,yy=Y*cy-zz*sy;
      const k=1900/(1900-(Y*sy+zz*cy-Z));
      xy.push(dx+(xx*cr-yy*sr)*k,dy-390+(xx*sr+yy*cr)*k);
     }
     metal.beginFill(color,.24*intensity).drawPolygon(xy).endFill();
    }
   }
  }
  const x=yaw/.32,y=pitch/.22;
  const vx=clip((x-prev)/Math.max(.001,dt),-5,5),vy=clip((y-prevY)/Math.max(.001,dt),-4,4);
  prev=x;prevY=y;
  const breath=value('Breath')-.5;
  const swing=spring('chain',-.35*vx-.13*x,11,.42,dt);
  const lift=spring('lift',.25*vy-.31*syllable,13,.52,dt);
  const drop=spring('drop',-.17*vx-.08*x,7.4,.4,dt);
  const cloth=spring('cloth',-.16*x-.095*vx+.14*Math.sin(t*1.05),4.3,.75,dt);
  const gold=spring('gold',-.17*vx+.19*breath,8,.56,dt);
  for(const m of byIndex){
   const {id,index,output:o,meta:a,side:s}=m,src=read(index);
   if(m.head){
    const temple=id.startsWith('temple');
    for(let j=0;j<src.length;j+=2){
     const k=j*3,w=temple&&!manual?a[k+5]:0;
     const X=a[k]-570+w*clip(swing*5,-8,8),Y=a[k+1]-266+w*clip(lift*5+s*swing*1.8,-5,6),Z=a[k+4];
     // Rotate around the skull. The change in depth, rather than absolute
     // depth, drives perspective so the frontal artwork stays undistorted.
     const xx=X*cx+Z*sx,zz=Z*cx-X*sx,yy=Y*cy-zz*sy;
     const projection=1900/(1900-(Y*sy+zz*cy-Z));
     const px=570+dx+(xx*cr-yy*sr)*projection,py=266+dy+(xx*sr+yy*cr)*projection;
     o[j]=(px-ox)/pixels;o[j+1]=(oy-py)/pixels;
    }
    continue;
   }
   o.set(src);
   if(manual)continue;
   const plume=id.startsWith('plume'),ruff=id.startsWith('ruff'),lock=id.startsWith('lock');
   const coat=id.startsWith('coat'),cape=id.startsWith('cape'),rope=id.startsWith('chain');
   if(!plume&&!ruff&&!lock&&!coat&&!cape&&!rope&&id!=='drop')continue;
   const hair=lock?spring(id,-.31*x-.19*vx+.09*Math.sin(t*1.47+s),s<0?6.8:7.55,.66,dt):0;
   const fur=(ruff||plume)?spring(id,breath+.23*syllable-s*vx*.12,s<0?9.7:8.45,.57,dt):0;
   for(let j=0;j<src.length;j+=2){
    const k=j*3,u=a[k+2],v=a[k+3],outer=s<0?1-u:u;
    let mx=0,my=0;
    if(lock){
     const flex=ease((v-.17)/.83);
     mx=flex*(clip(hair,-1,1)*15-6*sr);my=flex*(1.5*hair*hair+2*s*hair);
    }else if(ruff){
     const tip=ease((v-.39)/.61);
     mx=tip*(s*fur*5+gold*3);my=tip*fur*5;
    }else if(plume){
     const edge=ease((.72-v)*1.55)*ease(outer*2.5);
     mx=edge*s*fur*7;my=edge*(-fur*8+s*gold*2);
    }else if(cape){
     mx=a[k+4]*clip(cloth*14+s*breath*2,-7,7);my=1.2*a[k+4]*cloth*s;
    }else if(coat){
     // Keep seams against the arms, the belt and the lower cut locked.
     const w=ease((v-.36)*2.2)*Math.sin(u*Math.PI)**2;
     mx=w*(10*cloth+s*breath*2.4);my=w*(1-v)*breath*3;
    }else if(rope){
     const tier=Number(id.slice(-1));
     // Two short hanging spans with a centre clasp and a pinned outer end.
     const span=Math.abs(Math.sin(2*Math.PI*u));
     const sag=span*(tier*5.5+6);
     mx=a[k+4]*(tier*.65*gold+drop*1.8);
     my=sag+span*(tier*breath*1.45+lift*1.2+s*gold*1.8);
    }else if(id==='drop'){
     const theta=clip(drop*.116,-.12,.12);
     const xx=a[k]-570,yy=Math.max(0,a[k+1]-670);
     mx=yy*Math.sin(theta);my=yy*(Math.cos(theta)-1)-xx*Math.sin(theta);
    }
    o[j]+=mx/pixels;o[j+1]-=my/pixels;
   }
  }
 }
 return {pose,step,attach,labels:byIndex.map(m=>m.label),layers:lookup};
}
