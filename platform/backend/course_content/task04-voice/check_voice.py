"""DSP, protocol, widget and physical channel acceptance; no simulated hardware success."""
from pathlib import Path
import sys,json,hashlib,random
import numpy as np
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
import voice_lab as v
checks=[]
def check(name,fn):
    fn();checks.append({'name':name,'status':'passed'})
def dsp():
    r,x,p=v.sample();assert hashlib.sha256(Path(p['file']).read_bytes()).hexdigest()==p['sha256']
    noisy,noise=v.add_noise(x,5,42);assert abs(v.snr(x,noisy)-5)<1e-6
    y=v.spectral_denoise(noisy,noise[:r],0);assert np.max(np.abs(y-noisy))<1e-6
    for n in [1,100,512,1025,len(x)]:
        y=v.spectral_denoise(noisy[:n],noise[:100],1);assert len(y)==n and np.isfinite(y).all()
    silence,info=v.enhance(np.zeros(100));assert not silence.any()
    assert v.cer('你好','你好')==0 and v.cer('你好','你')==.5
    y,info=v.enhance(x*.1+.1);assert abs(y).max()<=.95 and info['gain']<=4
    v.save(ROOT/'dsp-metrics.json',{'input_snr_db':v.snr(x,noisy),'processed_snr_db':v.snr(x,v.spectral_denoise(noisy,noise[:r],1))})
check('public_source_hash_and_dsp_boundaries',dsp)
def protocol():
    packet=v.teaching_wake(359,9);bad=bytearray(packet);bad[-1]^=1
    assert not v.decode(bytes(bad))
    rng=random.Random(42)
    for _ in range(50):
        wire=b'junk'+bytes(bad)+packet*3;parser=v.StreamDecoder();out=[]
        while wire:
            n=rng.randint(1,19);out+=parser.feed(wire[:n]);wire=wire[n:]
        assert len(out)==3 and all(r['wake_angle']==359 for r in out)
check('random_serial_fragmentation_and_checksum',protocol)
def dialogue():
    d=v.Dialogue();assert d.answer('怎么做')['status']=='handoff'
    d.answer('降噪');assert d.answer('怎么做')['topic']=='denoise'
    assert d.answer('明天天气如何？')['status']=='handoff'
    d.answer('退出');assert d.answer('怎么做')['status']=='handoff'
check('dialogue_context_reset_and_handoff',dialogue)
def widgets():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        ns={'RESULTS':Path(td)};ui=v.input_panel(ns);ui['button'].click()
        assert ns['provenance']['source']=='public_audio'
        ui['output'].append_stdout('stale-output');assert ui['output'].outputs
        ui['mode'].value='upload';assert not ui['output'].outputs and ns['INPUT_READY'] is False
        ui['mode'].value='mic';assert not ui['output'].outputs
        # Merely switching must never initiate recording.
        assert ns['provenance']['source']=='public_audio'
        ui['panel'].close()
check('input_mode_switch_clears_output_without_recording',widgets)
hardware={}
import microphone_smoke,speech
try:
    target=ROOT/'acceptance-usb-recording.wav'
    recorded=microphone_smoke.record_audio(target,seconds=3)
    rate,x=v.read_audio(target)
    hardware['usb_recording']={'channel_status':'passed','signal_quality':'near_silence' if v.stats(x,rate)['rms']<.001 else 'signal_present','metadata':recorded,'signal':v.stats(x,rate)}
except Exception as e:hardware['usb_recording']={'status':'failed','error':str(e)}
try:
    job=v.remote_job('wake',{'seconds':2},timeout=20)
    hardware['remote_listen_request']={'status':'passed','job':job}
    result=job.get('result',{})
    hardware['real_wake']={'status':'passed' if result.get('detected') else 'not_observed','result':result}
except Exception as e:hardware['remote_listen_request']={'status':'failed','error':str(e)}
v.save(ROOT/'functional-validation.json',{'software':checks,'hardware':hardware,'speaker_playback':'not_run'})
print(json.dumps({'software':checks,'hardware':hardware},ensure_ascii=False),flush=True)
