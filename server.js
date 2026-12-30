'use strict';
const http = require('node:http');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const WebSocket = require('ws');

const PORT = Number(process.env.PORT || 10000);
const HOST = '0.0.0.0';
const PUBLIC = path.join(__dirname, 'public');
const rooms = new Map();
const ROOM_TTL = 8 * 60 * 60 * 1000;
const MAX_VIEWERS = 50;
const mime = { '.html':'text/html; charset=utf-8', '.js':'text/javascript; charset=utf-8', '.css':'text/css; charset=utf-8', '.png':'image/png', '.jpg':'image/jpeg', '.webp':'image/webp', '.svg':'image/svg+xml' };
const initialState = () => ({ stage:'intro', current:0, remaining:30, started:false, running:false, locked:false, duration:30, revealedAnswers:0, activeExplanation:-1, timerStatus:'' });
function send(ws, value) { if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(value)); }
function validCode(value) { return typeof value === 'string' && /^[A-Z0-9]{6}$/.test(value); }
function safeState(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return null;
  const stage = ['intro','game','results'].includes(value.stage) ? value.stage : 'intro';
  const num = (v, min, max, fallback) => Number.isFinite(Number(v)) ? Math.max(min, Math.min(max, Math.round(Number(v)))) : fallback;
  return { stage, current:num(value.current,0,2,0), remaining:num(value.remaining,0,300,30), started:!!value.started, running:!!value.running, locked:!!value.locked, duration:num(value.duration,5,300,30), revealedAnswers:num(value.revealedAnswers,0,3,0), activeExplanation:num(value.activeExplanation,-1,2,-1), timerStatus:typeof value.timerStatus==='string'?value.timerStatus.slice(0,240):'' };
}
function broadcast(room, payload) { for (const client of room.clients) send(client, payload); }
function expireRooms() { const now=Date.now(); for (const [code,room] of rooms) if(now-room.updatedAt>ROOM_TTL&&room.clients.size===0) rooms.delete(code); }
function makeCode() { const alphabet='ABCDEFGHJKLMNPQRSTUVWXYZ23456789'; let code; do { code=Array.from(crypto.randomBytes(6),b=>alphabet[b%alphabet.length]).join(''); } while(rooms.has(code)); return code; }
const server = http.createServer((req,res)=>{
  // Parse only the URL pathname so health checks keep working when a query
  // string (for example, ?utm_source=...) is appended by a browser or proxy.
  let pathname; try{pathname=decodeURIComponent(new URL(req.url,'http://localhost').pathname);}catch{res.writeHead(400);return res.end('Bad request');}
  if(pathname==='/health'){res.writeHead(200,{'content-type':'text/plain; charset=utf-8','cache-control':'no-store'});return res.end('ok');}
  if(pathname==='/')pathname='/index.html';
  const file=path.resolve(PUBLIC,'.'+pathname);
  if(!file.startsWith(PUBLIC+path.sep)&&file!==path.join(PUBLIC,'index.html')){res.writeHead(403);return res.end('Forbidden');}
  fs.readFile(file,(err,data)=>{if(err){res.writeHead(err.code==='ENOENT'?404:500);return res.end('Not found');}res.writeHead(200,{'content-type':mime[path.extname(file)]||'application/octet-stream','cache-control':path.extname(file)==='.html'?'no-cache':'public, max-age=3600','x-content-type-options':'nosniff'});res.end(data);});
});
const wss = new WebSocket.Server({server,path:'/ws',maxPayload:16*1024});
wss.on('connection',ws=>{
  ws.isAlive=true;ws.on('pong',()=>{ws.isAlive=true;});
  ws.on('message',raw=>{
    let msg;try{msg=JSON.parse(raw.toString());}catch{return send(ws,{type:'error',message:'Некорректное сообщение.'});}
    if(!msg||typeof msg.type!=='string')return;
    if(msg.type==='create'){
      expireRooms();if(rooms.size>=300)return send(ws,{type:'error',message:'Сейчас слишком много активных комнат. Попробуйте позже.'});
      const code=makeCode(),token=crypto.randomBytes(32).toString('hex');rooms.set(code,{token,state:initialState(),clients:new Set(),updatedAt:Date.now()});return send(ws,{type:'created',room:code,token});
    }
    if(msg.type==='join'){
      const code=String(msg.room||'').toUpperCase(),room=rooms.get(code);if(!validCode(code)||!room)return send(ws,{type:'error',message:'Комната не найдена. Проверь код или попроси ведущего создать новую.'});
      const viewers=[...room.clients].filter(c=>c.role==='viewer'&&c.readyState===WebSocket.OPEN).length;if(viewers>=MAX_VIEWERS)return send(ws,{type:'error',message:'В комнате достигнут лимит зрителей.'});
      ws.room=code;ws.role='viewer';room.clients.add(ws);room.updatedAt=Date.now();return send(ws,{type:'joined',state:room.state});
    }
    if(msg.type==='host'){
      const code=String(msg.room||'').toUpperCase(),room=rooms.get(code),provided=typeof msg.token==='string'?Buffer.from(msg.token):Buffer.alloc(0),expected=room?Buffer.from(room.token):Buffer.alloc(0);
      if(!validCode(code)||!room||provided.length!==expected.length||!crypto.timingSafeEqual(provided,expected))return send(ws,{type:'error',message:'Не удалось подтвердить права ведущего. Откройте ссылку ведущего заново.'});
      for(const client of room.clients)if(client.role==='host'&&client!==ws){send(client,{type:'error',message:'Ведущий подключился в другой вкладке.'});client.close();}
      ws.room=code;ws.role='host';room.clients.add(ws);room.updatedAt=Date.now();return send(ws,{type:'hostReady',state:room.state});
    }
    if(msg.type==='sync'){
      const code=String(msg.room||'').toUpperCase(),room=rooms.get(code),provided=typeof msg.token==='string'?Buffer.from(msg.token):Buffer.alloc(0),expected=room?Buffer.from(room.token):Buffer.alloc(0);
      if(!room||ws.role!=='host'||ws.room!==code||provided.length!==expected.length||!crypto.timingSafeEqual(provided,expected))return send(ws,{type:'error',message:'Синхронизация отклонена: нет прав ведущего.'});
      const state=safeState(msg.state);if(!state)return;room.state=state;room.updatedAt=Date.now();broadcast(room,{type:'state',state});
    }
  });
  ws.on('close',()=>{const room=rooms.get(ws.room);if(room){room.clients.delete(ws);room.updatedAt=Date.now();}});
});
const heartbeat=setInterval(()=>{for(const ws of wss.clients){if(!ws.isAlive){ws.terminate();continue;}ws.isAlive=false;ws.ping();}expireRooms();},30000);
server.on('close',()=>clearInterval(heartbeat));
server.listen(PORT,HOST,()=>console.log(`Guilty Gear Blitz server listening on ${HOST}:${PORT}`));
