import sys,json,glob
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0,'/home/nvidia/ai-course/tools')
from microphone_smoke import listen_serial
ports=glob.glob('/dev/serial/by-id/usb-*')
with ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda p:listen_serial(p,30),ports))
Path('/home/nvidia/ai-course/.diagnostics/microphone/wake-both-ports.json').write_text(json.dumps(results,ensure_ascii=False,indent=2))
for result in results:
    print(json.dumps({'port':result['port'],'bytes_received':result['bytes_received'],'frame_count':len(result['frames']),'wake_events':[f for f in result['frames'] if f['command']==4],'sample_hex':result['sample_hex']},ensure_ascii=False))
