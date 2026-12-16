import {photos} from './photos/catalog.js'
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
    const detail=(await res.json().catch(()=>({}))).detail
    throw Error(Array.isArray(detail)?detail.map(d=>d.loc.at(-1)+' — '+d.msg).join(', '):detail||'Request failed')
  }
  return res.json()
}
async function run(action,message=''){
  if(busy)return
  busy=true
  $('#board').inert=true
  $('#auth').inert=true
  clearTimeout(timer)
  notice.textContent='Loading…'
  try{
    await action()
    data=await api('planner')
    render()
    notice.textContent=message
    timer=setTimeout(()=>notice.textContent='',2400)
  }catch(e){
    notice.textContent=e.message+' · Refresh to reload.'
    if(data){
      try{ data=await api('planner') }catch{ /* Keep the last successful view. */ }
      render()
    }
  }finally{
    busy=false
    $('#board').inert=false
    $('#auth').inert=false
  }
}
auth.onsubmit=e=>{
  e.preventDefault()
  run(async()=>{
    token=(await api(e.submitter.value,'POST',Object.fromEntries(new FormData(auth)))).token
    sessionStorage.token=token
    auth.reset()
  })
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
    tab='Discover'
    query=school=''
    when='all'
  },'Opportunity saved')
}
let selected, tab='Discover', query='', when='upcoming', school=''
const filters=$('#filters'), dialog=$('dialog')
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
function photoId(o){
  const key=o.source_url || o.title
  if(Object.hasOwn(photos,key))return photos[key]
  const gallery=Object.values(photos)
  return gallery[(o.id-1)%gallery.length]
}
function image(parent,o){
  const img=add(parent,'img','')
  img.alt=''
  if(parent.tagName==='BUTTON')img.loading='lazy'
  img.src='/photos/'+photoId(o)+'.webp'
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
  if(target===2){
    if(required.length){
      expanded=o.id
      render()
      notice.textContent='Check each required document to reach Ready.'
      const pending=cards.querySelector('[data-program="'+o.id+'"] .fold input[data-required]:not(:checked)')
      pending?.focus()
      return
    }
    notice.textContent='Ready is locked. Ask the coordinator to confirm required documents.'
    clearTimeout(timer)
    timer=setTimeout(()=>notice.textContent='',4500)
    return
  }
  if((target===1&&!o.ready)||(target===0&&!checked.length))return send()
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
    add(form,'p','This will clear these checkmarks, including any optional documents.')
    const list=add(form,'ul','')
    for(const d of checked)add(list,'li',d.label)
  }
  const cancel=add(form,'button','Cancel','light')
  cancel.type='button'
  cancel.onclick=()=>modal.close()
  add(form,'button',target===1?'Reopen':'Clear and move')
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
function progress(parent,o,style,container=parent){
  const required=mandatory(o)
  const docs=required.length?required:o.documents
  const done=docs.filter(d=>d.done).length
  const label=done+' of '+docs.length+(required.length?' required':' optional')
  add(parent,'span',label)
  const track=add(container,'div','',style)
  track.setAttribute('role','progressbar')
  track.setAttribute('aria-label',required.length?'Required documents':'Optional documents')
  track.setAttribute('aria-valuenow',done)
  track.setAttribute('aria-valuemax',docs.length)
  add(track,'span','').style.width=100*done/docs.length+'%'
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
      box.dataset.program=o.id
      draggableCard(box,o,index)
      const open=add(box,'button','','program')
      open.onclick=()=>{selected=o.id;boardView=false;sessionStorage.planView='list';render()
        if(matchMedia('(max-width:760px)').matches)$('article').scrollIntoView()}
      image(open,o)
      open.querySelector('img').draggable=false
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
      const summary=add(fold,'summary','')
      progress(summary,o,'meter')
      for(const d of o.documents){
        const label=add(fold,'label','')
        const input=add(label,'input','')
        input.type='checkbox'
        input.checked=d.done
        if(d.required)input.dataset.required="true"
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
  $('#intro').hidden=true
  $('#board').hidden=false
  const account=$('#account'),nav=$('nav'),actions=$('#actions'),admin=data.role==='coordinator'
  account.textContent=data.username
  button(account,'Sign out',logout,true)
  nav.replaceChildren()
  for(const title of admin?['Discover','Updates']:['Discover','My plan','Updates']){
    const el=add(nav,'button',title,tab===title?'active':'')
    if(tab===title)el.setAttribute('aria-current','page')
    el.onclick=()=>{tab=title;editor.hidden=true;query='';school='';when=title==='Discover'?'upcoming':'all';render()}
  }
  const updates=tab==='Updates', plan=tab==='My plan'
  $('#heading').textContent=updates?'Updates':plan?'My plan':admin?'Manage programs':'Find a program'
  filters.elements.when.value=when
  $('#summary').textContent=[query,school,updates?'Source changes & next 30 days':filters.elements.when.selectedOptions[0].textContent,'Earliest first'].filter(Boolean).join('  ·  ')
  actions.replaceChildren()
  if(plan)viewControls(actions)
  if(admin)button(actions,'+ New program',()=>edit())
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
    if(![o.title,o.university,o.country].join(' ').toLowerCase().includes(query.toLowerCase()))return false
    if(when==='open')return openNow(o)
    if(when==='past')return expired(o)
    if(when==='soon')return available(o)&&days(o)<=30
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
  const credit=add(panel,'a','Photo credits ↗','credit')
  credit.href='/photos/credits.html#p'+photoId(o)
  credit.target='_blank'
  credit.rel='noopener'
  add(panel,'h2',o.title)
  add(panel,'div','Due '+date(o).toLocaleDateString('en-GB',{dateStyle:'long'})+'  ·  '+due(o))
  if(o.imported)sourceInfo(panel,o)
  const controls=add(panel,'div','','controls')
  if(o.editable){
    button(controls,'Edit program',()=>edit(o))
    button(controls,o.imported?'Archive':'Delete',()=>confirm(o.imported?'Hide this program? Saved applications will be kept.':'Delete program and associated applications?')&&run(()=>api(path,'DELETE'),o.imported?'Archived':'Deleted'),true)
  }else if(a){
    button(controls,'Remove from plan',()=>confirm('Remove this application and progress?')&&run(()=>api('applications/'+a,'DELETE'),'Removed'),true)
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
  progress(head,o,'track',panel)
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
if(token)run(()=>{})
