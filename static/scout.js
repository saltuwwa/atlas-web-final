let revision=0
const date=value=>value ? new Date(value).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short'}) : '—'
const criteria=['preferred_countries','institutions','interests','kind','period','funding_preference']
const lists=['reminders','excluded_countries','preferred_countries','institutions','interests','documents']
const numbers=['prep_days','daily_limit','study_year','age','gpa','gpa_scale','ielts_score','toefl_score','hours_per_week']
const settings=['style','frequency','language','daily_limit','briefing_time','timezone','reminders','instructions','prep_days']
const background=['achievements','links','languages','certificates','career','excluded_countries',
  'travel_budget','visa','format','availability','max_duration','university','field','degree_level','study_year','graduation','nationality','residence','age',
  'gpa','gpa_scale','english_level','ielts_score','toefl_score','hours_per_week','research','publications',
  'experience','documents','long_term_goal']
const labels={preferred_countries:'Countries',institutions:'Target universities',kind:'Programme type',
  field:'Major',nationality:'Citizenship',degree_level:'Current degree',graduation:'Expected graduation',
  ielts_score:'IELTS',toefl_score:'TOEFL',gpa:'GPA',gpa_scale:'GPA scale',documents:'Existing documents',
  period:'Target period',hours_per_week:'Preparation hours / week'}
function mode(value=''){
  return value.startsWith('offline')?'Read with local rules · Bedrock not used ('+(value.split(': ')[1]||'disabled')+')':value==='bedrock'?'Read by Amazon Bedrock':value
}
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
      const options={style:['focused','balanced','ambitious'],frequency:['daily','weekly','manual'],
        language:['English','Russian','Kazakh']}
      const el=add(l,options[key]?'select':['achievements','instructions','goal'].includes(key)?'textarea':'input','')
      for(const opt of options[key]||[])el.add(new Option(label(opt),opt))
      if(key==='briefing_time')el.type='time'
      el.name=key
      el.value=Array.isArray(values[key])?values[key].join(', '):values[key]??''
      if(lists.includes(key))el.placeholder='Separate with commas'
      if(numbers.includes(key)){el.type='number';el.step='any'}
      if(key==='graduation')el.type='date'
      return el
    })
    return ()=>Object.fromEntries(inputs.map(({name:k,value:v})=>[k,k==='reminders'?v.split(',').filter(Boolean).map(Number):lists.includes(k)
      ?v.split(',').map(s=>s.trim()).filter(Boolean):numbers.includes(k)?(v?Number(v):null)
      :k==='graduation'&&!v?null:v.trim()]))
  }
  let profile,first=false
  function ask(parent){
    const form=add(parent,'form','','scAsk')
    const input=add(form,'input','')
    input.placeholder='What should I do this week?'
    input.setAttribute('aria-label','Ask Atlas')
    input.maxLength=2000
    const answer=add(parent,'div','','scAnswer')
    const send=action(form,'Ask Atlas',async()=>{
      const r=await api('scout/ask','POST',{goal:input.value})
      answer.replaceChildren()
      add(answer,'small',mode(r.mode))
      add(answer,'p',r.text)
      for(const f of r.links){
        const row=add(answer,'p',f.title+' · '+date(f.checked)+' · ')
        link(row,f.url)
      }
      if(r.proposal)action(answer,'Confirm update',()=>refresh(()=>api('profile','PATCH',r.proposal),'Profile updated'),true)
      if(r.mission)action(answer,'Review goal',()=>goalForm(null,r.mission))
    },true)
    form.onsubmit=e=>{e.preventDefault();send.click()}
  }
  function welcome(){
    page.replaceChildren()
    const box=add(page,'div','','scGoal')
    const hello=add(box,'h1','Hey, I’m Atlas. ')
    const cat=add(hello,'img','','scWave')
    Object.assign(cat,{src:'/photos/atlas-cat.webp',alt:'',width:96,height:96})
    add(box,'p','Tell me where you want to go. I’ll look for opportunities, track deadlines and help you prepare.')
    action(box,'Let’s begin',()=>goalForm(),true)
    action(box,'Explore first',()=>go('Discover'))
  }
  async function onboarding(step,p,parsed){
    page.replaceChildren()
    window.scrollTo(0,0)
    const groups=[
      ['Where are you studying?','I’ll check academic restrictions against these details.',
        ['university','field','degree_level','study_year','graduation','nationality','residence','gpa','gpa_scale','languages','ielts_score','toefl_score']],
      ['What have you done that you’re proud of?','Include projects, research, competitions or work. Paste selected CV lines only. No contact details needed.',
        ['achievements','links','career']],
      ['What needs to fit your life?','I’ll use your time budget to suggest when to start. Excluded countries stay out of new recommendations.',
        ['funding_preference','excluded_countries','travel_budget','visa','format','availability','max_duration','hours_per_week','documents']],
      ['How should I work for you?','Weekly checks target Monday. Manual mode stops scheduled checks. Saving profile changes still updates matches.',
        ['style','frequency','language','daily_limit','briefing_time','timezone','reminders','instructions']]
    ]
    if(!parsed)parsed=await api('scout/interpret-goal','POST',{goal:p.goal})
    if(!current())return
    if(step>=groups.length){
      const c={...parsed.criteria}
      for(const k of criteria)if(k in p)c[k]=p[k]
      return review(p.goal,{...parsed,criteria:c,profile:p},null,true)
    }
    const [title,why,keys]=groups[step]
    const box=add(page,'div','','scStep')
    add(box,'small','Your profile   /   '+(step+1)+' of 4')
    add(box,'h1',title)
    add(box,'p',why)
    const form=add(box,'form','')
    form.onsubmit=e=>e.preventDefault()
    const values=formFields(form,keys.filter(k=>step!==0||!p[k]),p)
    const foot=add(box,'div','','scActions')
    async function next(save){
      const profile=save?{...p,...values()}:p
      await api('profile/draft','PUT',{step:step+1,profile})
      if(current())onboarding(step+1,profile,parsed)
    }
    action(foot,step===3?'Review my profile':'Continue',()=>next(true),true)
    action(foot,'Skip',()=>next(false))
    action(foot,'Back',()=>step?onboarding(step-1,p,parsed):goalForm(null,p.goal))
  }

  function review(goal,parsed,mission,setup=false){
    page.replaceChildren()
    header('Check your mission',mode(parsed.mode)+' · Edit anything Atlas missed before saving.')
    if(setup){
      const info=parsed.profile
      add(page,'p',[info.field,info.university,info.long_term_goal].filter(Boolean).join(' · '))
      add(page,'p',goal)
      add(page,'p',label(info.frequency)+' · '+info.briefing_time+' '+info.timezone+' · '+info.style)
    }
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
    if(setup){
      const section=add(form,'details','')
      section.open=false
      add(section,'summary','Edit my profile')
      const known=Object.fromEntries(Object.entries(profile).filter(([,v])=>v!=null&&v!==''&&v.length!==0))
      personal=formFields(section,[...background,...settings],{...parsed.profile,...known})
    }
    const foot=add(form,'div','','scActions')
    action(foot,setup?'Start working for me':mission?'Save changes':'Create mission',async()=>{
      const c=values()
      c.strict=checks.filter(b=>b.checked).map(b=>b.value)
      c.tools=parsed.criteria.tools
      if(c.kind!==parsed.criteria.kind)c.tools=['catalogue']
      if(c.kind==='research')c.tools=['research']
      if(c.kind==='scholarship')c.tools=['scholarships']
      if(setup){
        const {kind,tools,strict,...prefs}=c
        const run=await api('scout/onboard','POST',{profile:{...prefs,...personal(),goal},
            mission:{goal,title:name.value,criteria:c}})
        page.replaceChildren()
        header('First check','Reading your saved research activity')
        return poll(add(page,'div',''),run.id)
      }
      await api('scout/missions'+(mission?'/'+mission.id:''),mission?'PATCH':'POST',
        {goal,title:name.value,criteria:c})
      if(current())go('Atlas')
    },true)
    action(foot,'Back',()=>goalForm(mission,goal))
    form.onsubmit=e=>e.preventDefault()
    window.scrollTo(0,0)
  }
  function goalForm(mission,initial){
    page.replaceChildren()
    const section=add(page,'div','','scGoal')
    add(section,'h1','What would you love to achieve in the next few years?')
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
      if(!current())return
      if(first){
        const p={...parsed.profile,...parsed.criteria,...profile,goal}
        for(const k of ['kind','strict','tools'])delete p[k]
        return onboarding(0,p,parsed)
      }
      review(goal,parsed,mission)
    },true)
    action(foot,mission?'Edit criteria':'Explore programmes',()=>mission?
      review(mission.goal,{criteria:mission.criteria,mode:'Saved criteria'},mission):go('Discover'))
    add(section,'small','You decide what to save. Atlas never submits applications.')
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
    for(const text of [...f.eligibility.excluded,...f.eligibility.missing,...f.eligibility.matched])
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
      if(t.excerpt){
        const proof=add(row,'details','')
        add(proof,'summary','Instructions · due '+t.deadline)
        add(proof,'p',t.excerpt)
      }
      if(!t.id)action(row,'Dismiss suggestion',()=>refresh(()=>api('roadmap/'+t.application+'/dismiss','POST')))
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
    const steps={LOAD_CONTEXT:'Context',REVIEW_GOALS:'Goals',IDENTIFY_INFORMATION_GAPS:'Gaps',PLAN_ACTIONS:'Plan',SELECT_TOOLS:'Tools',EXECUTE_TOOLS:'Run',VERIFY_RESULTS:'Verify',UPDATE_MEMORY:'Memory',UPDATE_RECOMMENDATIONS:'Recommendations',GENERATE_BRIEF:'Brief',SCHEDULE_NEXT_RUN:'Schedule'}
    const list=add(parent,'ol','','scSteps')
    for(const event of run.events){
      const item=add(list,'li','')
      add(item,'small',[steps[event.operation]||label(event.operation||''),date(event.at)].filter(Boolean).join(' · '))
      add(item,'span',event.message)
    }
    if(run.brief.planner)add(parent,'p','Planner · '+run.brief.planner)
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
      else go('Atlas')
    }catch(e){error.textContent=e.message}
  }
  try{
    const saved=await api('profile')
    profile=saved.profile||{}
    if(!current())return
    if(tab==='Preparation'){
      action(header('Preparation timeline','Parallel tasks · Edit start dates or clear to restore suggestions.'),'My plan',()=>go('My plan'))
      return roadmap(page,await api('roadmap'))
    }
    if(tab==='Profile'){
      header('Your profile','Optional details help Atlas check requirements. Changes apply on your next run.')
      const form=add(page,'form','')
      const values=formFields(form,['goal',...settings,...background,...criteria.filter(k=>k!=='kind')],{hours_per_week:5,prep_days:7,timezone:'Asia/Almaty',briefing_time:'08:00',frequency:'daily',language:'English',style:'balanced',daily_limit:5,...profile})
      form.onsubmit=e=>e.preventDefault()
      action(form,'Save profile',()=>refresh(()=>api('profile','PATCH',values()),'Profile saved'),true)
      const memory=add(page,'details','','scMemory')
      add(memory,'summary','What Atlas remembers')
      add(memory,'p','Remove a field to reset its profile value. Manage mission text and run history separately in Atlas.')
      for(const [key,meta] of Object.entries(saved.memory||{})){
        const row=add(memory,'div','','scActions')
        add(row,'b',label(key)+' · '+profile[key])
        add(row,'small',meta.source+' · '+date(meta.updated))
        action(row,'Forget',()=>refresh(()=>api('profile/memory/'+key,'DELETE'),'Memory removed'))
      }
      return
    }
    const today=await api('today')
    if(!current())return
    if(!today.missions.length){
      first=!profile.goal
      if(first&&saved.draft)return onboarding(saved.draft.step,saved.draft.profile)
      return first?welcome():goalForm()
    }
    if(tab==='Today'){
      action(header(({Russian:'Привет, ',Kazakh:'Сәлем, ',English:'Hello, '}[profile.language]||'Hello, ')+data.username,today.last?'Last catalogue check · '+date(today.last.finished):
        'Run a mission to check the catalogue.'),'Open Atlas',()=>go('Atlas'),true)
      ask(page)
      const layout=add(page,'div','','scLayout')
      const feed=add(layout,'div','')
      add(feed,'h2',today.unread?(today.unread-today.changed)+' new · '+today.changed+' changed':'Your next steps')
      if(today.last?.status==='partial')add(feed,'p','Partial check. Verify dates on the official pages.')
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
      const side=add(layout,'div','')
      roadmap(side,today.tasks.filter(t=>!t.done).slice(0,3))
      action(side,'All tasks',()=>go('Preparation'))
      add(side,'h2','Upcoming deadlines')
      for(const d of today.deadlines.slice(0,5))add(side,'p',(d.reminder?'Reminder · ':'')+d.deadline+' · '+d.title)
      if(!today.deadlines.length)add(side,'p','No upcoming deadlines.')
      return
    }
    action(header('Atlas','Check the shared catalogue against your goals.'),'New mission',()=>goalForm(),true)
    ask(page)
    action(page,'Agent settings',()=>go('Profile'))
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
      if(m.active&&m.next_at)add(side,'p','Next target · '+date(m.next_at)+' (requires scheduler)')
      const log=add(side,'div','')
      const history=runs.filter(r=>r.mission===m.id)
      if(history[0]?.status==='running')poll(log,history[0].id)
      else if(m.active)action(buttons,'Run Atlas',async()=>{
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
