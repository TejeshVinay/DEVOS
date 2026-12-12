'use strict';
const $=id=>document.getElementById(id);
let csrf='', project=null, run=null, artifact=null, generation=0, polling=false, busy=false, historyKey='', artifactKey='', questionKey='';
const pending=new Map();
function notice(message=''){ $('notice').textContent=message; $('notice').hidden=!message; }
async function request(path,body){
  const options={credentials:'same-origin',headers:{}};
  if(body!==undefined){options.method='POST';options.headers={'Content-Type':'application/json','X-CSRF-Token':csrf};options.body=JSON.stringify(body);}
  let response;
  try{response=await fetch(path,options);}catch(error){throw new Error('Connection lost. The outcome may be uncertain; do not start another run blindly.');}
  const data=await response.json();
  if(!response.ok){const error=new Error(typeof data.detail==='string'?data.detail:JSON.stringify(data.detail));error.status=response.status;error.code=data.code;throw error;}
  return data;
}
async function mutate(path,body={}){
  const key=JSON.stringify([path,body]);
  if(!pending.has(key))pending.set(key,crypto.randomUUID());
  try{const result=await request(path,{...body,command_id:pending.get(key)});pending.delete(key);return result;}
  catch(error){if(error.status && error.status<500 && !['COMMAND_UNCONFIRMED','CONTROLLER_UNAVAILABLE'].includes(error.code))pending.delete(key);throw error;}
}
function base(){return `/api/projects/${encodeURIComponent(project.id)}/runs`;}
function runBase(){return `${base()}/${encodeURIComponent(run.id)}`;}
function option(value,text){const node=document.createElement('option');node.value=value;node.textContent=text;return node;}
function reset(){run=null;artifact=null;historyKey='';artifactKey='';questionKey='';render();}
async function projects(selected){
  const rows=await request('/api/projects');$('projects').replaceChildren(option('','Select project'));
  for(const row of rows)$('projects').append(option(row.id,row.name));
  $('projects')._rows=rows;
  if(selected){$('projects').value=selected.id;await selectProject(selected);}
}
async function selectProject(value){
  generation++;project=value;reset();$('project-title').textContent=project?project.name:'Meeting workspace';
  $('runs').replaceChildren(option('','Select meeting'));
  if(!project)return;
  const ticket=generation;const rows=await request(base());if(ticket!==generation)return;
  for(const row of rows)$('runs').append(option(row.id,`${row.phase} · ${row.status} · ${row.id.slice(0,8)}`));
  if(rows.length){run=rows.at(-1);$('runs').value=run.id;render();}
  $('setup').hidden=true;
}
function contribution(text){
  try{const value=JSON.parse(text);if(typeof value.text==='string')return value.text;return JSON.stringify(value,null,2);}catch{return text;}
}
function render(){
  $('projects').disabled=busy;$('runs').disabled=busy;
  $('status').textContent=run?run.status:'IDLE';
  $('start').disabled=!project||busy||Boolean(run&&run.phase!=='ARTIFACTS_APPROVED'&&run.status!=='ARCHIVED');
  $('pause').disabled=!run||busy||!['RUNNING','PAUSING'].includes(run.status);
  $('resume').disabled=!run||busy||!['PAUSED','FAILED'].includes(run.status)||run.questions.length>0||Boolean(run.inflight)||['AWAITING_ARTIFACT_APPROVAL','ARTIFACTS_APPROVED'].includes(run.phase);
  $('recover').disabled=!run||busy||Boolean(run.inflight);$('new-run').disabled=!run||busy||Boolean(run.inflight)||run.status==='RUNNING';
  $('send').disabled=!run||busy;
  if(!run){$('phase').textContent=project?'Project saved. Choose Start meeting.':'Select or save a project to begin.';$('waiting').textContent='No paid API work starts until you choose Start meeting or Resume.';$('transcript').textContent='No meeting selected.';$('questions').replaceChildren();$('artifact-list').replaceChildren();$('artifact-content').hidden=true;return;}
  const step=run.queue[run.cursor];$('phase').textContent=`${run.phase} · ${step?step[0]:'complete'} · epoch ${run.epoch}`;
  $('waiting').textContent=run.error|| (run.inflight?`${step?step[1]:'Agent'} is waiting for the external provider. Responses appear when received.`:run.questions.length?'Waiting for your answer, then explicit Resume.':run.phase==='AWAITING_ARTIFACT_APPROVAL'?'Artifacts are ready for your individual review.':run.phase==='ARTIFACTS_APPROVED'?'Required artifacts approved. Coding is a later milestone.':'Saved state. No automatic recovery or paid retry.');
  const filter=$('agent').value;const messages=run.history.filter(e=>!filter||e.speaker===filter);
  const signature=JSON.stringify([run.id,filter,messages]);
  if(signature!==historyKey){historyKey=signature;const pane=$('transcript');const follow=pane.scrollHeight-pane.scrollTop-pane.clientHeight<70;pane.replaceChildren();
    for(const item of messages){const node=document.createElement('article');node.className='message';const title=document.createElement('div');title.className='message-title';title.textContent=`${item.speaker==='human'?'You':item.speaker} · ${item.kind}`;const content=document.createElement('div');content.className='message-body';content.textContent=contribution(item.text);node.append(title,content);pane.append(node);}
    if(!messages.length)pane.textContent='Waiting for the first public contribution.';if(follow)pane.scrollTop=pane.scrollHeight;
  }
  const qkey=JSON.stringify(run.questions);
  if(qkey!==questionKey){questionKey=qkey;$('questions').replaceChildren();for(const q of run.questions){const box=document.createElement('div');box.className='question';const text=document.createElement('p');text.textContent=`${q.speaker}: ${q.text}`;box.append(text);for(const value of q.options){const button=document.createElement('button');button.type='button';button.textContent=value;button.onclick=()=>{$('human-text').value=value;$('human-text').focus();};box.append(button);}$('questions').append(box);}}
  const akey=JSON.stringify(run.artifacts.map(a=>[a.name,a.digest,a.approved]));
  if(akey!==artifactKey){artifactKey=akey;$('artifact-list').replaceChildren();artifact=run.artifacts.find(a=>artifact&&a.name===artifact.name)||null;for(const item of run.artifacts){const button=document.createElement('button');button.textContent=`${item.name} · ${item.approved?'Approved':item.required?'Needs approval':'Evidence'}`;button.onclick=()=>{artifact=item;renderArtifact();};$('artifact-list').append(button);}}
  $('artifact-empty').hidden=run.artifacts.length>0;renderArtifact();
}
function renderArtifact(){
  $('artifact-title').textContent=artifact?artifact.name:'';$('artifact-content').hidden=!artifact;
  if(artifact)$('artifact-content').textContent=artifact.content;
  for(const id of ['editor','import-edit','approve'])$(id).disabled=!artifact||busy;
  $('approve').disabled=!artifact||busy||artifact.approved||!artifact.required||!run||run.phase!=='AWAITING_ARTIFACT_APPROVAL';
}
async function poll(){if(polling||busy||!project||!run)return;polling=true;const ticket=generation;const path=runBase();try{const value=await request(path);if(ticket===generation){run=value;render();$('connection').textContent='Connected';}}catch(error){notice(error.message);$('connection').textContent='Disconnected';}finally{polling=false;}}
async function action(callback){if(busy)return;generation++;busy=true;render();notice();try{await callback();}catch(error){notice(error.message);}finally{busy=false;render();}}
$('project-form').onsubmit=event=>{event.preventDefault();action(async()=>{const form=new FormData(event.target);const saved=await mutate('/api/projects',{name:form.get('name'),location:form.get('location'),description:form.get('description'),attachments:form.get('attachments').split('\n').map(s=>s.trim()).filter(Boolean),repo_url:form.get('repo_url')||null});await projects(saved);});};
$('projects').onchange=()=>action(()=>selectProject($('projects')._rows.find(p=>p.id===$('projects').value)||null));
$('runs').onchange=()=>action(async()=>{generation++;const ticket=generation;const id=$('runs').value;if(!id){reset();return;}const result=await request(`${base()}/${encodeURIComponent(id)}`);if(ticket===generation){run=result;artifact=null;historyKey='';artifactKey='';render();}});
$('show-setup').onclick=()=>{$('setup').hidden=!$('setup').hidden;};
$('agent').onchange=render;
$('start').onclick=()=>action(async()=>{run=await mutate(base());generation++;historyKey='';render();await updateRuns();});
async function updateRuns(){const rows=await request(base());$('runs').replaceChildren(option('','Select meeting'));for(const value of rows)$('runs').append(option(value.id,`${value.phase} · ${value.id.slice(0,8)}`));if(run)$('runs').value=run.id;}
$('pause').onclick=()=>action(async()=>{run=await mutate(runBase()+'/interrupt',{epoch:run.epoch,kind:'stop',text:'Human requested pause'});});
$('resume').onclick=()=>action(async()=>{run=await mutate(runBase()+'/resume',{epoch:run.epoch});});
$('recover').onclick=()=>action(async()=>{run=await mutate(runBase()+'/recover',{choice:'continue'});notice('Recovered saved run. Answer questions if present, then explicitly Resume.');});
$('new-run').onclick=()=>{if(confirm('Archive this meeting and start a new paid API meeting? History will be preserved.'))action(async()=>{await mutate(runBase()+'/recover',{choice:'new'});run=await mutate(base());generation++;await updateRuns();});};
$('human-form').onsubmit=event=>{event.preventDefault();action(async()=>{const text=$('human-text').value;const question=run.questions[0];run=question?await mutate(runBase()+'/answer',{epoch:run.epoch,question_id:question.id,text}):await mutate(runBase()+'/interrupt',{epoch:run.epoch,kind:$('kind').value,text});$('human-text').value='';});};
$('approve').onclick=()=>action(async()=>{run=await mutate(runBase()+'/artifacts/approve',{epoch:run.epoch,name:artifact.name,digest:artifact.digest});});
$('editor').onclick=()=>action(async()=>{const result=await mutate(runBase()+'/artifacts/open',{name:artifact.name});if(!result.opened)notice('Editor command unavailable. Open this path manually: '+result.path);});
$('import-edit').onclick=()=>action(async()=>{run=await mutate(runBase()+'/artifacts/import',{epoch:run.epoch,name:artifact.name,digest:artifact.digest});artifact=null;notice('Edit imported as a proposal. Resume discussion and obtain fresh approval.');});
async function init(){try{const token=new URLSearchParams(location.hash.slice(1)).get('token');history.replaceState(null,'',location.pathname);const reply=token?await request('/api/session',{token}):await request('/api/session');csrf=reply.csrf;$('connection').textContent='Connected';await projects();setInterval(poll,1000);}catch(error){$('connection').textContent='Authentication required';notice(error.message+' Open the private URL printed by devos.cmd web.');}}
init();
