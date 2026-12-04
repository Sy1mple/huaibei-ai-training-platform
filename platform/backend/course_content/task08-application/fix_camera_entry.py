from pathlib import Path
import ast,shutil,time,re
BASE=Path('/home/nvidia/ai-course');backup=BASE/'backups'/('camera-entry-'+time.strftime('%Y%m%d-%H%M%S'))
def write(p,text):
    dest=backup/p.relative_to(BASE);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest)
    temp=p.with_name(p.name+'.camera-tmp');temp.write_text(text,encoding='utf8');temp.replace(p)
p=BASE/'backend/api.py';s=p.read_text();old="   else:result={'output':engine.capture(folder/'camera.jpg',body.get('device','/dev/video0'))}"
assert old in s
s=s.replace(old,"""   elif body.get('camera_sdk') is True:
    import sys,shutil
    sys.path.insert(0,str(ROOT/'course_content/task08-application'))
    from application_sdk import TicketSDK
    mode=body.get('depth_mode','640x480@30')
    if mode not in ('640x480@30','1280x1024@7'):raise ValueError('Unsupported SDK camera mode')
    captured=TicketSDK(folder/'camera-sdk').capture(mode)
    shutil.copy2(captured,folder/'camera.jpg')
    result={'output':str(folder/'camera.jpg'),'source':'modified_camera_sdk','depth_mode':mode}
   else:result={'output':engine.capture(folder/'camera.jpg',body.get('device','/dev/video0'))}""")
ast.parse(s);write(p,s)
p=BASE/'task01-app/web/task08.js';s=p.read_text()
a=s.index('async function startCamera() {');b=s.index('\nfunction displayIssue(',a)
s=s[:a]+'''async function startCamera() {
  stopCamera();
  const key = cameraRequest;
  const panel = $('#camera-panel');
  const start = $('[data-action="open-camera"]');
  start.disabled = true;
  $('[data-action="stop-camera"]').hidden = false;
  panel.hidden = false;
  try {
    const request = await fetch('/api/v2/devices/capture', {method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({task:'rgb_capture',camera_sdk:true,depth_mode:'640x480@30'})});
    let job = await request.json();
    if (!request.ok) throw new Error(job.error || '开发板SDK采集请求失败');
    const id = job.id;
    const deadline = Date.now() + 60000;
    while (!['completed','failed'].includes(job.status)) {
      if (key !== cameraRequest || !panel.isConnected || tab !== 'scan') return;
      if (Date.now() > deadline) throw new Error('SDK采集等待超时，请稍后查询任务，不要连续重复点击');
      await new Promise(resolve => setTimeout(resolve,300));
      const response = await fetch('/api/v2/jobs/' + id, {cache:'no-store'});
      job = await response.json();
      if (!response.ok) throw new Error(job.error || '无法查询采集任务');
    }
    if (job.status === 'failed') throw new Error(job.error || '开发板SDK采集失败');
    if (key !== cameraRequest || !panel.isConnected || tab !== 'scan') return;
    const image = new Image();
    image.src = '/api/v2/jobs/' + id + '/artifacts/camera.jpg';
    await new Promise((resolve,reject) => {image.onload=resolve;image.onerror=()=>reject(new Error('开发板图像读取失败'));});
    if (key !== cameraRequest || !panel.isConnected || tab !== 'scan') return;
    const canvas = captureImage(image,image.naturalWidth,image.naturalHeight);
    scanPreview = canvas.toDataURL('image/png');
    await recordScan(readCanvas(canvas),'camera');
  } finally {
    if (key === cameraRequest && start.isConnected) start.disabled=false;
  }
}
''' + s[b:]
s=s.replace('panel.querySelector(\'video\').srcObject = null;',"const video = panel.querySelector('video');\n  if (video) video.srcObject = null;")
s=s.replace('打开相机','开发板SDK拍照').replace('关闭相机','关闭采集预览')
s=s.replace('图片和相机帧留在浏览器。','上传图片由浏览器读取；SDK拍照使用开发板上的摄像头，图片从开发板返回。')
s=s.replace('<video autoplay muted playsinline aria-label="票码相机预览"></video>','<p>正在通过修改版SDK读取开发板摄像头，请稍候…</p>')
s=s.replace("camera:'相机画面'","camera:'开发板SDK图像'")
assert 'getUserMedia' not in s and 'mediaDevices' not in s
write(p,s)
p=BASE/'task01-app/web/task08.html';s=p.read_text();s=re.sub(r'(/task08.js)(?:\?v=[^"\s]+)?',lambda m:m[1]+'?v=sdk-camera-'+time.strftime('%Y%m%d%H%M%S'),s);write(p,s)
print('Patched legacy task08 camera to modified SDK. Backup:',backup)
