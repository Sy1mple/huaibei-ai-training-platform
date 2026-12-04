import sys,json
sys.path.insert(0,'/home/nvidia/ai-course/tools')
from microphone_smoke import listen_serial
from pathlib import Path
p='/dev/serial/by-id/usb-WCH.CN_USB_Single_Serial_0004-if00'
report=listen_serial(p,30)
Path('/home/nvidia/ai-course/.diagnostics/microphone/wake-test.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
print(json.dumps(report,ensure_ascii=False,indent=2))
