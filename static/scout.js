let revision=0
const date=value=>value ? new Date(value).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short'}) : '—'
const criteria=['preferred_countries','institutions','interests','kind','period','funding_preference']
const lists=['preferred_countries','institutions','interests','documents']
const numbers=['study_year','age','gpa','gpa_scale','ielts_score','toefl_score','hours_per_week']
const background=['university','field','degree_level','study_year','graduation','nationality','residence','age',
  'gpa','gpa_scale','english_level','ielts_score','toefl_score','hours_per_week','research','publications',
  'experience','documents','long_term_goal']
const labels={preferred_countries:'Countries',institutions:'Target universities',kind:'Programme type',
  field:'Major',nationality:'Citizenship',degree_level:'Current degree',graduation:'Expected graduation',
  ielts_score:'IELTS',toefl_score:'TOEFL',gpa:'GPA',gpa_scale:'GPA scale',documents:'Existing documents',
  period:'Target period',hours_per_week:'Preparation hours / week'}
function label(key){
  return labels[key]||key.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
}

export async function workspace({api,add,tab,data,go,refresh}){
  const id=++revision,root=document.querySelector('#workspace')
  root.replaceChildren()
  const error=add(root,'p','','scError')
  error.role='alert'
  const page=add(root,'div','','scPage')
  const current=()=>revision===id&&!root.hidden
  function action(parent,title,fn,primary=false){
    const b=add(parent,'button',title,primary?'':'light')
    b.type='button'
    b.onclick=async()=>{
      error.textContent=''
      b.disabled=true
      try{await fn()}catch(e){error.textContent=e.message}
      finally{b.disabled=false}
    }
    return b
  }
  function link(parent,url){
    const el=add(parent,'a','Official source ↗')
    el.href=url
    el.target='_blank'
    el.rel='noopener noreferrer'
  }
  function header(title,sub){
    const head=add(page,'div','','scHead')
    const text=add(head,'div','')
    add(text,'h1',title)
    if(sub)add(text,'p',sub)
    return head
  }
  function formFields(parent,keys,values){
    const group=add(parent,'div','','scFields')
    const inputs=keys.map(key=>{
      const l=add(group,'label',label(key))
      const el=add(l,'input','')
      el.name=key
      el.value=Array.isArray(values[key])?values[key].join(', '):values[key]??''
      if(lists.includes(key))el.placeholder='Separate with commas'
      if(numbers.includes(key)){el.type='number';el.step='any'}
      if(key==='graduation')el.type='date'
      return el
    })
    return ()=>Object.fromEntries(inputs.map(({name:k,value:v})=>[k,lists.includes(k)
      ?v.split(',').map(s=>s.trim()).filter(Boolean):numbers.includes(k)?(v?Number(v):null)
      :k==='graduation'&&!v?null:v.trim()]))
  }
  let profile
  function review(goal,parsed,mission){
    page.replaceChildren()
    header('Check your mission',parsed.mode+' · Edit anything Scout missed before saving.')
    const form=add(page,'form','')
    const name=add(add(form,'label','Mission name'),'input','')
    name.maxLength=100
    const c=parsed.criteria
    const summary=[c.kind||'Opportunities',c.preferred_countries.join(', '),c.period].filter(Boolean).join(' · ')
    name.value=mission?.title||label(summary).slice(0,100)
    const values=formFields(form,criteria,parsed.criteria)
    const hard=add(form,'fieldset','')
    add(hard,'legend','Require an exact match for')
    const checks=['country','institution','field','funding','period','type'].map(key=>{
      const l=add(hard,'label',label(key))
      const box=document.createElement('input')
      box.type='checkbox'
      box.value=key
      box.checked=parsed.criteria.strict.includes(key)
      l.prepend(box)
      return box
    })
    let personal
    if(!mission){
      const section=add(form,'details','')
      section.open=!profile.goal
      add(section,'summary','Your background · optional')
      const known=Object.fromEntries(Object.entries(profile).filter(([,v])=>v!=null&&v!==''&&v.length!==0))
      personal=formFields(section,background,{...parsed.profile,...known})
    }
    const foot=add(form,'div','','scActions')
    action(foot,mission?'Save changes':'Create mission',async()=>{
      const c=values()
      c.strict=checks.filter(b=>b.checked).map(b=>b.value)
      c.tools=parsed.criteria.tools
      if(c.kind!==parsed.criteria.kind)c.tools=['catalogue']
      if(c.kind==='research')c.tools=['research']
      if(c.kind==='scholarship')c.tools=['scholarships']
      if(!mission){
        const {kind,tools,strict,...prefs}=c
        await api('profile','PATCH',{...prefs,...personal(),goal})
      }
      await api('scout/missions'+(mission?'/'+mission.id:''),mission?'PATCH':'POST',
        {goal,title:name.value,criteria:c})
      if(current())go('Scout')
    },true)
    action(foot,'Back',()=>goalForm(mission,goal))
    form.onsubmit=e=>e.preventDefault()
    window.scrollTo(0,0)
  }
  function goalForm(mission,initial){
    page.replaceChildren()
    const section=add(page,'div','','scGoal')
    add(section,'h1','What do you want to achieve?')
    add(section,'p','Describe your subject, destination and timing. Leave out anything you’re still deciding.')
    const input=add(section,'textarea','')
    input.setAttribute('aria-label','Your goal')
    input.maxLength=2000
    input.placeholder='I’m looking for a summer research programme in Japan in 2027…'
    input.value=initial??mission?.goal??profile.goal??''
    const foot=add(section,'div','','scActions')
    action(foot,'Review goal →',async()=>{
      const goal=input.value.trim()
      if(!goal)throw Error('Describe your goal first.')
      const parsed=mission&&mission.goal===goal?{criteria:mission.criteria,mode:'Saved criteria'}
        :await api('scout/interpret-goal','POST',{goal})
      if(current())review(goal,parsed,mission)
    },true)
    action(foot,mission?'Edit criteria':'Explore programmes',()=>mission?
      review(mission.goal,{criteria:mission.criteria,mode:'Saved criteria'},mission):go('Discover'))
    add(section,'small','You decide what to save. Scout never submits applications.')
  }
  function finding(parent,f){
    const item=add(parent,'details','','scResult')
    const bar=add(item,'summary','')
    add(bar,'small',[f.country,f.status,f.unread?'Unread':''].filter(Boolean).join(' · '))
    add(bar,'h3',f.title)
    add(bar,'p',f.institution+' · Deadline '+f.deadline)
    add(bar,'p',f.funding||'Funding unconfirmed')
    if(f.preferences.length)add(bar,'small',f.preferences.join(' · '))
    add(bar,'b',f.why.join(' · '))
    if(Object.keys(f.change).length){
      add(item,'h3','What changed')
      for(const [key,d] of Object.entries(f.change)){
        add(item,'p',label(key)+' · '+JSON.stringify(d.before)+' → '+JSON.stringify(d.after))
      }
    }
    const body=add(item,'div','','scBody')
    add(body,'h3',label(f.eligibility.status))
    for(const text of [...f.eligibility.excluded,...f.eligibility.missing,...f.eligibility.matched,...f.preferences])
      add(body,'p',text)
    const unknown=add(body,'details','')
    add(unknown,'summary','Conditions to verify ('+f.eligibility.unknown.length+')')
    for(const text of f.eligibility.unknown)add(unknown,'p',text)
    const proof=add(body,'details','')
    add(proof,'summary','Source evidence · '+date(f.checked))
    for(const [key,text] of Object.entries(f.evidence)){
      if(text){add(proof,'b',label(key));add(proof,'p',text)}
    }
    const actions=add(body,'div','','scActions')
    link(actions,f.url)
    if(data.listings.find(o=>o.id===f.id)?.application)action(actions,'View plan',()=>go('My plan'))
    else if(!f.archived)action(actions,'Save to my plan',()=>refresh(async()=>{
      await api('opportunities/'+f.id+'/save','POST')
      await decide(false)
    },'Saved to your plan'),true)
    const decide=ignored=>api('scout/findings/'+f.mission+'/'+f.id,'PATCH',{ignored})
    if(f.unread)action(actions,'Mark read',async()=>{await decide(false);go(tab)})
    action(actions,f.ignored?'Restore':'Ignore',async()=>{await decide(!f.ignored);go(tab)})
  }
  function roadmap(parent,tasks){
    add(parent,'h2','Preparation')
    if(!tasks.length)add(parent,'p','Save a programme to see your next steps.')
    for(const t of tasks){
      const row=add(parent,'div','','scTask')
      add(row,'small',t.title)
      const l=add(row,'label',t.label)
      if(t.id){
        const box=document.createElement('input')
        box.type='checkbox'
        box.checked=t.done
        l.prepend(box)
        box.onchange=()=>refresh(()=>api('applications/'+t.application+'/'+t.id,'PUT',{done:box.checked}))
      }
      add(row,'p',t.done?'Done':(t.mandatory?'Required':'Suggested')+' · '+t.days+' days · '+
        (t.slack<0?'Short by '+(-t.slack)+' days':t.slack+' days spare'))
      if(!t.done){
        const field=add(add(row,'label','Start by '),'input','')
        field.type='date'
        field.value=t.start
        field.onchange=()=>refresh(()=>api('roadmap/'+t.application+'/'+t.id,'PATCH',{start:field.value||null}))
      }
      link(row,t.url)
    }
  }
  function activity(parent,run){
    add(parent,'b',label(run.status)+' · '+date(run.started))
    for(const event of run.events)add(parent,'p',date(event.at)+' · '+event.message)
    if(run.brief.sources)add(parent,'p','Catalogue sources · '+(run.brief.sources.join(', ')||'None'))
  }
  async function poll(box,rid){
    if(!current()||!box.isConnected)return
    try{
      const run=await api('scout/runs/'+rid)
      if(!current())return
      box.replaceChildren()
      activity(box,run)
      if(run.status==='running')setTimeout(()=>poll(box,rid),650)
      else go('Scout')
    }catch(e){error.textContent=e.message}
  }
  try{
    profile=(await api('profile')).profile||{}
    if(!current())return
    if(tab==='Profile'){
      header('Your profile','Optional details help Scout check requirements. Changes apply on your next run.')
      const form=add(page,'form','')
      const values=formFields(form,['goal',...background,...criteria.filter(k=>k!=='kind')],{hours_per_week:5,...profile})
      form.onsubmit=e=>e.preventDefault()
      action(form,'Save profile',()=>refresh(()=>api('profile','PATCH',values()),'Profile saved'),true)
      return
    }
    const today=await api('today')
    if(!current())return
    if(!today.missions.length&&!today.tasks.length)return goalForm()
    if(tab==='Today'){
      action(header('Hello, '+data.username,today.last?'Last catalogue check · '+date(today.last.finished):
        'Run a mission to check the catalogue.'),'Open Scout',()=>go('Scout'),true)
      const layout=add(page,'div','','scLayout')
      const feed=add(layout,'div','')
      add(feed,'h2','Unread discoveries & changes')
      if(!today.updates.length){
        add(feed,'p','No unread updates.')
        if(today.last)add(feed,'p',today.last.brief.checked+' records in the last catalogue check.')
        const next=today.tasks.find(t=>!t.done)
        if(next){
          add(feed,'h3','Next step · '+next.label)
          add(feed,'p',next.excerpt||'Review the application instructions.')
          link(feed,next.url)
        }
      }
      today.updates.forEach(f=>finding(feed,f))
      roadmap(add(layout,'div',''),today.tasks)
      return
    }
    action(header('Scout','Check the shared catalogue against your goals.'),'New mission',()=>goalForm(),true)
    const [runs,results]=await Promise.all([api('scout/runs'),api('scout/findings')])
    if(!current())return
    for(const m of today.missions){
      const layout=add(page,'div','','scLayout')
      const main=add(layout,'div','')
      add(main,'h2',m.title)
      if(m.goal!==m.title)add(main,'p',m.goal)
      add(main,'p',m.discoveries+' discoveries · '+m.unread+' unread')
      const buttons=add(main,'div','','scActions')
      const side=add(layout,'div','','scLog')
      add(side,'h3',m.active?'Active':'Paused')
      add(side,'p','Last check · '+date(m.last_at))
      if(m.active)add(side,'p','Next target · '+date(m.next_at)+' (requires scheduler)')
      const log=add(side,'div','')
      const history=runs.filter(r=>r.mission===m.id)
      if(history[0]?.status==='running')poll(log,history[0].id)
      else if(m.active)action(buttons,'Run Scout',async()=>{
        const r=await api('scout/missions/'+m.id+'/run','POST')
        await poll(log,r.id)
      },true)
      for(const r of history){
        const entry=add(side,'details','')
        add(entry,'summary',label(r.status)+' · '+date(r.started))
        activity(entry,r)
      }
      const path='scout/missions/'+m.id
      action(buttons,m.active?'Pause':'Resume',async()=>{
        await api(path+(m.active?'/pause':'/resume'),'POST');go(tab)
      })
      action(buttons,'Edit',()=>goalForm(m))
      action(buttons,'Delete',async()=>{
        if(confirm('Delete mission and history? Saved applications will stay.')){
          await api(path,'DELETE');go(tab)
        }
      })
      const list=results.filter(f=>f.mission===m.id).sort((a,b)=>b.why.length-a.why.length||a.deadline.localeCompare(b.deadline))
      if(!list.length)add(main,'p',m.last_at?'No matches. Try relaxing a required filter.':'No checks yet.')
      list.filter(f=>!f.ignored).forEach(f=>finding(main,f))
      if(list.some(f=>f.ignored)){
        const hidden=add(main,'details','')
        add(hidden,'summary','Ignored')
        list.filter(f=>f.ignored).forEach(f=>finding(hidden,f))
      }
    }
  }catch(e){error.textContent=e.message}
}
