from pathlib import Path
from urllib.request import Request,ProxyHandler,build_opener
import json
import os
import time
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).parent
BASE='http://192.168.1.105:8777'
PREFIX='/course-assets/microcourses/v1/'


def main():
    op=build_opener(ProxyHandler({}))
    with op.open(BASE+PREFIX+'manifest.json') as response:manifest=json.load(response)
    assert len(manifest['videos'])==9
    expected={r['id']:r for r in manifest['videos']}
    report={'status':'running','base':BASE,'checked_at':time.strftime('%Y-%m-%d %H:%M:%S'),
            'http':[],'overview':[],'tasks':[],'mobile':[],'page_errors':[]}
    for row in manifest['videos']:
        with op.open(Request(BASE+row['src'],method='HEAD'),timeout=15) as response:
            assert response.status==200
            assert response.headers['Content-Type'].startswith('video/mp4')
            assert int(response.headers['Content-Length'])==row['bytes']
        with op.open(Request(BASE+row['src'],headers={'Range':'bytes=0-255'}),timeout=15) as response:
            assert response.status==206
            assert response.headers['Content-Range']==f"bytes 0-255/{row['bytes']}"
            assert response.read()==(ROOT/'assets'/f"task{row['id']}.mp4").read_bytes()[:256]
        report['http'].append({'task':row['id'],'head':'passed','content_type':'video/mp4','byte_range':206,'correct_file':'passed'})
    counts={}
    for n in range(1,10):
        task=f'{n:02d}'
        with op.open(BASE+f'/api/v2/courses/{task}/chapters') as response:data=json.load(response)
        counts[task]=len(data['chapters'])
    assert sum(counts.values())==108
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(Path(os.environ['PROGRAMFILES(X86)'])/'Microsoft/Edge/Application/msedge.exe'),
                                  headless=True,args=['--no-proxy-server'])
        page=browser.new_page(viewport={'width':1600,'height':1050})
        page.on('pageerror',lambda e:report['page_errors'].append(str(e)))
        page.goto(BASE+'/courses',wait_until='networkidle')
        page.wait_for_selector('.microcourse-open')
        assert page.locator('.microcourse-open').count()==9
        page.screenshot(path=str(ROOT/'overview-with-videos.png'),full_page=True)
        for task,row in expected.items():
            button=page.locator(f'button[data-microcourse="{task}"]')
            button.click()
            dialog=page.locator('.microcourse-dialog')
            dialog.wait_for(state='visible')
            page.wait_for_function('(title)=>document.getElementById("microcourse-title").textContent===title',
                                   arg=f"实训任务{int(task)}：{row['title']}")
            video=page.locator('.microcourse-player')
            page.wait_for_function('document.querySelector(".microcourse-player").readyState>=1',timeout=25000)
            initial=video.evaluate('e=>({src:new URL(e.currentSrc).pathname,duration:e.duration,paused:e.paused,error:e.error})')
            assert initial['src']==row['src'] and abs(initial['duration']-row['seconds'])<1.2 and initial['paused']
            assert page.locator('.microcourse-chapter').count()==len(row['chapters'])
            video.evaluate('e=>{e.muted=true;return e.play()}')
            page.wait_for_function('document.querySelector(".microcourse-player").currentTime>.4',timeout=10000)
            video.evaluate('e=>e.pause()')
            chapter=row['chapters'][2]
            page.locator('.microcourse-chapter').nth(2).click()
            page.wait_for_function('(start)=>Math.abs(document.querySelector(".microcourse-player").currentTime-start)<.7',arg=chapter['start'],timeout=10000)
            assert page.locator('.microcourse-chapter[aria-current=true]').count()==1
            if task=='05':
                video.evaluate('e=>{e.currentTime=360}')
                page.wait_for_function('document.querySelector(".microcourse-player").readyState>=2&&!document.querySelector(".microcourse-player").seeking')
                page.screenshot(path=str(ROOT/'overview-task05-player.png'))
            page.keyboard.press('Escape')
            assert not dialog.is_visible()
            assert video.evaluate('e=>e.paused&&!e.hasAttribute("src")')
            assert button.evaluate('e=>document.activeElement===e')
            report['overview'].append({'task':task,'matching_title_and_source':'passed','playback':'passed',
                                        'seek_chapter':'passed','close_stops_playback':'passed','focus_returns':'passed'})
            print('OVERVIEW',task,'passed',flush=True)
        for task,row in expected.items():
            page.goto(BASE+'/training/'+task,wait_until='networkidle')
            page.wait_for_selector('.chapter-launch[href]')
            assert page.locator('.microcourse-open').count()==1
            assert page.locator('.chapter-launch[href]').count()==counts[task]
            button=page.locator('.microcourse-task-actions .microcourse-open')
            assert button.get_attribute('data-microcourse')==task
            button.click()
            page.wait_for_function('(t)=>document.getElementById("microcourse-title").textContent.endsWith(t)',arg=row['title'])
            page.wait_for_function('document.querySelector(".microcourse-player").readyState>=1',timeout=25000)
            assert page.locator('.microcourse-player').evaluate('e=>new URL(e.currentSrc).pathname')==row['src']
            page.get_by_role('button',name='关闭微课视频').click()
            assert page.locator('#task-go').get_attribute('href')=='#chapter-course'
            if task=='05':page.screenshot(path=str(ROOT/'task05-with-video-button.png'),full_page=True)
            report['tasks'].append({'task':task,'video_entry':'passed','correct_video':'passed','chapter_links':counts[task]})
            print('TASK',task,'passed',flush=True)
        # Missing video failure stays in the dialog and recovers after retry.
        page.goto(BASE+'/training/01',wait_until='networkidle')
        page.route('**/course-assets/microcourses/v1/task01.mp4',lambda route:route.fulfill(status=404,body='not found'))
        page.locator('.microcourse-open').click()
        page.wait_for_selector('.microcourse-message.is-error',timeout=20000)
        page.get_by_role('button',name='关闭微课视频').click()
        page.unroute('**/course-assets/microcourses/v1/task01.mp4')
        page.locator('.microcourse-open').click()
        page.wait_for_function('document.querySelector(".microcourse-player").readyState>=1',timeout=25000)
        page.get_by_role('button',name='关闭微课视频').click()
        report['unavailable_video_and_retry']='passed'
        for path in ['/courses','/training/05']:
            page.set_viewport_size({'width':390,'height':844})
            page.goto(BASE+path,wait_until='networkidle')
            button=page.locator('[data-microcourse="05"]')
            button.click()
            page.wait_for_function('document.querySelector(".microcourse-player").readyState>=1',timeout=25000)
            bounds=page.locator('.microcourse-dialog').bounding_box()
            assert bounds['x']>=0 and bounds['x']+bounds['width']<=391,bounds
            assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth+1')
            assert page.locator('.microcourse-chapter').count()==19
            page.screenshot(path=str(ROOT/('mobile-overview-player.png' if path=='/courses' else 'mobile-task05-player.png')))
            page.get_by_role('button',name='关闭微课视频').click()
            report['mobile'].append({'path':path,'width':390,'no_horizontal_overflow':'passed','dialog_and_chapters':'passed'})
        browser.close()
    assert not report['page_errors'],report['page_errors']
    report['status']='passed';report['total_chapter_links']=sum(counts.values())
    (ROOT/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS: 9 overview entries, 9 task entries, actual playback/seek, mobile, range, retry; 108 chapter links retained',flush=True)


if __name__=='__main__':main()
