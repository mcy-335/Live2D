"""Check both character profiles in the app without touching user settings or chat."""
import asyncio,os,socket,sys,json,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'backend'))
native=os.environ.get('CAP_NATIVE_TEST')=='1'
speech=native and os.environ.get('CAP_NATIVE_SPEECH')=='1'
with socket.socket() as sock:
    sock.bind(('127.0.0.1',18753 if native else 0))
    os.environ['FEIYUE_PET_PORT']=str(sock.getsockname()[1])
import server
from server import store
async def main():
    with tempfile.TemporaryDirectory() as tmp:
        store.CONFIG_PATH=Path(tmp)/'config.json'
        store.DB_PATH=Path(tmp)/'test.sqlite'
        store.key_store.read_key=lambda *a:''
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            endpoint=f'http://127.0.0.1:{sock.getsockname()[1]}'
        store.CONFIG_PATH.write_text(json.dumps({'active_character':'capitano','active_provider':'ollama','gpt_sovits':{'enabled':False}}))
        old=store.load_config
        def load():
            cfg=old()
            cfg['gpt_sovits'].update(enabled=speech,endpoint=endpoint)
            return cfg
        store.load_config=load
        app=server.uvicorn.Server(server.uvicorn.Config(server.app,host='127.0.0.1',port=server.PORT,log_level='warning',access_log=False))
        task=asyncio.create_task(app.serve())
        try:
            while not app.started:
                if task.done():await task;raise RuntimeError('unavailable')
                await asyncio.sleep(.1)
            if native:
                # Use a disposable home and a binary with no production backend
                # adjacent to it. Only the isolated server above should be used.
                import shutil
                exe=Path(tmp)/'ArlecchinoPet.exe'
                shutil.copyfile(root/exe.name,exe)
                env=dict(os.environ,FEIYUE_PET_HOME=str(Path(tmp)/'home'),PET_TEST_EXE=str(exe))
                proc=await asyncio.create_subprocess_exec('powershell.exe','-NoProfile','-Command',
                    "$p=Start-Process -FilePath $env:PET_TEST_EXE -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru; exit $p.ExitCode",
                    env=env,cwd=tmp)
                result=await proc.wait()
                report=Path(env['FEIYUE_PET_HOME'])/'self-test.txt'
                status=report.read_text(encoding='utf-8-sig') if report.exists() else ''
                print(status,flush=True)
                if result or 'OFFLINE="ok"' not in status or '"params":38' not in status or 'gearInHits=True' not in status:
                    raise RuntimeError('Native WebView2 test failed')
                if speech:
                    assert '"voice":true' in status
                    weights=server.voice.runtime.weights
                    selected=store.get_profile('capitano')['voice']['sovits_weights_path']
                    assert weights['vits_weights_path']==str((root/selected).resolve())
                    await server.select_character(server.ProfileIn(id='feiyue'))
                    assert server.voice.runtime.child is None
                    assert not load()['gpt_sovits'].get('sovits_weights_path')
                    print('Native /api/tts OK. Released Capitano and restored Arlecchino config.')
            else:
                script={'1':'capitano_preview.cjs','poses':'capitano_poses.cjs'}.get(os.environ.get('CAP_PREVIEW'),'capitano_check.cjs')
                proc=await asyncio.create_subprocess_exec('node',str(root/'tests'/script),f'http://127.0.0.1:{server.PORT}')
                if await proc.wait():raise RuntimeError('Live2D check failed')
        finally:
            app.should_exit=True
            await task
asyncio.run(main())
