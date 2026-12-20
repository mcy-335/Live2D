"""Make local smoke-test samples through the production voice worker using an isolated port."""
import asyncio,copy,json,os,socket,sys,io,wave
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'backend'))
os.environ['FEIYUE_PET_HOME']=str(root/'petdata')
import server,store,voice,http_clients
out=root/'data/voice/capitano'
samples=out/'verification'
samples.mkdir(exist_ok=True)
test_texts=['我回来了。今天过得如何？','不必勉强自己。休息片刻，我会在这里等你。','道路尚未走到尽头。接下来的路，我们一起走。']
async def test():
    cfg=copy.deepcopy(store.DEFAULT_CONFIG)
    profile=store.get_profile('capitano')
    settings=cfg['gpt_sovits']
    settings.update(profile['voice'])
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        settings.update(endpoint='http://127.0.0.1:%s'%s.getsockname()[1],startup_wait=240,warm_mode='on_demand')
    assert settings['enabled'] and (root/settings['sovits_weights_path']).is_file()
    try:
        for i,txt in enumerate(test_texts,1):
            settings['seed']=380+i
            print(i,txt,flush=True)
            data=b''.join([x async for x in voice.audio_chunks(cfg,txt,streaming=(i==2))])
            with wave.open(io.BytesIO(data)) as w:
                assert (w.getnchannels(),w.getsampwidth(),w.getframerate())==(1,2,32000)
                # The streaming endpoint cannot set a final data size in its
                # initial header. Match speech.js and read the full PCM body.
                if i==2:
                    assert data[36:40]==b'data' and len(data)%2==0
                    pcm=data[44:]
                else:
                    pcm=w.readframes(32000*30)
            print('duration',len(pcm)/64000,'weights',voice.runtime.weights,flush=True)
            assert 64000<len(pcm)<15*64000
            with wave.open(str(samples/('sample%d.wav'%i)),'wb') as w:
                w.setparams((1,2,32000,0,'NONE','not compressed'))
                w.writeframes(pcm)
        (samples/'sentences.json').write_text(json.dumps(test_texts,ensure_ascii=False,indent=2),encoding='utf8')
    finally:
        await voice.runtime.close()
        await http_clients.close()
asyncio.run(test())
