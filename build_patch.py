from pathlib import Path
p=Path('/mnt/data/gg_blitz_online/public/index.html')
s=p.read_text()
api=r'''
  // Публичный интерфейс для сетевого режима: состояние остаётся внутри этой мини-игры.
  function getPublicState(){
    const stage=!$('intro').classList.contains('hidden')?'intro':(!$('game').classList.contains('hidden')?'game':'results');
    return {stage,current,remaining,started,running,locked:earlyLocked,duration:durations[0],revealedAnswers,activeExplanation,timerStatus:$('timerStatus')?.textContent||''};
  }
  function applyPublicState(s){
    if(!s||typeof s!=='object')return;
    stopTimer();
    if(Number.isInteger(s.duration))durations.fill(Math.max(5,Math.min(300,s.duration)));
    if(Number.isInteger(s.current))current=Math.max(0,Math.min(2,s.current));
    if(s.stage==='intro'){
      $('intro').classList.remove('hidden');$('game').classList.add('hidden');$('results').classList.add('hidden');
      remaining=durations[current];started=false;earlyLocked=false;return;
    }
    if(s.stage==='game'){
      if($('game').classList.contains('hidden')||$('results').classList.contains('hidden')===false||Number($('game').dataset.round)!==current){
        showQuestion();$('game').dataset.round=String(current);
      }
      remaining=Math.max(0,Math.min(300,Number(s.remaining)||0));
      started=!!s.started;earlyLocked=!!s.locked;
      $('timerStatus').textContent=String(s.timerStatus||'');
      paintTimer();
      $('timerButton').disabled=true;$('earlyAnswerButton').disabled=true;$('nextButton').disabled=true;
      return;
    }
    if(s.stage==='results'){
      if($('results').classList.contains('hidden'))showResults();
      const target=Math.max(0,Math.min(3,Number(s.revealedAnswers)||0));
      while(revealedAnswers<target){$('resultGrid').children[revealedAnswers]?.click();}
      const explanation=Number.isInteger(s.activeExplanation)?s.activeExplanation:-1;
      if(activeExplanation!==explanation){
        if(activeExplanation>=0)$('resultGrid').children[activeExplanation]?.click();
        if(explanation>=0 && explanation<revealedAnswers)$('resultGrid').children[explanation]?.click();
      }
      $('resultGrid').querySelectorAll('button').forEach(b=>b.disabled=true);
    }
  }
  window.GGBlitz={getState:getPublicState,applyState:applyPublicState};
'''
needle='  renderSettings();\n})();'
if needle not in s: raise SystemExit('Could not find API insertion point')
s=s.replace(needle,api+'\n'+needle,1)
network_ui=r'''
<style>
#onlineLauncher{max-width:900px;margin:0 auto 22px;padding:22px;border:1px solid rgba(255,255,255,.13);border-radius:20px;background:linear-gradient(140deg,#17172b,#10101b);box-shadow:0 18px 55px #0005}
#onlineLauncher h2{margin:0 0 8px;font-size:23px}#onlineLauncher p{color:#c7c3da;line-height:1.6;margin:8px 0 14px}
.online-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px}.online-card{padding:14px;border:1px solid rgba(255,255,255,.12);border-radius:14px;background:#090914;min-width:0}.online-card label{display:block;color:#aaa7bf;font-size:12px;margin-bottom:6px}.online-card input{width:100%;padding:11px;border:1px solid #ffffff22;border-radius:10px;background:#18182a;color:#fff;margin-bottom:10px}.online-actions{display:flex;gap:9px;flex-wrap:wrap}.online-status{font-size:12px;color:#ffc86a;margin-top:10px;overflow-wrap:anywhere}.online-share{padding:12px;border-radius:12px;background:#ffffff0a;margin-top:12px;overflow-wrap:anywhere;display:none}.online-share code{white-space:normal;color:#65e4e4}.online-role{font-size:11px;color:#65e4e4;letter-spacing:.12em;text-transform:uppercase;font-weight:900;margin-bottom:8px}
@media(max-width:650px){.online-grid{grid-template-columns:1fr}#onlineLauncher{margin:0 0 14px;padding:16px}}
</style>
<section id="onlineLauncher">
  <div class="online-role">Онлайн-режим · общая игровая комната</div>
  <h2>Guilty Gear Blitz — играйте вместе</h2>
  <p>Создайте комнату для ведущего или подключитесь по коду. Ведущий управляет вопросами и таймером, остальные видят синхронную трансляцию игры в отдельной вкладке браузера.</p>
  <div class="online-grid">
    <div class="online-card">
      <strong>1. Адрес сервера</strong>
      <label for="serverAddress">URL опубликованного сервера (например, https://your-app.onrender.com)</label>
      <input id="serverAddress" type="url" placeholder="https://your-app.onrender.com" autocomplete="url">
      <div class="online-actions"><button class="primary" id="createOnlineRoom">Создать комнату (ведущий)</button></div>
    </div>
    <div class="online-card">
      <strong>2. Подключение игроков</strong>
      <label for="roomCodeInput">Код комнаты от ведущего</label>
      <input id="roomCodeInput" type="text" maxlength="8" placeholder="Например, A7K9Q2" autocapitalize="characters">
      <div class="online-actions"><button class="secondary" id="joinOnlineRoom">Открыть игру (игрок)</button></div>
    </div>
  </div>
  <div id="onlineStatus" class="online-status" role="status">Сначала опубликуйте сервер и вставьте его адрес.</div>
  <div id="onlineShare" class="online-share"><strong>Код и ссылка для игроков</strong><p>Передайте игрокам код комнаты или ссылку:</p><code id="onlineShareLink"></code><div class="online-actions" style="margin-top:10px"><button class="ghost" id="copyOnlineLink">Скопировать ссылку</button></div></div>
  <p class="footnote">Если кнопка не открывает вкладку из SIGame, разрешите всплывающие окна для приложения или скопируйте ссылку и откройте её вручную.</p>
</section>
<script>
(function(){
 const $=id=>document.getElementById(id);const params=new URLSearchParams(location.search);
 const room=params.get('room'),role=params.get('role'),token=params.get('token');
 const remoteMode=!!(room&&role);
 const panel=$('onlineLauncher');
 if(remoteMode){panel.classList.add('hidden');$('intro').classList.remove('hidden');}
 else{$('intro').classList.add('hidden');$('game').classList.add('hidden');$('results').classList.add('hidden');}
 const status=(t)=>{$('onlineStatus').textContent=t;};
 function cleanBase(){let v=$('serverAddress').value.trim();if(!v)throw new Error('Укажи адрес опубликованного сервера.');if(!/^https?:\/\//i.test(v))v='https://'+v;const u=new URL(v);if(u.protocol!=='https:'&&u.hostname!=='localhost'&&u.hostname!=='127.0.0.1')throw new Error('Для публичного сервера нужен HTTPS.');return u.origin;}
 function wsUrl(base){return base.replace(/^https:/,'wss:').replace(/^http:/,'ws:')+'/ws';}
 $('createOnlineRoom').addEventListener('click',()=>{
   let popup;try{popup=window.open('about:blank','_blank');const base=cleanBase();status('Подключаемся к серверу и создаём комнату…');const ws=new WebSocket(wsUrl(base));
     ws.onopen=()=>ws.send(JSON.stringify({type:'create'}));
     ws.onmessage=e=>{let m;try{m=JSON.parse(e.data)}catch{return}if(m.type==='created'){
       const target=base+'/?room='+encodeURIComponent(m.room)+'&role=host&token='+encodeURIComponent(m.token);
       $('roomCodeInput').value=m.room;$('onlineShare').style.display='block';$('onlineShareLink').textContent=target;
       if(popup)popup.location.href=target;else status('Комната создана. Открой ссылку ниже в новой вкладке.');
       status('Комната '+m.room+' создана. Ты — ведущий. Отправь игрокам код или ссылку.');ws.close();
     }else if(m.type==='error'){status(m.message||'Ошибка сервера.');if(popup)popup.close();ws.close();}};
     ws.onerror=()=>{status('Не удалось подключиться. Проверь адрес сервера и его доступность.');if(popup)popup.close();};
   }catch(err){if(popup)popup.close();status(err.message||'Не удалось создать комнату.');}
 });
 $('joinOnlineRoom').addEventListener('click',()=>{try{const base=cleanBase();const code=$('roomCodeInput').value.trim().toUpperCase();if(!/^[A-Z0-9]{6}$/.test(code))throw new Error('Код комнаты должен состоять из 6 символов.');window.open(base+'/?room='+encodeURIComponent(code)+'&role=viewer','_blank','noopener');}catch(err){status(err.message);}});
 $('copyOnlineLink').addEventListener('click',async()=>{try{await navigator.clipboard.writeText($('onlineShareLink').textContent);status('Ссылка скопирована.');}catch{status('Не удалось скопировать автоматически — выдели ссылку и скопируй её вручную.');}});
 if(!remoteMode)return;
 const isHost=role==='host'&&!!token;const controls=['timerButton','earlyAnswerButton','nextButton','startGame'];
 document.querySelector('.host-tag')?.remove();
 const roleBadge=document.createElement('div');roleBadge.className='host-tag';roleBadge.textContent=isHost?'Ведущий · управление включено':'Зритель · только просмотр';document.querySelector('.topline').append(roleBadge);
 if(!isHost){controls.forEach(id=>{const el=$(id);if(el)el.disabled=true;});$('globalDuration')?.setAttribute('disabled','disabled');}
 let socket=null,lastState='',connected=false,applying=false;
 function connect(){
   const base=location.origin;socket=new WebSocket(wsUrl(base));
   socket.onopen=()=>{socket.send(JSON.stringify(isHost?{type:'host',room,token}:{type:'join',room}));};
   socket.onmessage=e=>{let m;try{m=JSON.parse(e.data)}catch{return}
     if(m.type==='joined'||m.type==='hostReady'){connected=true;status('Подключено к комнате '+room+'.');if(m.state&&window.GGBlitz){applying=true;window.GGBlitz.applyState(m.state);applying=false;}}
     if(m.type==='state'&&!isHost&&window.GGBlitz){applying=true;window.GGBlitz.applyState(m.state);applying=false;}
     if(m.type==='error'){status(m.message||'Ошибка подключения.');}
   };
   socket.onclose=()=>{connected=false;status('Связь прервалась. Переподключаемся…');setTimeout(connect,2500);};
   socket.onerror=()=>{status('Нет связи с сервером.');};
 }
 function sendState(){if(!isHost||!connected||applying||!window.GGBlitz)return;const state=window.GGBlitz.getState();const raw=JSON.stringify(state);if(raw!==lastState){lastState=raw;socket.send(JSON.stringify({type:'sync',room,token,state}));}}
 if(!isHost){controls.forEach(id=>{const el=$(id);if(el)el.disabled=true;});}
 connect();
 if(isHost){setInterval(sendState,350);document.addEventListener('visibilitychange',()=>{if(!document.hidden)sendState();});}
})();
</script>
'''
# Insert network launcher immediately after opening body content, before the old local UI.
needle='<div class="shell">'
if needle not in s: raise SystemExit('Could not find shell insertion point')
s=s.replace(needle,network_ui+'\n'+needle,1)
p.write_text(s)
