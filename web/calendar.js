export const PENDING='atlas.calendarAdd'
const groups=[['high','Act now'],['medium','Coming up'],['low','Later'],['past','Passed']]
const weekdays=['Mon','Tue','Wed','Thu','Fri','Sat','Sun']
const parse=s=>new Date(s+'T00:00:00')
const iso=d=>d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')
const shift=(d,n)=>new Date(d.getFullYear(),d.getMonth(),d.getDate()+n)
const plural=(n,word)=>n+' '+word+(n===1?'':'s')
let month=null, picked=null

function soon(e){
  const n=e.days
  if(n===0)return 'Today'
  if(n===1)return 'Tomorrow'
  if(n<0)return e.kind==='task'?'Overdue by '+plural(-n,'day'):'Closed '+plural(-n,'day')+' ago'
  return 'In '+plural(n,'day')
}

export async function syncGoogle(api,state){
  if(!state.google.connected||!state.google.pending)return ''
  let updated=0,removed=0
  for(let i=0;i<8;i++){
    const r=await api('calendar/google/sync','POST')
    updated+=r.updated
    removed+=r.removed
    if(!r.more)break
  }
  const parts=[updated&&plural(updated,'event')+' updated',removed&&plural(removed,'event')+' removed'].filter(Boolean)
  return parts.length?parts.join(' and ')+' in Google Calendar':''
}

// Every scholarship becomes one span: from its first document start date to its deadline.
function spans(events){
  const by=new Map()
  for(const e of events){
    const s=by.get(e.application)||{application:e.application,title:e.scholarship,start:e.date,end:e.date,ticks:[],deadline:null}
    if(e.kind==='deadline'){s.deadline=e;s.end=e.date}else s.ticks.push(e.date)
    if(e.date<s.start)s.start=e.date
    by.set(e.application,s)
  }
  const list=[...by.values()].filter(s=>s.deadline).sort((a,b)=>a.start.localeCompare(b.start)||a.end.localeCompare(b.end))
  const lanes=[]
  for(const s of list){
    let lane=lanes.findIndex(end=>end<s.start)
    if(lane<0)lane=lanes.length
    lanes[lane]=s.end
    s.lane=lane
    s.tone=s.deadline.past?'past':s.deadline.priority
  }
  return list
}

export async function calendar({api,add,go,flash,landed={}}){
  const root=document.querySelector('#workspace')
  root.replaceChildren()
  const error=add(root,'p','','scError')
  error.role='alert'
  const page=add(root,'div','','calPage')
  const live=()=>page.isConnected&&!root.hidden
  const skeleton=add(page,'div','','scSkeleton')
  for(let i=0;i<4;i++)add(skeleton,'span','')
  let state
  const load=async()=>{state=await api('calendar')}
  try{
    await load()
    try{
      const message=await syncGoogle(api,state)
      if(message){flash(message);await load()}
    }catch(e){
      error.textContent=e.message
      await load()
    }
    if(landed.error)error.textContent=landed.error
    const waiting=JSON.parse(sessionStorage.getItem(PENDING)||'null')
    sessionStorage.removeItem(PENDING)
    if(landed.connected&&waiting&&state.google.connected)await send(waiting)
  }catch(e){
    if(live()){skeleton.remove();error.textContent=e.message}
    return
  }
  if(live())draw()

  async function send(keys){
    const added=[],failed=[]
    for(let i=0;i<keys.length;i+=25){
      const r=await api('calendar/google','POST',{keys:keys.slice(i,i+25)})
      added.push(...r.added)
      failed.push(...r.failed)
    }
    await load()
    if(failed.length)error.textContent=plural(failed.length,'event')+' could not be added. Try again.'
    if(added.length)flash(added.length===1?'Added to Google Calendar':'Added '+added.length+' events to Google Calendar')
  }
  async function google(keys){
    if(!state.google.connected){
      sessionStorage.setItem(PENDING,JSON.stringify(keys))
      location.href=(await api('google/connect','POST')).url
      return
    }
    await send(keys)
  }
  function act(parent,title,fn,cls='light'){
    const b=add(parent,'button',title,cls)
    b.type='button'
    b.onclick=async()=>{
      error.textContent=''
      b.disabled=true
      try{await fn()}catch(e){
        error.textContent=e.message
        await load().catch(()=>{})
      }
      if(live())draw()
    }
    return b
  }

  function draw(){
    const focused=document.activeElement?.dataset?.date
    page.replaceChildren()
    const g=state.google,events=state.events
    const head=add(page,'div','','scHead')
    const text=add(head,'div','')
    add(text,'h1','Calendar')
    add(text,'p','Deadlines of your saved scholarships and the day to start each document.')
    const upcoming=events.filter(e=>!e.past),fresh=upcoming.filter(e=>e.google==='none')
    if(g.enabled&&upcoming.length){
      const all=!fresh.length?'Everything is in Google Calendar ✓':fresh.length===upcoming.length?'Add all to Google Calendar':'Add '+fresh.length+' new to Google Calendar'
      act(head,all,()=>google(fresh.map(e=>e.key)),'calMain').disabled=!fresh.length
    }
    if(g.enabled&&g.reconnect){
      const banner=add(page,'div','','calBanner')
      add(banner,'span','Google Calendar disconnected.')
      act(banner,'Reconnect',()=>google([]),'calMain')
    }else if(g.enabled&&g.connected){
      const status=add(page,'p','','calStatus')
      add(status,'span','Connected: '+g.email)
      act(status,'Disconnect',async()=>{
        if(!confirm('Disconnect Google Calendar? Events already added stay in your calendar.'))return
        await api('google','DELETE')
        await load()
        flash('Google Calendar disconnected')
      },'link')
    }
    if(!events.length){
      const empty=add(page,'div','','scEmpty calEmpty')
      add(empty,'p','Save a scholarship to see its deadline here')
      act(empty,'Discover scholarships',()=>go('Discover'),'')
      return
    }
    const layout=add(page,'div','','calLayout')
    const lanes=spans(events)
    grid(add(layout,'section','','calGrid'),lanes)
    list(add(layout,'section','','calList'))
    if(focused)page.querySelector(`[data-date="${focused}"]`)?.focus()
  }

  function grid(box,lanes){
    box.setAttribute('aria-label','Month')
    if(!month){const t=new Date();month=new Date(t.getFullYear(),t.getMonth(),1)}
    const bar=add(box,'div','','calMonth')
    const prev=act(bar,'‹',()=>{month=new Date(month.getFullYear(),month.getMonth()-1,1)},'plain calStep')
    prev.setAttribute('aria-label','Previous month')
    add(bar,'h2',month.toLocaleDateString('en-GB',{month:'long',year:'numeric'}))
    const next=act(bar,'›',()=>{month=new Date(month.getFullYear(),month.getMonth()+1,1)},'plain calStep')
    next.setAttribute('aria-label','Next month')
    act(bar,'Today',()=>{const t=new Date();month=new Date(t.getFullYear(),t.getMonth(),1)},'light calToday')
    const names=add(box,'div','','calNames')
    for(const n of weekdays)add(names,'span',n)
    const today=iso(new Date()),count=new Map()
    for(const e of state.events)count.set(e.date,(count.get(e.date)||0)+1)
    let start=shift(month,-((month.getDay()+6)%7))
    const last=new Date(month.getFullYear(),month.getMonth()+1,0)
    while(start<=last){
      const week=add(box,'div','','calWeek'),from=iso(start),to=iso(shift(start,6))
      for(let i=0;i<7;i++){
        const d=shift(start,i),key=iso(d),n=count.get(key)||0
        const cell=add(week,'button','','plain calDay')
        cell.type='button'
        cell.dataset.date=key
        cell.style.gridColumn=i+1
        if(d.getMonth()!==month.getMonth())cell.classList.add('out')
        if(key===today)cell.classList.add('today')
        if(key===picked)cell.classList.add('picked')
        cell.setAttribute('aria-pressed',String(key===picked))
        cell.setAttribute('aria-label',d.toLocaleDateString('en-GB',{day:'numeric',month:'long'})+(n?', '+plural(n,'event'):''))
        add(cell,'span',d.getDate(),'calNum')
        const hidden=lanes.filter(s=>s.lane>2&&(s.end===key||s.ticks.includes(key))).length
        if(hidden)add(cell,'small','+'+hidden,'calMore')
        cell.onclick=()=>{picked=picked===key?null:key;draw()}
      }
      for(const s of lanes){
        if(s.lane>2||s.end<from||s.start>to)continue
        const a=Math.max(0,Math.round((parse(s.start)-start)/864e5)),b=Math.min(6,Math.round((parse(s.end)-start)/864e5))
        const el=add(week,'div','','calBar '+s.tone)
        el.dataset.app=s.application
        el.style.gridColumn=(a+1)+'/'+(b+2)
        el.style.gridRow=s.lane+2
        if(s.start<from)el.classList.add('open')
        if(s.end<=to)el.classList.add('cap')
        el.setAttribute('aria-hidden','true')
        add(el,'span',s.title)
        for(const t of s.ticks){
          const c=Math.round((parse(t)-start)/864e5)
          if(c<a||c>b)continue
          add(el,'i','','calTick').style.left=((c-a+.5)/(b-a+1)*100)+'%'
        }
      }
      start=shift(start,7)
    }
    const key=add(box,'p','','calKey')
    for(const [tone,title] of [['high','Due within a week'],['medium','Within a month'],['low','Later']])
      add(add(key,'span',''),'i','','calSwatch '+tone).after(title)
    add(key,'span','Ticks mark the day to start a document')
  }

  function list(box){
    const g=state.google
    const shown=picked?state.events.filter(e=>e.date===picked):state.events
    if(picked){
      const filter=add(box,'p','','calFilter')
      add(filter,'span','Showing '+parse(picked).toLocaleDateString('en-GB',{day:'numeric',month:'long'}))
      act(filter,'Show all',()=>{picked=null},'link')
      if(!shown.length)add(box,'p','Nothing is due on this day.','calNone')
    }
    for(const [tone,title] of groups){
      const items=shown.filter(e=>tone==='past'?e.past:!e.past&&e.priority===tone)
      if(!items.length)continue
      add(box,'h2',title,'calGroup '+tone)
      const ul=add(box,'ul','','calItems')
      for(const e of items){
        const li=add(ul,'li','','calRow '+(e.past?'past':e.priority))
        li.dataset.app=e.application
        const d=parse(e.date),when=add(li,'time','','calDate')
        when.dateTime=e.date
        add(when,'b',d.getDate())
        add(when,'span',d.toLocaleDateString('en-GB',{month:'short'}))
        const body=add(li,'div','','calText')
        add(body,'h3',e.title)
        const meta=add(body,'p','','calMeta')
        add(meta,'span',soon(e))
        act(meta,'View in My plan',()=>go('My plan',e.opportunity),'link')
        if(g.enabled&&!e.past){
          const side=add(meta,'span','','calGoogle')
          if(e.google==='added'){
            add(side,'span','In Google Calendar ✓','calIn')
            act(side,'Remove',async()=>{
              await api('calendar/google/'+encodeURIComponent(e.key),'DELETE')
              await load()
              flash('Removed from Google Calendar')
            },'link')
          }else act(side,e.google==='stale'?'Update in Google Calendar':'Add to Google Calendar',()=>google([e.key]),'link calAdd')
        }
        const light=on=>{
          box.closest('.calLayout')?.querySelector('.calGrid')?.classList.toggle('lighting',on)
          for(const b of page.querySelectorAll(`.calBar[data-app="${e.application}"]`))b.classList.toggle('lit',on)
        }
        li.onmouseenter=()=>light(true)
        li.onmouseleave=()=>light(false)
        li.addEventListener('focusin',()=>light(true))
        li.addEventListener('focusout',()=>light(false))
      }
    }
  }
}
