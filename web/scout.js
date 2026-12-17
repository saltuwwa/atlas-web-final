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
const stages={LOAD_CONTEXT:'Reading your profile',REVIEW_GOALS:'Understanding your goal',IDENTIFY_INFORMATION_GAPS:'Noting what I don’t know yet',
  PLAN_ACTIONS:'Planning the search',SELECT_TOOLS:'Choosing sources',EXECUTE_TOOLS:'Searching official pages',VERIFY_RESULTS:'Checking the evidence',
  UPDATE_MEMORY:'Updating memory',UPDATE_RECOMMENDATIONS:'Ranking matches',GENERATE_BRIEF:'Writing your brief',SCHEDULE_NEXT_RUN:'Scheduling the next check',finish:'Done'}
function mode(value=''){
  if(value.startsWith('offline'))return 'Understood with local rules (AI off)'
  return {bedrock:'Understood by Amazon Bedrock',gateway:'Understood by AI (Vercel AI Gateway)'}[value.replace(' cache','')]||value
}
function label(key){
  return labels[key]||key.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase())
}
const chip=text=>text.replace(/^(Country|Institution|Field|Funding|Type|Period): /,'')

export async function workspace({api,add,tab,data,cover,go,refresh}){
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
        language:['English','Russian','Kazakh'],degree_level:['','bachelor','master','phd']}
      const long=['achievements','instructions','goal','experience','research'].includes(key)
      const el=add(l,options[key]?'select':long?'textarea':'input','')
      for(const opt of options[key]||[])el.add(new Option(opt==='phd'?'PhD':opt?label(opt):'Choose…',opt))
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
  const questions=['What should I do this week?','Am I eligible?','Why this match?','What if I get IELTS 7.5?']
  function todo(parent,list){
    const ol=add(parent,'ol','','scSteps2')
    for(const st of list){
      const li=add(ol,'li','',st.urgent?'urgent':'')
      const body=add(li,'div','')
      add(body,'b',st.text)
      if(st.detail)add(body,'small',st.detail)
      const act=add(li,'div','','scStepAct')
      if(st.kind==='save')action(act,'Save',()=>refresh(async()=>{
        await api('opportunities/'+st.opportunity+'/save','POST')
        await api('scout/findings/'+st.mission+'/'+st.opportunity,'PATCH',{ignored:false})
      },'Saved to your plan'),true)
      if(st.kind==='task')action(act,'Open',()=>go('Preparation'),true)
      if(st.kind==='deadline')action(act,'Open plan',()=>go('My plan'),true)
      if(st.kind==='goal')action(act,'Add a goal',()=>goalForm(),true)
      if(st.kind==='profile'){
        const form=add(li,'form','','scInline')
        form.onsubmit=e=>e.preventDefault()
        const read=formFields(form,st.fields,{})
        action(form,'Save',()=>refresh(()=>api('profile','PATCH',read()),'Thanks. Rechecking your matches.'),true)
      }
      if(st.url&&st.kind!=='profile')link(act,st.url,'Official page ↗').className='scQuiet'
    }
    return ol
  }
  function ask(parent,placeholder='Ask Atlas anything'){
    const form=add(parent,'form','','scAsk')
    const input=add(form,'input','')
    input.placeholder=placeholder
    input.setAttribute('aria-label','Ask Atlas')
    input.maxLength=2000
    const answer=add(parent,'div','','scAnswer')
    answer.setAttribute('aria-live','polite')
    const send=action(form,'Ask',async()=>{
      if(!input.value.trim())throw Error('Type a question first.')
      send.textContent='Thinking…'
      try{
        const r=await api('scout/ask','POST',{goal:input.value})
        answer.replaceChildren()
        const who=add(answer,'div','','scWho')
        Object.assign(add(who,'img',''),{src:'/photos/atlas-cat.webp',alt:'',width:28,height:28})
        add(who,'p',r.text)
        if(r.steps?.length)todo(answer,r.steps)
        for(const f of r.links||[]){
          const row=add(answer,'p','','scSource')
          link(row,f.url,f.title+' ↗')
          add(row,'small','Checked '+date(f.checked))
        }
        const row=add(answer,'div','','scActions')
        if(r.proposal)action(row,'Confirm update',()=>refresh(()=>api('profile','PATCH',r.proposal),'Profile updated'),true)
        if(r.mission)action(row,'Review goal',()=>goalForm(null,r.mission),true)
        if(!row.children.length)row.remove()
        if(r.mode&&!/^(Local rules|offline)/.test(r.mode))add(answer,'small',mode(r.mode),'scMode')
      }finally{send.textContent='Ask'}
    },true)
    form.onsubmit=e=>{e.preventDefault();send.click()}
    const ideas=add(parent,'div','','scIdeas scQuestions')
    for(const q of questions)add(ideas,'button',q,'chipButton').onclick=()=>{input.value=q;send.click()}
  }

  function lastName(name){return name.split(' ').filter(w=>!/^[A-Z]\.?$/.test(w)).pop()||name}
  function draft(person,paper,topic,programme){
    const p=profile,year=p.study_year?p.study_year+(['st','nd','rd'][p.study_year-1]||'th')+'-year ':''
    const level={bachelor:'bachelor’s',master:'master’s',phd:'PhD'}[p.degree_level]||'[bachelor’s/master’s]'
    const lines=[
      'Subject: Prospective research student interested in '+topic,
      '',
      'Dear Professor '+lastName(person.name)+',',
      '',
      'My name is '+(data.name||'[your name]')+', and I am a '+year+level+' student in '+(p.field||'[your major]')+' at '+(p.university||'[your university]')+'.'+
        (paper?' I recently read your paper “'+paper.title+'”'+(paper.year?' ('+paper.year+')':'')+', and [one sentence, in your own words, on what you found interesting and why].':''),
      '',
      'I am very interested in '+topic+(programme?' and I am applying to '+programme:'')+'. Would there be a possibility to work in your group'+(p.period?' in '+p.period:'')+'?',
    ]
    const background=[p.research,p.achievements].filter(Boolean).join(' ')
    if(background)lines.push('','A little about me: '+background)
    lines.push('','I have attached my CV and transcript. Thank you very much for your time.','','Best regards,',data.name||'[your name]')
    return lines.join('\n')
  }
  async function professors(){
    const pre=JSON.parse(sessionStorage.getItem('atlas.prof')||'null')
    sessionStorage.removeItem('atlas.prof')
    header('Professors','People at your target universities who actively publish on what you want to do. Real recent papers, so your first email can be specific.')
    const form=add(page,'form','','scProfSearch')
    const uni=add(add(form,'label','University'),'input','')
    const topic=add(add(form,'label','Research topic'),'input','')
    uni.placeholder='ETH Zurich';topic.placeholder='computer vision'
    uni.value=pre?.institution||profile.institutions?.[0]||''
    topic.value=(profile.interests||[])[0]||profile.field||''
    const find=action(form,'Find professors',()=>run(),true)
    form.onsubmit=e=>{e.preventDefault();find.click()}
    const ideas=add(page,'div','','scIdeas scQuestions')
    const results=add(page,'div','','scProfs')
    const unis=[...new Set([...(profile.institutions||[]),...(await api('scout/findings').catch(()=>[])).map(f=>f.institution)].filter(Boolean))].slice(0,6)
    if(!current())return
    for(const u of unis)add(ideas,'button',u,'chipButton').onclick=()=>{uni.value=u;find.click()}
    async function run(){
      if(!uni.value.trim()||!topic.value.trim())throw Error('Add a university and a topic.')
      results.replaceChildren()
      const wait=add(results,'p','Reading recent papers at '+uni.value.trim()+'…','scWaiting')
      const r=await api('scout/professors?'+new URLSearchParams({institution:uni.value.trim(),topic:topic.value.trim()}))
      if(!current())return
      wait.remove()
      const head=add(results,'p','','scProfHead')
      head.textContent=r.people.length?r.people.length+' researchers at '+r.institution+' published on “'+r.topic+'” since '+r.since.slice(0,4)+'. Most active first.'
        :'No senior researchers at '+r.institution+' published on “'+r.topic+'” recently. Try a broader topic.'
      for(const person of r.people){
        const card=add(results,'div','','scProf')
        const top=add(card,'div','','scProfTop')
        const who=add(top,'div','')
        add(who,'h3',person.name)
        add(who,'small',person.matched+(person.matched===1?' paper':' papers')+' on this topic · h-index '+person.h_index)
        const links=add(top,'div','','scProfLinks')
        link(links,person.profile,'Publications ↗')
        if(person.orcid)link(links,person.orcid,'ORCID ↗')
        if(person.topics.length){const tags=add(card,'div','','scChips');for(const t of person.topics)add(tags,'span',t)}
        if(person.papers.length){
          add(card,'h4','Recent on '+r.topic)
          const ul=add(card,'ul','','scPapers')
          for(const paper of person.papers){const li=add(ul,'li','');link(li,paper.url,paper.title);if(paper.year)add(li,'small',' '+paper.year)}
        }
        const row=add(card,'div','','scActions')
        const box=add(card,'div','','scDraft')
        action(row,'Write a first email',()=>{
          box.replaceChildren()
          const text=add(box,'textarea','')
          text.value=draft(person,person.papers[0],r.topic,pre?.programme)
          text.rows=14
          text.setAttribute('aria-label','Email draft to '+person.name)
          const bar=add(box,'div','','scActions')
          const copy=action(bar,'Copy',async()=>{await navigator.clipboard.writeText(text.value);copy.textContent='Copied'},true)
          link(bar,'https://www.google.com/search?q='+encodeURIComponent(person.name+' '+r.institution+' email'),'Find their email ↗')
          add(box,'small','Atlas never emails anyone for you. Replace the [brackets] with your own words: professors notice a specific sentence.','scFine')
          text.focus()
        },true)
      }
    }
    if(uni.value&&topic.value)find.click()
  }

  const examples=['Funded summer research in Switzerland in 2027','A fully funded master’s in Germany','Undergraduate research in Japan, computer vision']
  function welcome(initial=''){
    page.replaceChildren()
    window.scrollTo(0,0)
    const box=add(page,'form','','scStart')
    box.onsubmit=e=>e.preventDefault()
    const hello=add(box,'h1','Hey, I’m Atlas ')
    const cat=add(hello,'img','','scWave')
    Object.assign(cat,{src:'/photos/atlas-cat.webp',alt:'',width:96,height:96})
    add(box,'p','What are you looking for? Say it like you would to a friend.')
    const input=add(box,'textarea','')
    input.setAttribute('aria-label','What are you looking for?')
    input.maxLength=2000
    input.rows=2
    input.placeholder='Funded summer research in Japan in 2027'
    input.value=initial
    const ideas=add(box,'div','','scIdeas')
    for(const text of examples)add(ideas,'button',text,'chipButton').onclick=()=>{input.value=text;submit.click()}
    const foot=add(box,'div','','scActions')
    const submit=action(foot,'Find programmes',async()=>{
      const goal=input.value.trim()
      if(goal.length<3)throw Error('Write a few words first, or tap an example.')
      submit.textContent='Reading…'
      const parsed=await api('scout/interpret-goal','POST',{goal})
      if(current())confirmGoal(goal,parsed)
    },true)
    action(foot,'Just browse',()=>go('Discover'))
    add(box,'small','Atlas never applies or emails anyone for you.','scFine')
    input.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();submit.click()}}
    input.focus()
  }
  function confirmGoal(goal,parsed){
    page.replaceChildren()
    window.scrollTo(0,0)
    const info={...parsed.profile},c=parsed.criteria
    const box=add(page,'div','','scStart')
    add(box,'h1','Got it')
    const said=add(box,'p','','scUnderstood')
    const put=(text,strong)=>strong?add(said,'b',strong):said.append(text)
    put('I’ll look for ')
    put('',c.kind==='research'?'research programmes':c.kind==='scholarship'?'scholarships':'opportunities')
    if(c.interests.length){put(' in ');put('',c.interests.join(', '))}
    if(c.preferred_countries.length){put(' in ');put('',c.preferred_countries.join(' or '))}
    if(c.period){put(' for ');put('',c.period)}
    if(c.funding_preference){put(', ');put('',c.funding_preference)}
    put('.')
    add(box,'p','Two optional taps so I can check eligibility for you.','scMuted')
    const level=add(box,'div','','scPick')
    add(level,'span','You’re studying for')
    let degree=info.degree_level||profile.degree_level||''
    const pills=['bachelor','master','phd'].map(v=>{
      const b=add(level,'button',v==='phd'?'PhD':label(v)+'’s','pill')
      b.type='button'
      b.setAttribute('aria-pressed',String(v===degree))
      b.onclick=()=>{degree=degree===v?'':v;pills.forEach(p=>p.setAttribute('aria-pressed',String(p===b&&degree===v)))}
      return b
    })
    const citizen=add(add(box,'label','','scPick'),'input','')
    citizen.before(Object.assign(document.createElement('span'),{textContent:'Citizenship'}))
    citizen.placeholder='Kazakhstan'
    citizen.value=info.nationality||profile.nationality||''
    const more=add(box,'details','','scMore')
    add(more,'summary','Fine-tune the search')
    const form=add(more,'form','')
    form.onsubmit=e=>e.preventDefault()
    const values=formFields(form,criteria,c)
    const foot=add(box,'div','','scActions')
    action(foot,'Start searching',async()=>{
      const picked=values()
      picked.strict=c.strict
      picked.tools=picked.kind==='research'?['research']:picked.kind==='scholarship'?['scholarships']:picked.kind!==c.kind?['catalogue']:c.tools
      const {kind,tools,strict,...prefs}=picked
      const known=Object.fromEntries(Object.entries({...info,...profile}).filter(([,v])=>v!=null&&v!==''&&v.length!==0))
      const title=[picked.kind?label(picked.kind):'Opportunities',picked.preferred_countries.join(', '),picked.period].filter(Boolean).join(' · ').slice(0,100)
      const run=await api('scout/onboard','POST',{profile:{...known,...prefs,degree_level:degree,nationality:citizen.value.trim(),goal},
        mission:{goal,title,criteria:picked}})
      page.replaceChildren()
      const first=add(page,'div','','scFirstRun')
      header('Searching for you','Reading official pages. About ten seconds.',first)
      return live(add(first,'div','','scLive'),run.id,()=>go('Today'))
    },true)
    action(foot,'Back',()=>welcome(goal))
  }
  function goalForm(mission,initial){
    page.replaceChildren()
    window.scrollTo(0,0)
    const section=add(page,'div','','scGoal')
    add(section,'h1',mission?'Edit goal':'New goal')
    const input=add(section,'textarea','')
    input.setAttribute('aria-label','Your goal')
    input.maxLength=2000
    input.placeholder='Funded summer research in Japan in 2027'
    input.value=initial??mission?.goal??''
    const foot=add(section,'div','','scActions')
    action(foot,'Continue',async()=>{
      const goal=input.value.trim()
      if(goal.length<3)throw Error('Write a few words first.')
      const parsed=mission&&mission.goal===goal?{criteria:mission.criteria,mode:'Saved criteria'}
        :await api('scout/interpret-goal','POST',{goal})
      if(current())review(goal,parsed,mission)
    },true)
    action(foot,'Cancel',()=>go('Atlas'))
    if(!mission){
      const ideas=add(section,'div','','scIdeas')
      for(const text of examples)add(ideas,'button',text,'chipButton').onclick=()=>{input.value=text;input.focus()}
    }
    input.focus()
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
  function review(goal,parsed,mission){
    page.replaceChildren()
    window.scrollTo(0,0)
    header('Check this goal')
    const layout=add(page,'div','','scReview')
    const summary=add(layout,'aside','','scSummary')
    for(const line of understood(parsed.profile||profile,parsed.criteria))add(summary,'p',line)
    add(summary,'blockquote',goal)
    const form=add(layout,'form','')
    form.onsubmit=e=>e.preventDefault()
    const nameField=add(form,'label','')
    add(nameField,'span','Name')
    const name=add(nameField,'input','')
    name.maxLength=100
    const c=parsed.criteria
    name.value=mission?.title||[c.kind?label(c.kind):'Opportunities',c.preferred_countries.join(', '),c.period].filter(Boolean).join(' · ').slice(0,100)
    const values=formFields(form,criteria,c)
    const more=add(form,'details','','scMore')
    add(more,'summary','Exact matches only')
    const hard=add(more,'fieldset','')
    const checks=['country','institution','field','funding','period','type'].map(key=>{
      const l=add(hard,'label',label(key))
      const box=document.createElement('input')
      box.type='checkbox'
      box.value=key
      box.checked=c.strict.includes(key)
      l.prepend(box)
      return box
    })
    const foot=add(form,'div','','scActions')
    action(foot,mission?'Save changes':'Add goal',async()=>{
      const picked=values()
      picked.strict=checks.filter(b=>b.checked).map(b=>b.value)
      picked.tools=picked.kind==='research'?['research']:picked.kind==='scholarship'?['scholarships']:picked.kind!==c.kind?['catalogue']:c.tools
      await api('scout/missions'+(mission?'/'+mission.id:''),mission?'PATCH':'POST',{goal,title:name.value,criteria:picked})
      if(current())go('Atlas')
    },true)
    action(foot,'Back',()=>goalForm(mission,goal))
  }

  function steps(list,events,from=0){
    for(const event of events.slice(from)){
      const item=add(list,'li','',event.status==='failed'?'failed':'')
      add(item,'b',stages[event.operation]||label(event.operation||''))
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
    cover(bar,{source_url:f.url,title:f.title,country:f.country,university:f.institution,deadline:f.deadline})
    const text=add(bar,'div','','scText')
    const meta=add(text,'small','')
    const shut=['closed','expired'].includes(f.status)
    meta.textContent=[f.institution,shut?'':left(f.deadline)].filter(Boolean).join(' · ')
    if(shut){add(meta,'em','Closed','scShut');item.classList.add('shut')}
    if(f.unread&&!Object.keys(f.change).length)add(meta,'em','New')
    if(Object.keys(f.change).length)add(meta,'em','Changed')
    add(text,'h3',f.title)
    if(f.funding)add(text,'p',f.funding)
    const tags=add(text,'div','','scChips')
    for(const w of f.why.slice(0,3))add(tags,'span',chip(w))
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
    const open=[...f.eligibility.unknown,...f.preferences.map(g=>g.replace(/^Check (\w+): /,'$1 not stated: '))]
    if(open.length){
      const unknown=add(body,'details','')
      add(unknown,'summary','Check yourself ('+open.length+')')
      for(const text of open)add(unknown,'p',text)
    }
    const liveBox=add(body,'div','','scLiveCheck')
    let checked=false
    async function verify(){
      checked=true
      liveBox.replaceChildren()
      liveBox.className='scLiveCheck busy'
      add(liveBox,'p','Re-reading the official page now…')
      try{
        const r=await api('opportunities/'+f.id+'/verify','POST')
        liveBox.replaceChildren()
        liveBox.className='scLiveCheck '+(r.closed?'bad':!r.reachable?'':'good')
        const head=add(liveBox,'p','','scLiveHead')
        add(head,'b',!r.reachable?'Could not reach the official page right now':r.closed?'The official page says applications are closed':
          r.open?'Live check: the official page says applications are open':'Live check: official page read just now')
        if(r.reachable){
          const kept=r.quotes.filter(q=>q.found).length
          if(r.quotes.length)add(head,'small',kept+' of '+r.quotes.length+' saved facts are still on the page word for word')
          for(const q of r.quotes.filter(q=>!q.found).slice(0,3))add(liveBox,'p','Changed or moved: '+label(q.label)+'. Check it on the page.','scMiss')
        }
        if(r.closed){item.classList.add('shut');meta.querySelector('em:not(.scShut)')?.remove()
          if(!meta.querySelector('.scShut'))add(meta,'em','Closed','scShut')}
        const again=add(liveBox,'button','Check again','link');again.type='button';again.onclick=verify
      }catch(e){liveBox.className='scLiveCheck';liveBox.replaceChildren();add(liveBox,'p',e.message)}
    }
    const proof=add(body,'details','')
    add(proof,'summary','Proof from the official page')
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
    if(f.institution)action(actions,'Professors here',()=>{
      sessionStorage.setItem('atlas.prof',JSON.stringify({institution:f.institution,programme:f.title}))
      go('Professors')
    })
    link(actions,f.url)
    item.ontoggle=()=>{
      if(item.open&&f.unread)decide(false).catch(()=>{})
      if(item.open&&!checked&&!shut)verify()
    }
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
    if(compact){
      add(row,'p',t.done?'Done':t.slack<0?(-t.slack)+' days behind':'Start by '+day(t.start),urgent?'urgent':'')
      return
    }
    add(row,'p',t.done?'Done':[t.mandatory?'Required':'Suggested','start '+day(t.start),
      t.slack<0?(-t.slack)+' days behind':t.slack+' days spare'].join(' · '),urgent?'urgent':'')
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
    return hello[h<12?0:h<18?1:2]+', '+((data.name||'').split(' ')[0]||data.username)
  }

  try{
    const saved=await api('profile')
    profile=saved.profile||{}
    if(!current())return
    skeleton.remove()
    if(tab==='Preparation'){
      action(header('Preparation','Documents to prepare, soonest first.'),'Back to My plan',()=>go('My plan'))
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
    if(tab==='Professors'){
      professors()
      return
    }
    if(tab==='Profile'){
      header('Profile','Private to you. The more Atlas knows, the sharper the matches.')
      const memory=add(page,'section','','scMemory')
      add(memory,'h2','What Atlas remembers')
      add(memory,'p','Forget anything and Atlas stops using it.')
      const facts=Object.entries(saved.memory||{}).filter(([k])=>profile[k]!=null&&profile[k]!==''&&profile[k].length!==0&&!settings.includes(k)&&k!=='hours_per_week')
      if(!facts.length)add(memory,'p','Nothing yet.','scEmpty')
      const grid=add(memory,'div','','scFacts')
      for(const [key,meta] of facts){
        const row=add(grid,'div','','scFact')
        add(row,'small',label(key))
        add(row,'b',Array.isArray(profile[key])?profile[key].join(', '):String(profile[key]))
        const b=action(row,'Forget',()=>refresh(()=>api('profile/memory/'+key,'DELETE'),'Atlas forgot '+label(key).toLowerCase()))
        b.className='link'
        b.title='From '+meta.source.toLowerCase()+', '+ago(meta.updated)
      }
      const form=add(page,'form','','scProfile')
      form.onsubmit=e=>e.preventDefault()
      const readers=[]
      const defaults={hours_per_week:5,prep_days:7,timezone:'Asia/Almaty',briefing_time:'08:00',frequency:'daily',language:'English',style:'balanced',daily_limit:5,reminders:[30,14,7,3,1]}
      for(const [title,why,keys] of groups){
        const set=add(form,'details','','scGroup')
        const filled=keys.filter(k=>profile[k]!=null&&profile[k]!==''&&profile[k].length!==0).length
        const sum=add(set,'summary',title)
        add(sum,'small',filled+' of '+keys.length)
        add(set,'p',why,'scMuted')
        readers.push(formFields(set,keys,{...defaults,...profile}))
      }
      const bar=add(form,'div','','scSave')
      action(bar,'Save profile',()=>refresh(()=>api('profile','PATCH',Object.assign({},...readers.map(r=>r()))),'Saved. Atlas is rechecking your goals.'),true)
      return
    }
    const today=await api('today')
    if(!current())return
    if(!today.missions.length){
      first=!profile.goal
      return first?welcome(saved.draft?.profile?.goal||''):goalForm()
    }
    if(tab==='Today'){
      const fresh=Math.max(today.unread||0,today.updates.length)
      const changed=today.changed??today.updates.filter(f=>Object.keys(f.change||{}).length).length
      const soon=today.deadlines[0]
      const news=fresh?(fresh-changed?(fresh-changed)+((fresh-changed)===1?' new match':' new matches'):'')
        +(fresh-changed&&changed?' and ':'')+(changed?changed+' changed':'')+' since your last visit':'Nothing new since your last visit'
      const hero=add(page,'section','','scHero')
      const hi=add(hero,'div','','scHi')
      const hello=add(hi,'div','','scHello')
      add(hello,'h1',greeting())
      Object.assign(add(hello,'img','','scAvatar'),{src:'/photos/atlas-heart.webp',alt:'',width:120,height:112})
      add(hi,'p',news+(soon?'. Your next deadline '+(soon.days===0?'is today':soon.days===1?'is tomorrow':'is in '+soon.days+' days')+'.':'.'),'scLead')
      agent(hi,today)
      const brief=add(hero,'div','','scBrief')
      const list=today.brief||[]
      add(brief,'h2',list.length>1?'Today I’d do '+(list.length===2?'two':'three')+' things':'One thing for today')
      todo(brief,list)
      const layout=add(page,'div','','scLayout')
      const feed=add(layout,'div','')
      add(feed,'h2',fresh?'New for you':'Your matches')
      if(today.last?.status==='partial')add(feed,'p','Some sources could not be read in the last check. Confirm dates on the official pages.','scNote')
      if(!today.updates.length){
        const empty=add(feed,'div','','scEmpty')
        add(empty,'p','All caught up. New matches land here after the next check.')
        action(empty,'See all matches',()=>go('Atlas'))
      }
      today.updates.forEach(f=>finding(feed,f))
      const chat=add(feed,'section','','scChat')
      add(chat,'h2','Ask Atlas')
      ask(chat)
      const side=add(layout,'div','','scSide')
      add(side,'h2','Preparation')
      const open=today.tasks.filter(t=>!t.done)
      if(!open.length)add(side,'p','Save a programme and I’ll plan its documents here.','scEmpty')
      open.slice(0,3).forEach(t=>task(side,t,true))
      if(today.tasks.length)action(side,'All tasks',()=>go('Preparation'))
      add(side,'h2','Deadlines')
      const dl=add(side,'ul','','scDeadlines')
      for(const d of today.deadlines.slice(0,5)){
        const li=add(dl,'li','',d.days<=7?'urgent':'')
        add(li,'span',d.title)
        add(li,'b',left(d.deadline))
      }
      if(!today.deadlines.length)add(side,'p','Deadlines of saved programmes show up here.','scEmpty')
      return
    }
    header('Atlas','Your goals, matches and everything Atlas did.')
    agent(page,today)
    ask(page,'Ask anything: what if I get IELTS 7.5?')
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
