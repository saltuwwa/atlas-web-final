import {workspace} from './scout.js'
import {calendar,syncGoogle,PENDING} from './calendar.js'
const $=s=>document.querySelector(s)
const auth=$('#auth'), editor=$('#editor'), cards=$('#cards'), notice=$('#notice')
let token=sessionStorage.token, data, editing, busy=false, timer
function add(parent,tag,text,cls=''){
  const el=document.createElement(tag)
  el.textContent=text
  el.className=cls
  parent.append(el)
  return el
}
function button(parent,text,action,light=false){
  add(parent,'button',text,light?'light':'').onclick=action
}
function setTheme(theme){
  document.documentElement.dataset.theme=theme
  const label=theme==='dark'?'Switch to light theme':'Switch to dark theme'
  document.querySelectorAll('.themeSwitch').forEach(control=>{
    control.title=label
    control.setAttribute('aria-label',label)
  })
}
setTheme(document.documentElement.dataset.theme||'light')
document.querySelectorAll('.themeSwitch').forEach(control=>{
  control.onclick=()=>{
    const theme=document.documentElement.dataset.theme==='dark'?'light':'dark'
    setTheme(theme)
    try{localStorage.setItem('atlas.theme',theme)}catch{}
  }
})
function passwordDialog(){
  const modal=add(document.body,'dialog','','moveDialog')
  const form=add(modal,'form','')
  add(form,'h2','Change password')
  add(form,'p','Other signed-in devices will be signed out.')
  const field=(text,name)=>{
    const input=add(add(form,'label',text),'input','')
    Object.assign(input,{name,type:'password',required:true,maxLength:128,autocomplete:name==='current'?'current-password':'new-password'})
    if(name!=='current')input.minLength=8
    return input
  }
  field('Current password','current')
  const fresh=field('New password','new'), again=field('Repeat new password','repeat')
  const error=add(form,'p','','hint')
  error.setAttribute('role','alert')
  const cancel=add(form,'button','Cancel','light')
  cancel.type='button'
  cancel.onclick=()=>modal.close()
  const submit=add(form,'button','Change password')
  form.onsubmit=async e=>{
    e.preventDefault()
    if(fresh.value!==again.value){error.textContent='New passwords do not match.';return}
    submit.disabled=true
    error.textContent='Saving…'
    try{
      token=(await api('account/password','PUT',{current:form.elements.current.value,new:fresh.value})).token
      sessionStorage.token=token
      modal.close()
      notice.textContent='Password changed'
      clearTimeout(timer)
      timer=setTimeout(()=>notice.textContent='',2400)
    }catch(err){
      error.textContent=err.message
      submit.disabled=false
    }
  }
  modal.onclose=()=>modal.remove()
  modal.showModal()
  form.elements.current.focus()
}
function logout(){
  sessionStorage.removeItem('token')
  location.reload()
}
async function api(path,method='GET',body){
  const headers={'Content-Type':'application/json'}
  if(token) headers.Authorization='Bearer '+token
  const res=await fetch('/api/'+path,{method,headers,body:JSON.stringify(body)})
  if(res.status===401 && token) logout()
  if(!res.ok){
    const detail=(await res.json()).detail
    throw Error(Array.isArray(detail)?detail.map(d=>d.loc.at(-1)+': '+d.msg).join(', '):detail||'Request failed')
  }
  return res.json()
}
async function run(action,message=''){
  if(busy)return
  busy=true
  $('main').inert=true
  clearTimeout(timer)
  const label=submitAuth.textContent
  if(access.open){
    auth.inert=true
    $('#feedback').textContent=''
    submitAuth.textContent=submitAuth.value==='register'?'Creating your account…':'Signing in…'
    submitAuth.classList.add('busy')
    submitAuth.setAttribute('aria-busy','true')
  }else notice.textContent='Loading…'
  try{
    await action()
    data=await api('planner')
    render()
    notice.textContent=message
    timer=setTimeout(()=>notice.textContent='',2400)
  }catch(e){
    if(access.open)$('#feedback').textContent=e.message
    else notice.textContent=e.message+' · Refresh to reload.'
    if(data)render()
    else delete document.documentElement.dataset.session
  }finally{
    auth.inert=false;busy=false;$('main').inert=false
    if(submitAuth.classList.contains('busy')){submitAuth.textContent=label;submitAuth.classList.remove('busy');submitAuth.removeAttribute('aria-busy')}
  }
}
const access=$('#access'), submitAuth=$('#submitAuth')
function enter(mode){
  const signup=mode==='register'
  submitAuth.value=mode
  $('#accessTitle').textContent=signup?'Create a student account':'Sign in to atlas.'
  submitAuth.textContent=signup?'Create account':'Sign in'
  $('#switchAuth').textContent=signup?'Already registered? Sign in':'Register as student'
  auth.elements.password.autocomplete=signup?'new-password':'current-password'
  $('#feedback').textContent=''
  if(!access.open)access.showModal()
  scheduleSlide()
  auth.elements.username.focus()
}
const entries=[...document.querySelectorAll('[data-entry]')]
for(const btn of entries){
  btn.dataset.label=btn.innerHTML
  btn.onclick=()=>data?render():enter(btn.dataset.entry)
}
function showLanding(){
  $('header').hidden=true
  $('#board').hidden=true
  $('#workspace').hidden=true
  $('#intro').hidden=false
  for(const btn of entries)btn.innerHTML=data?(btn.dataset.entry==='login'?'Open workspace':'Open my workspace <span>→</span>'):btn.dataset.label
  scrollTo({top:0})
  scheduleSlide()
}
$('#home').onclick=showLanding
$('#dismiss').onclick=()=>access.close()
access.onclose=()=>auth.reset()
$('#switchAuth').onclick=()=>enter(submitAuth.value==='login'?'register':'login')
const slides=[
  ['Graduation day','Graduates throwing their caps into the air'],
  ['University of Sydney, Australia','The illuminated Quadrangle at night'],
  ['Study group','Students working together in a library'],
  ['Campus library','Reading tables beside floor-to-ceiling windows'],
  ['In the lecture hall','Students attending a university lecture'],
  ['University of Auckland, New Zealand','University clock tower framed by trees']
]
const vista=$('.vista'), playback=$('#playback')
const reduced=matchMedia('(prefers-reduced-motion: reduce)')
let slide=0, target=0, sliding=false, paused=reduced.matches, visible=true
let progress, autoStep=1
const markers=slides.map(([label],i)=>{
  const marker=add($('#timeline'),'button','')
  marker.setAttribute('aria-label','Show '+label)
  marker.onclick=()=>showSlide(i)
  add(marker,'i','')
  return marker
})

function scheduleSlide(){
  const running=visible&&!paused&&!document.hidden&&!access.open&&!$('#intro').hidden
  vista.classList.toggle('still',!running)
  playback.setAttribute('aria-label',paused?'Play slideshow':'Pause slideshow')
  playback.querySelector('path').setAttribute('d',paused?'M5 2l11 7-11 7z':'M4 3h3v12H4zm7 0h3v12h-3z')
  if(!progress||sliding)return
  if(running)progress.play()
  else progress.pause()
}
function startSlide(){
  markers.forEach((marker,i)=>marker.setAttribute('aria-current',String(i===slide)))
  progress?.cancel()
  progress=markers[slide].firstChild.animate(
    [{transform:'scaleX(0)'},{transform:'scaleX(1)'}],{duration:6000,fill:'both'})
  progress.onfinish=()=>rotate(autoStep,true)
  scheduleSlide()
}
function rotate(step,automatic=false){
  showSlide((target+step+slides.length)%slides.length,automatic)
}
async function showSlide(index,automatic=false){
  target=index
  if(sliding||slide===index)return
  sliding=true
  progress.pause()
  const current=$('#scene').parentElement
  const incoming=current.cloneNode(true)
  const img=incoming.querySelector('img')
  const source=incoming.querySelector('source')
  img.removeAttribute('id')
  source.removeAttribute('id')
  source.srcset='/photos/scene-'+index+'-sm.webp'
  img.src='/photos/scene-'+index+'.webp'
  img.alt=slides[index][1]
  incoming.setAttribute('aria-hidden','true')
  current.after(incoming)
  try{
    await img.decode()
  }catch{
    incoming.remove()
    sliding=false
    if(target!==index)return showSlide(target)
    autoStep=(index-slide+slides.length)%(slides.length)+1
    if(autoStep===slides.length)autoStep=1
    target=slide
    startSlide()
    return
  }
  if(target!==index){
    incoming.remove()
    sliding=false
    if(target===slide)return startSlide()
    return showSlide(target)
  }
  slide=index
  autoStep=1
  $('#slideNum').textContent=String(slide+1).padStart(2,'0')+' / '+String(slides.length).padStart(2,'0')
  $('#campus').textContent=slides[index][0]
  markers.forEach((marker,i)=>marker.setAttribute('aria-current',String(i===slide)))
  progress.cancel()
  incoming.removeAttribute('aria-hidden')
  if(!reduced.matches){
    $('#campus').animate([{opacity:0,transform:'translateY(8px)'},{opacity:1,transform:'none'}],240)
    const fade=incoming.animate([{opacity:0},{opacity:1}],
      {duration:automatic?950:280,easing:'cubic-bezier(.4,0,.2,1)'})
    await fade.finished
  }
  current.remove()
  img.id='scene'
  source.id='portrait'
  sliding=false
  startSlide()
  if(target!==slide)showSlide(target)
}
const demoBoxes=[...document.querySelectorAll('.pass input')]
function updateDemo(){
  const count=demoBoxes.filter(box=>box.checked).length
  $('#demoCount').textContent=count+' / 3'
  $('#demoStatus').textContent=['Not started','In progress','In progress','Ready ✓'][count]
  $('.rail div').style.width=count/3*100+'%'
  $('.pass').classList.toggle('complete',count===3)
  $('#demoHint').textContent=['Check a document to start','Two documents left','Tick the last item to finish','All documents ready'][count]
}
demoBoxes.forEach(box=>box.onchange=updateDemo)
updateDemo()
// How it works: each feature shows its real screen; the lime line shows when the next one comes.
const guide=$('#guide'), howTabs=[...guide.querySelectorAll('[role=tab]')]
function showHow(i,chosen=false){
  howTabs.forEach((tab,k)=>{
    const on=k===i
    tab.setAttribute('aria-selected',on)
    tab.tabIndex=on?0:-1
    const panel=$('#'+tab.getAttribute('aria-controls'))
    panel.classList.toggle('on',on)
    panel.inert=!on
  })
  if(chosen)guide.classList.remove('auto')
}
howTabs.forEach((tab,i)=>{
  tab.onclick=()=>showHow(i,true)
  tab.onkeydown=e=>{
    const step={ArrowDown:1,ArrowRight:1,ArrowUp:-1,ArrowLeft:-1}[e.key]
    if(!step)return
    e.preventDefault()
    const next=(i+step+howTabs.length)%howTabs.length
    showHow(next,true)
    howTabs[next].focus()
  }
  tab.querySelector('i').onanimationend=()=>{if(guide.classList.contains('auto'))showHow((i+1)%howTabs.length)}
})
if(!reduced.matches)guide.classList.add('auto')
new IntersectionObserver(([entry])=>guide.classList.toggle('idle',!entry.isIntersecting),{threshold:.35}).observe(guide)
document.addEventListener('visibilitychange',scheduleSlide)
access.addEventListener('close',scheduleSlide)
reduced.onchange=()=>{paused=reduced.matches;scheduleSlide()}
playback.onclick=()=>{paused=!paused;scheduleSlide()}
$('#prev').onclick=()=>rotate(-1)
$('#next').onclick=()=>rotate(1)
$('.sceneNav').onkeydown=e=>{
  if(e.key==='ArrowLeft'||e.key==='ArrowRight'){
    e.preventDefault()
    rotate(e.key==='ArrowLeft'?-1:1)
  }
}
let touch
vista.addEventListener('touchstart',e=>{
  touch=e.touches.length===1&&!e.target.closest('button,a,.pass')?e.touches[0]:null
},{passive:true})
vista.addEventListener('touchend',e=>{
  if(!touch)return
  const dx=e.changedTouches[0].clientX-touch.clientX
  const dy=e.changedTouches[0].clientY-touch.clientY
  touch=null
  if(Math.abs(dx)>Math.max(48,Math.abs(dy)*1.6))rotate(dx<0?1:-1)
})
new IntersectionObserver(([entry])=>{
  visible=entry.isIntersecting
  scheduleSlide()
}).observe($('.pitch'))
startSlide()
auth.onsubmit=e=>{
  e.preventDefault()
  run(async()=>{
    token=(await api(submitAuth.value,'POST',Object.fromEntries(new FormData(auth)))).token
    sessionStorage.token=token
    window.scrollTo(0,0)
    auth.reset()
  }).then(autoSync)
}
function edit(o){
  editing=o?.id
  editor.reset()
  if(o){
    for(const key of ['title','description','deadline']) editor.elements[key].value=o[key]
    for(const key of ['required','optional'])
      editor.elements[key].value=o.documents.filter(d=>d.required===(key==='required')).map(d=>d.label).join('\n')
  }
  editor.hidden=false
  editor.elements.title.focus()
}
$('#cancel').onclick=()=>editor.hidden=true
editor.onsubmit=e=>{
  e.preventDefault()
  const body=Object.fromEntries(new FormData(editor))
  for(const key of ['required','optional'])body[key]=body[key].split('\n').map(x=>x.trim()).filter(Boolean)
  run(async()=>{
    selected=await api('opportunities'+(editing?'/'+editing:''),editing?'PUT':'POST',body)
    editor.hidden=true
  },'Opportunity saved')
}
let selected, tab='Today', query='', when='upcoming', school=''
const filters=$('#filters'), dialog=$('#filters').closest('dialog')
$('#close').onclick=()=>dialog.close()
filters.onsubmit=e=>{
  e.preventDefault()
  query=filters.elements.query.value.trim()
  school=filters.elements.school.value
  when=filters.elements.when.value
  dialog.close()
  render()
}
const date=o=>new Date(o.deadline+'T00:00:00')
const days=o=>Math.round((date(o)-new Date().setHours(0,0,0,0))/86400000)
const expired=o=>o.opportunity_status==='expired'||days(o)<0
const available=o=>!expired(o)&&!o.archived&&o.opportunity_status!=='closed'
const openNow=o=>available(o)&&(!o.imported||o.opportunity_status==='open')
const due=o=>o.archived?'Archived':o.opportunity_status==='closed'?'Closed':expired(o)?'Deadline passed':days(o)===0?'Due today':days(o)===1?'Due tomorrow':days(o)+' days left'
const mandatory=o=>o.documents.filter(d=>d.required)
const tints={australia:'#1d5c4b','new zealand':'#1f3d63',japan:'#8a2c3b',switzerland:'#3b3f57','united states':'#28427f','united kingdom':'#4b3a6e',germany:'#3a3d42',canada:'#7a2f2a',netherlands:'#9a4a1c',singapore:'#5a2f61',korea:'#2a5560',china:'#7d2b2b',france:'#2c4470'}
const palette=Object.values(tints)
function seed(text){
  let h=2166136261
  for(const c of text)h=Math.imul(h^c.charCodeAt(0),16777619)
  return h>>>0
}
function shortName(name){
  const plain=(name||'Independent').replace(/^The\s+/i,'').replace(/^University of\s+/i,'').replace(/\s+University$/i,'').trim()
  const words=plain.split(/\s+/)
  if(words.length===1||plain.length<=12)return plain
  if(/^[A-Z]{2,}/.test(words[0]))return words[0]
  return words.filter(w=>/^[A-Z]/.test(w)).map(w=>w[0]).join('').slice(0,5)
}
function image(parent,o){
  const h=seed(o.source_url||o.title), country=(o.country||'').toLowerCase()
  const cover=add(parent,'div','','cover')
  cover.setAttribute('aria-hidden','true')
  cover.style.setProperty('--tint',tints[country]||palette[h%palette.length])
  cover.style.setProperty('--x',20+h%60+'%')
  cover.style.setProperty('--y',15+(h>>7)%70+'%')
  cover.style.setProperty('--x2',(h>>13)%100+'%')
  cover.style.setProperty('--y2',(h>>19)%100+'%')
  cover.style.setProperty('--gap',7+(h>>3)%5+'px')
  const name=shortName(o.university)
  // The longest word must fit on one line, so it sets the font size instead of breaking.
  cover.style.setProperty('--len',Math.max(6,...name.split(/\s+/).map(w=>w.length)))
  add(cover,'b',name)
  add(cover,'span',o.country||'International')
  if(o.deadline&&!Number.isNaN(date(o).getTime()))
    add(cover,'time',date(o).toLocaleDateString('en-GB',{day:'2-digit',month:'short'}))
}
let boardView=sessionStorage.planView!=='list'
let expanded=null
function viewControls(actions){
  const group=add(actions,'div','','views')
  group.setAttribute('role','group')
  group.setAttribute('aria-label','My plan view')
  for(const [title,flag] of [['List',false],['Board',true]]){
    const choice=add(group,'button',title)
    choice.setAttribute('aria-pressed',String(boardView===flag))
    choice.onclick=()=>{
      boardView=flag
      sessionStorage.planView=flag?'board':'list'
      render()
    }
  }
}
function stage(o){
  return o.ready?2:(o.started||o.documents.some(d=>d.done))?1:0
}
const stages=['Not started','In progress','Ready']
let dragging=null
function clearDrag(){
  dragging=null
  cards.querySelectorAll('.dragging,.dropTarget').forEach(el=>el.classList.remove('dragging','dropTarget'))
}
function moveCard(o,target){
  if(busy||stage(o)===target)return
  if(typeof o.started!=='boolean'){
    notice.textContent='Board update required. Restart preview.py and reload this page.'
    return
  }
  const required=mandatory(o)
  const checked=o.documents.filter(d=>d.done)
  const move={target:['todo','started','ready'][target],checked:checked.map(d=>d.id),required:required.map(d=>d.id)}
  const send=()=>run(()=>api('applications/'+o.application+'/stage','PUT',move),'Moved to '+stages[target])
  if(target===2&&!required.length){
    notice.textContent='Ready is locked. Ask the coordinator to confirm required documents.'
    clearTimeout(timer)
    timer=setTimeout(()=>notice.textContent='',4500)
    return
  }
  if(target===1&&!o.ready||target===0&&!checked.length)return send()
  const modal=add(document.body,'dialog','','moveDialog')
  const form=add(modal,'form','')
  add(form,'h2','Move to '+stages[target]+'?')
  add(form,'p',o.title)
  let select
  if(target===1){
    const label=add(form,'label','Which document needs more work? Its checkmark will be removed.')
    select=add(label,'select','')
    for(const d of required)select.add(new Option(d.label,d.id))
  }else{
    add(form,'p',target===2?'Confirm you have all these documents. They will be marked complete.':'This will clear these checkmarks, including any optional documents.')
    const list=add(form,'ul','')
    for(const d of target===2?required.filter(d=>!d.done):checked)add(list,'li',d.label)
  }
  const cancel=add(form,'button','Cancel','light')
  cancel.type='button'
  cancel.onclick=()=>modal.close()
  add(form,'button',target===2?'Confirm ready':target===1?'Reopen':'Clear and move')
  form.onsubmit=e=>{
    e.preventDefault()
    if(select)move.reopen=Number(select.value)
    modal.close()
    send()
  }
  modal.onclose=()=>modal.remove()
  modal.showModal()
}
function dropZone(lane,index){
  lane.ondragover=e=>{
    if(!dragging)return
    e.preventDefault()
    e.dataTransfer.dropEffect='move'
    lane.classList.add('dropTarget')
  }
  lane.ondragleave=e=>{
    if(!lane.contains(e.relatedTarget))lane.classList.remove('dropTarget')
  }
  lane.ondrop=e=>{
    e.preventDefault()
    const o=dragging
    clearDrag()
    if(o)moveCard(o,index)
  }
}
function draggableCard(box,o,index){
  box.draggable=true
  box.ondragstart=e=>{
    if(busy||e.target!==box){e.preventDefault();return}
    dragging=o
    e.dataTransfer.effectAllowed='move'
    e.dataTransfer.setData('text/plain',o.title)
    box.classList.add('dragging')
  }
  box.ondragend=clearDrag
  const line=add(box,'div','','moveLine')
  add(line,'span','⠿','grip').setAttribute('aria-hidden','true')
  const select=add(line,'select','')
  select.setAttribute('aria-label','Move '+o.title)
  stages.forEach((title,i)=>select.add(new Option(title,i)))
  if(!mandatory(o).length){
    select.options[2].disabled=true
    select.options[2].textContent='Ready (locked)'
  }
  select.selectedIndex=index
  select.onchange=()=>{
    const target=select.selectedIndex
    select.selectedIndex=index
    moveCard(o,target)
  }
}

function requirementNote(box,o){
  const note=add(box,'div','Ready locked · A coordinator must confirm required documents. ','pending')
  if(o.source_url && URL.canParse(o.source_url) && new URL(o.source_url).protocol==='https:'){
    const link=add(note,'a','Check university requirements ↗')
    link.href=o.source_url
    link.target='_blank'
    link.rel='noopener noreferrer'
  }
}
function renderBoard(list){
  const lanes=add(cards,'div','','lanes')
  for(const [index,title] of stages.entries()){
    const lane=add(lanes,'section','','lane')
    dropZone(lane,index)
    const items=list.filter(o=>stage(o)===index)
    const heading=add(lane,'h2',title)
    add(heading,'span',items.length)
    if(!items.length)add(lane,'div','No applications here','vacant')
    for(const o of items){
      const box=add(lane,'div','','task')
      draggableCard(box,o,index)
      const open=add(box,'button','','program')
      open.onclick=()=>{selected=o.id;boardView=false;sessionStorage.planView='list';render()
        if(matchMedia('(max-width:760px)').matches)$('article').scrollIntoView()}
      image(open,o)
      open.querySelector('.cover')?.setAttribute('draggable','false')
      const text=add(open,'span','')
      add(text,'small',o.university||'Scholarship')
      add(text,'span',o.title,'name')
      const dueLine=add(box,'div','','dueLine')
      add(dueLine,'time',date(o).toLocaleDateString('en-GB',{dateStyle:'medium'}))
      add(dueLine,'span',due(o),days(o)<=7&&!o.ready?'urgent':'')
      if(!o.documents.length){
        requirementNote(box,o)
        continue
      }
      const fold=add(box,'details','','fold')
      fold.open=expanded===o.id
      fold.ontoggle=()=>{
        if(!fold.isConnected)return
        if(fold.open)expanded=o.id
        else if(expanded===o.id)expanded=null
      }
      const done=o.documents.filter(d=>d.done).length
      const summary=add(fold,'summary',(mandatory(o).length?'Checklist · ':'Optional · ')+done+' of '+o.documents.length)
      const bar=add(summary,'span','','meter')
      add(bar,'span','').style.width=100*done/o.documents.length+'%'
      for(const d of o.documents){
        const label=add(fold,'label','')
        const input=add(label,'input','')
        input.type='checkbox'
        input.checked=d.done
        add(label,'span',d.label+(d.required?'':' (optional)'))
        input.onchange=()=>{
          expanded=o.id
          run(()=>api('applications/'+o.application+'/'+d.id,'PUT',{done:input.checked}),'Checklist updated')
        }
      }
      if(!mandatory(o).length)requirementNote(box,o)
    }
  }
}
function render(){
  delete document.documentElement.dataset.session
  $('#intro').hidden=true
  scheduleSlide()
  $('header').hidden=false
  if(access.open)access.close()
  $('#board').hidden=false
  const account=$('#account'),nav=$('nav'),actions=$('#actions'),admin=data.role==='coordinator'
  account.textContent=data.name||data.username
  account.title=data.username
  button(account,'Password',passwordDialog,true)
  button(account,'Sign out',logout,true)
  nav.replaceChildren()
  if(admin && tab==='Today')tab='Discover'
  for(const title of admin?['Discover','Updates']:['Today','Discover','My plan','Calendar','Professors','Atlas','Profile']){
    const el=add(nav,'button',title,tab===title?'active':'')
    el.onclick=()=>{tab=title;editor.hidden=true;query='';school='';when=title==='Discover'?'upcoming':'all';render()}
  }
  const personal=['Today','Calendar','Atlas','Profile','Preparation','Professors'].includes(tab)
  $('#board').hidden=personal
  $('#workspace').hidden=!personal
  if(tab==='Calendar'){
    const arrival=landed
    landed={}
    return calendar({api,add,flash,landed:arrival,go:(title,id)=>{tab=title;query='';school='';when=title==='Discover'?'upcoming':'all';if(id)selected=id;render()}})
  }
  if(personal)return workspace({api,add,tab,data,cover:image,go:title=>{tab=title;render()},refresh:run})
  const updates=tab==='Updates', plan=tab==='My plan'
  $('#heading').textContent=updates?'Updates':plan?'My plan':admin?'Manage programs':'Find a program'
  filters.elements.when.value=when
  $('#summary').textContent=[query,school,updates?'Source changes & next 30 days':filters.elements.when.selectedOptions[0].textContent,'Earliest first'].filter(Boolean).join('  ·  ')
  actions.replaceChildren()
  if(plan){
    viewControls(actions)
    button(actions,'Preparation',()=>{tab='Preparation';render()},true)
  }
  if(admin)button(actions,'+ New program',()=>edit())
  if(!admin&&tab==='Discover')button(actions,'Updates',()=>{tab='Updates';render()},true)
  if(!updates)button(actions,'Edit preferences',()=>{
    const universities=filters.elements.school
    universities.replaceChildren(new Option('All universities',''))
    for(const name of new Set(data.listings.map(o=>o.university).filter(Boolean))){
      universities.add(new Option(name,name))
    }
    universities.value=school
    filters.elements.query.value=query
    filters.elements.when.value=when
    dialog.showModal()
  },true)
  const list=data.listings.filter(o=>{
    if(plan&&!o.application)return false
    if(updates)return o.changes?.length || (available(o)&&days(o)<=30)
    if(school&&o.university!==school)return false
    if(![o.title,o.university,o.country,o.funding,o.description].join(' ').toLowerCase().includes(query.toLowerCase()))return false
    if(when==='open')return openNow(o)
    if(when==='past')return expired(o)
    if(when==='soon')return !expired(o)&&days(o)<=30
    if(when==='upcoming')return available(o)
    return when==='all'||!expired(o)
  })
  cards.replaceChildren()
  if(!list.length){
    const empty=add(cards,'section','','empty')
    add(empty,'h2',plan&&!data.listings.some(o=>o.application)?'Save a program to start your plan':updates?'No deadlines in the next 30 days':'No matching programs')
    button(empty,'Show all programs',()=>{query='';school='';when='all';tab='Discover';render()})
    return
  }
  if(plan&&boardView)return renderBoard(list)
  const current=list.find(o=>o.id===selected)||list[0]
  selected=current.id
  const timeline=add(cards,'aside',''),center=add(cards,'section','','list'),panel=add(cards,'article','')
  function choose(o){
    selected=o.id
    render()
    if(matchMedia('(max-width:760px)').matches)$('article').scrollIntoView({block:'start'})
  }
  const title=add(center,'div','','line')
  add(title,'h2',plan?'Saved programs':updates?'Changes & deadlines':list.every(openNow)?'Open programs':'Programs')
  add(title,'span',list.length+(list.length===1?' result':' results'))
  let month,previous
  for(const o of list){
    const key=o.deadline.slice(0,7)
    if(key!==month){
      month=key
      add(timeline,'h3',date(o).toLocaleDateString('en-US',{month:'long'}))
      add(timeline,'small',key.slice(0,4))
    }
    if(previous!==o.deadline){
      previous=o.deadline
      const day=add(timeline,'button',o.deadline.slice(-2),current.deadline===previous?'picked':'')
      day.onclick=()=>choose(o)
      day.setAttribute('aria-label',o.deadline)
    }
    const row=add(center,'button','',o===current?'row picked':'row')
    row.onclick=()=>choose(o)
    row.setAttribute('aria-pressed',o===current)
    image(row,o)
    const copy=add(row,'span','')
    add(copy,'span',o.title,'name')
    if(o.university)add(copy,'span',o.university,'school')
    const meta=add(copy,'span','','meta')
    add(meta,'span',date(o).toLocaleDateString('en-GB',{day:'2-digit',month:'short'}).toUpperCase())
    add(meta,'span',o.ready?'Ready':o.application?(stage(o)===1?'In progress':'Not started'):o.imported&&!o.documents.length?'Check source':o.documents.length+(o.documents.length===1?' document':' documents'))
    add(meta,'span',due(o))
  }
  detail(panel,current)
}
function detail(panel,o){
  const a=o.application,path='opportunities/'+o.id
  image(panel,o)
  add(panel,'h2',o.title)
  add(panel,'div','Due '+date(o).toLocaleDateString('en-GB',{dateStyle:'long'})+'  ·  '+due(o))
  if(o.imported)sourceInfo(panel,o)
  const controls=add(panel,'div','','controls')
  if(o.editable){
    button(controls,'Edit program',()=>edit(o))
    button(controls,o.imported?'Archive':'Delete',()=>confirm(o.imported?'Hide this program? Saved applications will be kept.':'Delete program and associated applications?')&&run(()=>api(path,'DELETE'),o.imported?'Archived':'Deleted'),true)
  }else if(a){
    button(controls,'Withdraw application',()=>confirm('Withdraw this application? It leaves My plan. Your checklist is kept and comes back if you save the program again.')&&run(()=>api('applications/'+a,'DELETE'),'Application withdrawn'),true)
  }else if(data.role==='student'){
    button(controls,'Save to my plan',()=>run(()=>api(path+'/save','POST'),'Saved to my plan'))
  }
  if(o.description){
    const text=add(panel,'p',o.description)
    text.hidden=true
    const link=add(controls,'button','Program details','link')
    link.onclick=()=>{text.hidden=!text.hidden;link.textContent=text.hidden?'Program details':'Hide details'}
  }
  const total=o.documents.length, count=o.documents.filter(d=>d.done).length
  const remaining=mandatory(o).filter(d=>!d.done).length
  const head=add(panel,'div','','line')
  add(head,'h3','Application checklist')
  if(!total){
    add(panel,'p','No confirmed document list. Check the university page for requirements.','hint')
    return
  }
  add(head,'span',count+' of '+total+(mandatory(o).length?' complete':' optional complete'))
  const track=add(panel,'div','','track')
  add(track,'div','').style.width=count/Math.max(total,1)*100+'%'
  for(const d of o.documents){
    const label=add(panel,'label','')
    add(label,'span',d.label+(d.required?'':' (optional)'))
    const box=document.createElement('input')
    box.type='checkbox'
    box.checked=d.done
    box.disabled=data.role!=='student'
    label.prepend(box)
    box.onchange=()=>run(async()=>{
      const id=a || await api(path+'/save','POST')
      await api('applications/'+id+'/'+d.id,'PUT',{done:box.checked})
    },a?'':'Saved to my plan')
  }
  add(panel,'p',!mandatory(o).length?'Required documents unconfirmed. Check the university page.':o.ready?'Ready · All required documents complete':a?remaining+' required remaining · '+(total-count-remaining)+' optional remaining':data.role==='student'?'Checking a document saves this program to My plan.':'Students track their progress privately.','hint')
}
function sourceInfo(panel,o){
  const info=add(panel,'section','','origin')
  add(info,'strong',[o.university,o.country].filter(Boolean).join(' · ')||'Imported scholarship','institution')
  if(o.funding)add(info,'div',o.funding)
  if(data.role==='student'){
    const result=add(info,'details','')
    add(result,'summary','My eligibility & evidence')
    result.ontoggle=async()=>{
      if(!result.open||result.children.length>1)return
      try{
        const r=await api('opportunities/'+o.id+'/eligibility')
        add(result,'b',r.status.replaceAll('_',' '))
        for(const text of [...r.excluded||[],...r.missing||[],...r.matched||[],...r.unknown||[]])
          add(result,'p',text)
        for(const [field,excerpt] of Object.entries(r.evidence||{})){
          add(result,'b',field)
          add(result,'p',excerpt)
        }
      }catch(e){add(result,'p',e.message)}
    }
  }
  const status=expired(o)?'Expired':({open:'Open',closed:'Closed'})[o.opportunity_status]||'Availability unconfirmed'
  add(info,'small',[status,o.review_status==='needs_review'?'Verify with university':'',o.last_checked_at?'Checked '+o.last_checked_at.slice(0,10):''].filter(Boolean).join(' · '))
  if(o.source_url&&URL.canParse(o.source_url)&&new URL(o.source_url).protocol==='https:'){
    const link=add(info,'a','University website ↗')
    link.href=o.source_url
    link.target='_blank'
    link.rel='noopener noreferrer'
  }
  if(o.changes?.length){
    const history=add(info,'details','')
    add(history,'summary','Source changes ('+o.changes.length+')')
    history.open=tab==='Updates'
    const ul=add(history,'ul','')
    for(const c of [...o.changes].reverse()){
      const detail=c.change_type==='deadline_changed'?' · '+c.old_value+' → '+c.new_value:''
      add(ul,'li',c.at.slice(0,10)+' · '+c.change_type.replaceAll('_',' ')+detail)
    }
  }
}
function flash(message){
  clearTimeout(timer)
  notice.textContent=message
  timer=setTimeout(()=>notice.textContent='',4000)
}
let synced=false
async function autoSync(){
  if(synced||!data||data.role!=='student'||tab==='Calendar')return
  synced=true
  try{
    const message=await syncGoogle(api,await api('calendar'))
    if(message)flash(message)
  }catch{}
}
const googleErrors={state:'The Google sign-in took too long or was opened in another browser. Try again.',
  denied:'Google access was cancelled.',google:'Google did not respond. Try again.',
  unverified:'Your Google email address is not verified. Verify it with Google or use a username and password.',
  scope:'Atlas needs permission to add events to your calendar. Tick the Google Calendar box and try again.'}
let landed={}
const arrival=new URLSearchParams(location.hash.slice(1))
if(['token','calendar','google_error'].some(k=>arrival.has(k))){
  history.replaceState(null,'',location.pathname+location.search)
  // A token is accepted only in the tab that started Google sign-in, so a crafted link cannot sign her into another account.
  const started=sessionStorage.getItem('atlas.googleLogin')
  sessionStorage.removeItem('atlas.googleLogin')
  if(arrival.get('token')&&started)token=sessionStorage.token=arrival.get('token')
  if(arrival.get('calendar')==='connected'){tab='Calendar';landed={connected:true}}
  const failure=arrival.get('google_error')
  if(failure){
    const message=googleErrors[failure]||googleErrors.google
    if(arrival.get('flow')==='calendar'&&token){sessionStorage.removeItem(PENDING);tab='Calendar';landed={error:message}}
    else if(!token){enter('login');$('#feedback').textContent=message}
  }
}
fetch('/api/config').then(r=>r.json()).then(c=>{$('#google').hidden=!c.google}).catch(()=>{})
$('#google a').onclick=()=>sessionStorage.setItem('atlas.googleLogin','1')
if(token)run(()=>{}).then(autoSync)
