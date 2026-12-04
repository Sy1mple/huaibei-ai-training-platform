from pathlib import Path
import sys,tempfile,json
import numpy as np
BASE=Path('/home/nvidia/ai-course');sys.path.insert(0,str(BASE/'backend/course_content/task06-industrial'))
import industrial_lab as quality
checks=[]
with tempfile.TemporaryDirectory() as tmp:
    folder=Path(tmp);q=quality.QualitySDK(folder);q.fit()
    groups={s:{r['group'] for r in q.rows_for(s)} for s in ['train','validation','test']}
    assert not groups['train']&groups['test'] and not groups['validation']&groups['test']
    for r in q.rows:
        img,mask=q.read(r);assert img.shape==mask.shape==(640,256)
    row=next(r for r in q.rows_for('test') if r['defective']);img,truth=q.read(row)
    before=q.inspect(img)[1];truth[:]=0;after=q.inspect(img)[1];assert np.array_equal(before,after)
    assert quality.mask_metrics(np.zeros((2,2)),np.zeros((2,2)))['iou'] is None
    assert quality.confusion([True,False],[False,True])=={'tp':0,'fp':1,'fn':1,'tn':0,'precision':0.,'recall':0.,'f1':0.}
    checks.append({'quality_assets':len(q.rows),'group_split':'passed','mask_leakage':'none','metrics':'passed'})
    for limit in [1,1.5,2]:
        assert quality.distance_rule({'status':'invalid_depth','z_m':None},limit)=='unknown'
    machine=quality.AlertState();r=[machine.update(x) for x in [True,True,None,False,False,False]]
    assert r[2]['active'] and r[2]['status']=='unknown' and r[-1]['event']=='alarm_cleared'
    checks.append({'unknown_depth_and_alarm_latch':'passed'})
    assert quality.command('关闭监控',{})['status']=='handoff'
    assert quality.command('把产品改为合格',{})['status']=='handoff'
    assert 'NG' in quality.command('查询质检结果',{'quality':'NG'})['answer']
    checks.append({'voice_read_only_commands':'passed'})
    for task in [6,7]:
        sys.path.insert(0,str(BASE/f'backend/course_content/task{task:02d}-industrial'))
        import importlib.util
        spec=importlib.util.spec_from_file_location(f'industrial_{task}',BASE/f'backend/course_content/task{task:02d}-industrial/industrial_lab.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        sdk=module.QualitySDK(folder) if task==6 else module.SafetySDK(folder)
        def blocked(*args,**kwargs):raise AssertionError('切换入口不能启动摄像头')
        sdk.capture=blocked
        ns={'sdk':sdk,'RESULTS':folder,'INPUT_READY':True};ui=module.inputs(ns,task);children=ui['panel'].children
        for _ in range(10):
            for source in ['upload','device','sample']:
                ui['output'].append_stdout('old output');ui['source'].value=source
                assert not ui['output'].outputs and not ns['INPUT_READY'];assert ui['panel'].children==children and ui['source'].comm
        ui['run'].click();assert ns['INPUT_READY']
        ui['panel'].close()
        checks.append({'task':task,'persistent_controls':30,'sample_import':'passed','no_automatic_camera':True})
    # Actual GPU result is independent from the explicit software coordinate tests.
    sys.path.insert(0,str(BASE/'backend/course_content/task07-industrial'))
    import importlib.util
    spec=importlib.util.spec_from_file_location('safety_gpu',BASE/'backend/course_content/task07-industrial/industrial_lab.py');safety=importlib.util.module_from_spec(spec);spec.loader.exec_module(safety)
    sdk=safety.SafetySDK(folder);frame=sdk.sample()[0];people,raw=sdk.detect(frame)
    assert raw['device']=='cuda:0' and not raw['cpu_fallback']
    checks.append({'actual_gpu':'passed','people':len(people),'person_z_m':[p['distance']['z_m'] for p in people],'depth_status':[p['distance']['status'] for p in people]})
    # Masked depth must remain unknown while visual detections are still available.
    zero=dict(frame,mm=np.zeros_like(frame['mm']));zero_people,_=sdk.detect(zero)
    assert all(p['distance']['z_m'] is None and quality.distance_rule(p['distance'])=='unknown' for p in zero_people)
    import rgbd_lab
    assert rgbd_lab.measure({'bgr':frame['bgr'],'mm':np.zeros_like(frame['mm']),'meta':{'has_depth':False}})['status']=='not_applicable'
    checks.append({'invalid_depth_still_detects_people':len(zero_people),'unknown_not_safe':'passed','ordinary_image_distance':'not_applicable'})
report={'status':'passed','checks':checks,'hardware_capture':'not_run','real_wake':'not_run','speaker':'not_run'}
quality.save(BASE/'backend/course_content/task06-industrial/rule-validation.json',report)
print('RULES',json.dumps(report,ensure_ascii=False),flush=True)
