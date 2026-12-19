const http=require('node:http'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'绯月Studio/public'),port=18752,host='127.0.0.1',url='http://'+host+':'+port+'/';
const mime={'.wasm':'application/wasm','.js':'text/javascript','.mjs':'text/javascript','.html':'text/html; charset=utf-8','.css':'text/css','.png':'image/png','.json':'application/json','.svg':'image/svg+xml'};
function open(){
 console.log('Feiyue Studio   '+url+'\nKeep this window open while using the studio. Press Ctrl+C to stop.');
 if (!process.argv.includes('--no-open'))require('node:child_process').spawn('rundll32.exe',['url.dll,FileProtocolHandler',url],{windowsHide:true}).unref();
}
http.createServer((req,res)=>{
 let p;
 try{p=decodeURIComponent(new URL(req.url,url).pathname)}catch{res.writeHead(400).end();return}
 if(req.headers.host!==host+':'+port || !['GET','HEAD'].includes(req.method)){res.writeHead(403).end();return}
 if(p==='/status'){res.end('FeiyueStudio');return}
 const file=path.resolve(root,'.'+(p==='/'?'/index.html':p));
 if(!file.startsWith(root+path.sep)||p.includes('\0')||p.includes(':')){res.writeHead(403).end();return}
 fs.stat(file,(err,s)=>{
 if(err||!s.isFile()){res.writeHead(404).end();return}
 res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream','Content-Length':s.size,'Cache-Control':p.startsWith('/vendor/')?'private, max-age=86400':'no-store','X-Content-Type-Options':'nosniff','Permissions-Policy':'camera=(self), microphone=(self)','Content-Security-Policy':"default-src 'self'; script-src 'self' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; media-src 'self' blob:; worker-src 'self' blob:; object-src 'none'; frame-ancestors 'none'"});
 if(req.method==='HEAD')res.end();else fs.createReadStream(file).on('error',()=>res.destroy()).pipe(res);
 });
}).on('error',async e=>{
 if(e.code==='EADDRINUSE'&&await fetch(url+'status').then(r=>r.text()).catch(()=>null)==='FeiyueStudio')open();
 else {console.error(e);process.exitCode=1}
}).listen(port,host,open);
