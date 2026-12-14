const $=s=>document.querySelector(s)
const auth=$('#auth'), editor=$('#editor'), cards=$('#cards'), notice=$('#notice')
let token=sessionStorage.token, data, saved=false, editing, busy=false, timer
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
    const detail=(await res.json()).detail
    throw Error(Array.isArray(detail)?detail.map(d=>d.loc.at(-1)+' — '+d.msg).join(', '):detail||'Request failed')
  }
  return res.json()
}
async function run(action,message=''){
  if(busy)return
  busy=true
  $('main').inert=true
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
    if(data)render()
  }finally{busy=false;$('main').inert=false}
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
    await api('opportunities'+(editing?'/'+editing:''),editing?'PUT':'POST',body)
    editor.hidden=true
  },'Opportunity saved')
}
function render(){
  $('#intro').hidden=true
  $('#board').hidden=false
  const account=$('#account'),nav=$('nav'),admin=data.role==='coordinator'
  account.textContent=data.username+' · '+data.role
  button(account,'Sign out',logout,true)
  $('#heading').textContent=admin?'Manage scholarships':saved?'My applications':'Explore scholarships'
  nav.replaceChildren()
  if(admin) button(nav,'+ New opportunity',()=>edit())
  else for(const [flag,label] of [[false,'All scholarships'],[true,'Saved ('+data.listings.filter(o=>o.application).length+')']])
    button(nav,label,()=>{saved=flag;render()},flag!==saved)
  cards.replaceChildren()
  for(const o of data.listings){
    const a=o.application, path='opportunities/'+o.id
    if(saved&&!a)continue
    const card=add(cards,'article','')
    const date=new Date(o.deadline+'T00:00:00')
    add(card,'b',(date<new Date().setHours(0,0,0,0)?'Past due · ':'Due ')+date.toLocaleDateString('en-GB',{dateStyle:'medium'}))
    if(a)add(card,'b',o.ready?'Ready':'In progress',o.ready?'ready':'')
    add(card,'h2',o.title)
    add(card,'p',o.description)
    const req=o.documents.filter(d=>d.required), count=req.filter(d=>d.done).length
    if(a){
      add(card,'p',count+' of '+req.length+' required documents complete')
      const bar=add(card,'progress','')
      bar.max=req.length
      bar.value=count
    }
    for(const d of o.documents){
      const label=add(card,'label',d.label+(d.required?'':' (optional)'))
      if(a){
        const box=document.createElement('input')
        box.type='checkbox'
        box.checked=d.done
        label.prepend(box)
        box.onchange=()=>run(()=>api('applications/'+a+'/'+d.id,'PUT',{done:box.checked}),'Checklist updated')
      }
    }
    if(o.editable){
      button(card,'Edit',()=>edit(o))
      button(card,'Delete',()=>confirm('Delete this scholarship and all associated applications?')&&run(()=>api(path,'DELETE'),'Deleted'),true)
    }else if(a)button(card,'Remove',()=>confirm('Remove this application and its progress?')&&run(()=>api('applications/'+a,'DELETE'),'Removed'),true)
    else if(!admin)button(card,'Save application',()=>run(()=>api(path+'/save','POST'),'Application saved'))
  }
  if(!cards.children.length)add(cards,'p',saved?'Save a scholarship to start your checklist.':'No opportunities yet.')
}
if(token)run(()=>{})
