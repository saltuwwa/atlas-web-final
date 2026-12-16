let revision=0
const rtf=new Intl.RelativeTimeFormat('en',{numeric:'auto'})
const date=value=>value?new Date(value).toLocaleString('en-GB',{dateStyle:'medium',timeStyle:'short'}):'Not yet'
const day=value=>new Date(value+'T00:00:00').toLocaleDateString('en-GB',{day:'numeric',month:'short',year:'numeric'})
function ago(value){
  if(!value)return 'not yet'
  const s=(new Date(value)-Date.now())/1000,a=Math.abs(s)
  for(const [unit,size] of [['day',86400],['hour',3600],['minute',60]])
    if(a>=size)return rtf.format(Math.round(s/size),unit)
  return s<0?'just now':'in a moment'
}
function left(deadline){
  const n=Math.round((new Date(deadline+'T00:00:00')-new Date().setHours(0,0,0,0))/86400000)
  return n<0?'Closed':n===0?'Due today':n===1?'Due tomorrow':n+' days left'
}
const criteria=['preferred_countries','institutions','interests','kind','period','funding_preference']
const lists=['reminders','excluded_countries','preferred_countries','institutions','interests','documents']
const numbers=['prep_days','daily_limit','study_year','age','gpa','gpa_scale','ielts_score','toefl_score','hours_per_week']
const groups=[
  ['About you','Atlas checks citizenship and study level against each programme.',
    ['goal','university','field','degree_level','study_year','graduation','nationality','residence','age']],
  ['Qualifications','Scores are compared with official minimums. Leave blank if you have not taken a test.',
    ['gpa','gpa_scale','english_level','ielts_score','toefl_score','languages','certificates','documents']],
  ['Experience','Used to explain why a programme fits you. Never shared.',
    ['achievements','research','publications','experience','links','career']],
  ['What you are looking for','These shape every new search.',
    ['long_term_goal','preferred_countries','institutions','interests','period','funding_preference']],
  ['Constraints','Excluded countries never appear in new recommendations.',
    ['excluded_countries','travel_budget','visa','format','availability','max_duration','hours_per_week']],
  ['How Atlas works for you','Daily or weekly checks run on their own. Manual means only when you ask.',
    ['style','frequency','language','daily_limit','briefing_time','timezone','reminders','prep_days','instructions']]
]
const settings=groups[5][2]
const background=groups.slice(0,5).flatMap(g=>g[2]).filter(k=>k!=='goal')
const labels={preferred_countries:'Countries',institutions:'Target universities',kind:'Programme type',
  field:'Major',nationality:'Citizenship',degree_level:'Current degree',graduation:'Expected graduation',
  ielts_score:'IELTS',toefl_score:'TOEFL',gpa:'GPA',gpa_scale:'GPA scale',documents:'Documents you already have',
  period:'When',hours_per_week:'Hours per week for preparation',funding_preference:'Funding',long_term_goal:'Long-term goal',
  daily_limit:'Updates per day',briefing_time:'Morning brief at',prep_days:'Default preparation days',
  reminders:'Remind me (days before)',instructions:'Personal instructions',style:'Research style',frequency:'How often to check',
  links:'GitHub, portfolio or LinkedIn',achievements:'What you are proud of',goal:'Your goal',max_duration:'Longest programme',
  english_level:'English level',study_year:'Year of study',format:'Remote or on-site'}
const hints={degree_level:'bachelor, master or phd',reminders:'30, 14, 7, 3, 1',documents:'CV, transcript',
  preferred_countries:'Japan, Switzerland',institutions:'ETH Zurich, MIT',interests:'machine learning, robotics',
  excluded_countries:'Separate with commas',period:'summer 2027',funding_preference:'fully funded',gpa_scale:'4 or 100'}
const status={open:'Applications open',upcoming:'Opens soon',unconfirmed:'Dates to confirm',closed:'Closed',expired:'Deadline passed'}
const verdict={meets_known_requirements:'You meet the known requirements',needs_verification:'A few conditions to check',
  missing_qualifications:'Missing a requirement',not_eligible:'Not eligible'}
const stages={LOAD_CONTEXT:'Context',REVIEW_GOALS:'Goals',IDENTIFY_INFORMATION_GAPS:'Gaps',PLAN_ACTIONS:'Plan',
  SELECT_TOOLS:'Tools',EXECUTE_TOOLS:'Search',VERIFY_RESULTS:'Verify',UPDATE_MEMORY:'Memory',
  UPDATE_RECOMMENDATIONS:'Recommendations',GENERATE_BRIEF:'Brief',SCHEDULE_NEXT_RUN:'Schedule',finish:'Done'}
function mode(value=''){
  return value.startsWith('offline')?'Understood with local rules (Bedrock off)':value==='bedrock'?'Understood by Amazon Bedrock':value
}
function label(key){
  return labels[key]||key.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
}
const chip=text=>text.replace(/^(Country|Institution|Field|Funding|Type|Period): /,'')

export async function workspace({api,add,tab,data,go,refresh}){
  const id=++revision,root=document.querySelector('#workspace')
  root.replaceChildren()
  const error=add(root,'p','','scError')
  error.role='alert'
  const page=add(root,'div','','scPage')
  const current=()=>revision===id&&!root.hidden
  const skeleton=add(page,'div','','scSkeleton')
  for(let i=0;i<4;i++)add(skeleton,'span','')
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
  function link(parent,url,text='Official page ↗'){
    const el=add(parent,'a',text)
    el.href=url
    el.target='_blank'
    el.rel='noopener noreferrer'
    return el
  }
  function header(title,sub,parent=page){
    const head=add(parent,'div','','scHead')
    const text=add(head,'div','')
    add(text,'h1',title)
    if(sub)add(text,'p',sub)
    return head
  }
  function formFields(parent,keys,values){
    const group=add(parent,'div','','scFields')
    const inputs=keys.map(key=>{
      const l=add(group,'label','')
      add(l,'span',label(key))
      const options={style:['focused','balanced','ambitious'],frequency:['daily','weekly','manual'],
        language:['English','Russian','Kazakh']}
      const long=['achievements','instructions','goal','experience','research'].includes(key)
      const el=add(l,options[key]?'select':long?'textarea':'input','')
      for(const opt of options[key]||[])el.add(new Option(label(opt),opt))
      if(key==='briefing_time')el.type='time'
      el.name=key
      el.value=Array.isArray(values[key])?values[key].join(', '):values[key]??''
      if(hints[key])el.placeholder=hints[key]
      if(numbers.includes(key)){el.type='number';el.step='any';el.inputMode='decimal'}
      if(key==='graduation')el.type='date'
      if(long)l.classList.add('wide')
      return el
    })
    return ()=>Object.fromEntries(inputs.map(({name:k,value:v})=>[k,k==='reminders'?v.split(',').filter(s=>s.trim()).map(Number):lists.includes(k)
      ?v.split(',').map(s=>s.trim()).filter(Boolean):numbers.includes(k)?(v?Number(v):null)
      :k==='graduation'&&!v?null:v.trim()]))
  }
  let profile,first=false
  function ask(parent,placeholder='Ask Atlas: what should I do this week?'){
    const form=add(parent,'form','','scAsk')
    const input=add(form,'input','')
    input.placeholder=placeholder
    input.setAttribute('aria-label','Ask Atlas')
    input.maxLength=2000
    const answer=add(parent,'div','','scAnswer')
    answer.setAttribute('aria-live','polite')
    const send=action(form,'Ask Atlas',async()=>{
      if(!input.value.trim())throw Error('Type a question first.')
      const r=await api('scout/ask','POST',{goal:input.value})
      answer.replaceChildren()
      add(answer,'p',r.text)
      for(const f of r.links){
        const row=add(answer,'p','','scSource')
        link(row,f.url,f.title+' ↗')
        add(row,'small','Checked '+date(f.checked))
      }
      const row=add(answer,'div','','scActions')
      if(r.proposal)action(row,'Confirm update',()=>refresh(()=>api('profile','PATCH',r.proposal),'Profile updated'),true)
      if(r.mission)action(row,'Review goal',()=>goalForm(null,r.mission),true)
      add(answer,'small',mode(r.mode))
    },true)
    form.onsubmit=e=>{e.preventDefault();send.click()}
  }

  function welcome(){
    page.replaceChildren()
    const box=add(page,'div','','scGoal scIntro')
    const hello=add(box,'h1','Hey, I’m Atlas ')
    const cat=add(hello,'img','','scWave')
    Object.assign(cat,{src:'/photos/atlas-cat.webp',alt:'',width:96,height:96})
    add(box,'p','Tell me where you want to go. I’ll keep looking for programmes, watch deadlines and plan your preparation, even while you’re away.')
    const row=add(box,'div','','scActions')
    action(row,'Let’s begin',()=>goalForm(),true)
    action(row,'Browse programmes',()=>go('Discover'))
    const how=add(box,'ol','','scHow')
    for(const [t,d] of [['You describe your goal','In your own words, English, Russian or Kazakh.'],
      ['Atlas keeps searching','It compares official programme pages with your profile on a schedule.'],
      ['You decide','Save what fits. Atlas never applies or emails anyone for you.']]){
      const li=add(how,'li','');add(li,'b',t);add(li,'span',d)
    }
  }
  function goalForm(mission,initial){
    page.replaceChildren()
    window.scrollTo(0,0)
    const section=add(page,'div','','scGoal')
    add(section,'h1','What would you love to achieve in the next few years?')
    add(section,'p','Mention your subject, where you want to go and when. Skip anything you haven’t decided yet.')
    const input=add(section,'textarea','')
    input.setAttribute('aria-label','Your goal')
    input.maxLength=2000
    input.placeholder='I’m a second-year Computer Science student. I want a funded summer research programme in Japan in 2027.'
    input.value=initial??mission?.goal??profile.goal??''
    const foot=add(section,'div','','scActions')
    action(foot,mission?'Review changes':'Continue',async()=>{
      const goal=input.value.trim()
      if(goal.length<3)throw Error('Describe your goal in a sentence first.')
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
    action(foot,mission?'Cancel':'Back',()=>mission?go('Atlas'):first?welcome():go('Atlas'))
    if(!mission){
      const ideas=add(section,'div','','scIdeas')
      add(ideas,'small','Examples')
      for(const text of ['Funded summer research in Switzerland in 2027',
        'A fully funded master’s scholarship in Germany',
        'Undergraduate research in Japan, computer vision'])
        add(ideas,'button',text,'chipButton').onclick=()=>{input.value=text;input.focus()}
    }
    input.focus()
  }
  async function onboarding(step,p,parsed){
    page.replaceChildren()
    window.scrollTo(0,0)
    const steps=[
      ['Where are you studying?','Atlas checks study level, citizenship and scores against each programme. Everything here is optional.',
        ['university','field','degree_level','study_year','graduation','nationality','residence','gpa','gpa_scale','ielts_score','toefl_score','languages']],
      ['What are you proud of?','Projects, research, competitions or work. Paste a few CV lines if that’s easier. No contact details needed.',
        ['achievements','links','career']],
      ['What needs to fit your life?','Atlas uses your weekly time to suggest when to start each document.',
        ['funding_preference','excluded_countries','visa','format','availability','max_duration','hours_per_week','documents']],
      ['How should Atlas work for you?','Daily checks run every morning, even when you’re offline. You can pause anytime.',
        ['style','frequency','language','daily_limit','briefing_time','timezone','reminders','instructions']]
    ]
    if(!parsed)parsed=await api('scout/interpret-goal','POST',{goal:p.goal})
    if(!current())return
    if(step>=steps.length){
      const c={...parsed.criteria}
      for(const k of criteria)if(k in p)c[k]=p[k]
      return review(p.goal,{...parsed,criteria:c,profile:p},null,true)
    }
    const [title,why,keys]=steps[step]
    const box=add(page,'div','','scStep')
    const progress=add(box,'div','','scProgress')
    progress.setAttribute('role','progressbar')
    progress.setAttribute('aria-label','Step '+(step+1)+' of 4')
    for(let i=0;i<4;i++)add(progress,'span','',i<=step?'on':'')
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
  function understood(info,c){
    const who=[info.study_year?'year '+info.study_year:'',info.field,info.degree_level].filter(Boolean).join(' ')
    const lines=[]
    lines.push(who?'You’re a '+who+' student'+(info.university?' at '+info.university:'')+'.':'You haven’t shared your studies yet, so I’ll keep requirements open.')
    const where=c.preferred_countries?.length?' in '+c.preferred_countries.join(' or '):''
    const what=(c.kind==='research'?'research programmes':c.kind==='scholarship'?'scholarships':'opportunities')+where+(c.period?' for '+c.period:'')
    lines.push('I’ll look for '+what+(c.funding_preference?', '+c.funding_preference:'')+'.')
    if(info.long_term_goal)lines.push('Longer term: '+info.long_term_goal+'.')
    return lines
  }
  function review(goal,parsed,mission,setup=false){
    page.replaceChildren()
    window.scrollTo(0,0)
    header(setup?'Here’s what I understood':'Check this goal',setup?'Correct anything I got wrong. You can change all of it later.':mode(parsed.mode))
    const layout=add(page,'div','','scReview')
    const summary=add(layout,'aside','','scSummary')
    for(const line of understood(parsed.profile||profile,parsed.criteria))add(summary,'p',line)
    add(summary,'blockquote',goal)
    if(setup)add(summary,'small',mode(parsed.mode))
    const form=add(layout,'form','')
    const nameField=add(form,'label','')
    add(nameField,'span','Name this goal')
    const name=add(nameField,'input','')
    name.maxLength=100
    const c=parsed.criteria
    name.value=mission?.title||[c.kind?label(c.kind):'Opportunities',c.preferred_countries.join(', '),c.period].filter(Boolean).join(' · ').slice(0,100)
    const values=formFields(form,criteria,parsed.criteria)
    const hard=add(form,'fieldset','')
    add(hard,'legend','Only show programmes that match exactly on')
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
      const section=add(form,'details','','scMore')
      add(section,'summary','Review my profile details')
      const known=Object.fromEntries(Object.entries(profile).filter(([,v])=>v!=null&&v!==''&&v.length!==0))
      personal=formFields(section,[...background,...settings],{...parsed.profile,...known})
    }
    const foot=add(form,'div','','scActions')
    action(foot,setup?'Start working for me':mission?'Save changes':'Add goal',async()=>{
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
        const box=add(page,'div','','scFirstRun')
        header('Atlas is on it','This is the real activity of your first search. It takes a few seconds.',box)
        return live(add(box,'div','','scLive'),run.id,()=>go('Today'))
      }
      await api('scout/missions'+(mission?'/'+mission.id:''),mission?'PATCH':'POST',
        {goal,title:name.value,criteria:c})
      if(current())go('Atlas')
    },true)
    action(foot,'Back',()=>goalForm(mission,goal))
    form.onsubmit=e=>e.preventDefault()
  }

  function steps(list,events,from=0){
    for(const event of events.slice(from)){
      const item=add(list,'li','',event.status==='failed'?'failed':'')
      add(item,'small',stages[event.operation]||label(event.operation||''))
      add(item,'span',event.message)
    }
  }
  function activity(parent,run){
    const list=add(parent,'ol','','scSteps')
    steps(list,run.events)
    if(run.brief.planner)add(parent,'p','Planner · '+run.brief.planner,'scNote')
  }
  async function live(box,rid,done){
    const list=add(box,'ol','','scSteps live')
    let shown=0
    while(current()&&box.isConnected){
      const run=await api('scout/runs/'+rid)
      steps(list,run.events,shown)
      shown=run.events.length
      if(run.status!=='running'){
        list.classList.remove('live')
        await new Promise(r=>setTimeout(r,700))
        if(current()&&box.isConnected)done(run)
        return run
      }
      await new Promise(r=>setTimeout(r,500))
    }
  }

  function finding(parent,f){
    const item=add(parent,'details','','scResult')
    const bar=add(item,'summary','')
    const meta=add(bar,'small','')
    meta.textContent=[f.country,status[f.status]||f.status,left(f.deadline)].filter(Boolean).join(' · ')
    if(f.unread&&!Object.keys(f.change).length)add(meta,'em','New')
    if(Object.keys(f.change).length)add(meta,'em','Changed')
    add(bar,'h3',f.title)
    add(bar,'p',f.institution+(f.funding?' · '+f.funding:' · Funding to confirm'))
    const tags=add(bar,'div','','scChips')
    for(const w of f.why)add(tags,'span',chip(w))
    for(const g of f.preferences)add(tags,'span','Not stated: '+g.replace(/^Check \w+: /,''),'soft')
    if(Object.keys(f.change).length){
      const box=add(item,'div','','scChange')
      add(box,'h4','What changed')
      for(const [key,d] of Object.entries(f.change)){
        const show=v=>typeof v==='string'?(status[v]||verdict[v]||v):v==null?'none':'updated'
        add(box,'p',label(key)+': '+show(d.before)+' → '+show(d.after))
      }
    }
    const body=add(item,'div','','scBody')
    add(body,'h4',verdict[f.eligibility.status]||label(f.eligibility.status))
    for(const text of [...f.eligibility.excluded,...f.eligibility.missing,...f.eligibility.matched])
      add(body,'p',text)
    if(f.eligibility.unknown.length){
      const unknown=add(body,'details','')
      add(unknown,'summary','Conditions to check yourself ('+f.eligibility.unknown.length+')')
      for(const text of f.eligibility.unknown)add(unknown,'p',text)
    }
    const proof=add(body,'details','')
    add(proof,'summary','Quotes from the official page · checked '+date(f.checked))
    for(const [key,text] of Object.entries(f.evidence)){
      if(text){add(proof,'b',label(key));add(proof,'p',text)}
    }
    const actions=add(body,'div','','scActions')
    const decide=ignored=>api('scout/findings/'+f.mission+'/'+f.id,'PATCH',{ignored})
    if(data.listings.find(o=>o.id===f.id)?.application)action(actions,'View plan',()=>go('My plan'))
    else if(!f.archived)action(actions,'Save to my plan',()=>refresh(async()=>{
      await api('opportunities/'+f.id+'/save','POST')
      await decide(false)
    },'Saved to your plan'),true)
    action(actions,f.ignored?'Show again':'Not interested',async()=>{await decide(!f.ignored);go(tab)})
    link(actions,f.url)
    item.ontoggle=()=>{if(item.open&&f.unread)decide(false).catch(()=>{})}
  }
  function task(parent,t,compact=false){
    const row=add(parent,'div','',compact?'scTask compact':'scTask')
    const l=add(row,'label','')
    if(t.id){
      const box=document.createElement('input')
      box.type='checkbox'
      box.checked=t.done
      l.append(box)
      box.onchange=()=>refresh(()=>api('applications/'+t.application+'/'+t.id,'PUT',{done:box.checked}),box.checked?'Marked done':'')
    }
    add(l,'span',t.label)
    const urgent=!t.done&&t.slack<=3
    add(row,'small',t.title)
    add(row,'p',t.done?'Done':[t.mandatory?'Required':'Suggested','start '+day(t.start),
      t.slack<0?(-t.slack)+' days behind':t.slack+' days spare'].join(' · '),urgent?'urgent':'')
    if(compact)return
    if(t.excerpt){
      const proof=add(row,'details','')
      add(proof,'summary','Official instructions')
      add(proof,'p',t.excerpt)
    }
    const tools=add(row,'div','','scActions')
    if(!t.done){
      const field=add(add(tools,'label','Start on '),'input','')
      field.type='date'
      field.value=t.start
      field.onchange=()=>refresh(()=>api('roadmap/'+t.application+'/'+t.id,'PATCH',{start:field.value||null}),'Start date saved')
    }
    if(!t.id)action(tools,'Dismiss',()=>refresh(()=>api('roadmap/'+t.application+'/dismiss','POST')))
    link(tools,t.url)
  }
  function agent(parent,today,{runnable=true}={}){
    const strip=add(parent,'section','','scAgent')
    const active=today.missions.filter(m=>m.active)
    const text=add(strip,'div','')
    const head=add(text,'p','','scAgentState')
    add(head,'span','',active.length?'on':'off')
    head.append(active.length?'Atlas is watching '+(active.length===1?'1 goal':active.length+' goals'):'Atlas is paused')
    add(text,'small',active.map(m=>m.title).join(' · ')||'Resume a goal in Atlas to restart checks.')
    const when=add(strip,'div','','scAgentWhen')
    const last=today.last
    add(when,'small','Last check '+ago(last?.finished))
    const next=active.map(m=>m.next_at).filter(Boolean).sort()[0]
    add(when,'small',next?'Next check '+ago(next):active.length?'Manual checks only':'')
    const box=add(parent,'div','','scLive')
    if(runnable&&active.length)action(strip,'Check now',async()=>{
      const r=await api('scout/missions/'+active[0].id+'/run','POST')
      box.replaceChildren()
      await live(box,r.id,()=>go(tab))
    },true)
    return strip
  }
  function greeting(){
    const h=new Date().getHours()
    const hello={Russian:['Доброе утро','Добрый день','Добрый вечер'],Kazakh:['Қайырлы таң','Қайырлы күн','Қайырлы кеш'],
      English:['Good morning','Good afternoon','Good evening']}[profile.language]||['Good morning','Good afternoon','Good evening']
    return hello[h<12?0:h<18?1:2]+', '+data.username
  }

  try{
    const saved=await api('profile')
    profile=saved.profile||{}
    if(!current())return
    skeleton.remove()
    if(tab==='Preparation'){
      action(header('Preparation','Every required document, with a suggested start date based on your weekly time. Change any date.'),'Back to My plan',()=>go('My plan'))
      const list=await api('roadmap')
      if(!list.length)add(page,'p','Save a programme to My plan and its documents appear here.','scEmpty')
      const open=list.filter(t=>!t.done),done=list.filter(t=>t.done)
      const col=add(page,'div','','scTasks')
      open.forEach(t=>task(col,t))
      if(done.length){
        const fold=add(page,'details','','scDone')
        add(fold,'summary','Done ('+done.length+')')
        done.forEach(t=>task(fold,t))
      }
      return
    }
    if(tab==='Profile'){
      header('Profile','Atlas uses this to judge eligibility and explain matches. It is private to you.')
      const memory=add(page,'section','','scMemory')
      add(memory,'h2','What Atlas remembers')
      add(memory,'p','Forget a fact and Atlas drops it from future searches and from the explanations it already wrote.')
      const facts=Object.entries(saved.memory||{}).filter(([k])=>profile[k]!=null&&profile[k]!=='')
      if(!facts.length)add(memory,'p','Nothing yet. Finish onboarding or fill in the sections below.','scEmpty')
      const grid=add(memory,'div','','scFacts')
      for(const [key,meta] of facts){
        const row=add(grid,'div','','scFact')
        add(row,'small',label(key))
        add(row,'b',Array.isArray(profile[key])?profile[key].join(', '):String(profile[key]))
        add(row,'span',meta.source+' · '+ago(meta.updated))
        action(row,'Forget',()=>refresh(()=>api('profile/memory/'+key,'DELETE'),'Atlas forgot '+label(key).toLowerCase()))
      }
      const form=add(page,'form','','scProfile')
      form.onsubmit=e=>e.preventDefault()
      const readers=[]
      const defaults={hours_per_week:5,prep_days:7,timezone:'Asia/Almaty',briefing_time:'08:00',frequency:'daily',language:'English',style:'balanced',daily_limit:5,reminders:[30,14,7,3,1]}
      for(const [title,why,keys] of groups){
        const set=add(form,'fieldset','')
        add(set,'legend',title)
        add(set,'p',why)
        readers.push(formFields(set,keys,{...defaults,...profile}))
      }
      const bar=add(form,'div','','scSave')
      action(bar,'Save profile',()=>refresh(()=>api('profile','PATCH',Object.assign({},...readers.map(r=>r()))),'Profile saved. Atlas is rechecking your goals.'),true)
      add(bar,'small','Saving starts a fresh check with the new details.')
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
      const fresh=today.unread-today.changed
      const parts=[fresh?fresh+(fresh===1?' new match':' new matches'):'',today.changed?today.changed+' changed':'']
      const soon=today.deadlines[0]
      header(greeting(),(parts.filter(Boolean).join(' and ')||'Nothing new since your last visit')+
        (soon?'. Next deadline '+left(soon.deadline).toLowerCase()+'.':'.'))
      agent(page,today)
      const layout=add(page,'div','','scLayout')
      const feed=add(layout,'div','')
      add(feed,'h2','For you')
      if(today.last?.status==='partial')add(feed,'p','Some sources could not be read in the last check. Confirm dates on the official pages.','scNote')
      if(!today.updates.length){
        const empty=add(feed,'div','','scEmpty')
        add(empty,'p','You’re up to date. Atlas will add new matches here after its next check.')
        action(empty,'See all matches',()=>go('Atlas'))
      }
      today.updates.forEach(f=>finding(feed,f))
      ask(feed)
      const side=add(layout,'div','','scSide')
      add(side,'h2','Next up')
      const open=today.tasks.filter(t=>!t.done)
      if(!open.length)add(side,'p','Save a programme and Atlas plans your documents.','scEmpty')
      open.slice(0,3).forEach(t=>task(side,t,true))
      if(today.tasks.length)action(side,'All tasks',()=>go('Preparation'))
      add(side,'h2','Deadlines')
      const dl=add(side,'ul','','scDeadlines')
      for(const d of today.deadlines.slice(0,5)){
        const li=add(dl,'li','',d.days<=7?'urgent':'')
        add(li,'span',d.title)
        add(li,'b',left(d.deadline))
      }
      if(!today.deadlines.length)add(side,'p','No saved deadlines yet.','scEmpty')
      return
    }
    header('Atlas','Your agent. It checks official programme pages against your goals on a schedule and records everything it does.')
    agent(page,today)
    ask(page,'Ask Atlas: why did you recommend this, what if I get IELTS 7.5…')
    const [runs,results]=await Promise.all([api('scout/runs'),api('scout/findings')])
    if(!current())return
    for(const m of today.missions){
      const layout=add(page,'div','','scLayout scGoalBlock')
      const main=add(layout,'div','')
      const top=add(main,'div','','scGoalHead')
      const t=add(top,'div','')
      add(t,'small',m.active?'Active goal':'Paused')
      add(t,'h2',m.title)
      if(m.goal!==m.title)add(t,'p',m.goal)
      const chips=add(t,'div','','scChips')
      const c=m.criteria
      for(const v of [...c.preferred_countries,...c.institutions,...c.interests,c.period,c.funding_preference,c.kind].filter(Boolean))
        add(chips,'span',v,c.strict.length?'':'')
      const buttons=add(main,'div','','scActions')
      const path='scout/missions/'+m.id
      action(buttons,'Edit goal',()=>goalForm(m))
      action(buttons,m.active?'Pause':'Resume',async()=>{
        await api(path+(m.active?'/pause':'/resume'),'POST');go(tab)
      })
      action(buttons,'Delete',async()=>{
        if(confirm('Delete this goal and its history? Saved applications stay in My plan.')){
          await api(path,'DELETE');go(tab)
        }
      })
      const list=results.filter(f=>f.mission===m.id).sort((a,b)=>b.why.length-a.why.length||a.deadline.localeCompare(b.deadline))
      const shown=list.filter(f=>!f.ignored)
      add(main,'h3',shown.length?shown.length+(shown.length===1?' match':' matches'):'Matches')
      if(!list.length)add(main,'p',m.last_at?'No matches yet. Unticking an exact-match rule usually helps.':'Atlas hasn’t checked this goal yet.','scEmpty')
      shown.forEach(f=>finding(main,f))
      if(list.some(f=>f.ignored)){
        const hidden=add(main,'details','','scDone')
        add(hidden,'summary','Not interested ('+list.filter(f=>f.ignored).length+')')
        list.filter(f=>f.ignored).forEach(f=>finding(hidden,f))
      }
      const side=add(layout,'div','','scLog')
      add(side,'h3','Activity')
      add(side,'p',m.active?(m.next_at?'Next check '+ago(m.next_at):'Checks only when you ask'):'Paused. No checks run.','scNote')
      const history=runs.filter(r=>r.mission===m.id)
      if(history[0]?.status==='running')live(add(side,'div','','scLive'),history[0].id,()=>go(tab))
      if(!history.length)add(side,'p','No runs yet.','scEmpty')
      for(const r of history.slice(0,8)){
        const entry=add(side,'details','')
        add(entry,'summary',({completed:'Completed',partial:'Partly completed',failed:'Failed',cancelled:'Cancelled',running:'Running'}[r.status]||r.status)+' · '+date(r.started))
        activity(entry,r)
      }
    }
    action(add(page,'div','','scActions'),'Add another goal',()=>goalForm())
  }catch(e){skeleton.remove();error.textContent=e.message}
}
