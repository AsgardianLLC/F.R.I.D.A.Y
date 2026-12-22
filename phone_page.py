"""The page your phone shows. Kept in one Python file so the Update button carries it."""
import functools
import json

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#080e14">
<title>F.R.I.D.A.Y</title>
<link rel="manifest" href="/manifest.json" crossorigin="use-credentials"><link rel="icon" href="/icon-192.png">
<link rel="stylesheet" href="/style.css"></head>
<body>
<canvas id="light" aria-hidden="true"></canvas>
<video id="lens" playsinline muted hidden></video>
<header><h1 id="name">F.R.I.D.A.Y</h1><time id="clock"></time></header>
<main>
  <button id="orb" aria-label="Talk to Friday, or stop her"></button>
  <div id="bar"><i></i></div>
  <p id="status" role="status">CONNECTING</p>
  <button id="install" hidden>INSTALL FRIDAY ON THIS PHONE</button>
  <p id="how" hidden>Tap Chrome's three dots, then "Add to Home screen" or "Install app".</p>
  <form id="pair" hidden>
    <label for="code">Click PHONE in her window on your PC, then type the code here.</label>
    <input id="code" inputmode="numeric" autocomplete="off" maxlength="6" placeholder="000000">
    <button>Pair this phone</button>
  </form>
  <section id="talk" aria-label="Conversation" tabindex="0"></section>
</main>
<footer><button id="mic">MIC OFF</button><button id="show">SHOW HER</button><button id="copy">COPY LAST</button></footer>
<input id="photo" type="file" accept="image/*" hidden>
<script src="/app.js"></script>
</body></html>
"""

STYLE = """
*{box-sizing:border-box;margin:0}
[hidden]{display:none!important}
html,body{height:100%}
body{background:#080e14;color:#d8f8ff;font:16px/1.45 Bahnschrift,system-ui,sans-serif;
 display:flex;flex-direction:column;height:100dvh;overflow:hidden;
 background-image:linear-gradient(#2e6b7d14 1px,transparent 1px),
 linear-gradient(90deg,#2e6b7d14 1px,transparent 1px),
 radial-gradient(circle at 50% 32%,#0e2836,#080e14 70%);
 background-size:30px 30px,30px 30px,auto}
#light{position:fixed;left:0;top:0;pointer-events:none}
#lens{position:fixed;inset:0;width:100%;height:100%;object-fit:cover;z-index:5;background:#080e14}
header{display:flex;justify-content:space-between;align-items:baseline;
 padding:calc(14px + env(safe-area-inset-top)) 18px 0}
h1,time,#status,footer button{font-family:ui-monospace,"Roboto Mono",Consolas,monospace}
h1{font-size:19px;letter-spacing:.04em}
time{color:#7fb9c6;font-size:15px}
main{flex:1;min-height:0;display:flex;flex-direction:column;align-items:center;padding:0 18px}
#orb{width:min(78vw,42dvh);height:min(78vw,42dvh);border:0;border-radius:50%;background:none;
 flex:none;margin-top:6px;-webkit-tap-highlight-color:transparent}
#orb:focus-visible,footer button:focus-visible,form button:focus-visible{outline:2px solid #00e5ff}
#bar{width:min(76vw,340px);height:6px;border:1px solid #2e6b7d;background:#0b1820;flex:none}
#bar i{display:block;height:100%;width:0;background:#2ecdc8}
#status{color:#7fb9c6;font-size:13px;text-align:center;margin:10px 0 12px;min-height:19px}
#talk{width:100%;max-width:560px;flex:1;min-height:0;overflow-y:auto;border:1px solid #2e6b7d;
 background:#10303f80;padding:12px 14px;overscroll-behavior:contain}
#talk b{display:block;color:#5b93a3;font:12px ui-monospace,"Roboto Mono",monospace;margin-top:12px}
#talk b:first-child{margin-top:0}
#talk p{white-space:pre-wrap;overflow-wrap:anywhere;user-select:text}
#talk p.me{color:#8fc6d2}
#install{flex:none;margin:0 0 12px;padding:13px 20px;min-height:46px;font-size:15px;font-weight:700;
 background:#1cd8a4;color:#04120d;border:0;border-radius:6px}
#install:focus-visible{outline:2px solid #00e5ff;outline-offset:2px}
#how{max-width:340px;text-align:center;margin:0 0 12px}
form{display:flex;flex-direction:column;gap:12px;max-width:340px;text-align:center}
#code{font:28px ui-monospace,monospace;letter-spacing:.3em;text-align:center;padding:10px;
 background:#0b1820;color:#d8f8ff;border:1px solid #2e6b7d}
form button{padding:14px;font-size:16px;background:#1cd8a4;color:#04120d;border:0;font-weight:700}
footer{display:flex;justify-content:space-around;padding:8px 12px calc(10px + env(safe-area-inset-bottom))}
footer button{background:none;border:0;color:#7fb9c6;font-size:14px;padding:12px 14px;min-height:44px}
"""

WORKLET = """
class Mic extends AudioWorkletProcessor{
 constructor(){super();this.b=new Float32Array(480);this.n=0}
 process(i){const c=i[0][0];if(c)for(const v of c){this.b[this.n++]=v;
  if(this.n===480){this.port.postMessage(this.b.slice());this.n=0}}return true}}
registerProcessor('mic',Mic)
"""

APP = r"""
'use strict';
const $=id=>document.getElementById(id);
const COLORS={starting:[46,107,125],idle:[46,205,200],listening:[0,229,255],thinking:[226,166,62],
 speaking:[40,232,180],muted:[74,92,102],error:[214,72,72]};
let me={name:'F.R.I.D.A.Y',wake:'Friday',wait:15,chat:true,pause:1.1,sensitivity:3,fillers:[]};
let state='starting',message='',muted=false,loud=0,wantLoud=0;
let audio=null,stream=null,node=null,analyser=null,source=null,lock=null;
let lastAnswer='',run=0;                 // run: goes up to cancel whatever is under way
let waitFrom=0,waitFor=0;
let picking=false;                       // choosing a photo, so don't start listening yet
let photo=null;                          // goes along with your next question
const inApp=navigator.userAgent.includes('FridayApp/');   // the real Android app
let screen=null;                         // what was on the phone when the side button was held
const cloud='cloud' in document.body.dataset;   // true when she doesn't run on your PC

const sees=()=>!!screen&&Date.now()-screen.at<300000;
function set(s,m){state=s;message=m||{starting:'CONNECTING',idle:`SAY "${me.wake.toUpperCase()}" OR TAP THE LIGHT`,
 listening:sees()?'I CAN SEE YOUR SCREEN. ASK AWAY':"GO AHEAD, I'M LISTENING",thinking:'THINKING',speaking:'TAP THE LIGHT TO STOP HER',
 muted:'MIC OFF. TAP THE LIGHT TO TURN ON',error:'TAP THE LIGHT TO TRY AGAIN'}[s];
 $('status').textContent=message}

async function post(path,body,sound){
 const r=await fetch(path,{method:'POST',body:sound?body:JSON.stringify(body),credentials:'same-origin',
  headers:{'X-Friday':'1','Content-Type':sound?'application/octet-stream':'application/json'}});
 if(r.status===401){if(cloud)location.reload();else showPair();throw new Error('unpaired')}
 return r}

function add(who,text){const t=$('talk'),b=document.createElement('b'),p=document.createElement('p');
 b.textContent=who;p.textContent=text;if(who==='YOU')p.className='me';t.append(b,p);
 while(t.childElementCount>120)t.firstElementChild.remove();t.scrollTop=t.scrollHeight}

// ---------------------------------------------------------------- listening
// The mic is watched the whole time it's her turn to listen, even while the last thing you
// said is being worked out, so nothing is lost in between. Finished phrases wait in a line.
const ears={on:false,levels:[],before:[],blocks:[],quiet:0,loudOnes:0,line:[]};
const PAUSE=()=>Math.max(1.5,me.pause);     // phones are used in noisier places than the PC
function dropPhrase(){ears.before=[];ears.blocks=[];ears.quiet=0;ears.loudOnes=0}
function listen(){ears.on=true;ears.line=[];dropPhrase()}
function deaf(){ears.on=false;ears.line=[];dropPhrase()}
const talkingNow=()=>ears.line.length>0||ears.loudOnes>=4;
function background(){                      // the quiet moments of the last five seconds
 if(!ears.levels.length)return .002;
 return [...ears.levels].sort((a,b)=>a-b)[Math.floor(ears.levels.length*.1)]}
function heardBlock(b){
 let sum=0;for(const v of b)sum+=v*v;const level=Math.sqrt(sum/b.length);
 if(state==='idle'||state==='listening')wantLoud=Math.max(Math.min(1,level*10),wantLoud*.85);
 if(!ears.on)return;
 ears.levels.push(level);if(ears.levels.length>166)ears.levels.shift();
 const room=background(),begun=ears.blocks.length>0;
 const isLoud=level>Math.max(.0015,room*(begun?1.7:2.6));   // easier to keep going than to start
 if(!begun){
  ears.before.push(b);if(ears.before.length>16)ears.before.shift();
  if(isLoud&&ears.levels.length>=20){ears.blocks=[...ears.before];ears.quiet=0;ears.loudOnes=1}
  return}
 ears.blocks.push(b);
 if(isLoud){ears.quiet=0;ears.loudOnes++}else ears.quiet++;
 if(ears.loudOnes===6)showHearing(true);
 if(ears.loudOnes<6&&ears.quiet>12){dropPhrase();return}    // a click or a bump
 if(ears.quiet*.03<PAUSE()&&ears.blocks.length<830)return;
 const blocks=ears.blocks,pcm=new Int16Array(blocks.length*480);
 blocks.forEach((x,i)=>{for(let j=0;j<480;j++)pcm[i*480+j]=Math.max(-1,Math.min(1,x[j]))*32767});
 dropPhrase();ears.line.push(pcm);showHearing(false)}
function showHearing(yes){if(state==='idle'||state==='listening')
 $('status').textContent=yes?'I HEAR YOU':state==='listening'?'GOT IT':message}

// Wait for someone to speak. Null if nobody starts in time, or if cancelled.
function phrase(seconds){return new Promise(ok=>{
 const mine=run,ends=seconds?performance.now()+seconds*1000:Infinity;
 const look=()=>{
  if(run!==mine)finish(null);
  else if(ears.line.length)finish(ears.line.shift());
  else if(performance.now()>ends&&!ears.blocks.length)finish(null)};
 const timer=setInterval(look,40);
 const finish=v=>{clearInterval(timer);ok(v)};look()})}

async function hear(pcm,mode){return (await post('/hear?mode='+mode,pcm.buffer,true)).json()}
const join=(a,b)=>a?(a.replace(/[\s.,\u2026-]+$/,'')+' '+b).trim():b;

// You may still be talking, or have trailed off. Collect the rest before she starts thinking.
async function rest(text,unfinished,mine){
 for(let turn=0;turn<8;turn++){
  if(!talkingNow()&&!unfinished)break;
  if(unfinished&&!talkingNow()){waitFrom=performance.now();waitFor=7000}
  const pcm=await phrase(talkingNow()?.4:7);if(run!==mine||!pcm)break;
  const h=await hear(pcm,'reply');if(run!==mine)break;
  if(h.command){text=join(text,h.command);unfinished=h.unfinished}else if(!unfinished)break}
 return run===mine?text:''}

async function words(seconds,mine){        // like wait_for_words on the PC
 waitFrom=performance.now();waitFor=seconds*1000;
 for(let missed=0;;){
  const left=(waitFrom+waitFor-performance.now())/1000;if(left<=0&&!talkingNow())return '';
  const pcm=await phrase(Math.max(.1,left));if(run!==mine||!pcm)return '';
  const h=await hear(pcm,'reply');if(run!==mine)return '';
  if(h.command)return h.done?'':rest(h.command,h.unfinished,mine);
  if(missed>5)return '';                  // a noisy room: wait for her name instead
  if(missed++<2){waitFrom=performance.now();set('listening',"DIDN'T CATCH THAT. SAY IT AGAIN")}
  else set('listening')}}

// ----------------------------------------------------------------- speaking
async function sound(text){const r=await post('/say',{text});
 return r.status===200?audio.decodeAudioData(await r.arrayBuffer()):null}
function play(buffer){return new Promise(ok=>{source=audio.createBufferSource();source.buffer=buffer;
 source.connect(analyser);source.onended=ok;source.start()})}
async function say(pieces,mine){
 deaf();                                   // never listens to her own voice
 let next=sound(pieces[0]);
 for(let i=0;i<pieces.length;i++){
  const now=await next;if(run!==mine)return;
  next=i+1<pieces.length?sound(pieces[i+1]):null;if(next)next.catch(()=>{});
  if(now){set('speaking');await play(now)}
  if(run!==mine)return}
 // The last word is still leaving the speaker, longer over Bluetooth. Don't hear it as you.
 await new Promise(ok=>setTimeout(ok,1000*Math.min(1.2,(audio.outputLatency||.1)+.3)));
 if(run===mine)listen()}

// ------------------------------------------------------------- conversation
// The Android app heard "Friday, ..." while she was closed and hands over what you said.
let handed=null;
window.fridayHeard=b64=>{const raw=atob(b64),pcm=new Int16Array(raw.length>>1);
 for(let i=0;i<pcm.length;i++)pcm[i]=raw.charCodeAt(2*i)|raw.charCodeAt(2*i+1)<<8;
 handed=pcm;if(stream&&!muted)converse(false)};
async function converse(startNow){
 const mine=++run;let talking=false;listen();
 if(source)try{source.stop()}catch{}
 try{
  for(;;){
   if(run!==mine||muted)return;
   let text='';
   const given=handed;handed=null;
   if((talking||startNow)&&!given){startNow=false;set('listening');text=await words(me.wait,mine);
    if(run!==mine)return;if(!text){talking=false;continue}}
   else{if(given)set('thinking','GOT IT');else{set('idle');waitFor=0}
    const pcm=given||await phrase(0);if(run!==mine)return;if(!pcm)continue;
    const h=await hear(pcm,given?'reply':'wake');if(run!==mine)return;
    if(h.command===null||h.done)continue;
    if(!h.command&&!talkingNow()){await say([`Yeah, ${me.boss}?`],mine);if(run!==mine)return;startNow=true;continue}
    text=h.command;
    if(h.unfinished||talkingNow())set('listening');
    text=await rest(text,h.unfinished,mine);if(run!==mine)return;if(!text)continue}
   deaf();
   let sent=photo;photo=null;$('show').textContent='SHOW HER';
   let kind=sent?'picked':'camera';
   if(!sent&&onScreen(text)&&(LOOK.test(text)||SCREEN.test(text))){sent=screen.picture;kind='screen'}
   if(cloud&&!sent&&LOOK.test(text)){set('thinking','LET ME SEE');sent=await lookAround(mine);if(run!==mine||!sent)return}
   const tag=()=>!sent?'YOU':kind==='screen'?'YOU, WITH YOUR SCREEN':'YOU, WITH A PHOTO';
   set('thinking');if(!talking)add(tag(),text);
   const asking=post('/ask',{text,followup:talking&&!sent,picture:sent,kind}).then(async r=>{const a=await r.json();
    if(!r.ok)throw new Error(a.error||'problem');return a});asking.catch(()=>{});
   let answer=await Promise.race([asking,new Promise(ok=>setTimeout(ok,6000))]);
   if(run!==mine)return;
   if(!answer&&!talking&&me.fillers.length){
    await say([me.fillers[Math.floor(Math.random()*me.fillers.length)]],mine);if(run!==mine)return;set('thinking')}
   answer=await asking;if(run!==mine)return;
   if(answer.look){                          // she wants to see it for herself
    if(onScreen(text)){sent=screen.picture;kind='screen'}
    else{kind='camera';set('thinking','LET ME SEE');sent=await lookAround(mine);if(run!==mine||!sent)return;set('thinking')}
    const r=await post('/ask',{text,followup:false,picture:sent,kind});answer=await r.json();
    if(!r.ok)throw new Error(answer.error||'problem');if(run!==mine)return}
   if(answer.ignored){photo=sent;talking=false;listen();continue}
   if(talking)add(tag(),text);
   lastAnswer=answer.answer;add(me.name,answer.answer);
   await say(answer.pieces,mine);if(run!==mine)return;
   talking=me.chat}
 }catch(e){if(run===mine&&e.message!=='unpaired'){run++;
  set('error',navigator.onLine?(cloud?'THAT DIDN\'T GO THROUGH. TAP TO RETRY':"CAN'T REACH HER. IS THE PC ON? TAP TO RETRY"):'PHONE IS OFFLINE. TAP TO RETRY')}}}

async function openMic(){
 if(!audio){audio=new AudioContext({sampleRate:16000});await audio.audioWorklet.addModule('/worklet.js');
  analyser=audio.createAnalyser();analyser.fftSize=512;analyser.connect(audio.destination)}
 await Promise.race([audio.resume(),new Promise(ok=>setTimeout(ok,900))]);
 if(audio.state!=='running')throw new Error('tap');   // Chrome wants a tap first
 if(!stream){stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,
   autoGainControl:false,channelCount:1}});
  node=new AudioWorkletNode(audio,'mic');node.port.onmessage=e=>heardBlock(e.data);
  const rumble=audio.createBiquadFilter();rumble.type='highpass';rumble.frequency.value=160;  // road and fans
  audio.createMediaStreamSource(stream).connect(rumble);rumble.connect(node)}
 try{lock=await navigator.wakeLock.request('screen')}catch{}}
function closeMic(){run++;if(source)try{source.stop()}catch{}
 if(stream)stream.getTracks().forEach(t=>t.stop());stream=null;if(node)node.disconnect();node=null;
 deaf();ears.levels=[];if(lock)lock.release().catch(()=>{});lock=null}

async function begin(startNow){
 try{await openMic()}catch(e){if(e.message==='tap')return set('starting','TAP THE LIGHT TO START');
  set('error',e.name==='NotAllowedError'?'ALLOW THE MIC FOR THIS SITE, THEN TAP':'NO MICROPHONE FOUND. TAP TO RETRY');return}
 muted=false;$('mic').textContent='MIC OFF';converse(startNow)}

$('orb').onclick=()=>{if(!$('pair').hidden)return;
 if(!stream||state==='error'||state==='muted')return begin(false);
 if(state==='speaking'){const mine=++run;if(source)try{source.stop()}catch{};setTimeout(()=>{if(run===mine)converse(false)},50)}
 else if(state==='idle')converse(true);
 else if(state==='listening')converse(false)};
$('mic').onclick=()=>{if(!$('pair').hidden)return;if(muted||!stream)return begin(false);
 closeMic();muted=true;set('muted');$('mic').textContent='MIC ON'};
$('copy').onclick=async()=>{if(!lastAnswer)return;try{await navigator.clipboard.writeText(lastAnswer);
 $('copy').textContent='COPIED'}catch{$('copy').textContent="COULDN'T COPY"}
 setTimeout(()=>$('copy').textContent='COPY LAST',1800)};
// The Android app hands over a picture of the screen she was called from.
window.fridayScreen=picture=>{screen=picture?{picture,at:Date.now()}:null;
 if(screen&&(state==='listening'||state==='idle'))$('status').textContent=message='I CAN SEE YOUR SCREEN. ASK AWAY'};
const CAMERA=/\b(?:camera|lens|in front of me|holding)\b/i,SCREEN=/\b(?:my|the|this) (?:phone|screen|page|app|post|video|article|message|text|picture|photo|email)\b/i;
const onScreen=text=>sees()&&!CAMERA.test(text);
// Her eyes: the back camera, on only for the moment she looks.
const LOOK=/\b(?:what am i (?:looking at|seeing|holding)|what (?:do|can) you see|(?:can|do) you see (?:this|that|it)|(?:look at|check out|read) (?:this|that|these|those)(?! (?:week|month|year|site|website|page|article|email))|what does (?:this|that|it) say|(?:use|open|through|with) (?:my|the|your) camera|in front of me)\b|\bwhat(?:'s|\u2019s| is| are) (?:this|that|these|those)(?: thing| things)?[?.! ]*$/i;
async function lookAround(mine){
 const lens=$('lens');let eye;
 const fail=why=>{if(run===mine){run++;set('error',why)}return null};
 try{eye=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'},width:{ideal:1920},height:{ideal:1080}}})}
 catch(e){return fail(e.name==='NotAllowedError'?'ALLOW THE CAMERA FOR FRIDAY, THEN TAP':"THE CAMERA DIDN'T OPEN. TAP TO GO ON")}
 try{
  lens.srcObject=eye;lens.hidden=false;await lens.play();
  await new Promise(ok=>setTimeout(ok,1600));            // time to aim and focus
  if(run!==mine)return null;
  if(!lens.videoWidth)return fail("THE CAMERA DIDN'T OPEN. TAP TO GO ON");
  const k=Math.min(1,1600/Math.max(lens.videoWidth,lens.videoHeight)),c=document.createElement('canvas');
  c.width=Math.round(lens.videoWidth*k);c.height=Math.round(lens.videoHeight*k);
  c.getContext('2d').drawImage(lens,0,0,c.width,c.height);
  return c.toDataURL('image/jpeg',.85).split(',')[1]
 }finally{eye.getTracks().forEach(t=>t.stop());lens.srcObject=null;lens.hidden=true}}
async function shrink(file){                 // small enough to send, big enough to read
 const p=await createImageBitmap(file),k=Math.min(1,1800/Math.max(p.width,p.height)),c=document.createElement('canvas');
 c.width=Math.round(p.width*k);c.height=Math.round(p.height*k);c.getContext('2d').drawImage(p,0,0,c.width,c.height);
 return c.toDataURL('image/jpeg',.85).split(',')[1]}
$('show').onclick=()=>{if($('pair').hidden){picking=true;$('photo').click()}};
$('photo').addEventListener('cancel',()=>{picking=false;openReady()});
$('photo').onchange=async()=>{picking=false;const f=$('photo').files[0];$('photo').value='';if(!f)return;
 try{photo=await shrink(f)}catch{set('error',"COULDN'T OPEN THAT PICTURE. TAP TO GO ON");return}
 $('show').textContent='PHOTO READY';begin(true)};
document.addEventListener('visibilitychange',()=>{   // never listens while hidden
 if(document.hidden){if(stream){closeMic();set('starting','TAP THE LIGHT TO START')}}
 else openReady()});
// Opened from her icon with the mic already allowed: she's listening straight away.
async function openReady(){
 if(!installed()||muted||stream||!$('pair').hidden||$('talk').hidden||picking)return false;
 if(!inApp)try{if((await navigator.permissions.query({name:'microphone'})).state!=='granted')return false}catch{return false}
 begin(true);return true}

// ------------------------------------------------------------------ install
let offer=null;                          // Chrome's own install box, once it's ready
const installed=()=>inApp||matchMedia('(display-mode: standalone)').matches;
$('install').hidden=installed();
addEventListener('beforeinstallprompt',e=>{e.preventDefault();offer=e;$('install').hidden=false;$('how').hidden=true});
addEventListener('appinstalled',()=>{offer=null;$('install').hidden=$('how').hidden=true});
$('install').onclick=async()=>{
 if(!offer){$('how').hidden=!$('how').hidden;return}   // not offered: say where it is in Chrome's menu
 const box=offer;offer=null;box.prompt();
 if((await box.userChoice).outcome==='accepted')$('install').hidden=true};

// ------------------------------------------------------------------ pairing
function showPair(){closeMic();$('pair').hidden=false;$('talk').hidden=true;set('starting','NOT PAIRED YET')}
$('pair').onsubmit=async e=>{e.preventDefault();
 const r=await post('/pair',{code:$('code').value.trim()}).catch(()=>null);
 if(r&&r.ok){$('code').value='';start()}
 else set('error',r?'THAT CODE DIDN\'T WORK. GET A NEW ONE':"CAN'T REACH THE PC")};
async function start(){
 let early=false;
 if(cloud){set('starting','WAKING HER UP');early=await openReady()}   // you can talk while she wakes
 try{const r=await fetch('/hello',{credentials:'same-origin'}),h=await r.json();
  if(h.setup){closeMic();return set('error',h.setup)}
  if(!r.ok)throw new Error(h.error);
  me={...me,...h};
  $('name').textContent=me.name;
  if(!h.paired)return showPair();
  $('pair').hidden=true;$('talk').hidden=false;
  if(!early&&!stream&&!await openReady())set('starting','TAP THE LIGHT TO START')
 }catch{closeMic();set('error',cloud?"SHE DIDN'T WAKE UP. REFRESH THE PAGE":"CAN'T REACH HER. IS THE PC ON?")}}

// ---------------------------------------------------------------- her light
const canvas=$('light'),g=canvas.getContext('2d'),N=1500,pts=[];
let seed=3;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647;
const gauss=()=>Math.sqrt(-2*Math.log(rnd()+1e-9))*Math.cos(6.2832*rnd());
for(let i=0;i<N;i++){const k=rnd()<.6?.025:.13;pts.push([i/N*Math.PI*2,gauss()*k,gauss()*k,gauss()*k,.35+.65*rnd()])}
let color=[...COLORS.starting],angle=0,clock=0,last=0,wave=new Uint8Array(512);
function draw(now){requestAnimationFrame(draw);if(document.hidden||now-last<30)return;
 const dt=Math.min(.1,(now-last)/1000);last=now;
 if(state==='speaking'&&analyser){analyser.getByteTimeDomainData(wave);let s=0;for(const v of wave)s+=(v-128)**2;
  wantLoud=Math.min(1,Math.sqrt(s/512)/128*5)}
 else if(state!=='idle'&&state!=='listening')wantLoud=0;
 loud+=(wantLoud-loud)*Math.min(1,dt*14);
 const goal=COLORS[state];color=color.map((c,i)=>c+(goal[i]-c)*Math.min(1,dt*6));
 angle+=dt*(state==='thinking'?1.6:state==='speaking'?.5:.22);clock+=dt*(1+1.5*loud);
 const box=$('orb').getBoundingClientRect(),ratio=Math.min(2,devicePixelRatio||1),pad=box.width*.15;
 const size=box.width+pad*2,px=Math.round(size*ratio);
 if(canvas.width!==px){canvas.width=canvas.height=px;canvas.style.width=canvas.style.height=size+'px'}
 canvas.style.transform=`translate(${box.left-pad}px,${box.top-pad}px)`;
 g.globalCompositeOperation='source-over';g.clearRect(0,0,px,px);g.globalCompositeOperation='lighter';
 const rgb=color.map(Math.round).join(','),halo=g.createRadialGradient(px/2,px/2,0,px/2,px/2,px*.42);
 halo.addColorStop(0,`rgba(${rgb},${.16+.22*loud})`);halo.addColorStop(1,`rgba(${rgb},0)`);
 g.fillStyle=halo;g.fillRect(0,0,px,px);
 const w=.05+.22*loud,spread=1+1.6*loud,ca=Math.cos(angle),sa=Math.sin(angle);
 const lean=.95+.12*Math.sin(.5*clock),cl=Math.cos(lean),sl=Math.sin(lean),scale=px*.215;
 g.fillStyle=`rgb(${rgb})`;
 for(const [a,dx,dz,dy,shine] of pts){
  const ring=1+.42*Math.cos(5*a)+w*Math.sin(9*a+2.6*clock);
  let x=ring*Math.cos(3*a)+dx*spread,z=ring*Math.sin(3*a)+dz*spread;
  let y=.62*Math.sin(5*a)+w*Math.sin(7*a-2.1*clock)+dy*spread;
  [x,z]=[x*ca+z*sa,z*ca-x*sa];[y,z]=[y*cl-z*sl,y*sl+z*cl];
  const d=Math.max(0,Math.min(1,(z+1.6)/3.2)),r=(1+1.5*d)*ratio;
  g.globalAlpha=Math.min(1,(.14+1.1*d**1.6)*shine*(.65+.35*Math.sin(2*a-1.8*clock))*(.8+.8*loud));
  g.fillRect(px/2+x*scale-r/2,px/2+y*scale-r/2,r,r)}
 g.globalAlpha=1;
 const bar=$('bar').firstElementChild;bar.style.background=`rgb(${rgb})`;
 if(state==='thinking'){const at=(now*.0008)%1.3;bar.style.marginLeft=Math.max(0,at-.3)*100+'%';bar.style.width=(Math.min(1,at)-Math.max(0,at-.3))*100+'%'}
 else{bar.style.marginLeft=0;bar.style.width=(state==='listening'&&waitFor?Math.max(0,1-(performance.now()-waitFrom)/waitFor)*100:0)+'%'}}
requestAnimationFrame(draw);
const tick=()=>$('clock').textContent=new Date().toLocaleTimeString([],{hour:'numeric',minute:'2-digit'});
tick();setInterval(tick,5000);
start();
"""

MANIFEST = json.dumps({
    "name": "F.R.I.D.A.Y", "short_name": "Friday", "start_url": "/", "id": "/",
    "display": "standalone", "orientation": "portrait",
    "background_color": "#080e14", "theme_color": "#080e14",
    "icons": [{"src": f"/icon-{s}.png", "sizes": f"{s}x{s}", "type": "image/png",
               "purpose": "any maskable"} for s in (192, 512)]})


@functools.lru_cache
def icon(size):
    """Her own light, as the app icon."""
    import numpy as np

    import eyes
    import light
    back = np.tile(np.array([8, 14, 20], np.float32), (size, size, 1))
    shape = light.Light(size)
    return eyes.png(shape.frame(back, np.array([46, 232, 214], np.float32), 0.35, 0.3, 1.2))


FILES = {
    "/": ("text/html; charset=utf-8", PAGE),
    "/style.css": ("text/css; charset=utf-8", STYLE),
    "/app.js": ("text/javascript; charset=utf-8", APP),
    "/worklet.js": ("text/javascript; charset=utf-8", WORKLET),
    "/manifest.json": ("application/manifest+json", MANIFEST),
    "/icon-192.png": ("image/png", lambda: icon(192)),
    "/icon-512.png": ("image/png", lambda: icon(512)),
}
