import {main, dialog, api, icon, toast} from './ui.js';

const measure = document.createElement('canvas').getContext('2d');
measure.font = '100px Arial';
let ask;

// Place selectable words over the original pixels. Fractional positions follow zoom and sidebar resizing.
export async function textLayer(target, page) {
  target.dataset.page = page.page;
  areaMode(false);
  const layer=document.createElement('div');
  layer.className='word-layer';
  layer.setAttribute('aria-label','Selectable page text');
  target.append(layer);
  target.querySelector('img').draggable=false;
  try {
    const {words}=await api('words?page='+page.page);
    if (!layer.isConnected) return;
    const fragment=document.createDocumentFragment();
    for (const [x,y,width,height,word] of words) {
      const span=document.createElement('span');
      const font=height*page.height/page.width;
      const stretch=width*100/(font*measure.measureText(word).width);
      span.style.cssText=`left:${100*x}%;top:${100*y}%;font-size:${font*100}cqw;transform:scaleX(${stretch})`;
      span.textContent=word+' ';
      fragment.append(span);
    }
    layer.replaceChildren(fragment);
    if (!words.length) layer.remove();
  } catch {
    if (layer.isConnected) {
      layer.remove();
      toast('Use Select area to ask about this page.');
    }
  }
}

function areaMode(on) {
  const target=main.querySelector('#page-image');
  if (!target) return;
  target.classList.toggle('selecting-area',on);
  const button=main.querySelector('#select-area');
  button.setAttribute('aria-pressed',String(on));
  button.querySelector('span').textContent=on?'Cancel':'Select area';
  target.querySelector('.clip-outline')?.remove();
  target.onpointerdown=null;
  if (!on) return;
  document.getSelection()?.removeAllRanges();
  toast('Drag around the part of the page you want to ask about.');
  target.onpointerdown=event=>{
    if (event.button!==0 || !event.isPrimary) return;
    event.preventDefault();
    const id=event.pointerId;
    target.setPointerCapture(id);
    const outline=document.createElement('span');
    outline.className='clip-outline';
    target.append(outline);
    const rect=target.getBoundingClientRect();
    const clamp=v=>Math.max(0,Math.min(1,v));
    const point=e=>[clamp((e.clientX-rect.left)/rect.width),clamp((e.clientY-rect.top)/rect.height)];
    const [x,y]=point(event);
    function drag(e) {
      const [u,v]=point(e);
      const box=[Math.min(x,u),Math.min(y,v),Math.max(x,u),Math.max(y,v)];
      outline.style.cssText=`left:${100*box[0]}%;top:${100*box[1]}%;width:${100*Math.abs(x-u)}%;height:${100*Math.abs(y-v)}%`;
      return box;
    }
    target.onpointermove=e=>{if (e.pointerId===id) drag(e);};
    target.onpointercancel=target.onpointerup=e=>{
      if (e.pointerId!==id) return;
      target.onpointercancel=target.onpointermove=target.onpointerup=null;
      if (!outline.isConnected) return;
      const box=drag(e);
      outline.remove();
      if (e.type==='pointercancel') return;
      if ((box[2]-box[0])*rect.width<8 || (box[3]-box[1])*rect.height<8) {
        toast('Drag to select a larger area.');
        return;
      }
      areaMode(false);
      ask({page:Number(target.dataset.page),box,pane:'source'});
    };
  };
}

function selection() {
  const root=dialog.open ? dialog : main;
  const field=document.activeElement;
  const pane=element=>element.closest('#activity')?'activity':element.closest('.reader')?'source':null;
  if (root.contains(field) && field.matches('textarea,input:not([type]),input[type=text],input[type=search]') &&
      field.selectionStart!==field.selectionEnd) {
    return {excerpt:field.value.slice(field.selectionStart,field.selectionEnd), rect:field.getBoundingClientRect(),pane:pane(field)};
  }
  const selected=document.getSelection();
  if (!selected?.rangeCount || selected.isCollapsed || !root.contains(selected.anchorNode) || !root.contains(selected.focusNode)) return;
  const range=selected.getRangeAt(0);
  const source=selected.anchorNode.parentElement?.closest('#page-image');
  const excerpt=source ? range.cloneContents().textContent.replace(/\s+/g,' ').trim() : selected.toString().trim();
  if (!excerpt) return;
  const rect=Array.from(range.getClientRects()).findLast(r=>r.bottom>0 && r.top<innerHeight && r.width>0);
  if (!rect) return;
  return {excerpt,rect,page:source?Number(source.dataset.page):null,pane:pane(selected.anchorNode.parentElement)};
}

export function installSelections(open) {
  ask=open;
  const pick=document.createElement('button');
  pick.id='ask-selection';
  pick.className='primary';
  pick.type='button';
  pick.hidden=true;
  pick.innerHTML=icon('sparkle')+' Ask AI';
  let captured,delay;
  function hide() {
    clearTimeout(delay);
    captured=null;
    pick.hidden=true;
  }
  function show() {
    const item=selection();
    if (!item || !item.excerpt.trim()) return hide();
    const {rect,...context}=item;
    captured=context;
    if (pick.parentElement!==(dialog.open?dialog:document.body)) (dialog.open?dialog:document.body).append(pick);
    pick.hidden=false;
    pick.style.left=Math.min(innerWidth-pick.offsetWidth-12,Math.max(10,rect.left+(rect.width-pick.offsetWidth)/2))+'px';
    const top=rect.bottom+10+pick.offsetHeight<innerHeight ? rect.bottom+9 : rect.top-pick.offsetHeight-9;
    pick.style.top=Math.max(8,Math.min(innerHeight-pick.offsetHeight-8,top))+'px';
  }
  function changed() {
    clearTimeout(delay);
    delay=setTimeout(show,100);
  }
  pick.onmousedown=event=>event.preventDefault();
  pick.onclick=()=>{
    const context=captured;
    hide();
    if (context) ask(context);
  };
  document.addEventListener('selectionchange',changed);
  document.addEventListener('select',changed);
  document.addEventListener('pointerup',changed);
  document.addEventListener('pointerdown',event=>{
    if (!pick.contains(event.target)) hide();
  });
  document.addEventListener('click',event=>{
    const button=event.target.closest('#select-area');
    if (button) areaMode(button.getAttribute('aria-pressed')!=='true');
  });
  document.addEventListener('keydown',event=>{
    if (event.key==='Escape') { hide(); areaMode(false); }
  });
  window.addEventListener('scroll',hide,true);
  window.addEventListener('resize',hide);
  window.addEventListener('hashchange',hide);
  dialog.addEventListener('close',hide);
  return ()=>captured || selection();
}
