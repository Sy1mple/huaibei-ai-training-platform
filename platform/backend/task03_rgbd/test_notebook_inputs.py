"""Input import, actual button callbacks, and matched depth round-trip checks."""
from pathlib import Path
from datetime import datetime,timezone
import json
import os
import time
import cv2
import numpy as np
import notebook_inputs as inputs
import rgbd_lab as lab

ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/'acceptance/20261130-190401/1280x1024-7'
DEST=ROOT/'input-validation'/time.strftime('%Y%m%d-%H%M%S')
DEST.mkdir(parents=True)
frames=lab.load_sequence(SOURCE)
photo=DEST/'ordinary.png';assert cv2.imwrite(str(photo),frames[0]['bgr'])
ordinary=inputs.ordinary_media(photo,DEST/'ordinary-image')
image_frame=lab.load_sequence(ordinary)[0]
assert not image_frame['meta']['has_depth']
assert lab.measure(image_frame)['status']=='not_applicable'
assert lab.distance_text(lab.measure(image_frame))==''
objects,image=lab.detection_distance(image_frame)
assert objects and all(o['distance']['status']=='not_applicable' for o in objects)
assert all(o['distance']['z_m'] is None for o in objects)
archive=inputs.export_example(SOURCE,DEST/'paired-example')
uploaded=DEST/'pair-upload';uploaded.mkdir();(uploaded/archive.name).write_bytes(archive.read_bytes())
paired=inputs.rgbd_files(uploaded,DEST/'paired-import')
round_trip=lab.load_sequence(paired)[0]
assert np.array_equal(round_trip['bgr'],frames[0]['bgr'])
assert np.array_equal(round_trip['mm'],frames[0]['mm'])
expected=lab.measure(frames[0])['z_m'];actual=lab.measure(round_trip)['z_m']
assert expected==actual
for depth,meta in [(np.zeros((3,3)),{'scale_mm':1,'alignment':'rgb_aligned'}),
                   (np.zeros(frames[0]['mm'].shape),{'alignment':'rgb_aligned'}),
                   (frames[0]['mm'],{'scale_mm':1,'alignment':'unknown'})]:
    try:inputs.frame_from_pair(frames[0]['bgr'],depth,meta)
    except ValueError:pass
    else:raise AssertionError('缺失尺度、配准或尺寸异常必须拒绝')
video=DEST/'ordinary.avi';h,w=frames[0]['bgr'].shape[:2]
writer=cv2.VideoWriter(str(video),cv2.VideoWriter_fourcc(*'MJPG'),7.,(w,h));assert writer.isOpened()
for frame in frames:writer.write(frame['bgr'])
writer.release()
video_input=inputs.ordinary_media(video,DEST/'ordinary-video',True)
assert len(lab.load_sequence(video_input))==len(frames)
try:inputs.ordinary_media(photo,DEST/'not-a-video',True)
except ValueError:pass
else:raise AssertionError('不能把单张图片冒充视频')

# Exercise the same FileUpload/Button callbacks used by a student, without a browser picker.
os.chdir(DEST)
namespace={'RESULTS':DEST/'widget-results','BACKEND':lab.BACKEND,'EVIDENCE':{}}
namespace['RESULTS'].mkdir()
inputs.apply_dataset(namespace,SOURCE)
panel=inputs.controls(namespace)
panel['source'].value='media'
panel['media'].value=({'name':'ordinary.png','type':'image/png','size':photo.stat().st_size,
                        'content':memoryview(photo.read_bytes()),'last_modified':datetime.now(timezone.utc)},)
panel['run'].click()
assert namespace['sequence']['source']=='uploaded_image'
assert lab.measure(namespace['frame'])['status']=='not_applicable'
panel['source'].value='rgbd'
panel['rgbd'].value=({'name':archive.name,'type':'application/zip','size':archive.stat().st_size,
                       'content':memoryview(archive.read_bytes()),'last_modified':datetime.now(timezone.utc)},)
panel['run'].click()
assert namespace['sequence']['source']=='uploaded_rgbd'
assert lab.measure(namespace['frame'])['z_m']==expected
result=dict(status='passed',ordinary_image=str(ordinary),ordinary_video=str(video_input),paired_input=str(paired),
            ui_upload_callbacks='image and RGB-D passed',rgbd_arrays='exact round trip',
            unknown_depth='not_applicable without blocking recognition',reference_z_m=expected)
lab.write_json(DEST/'results.json',result)
print('INPUT_VALIDATION',json.dumps(result,ensure_ascii=False),flush=True)
