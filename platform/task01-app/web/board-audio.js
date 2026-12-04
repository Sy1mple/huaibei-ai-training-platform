/* Browser chooses files and sends requests; audio processing/output runs on board. */
(() => {
  'use strict';
  const base64 = blob => new Promise((resolve,reject) => {
    const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('无法读取音频文件'));reader.readAsDataURL(blob);
  });
  async function request(action,blob,volume=100) {
    if (blob.size>12000000) throw Error('音频超过12MB');
    const response=await fetch('/api/v2/audio/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({data_base64:await base64(blob),volume})});
    const result=await response.json();if(!response.ok)throw Error(result.error||'开发板音频请求失败');return result;
  }
  async function playUrl(url,volume=100) {
    const target=new URL(url,location.origin);if(target.origin!==location.origin)throw Error('仅播放本课程音频');
    const r=await fetch(target.href);if(!r.ok)throw Error('读取音频失败');return request('play',await r.blob(),volume);
  }
  async function normalize(blob) {
    const r=await request('normalize',blob),raw=atob(r.data_base64),bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));
    return {blob:new Blob([bytes],{type:'audio/wav'}),seconds:r.seconds};
  }
  function button(source) {
    const b=document.createElement('button');b.type='button';b.className='btn ghost';b.textContent='开发板播放';
    attachVolume(b);b.addEventListener('click',async()=>{b.disabled=true;try{await(typeof source==='string'?playUrl(source,Number(b.dataset.volume??100)):request('play',source,Number(b.dataset.volume??100)));b.textContent='开发板播放完成 · 再播一次';}catch(e){b.textContent=e.message;}finally{b.disabled=false;}});const group=document.createElement('span');group.className='board-audio-controls';group.append(b.__volumeRow,b);return group;
  }
  function attachVolume(b) {
    if(b.dataset.volumeManaged)return;
    b.dataset.volumeManaged='true';b.dataset.volume='100';
    const row=document.createElement('label');row.className='board-volume';row.textContent='开发板音量 ';
    const slider=document.createElement('input');slider.type='range';slider.min='0';slider.max='100';slider.step='1';slider.value='100';slider.setAttribute('aria-label','开发板音量');
    const value=document.createElement('output');value.textContent='100%';
    slider.addEventListener('input',()=>{b.dataset.volume=slider.value;value.textContent=slider.value+'%';});
    row.append(slider,value);
    if(b.parentNode)b.before(row);else b.__volumeRow=row;
  }
  const mount=()=>document.querySelectorAll('[data-board-audio], [data-action="reply-play"]').forEach(attachVolume);
  new MutationObserver(mount).observe(document.documentElement,{childList:true,subtree:true});mount();
  document.addEventListener('click',async event=>{
    const b=event.target.closest('[data-board-audio]');if(!b||b.disabled)return;
    b.disabled=true;try{await playUrl(b.dataset.boardAudio,Number(b.dataset.volume??100));b.textContent='开发板播放完成 · 再播一次';}catch(e){b.textContent=e.message;}finally{b.disabled=false;}
  });
  window.BoardIO={playUrl,playBlob:(blob,volume=100)=>request('play',blob,volume),normalize,button};
})();
