(() => {
 if(!['http:','https:'].includes(location.protocol))return;
 let id,stream,room,sendingState=false;
 async function post(path,data){const res=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await res.json();if(!res.ok)throw Error(result.message||'연결을 확인해 주세요.');return result;}
 const lan=window.HideoutLan={
  async send(type,value){if(!id||!room)return;if(type==='state'&&sendingState)return;if(type==='state')sendingState=true;try{await post('/lan/message',{id,type,round:room.round,...(type==='seat'?{seat:value}:type==='state'?{state:value}:{value})});}catch(e){if(['seat','swap','ready','start','reset'].includes(type))lan.onError?.(e.message);}finally{if(type==='state')sendingState=false;}},
  async connect(){const params=new URLSearchParams(location.hash.slice(1)),ticket=params.get('ticket');if(ticket){history.replaceState(null,'',location.pathname+location.search);try{await post('/lan/auth',{ticket});}catch(e){lan.onBrowse?.(e.message);return;}}lan.onBrowse?.();},
  async enter(create,data){const joined=await post(create?'/lan/create':'/lan/join',data);id=joined.id;room=null;document.dispatchEvent(new Event('hideout:joined'));
   stream=new EventSource('/lan/events?id='+encodeURIComponent(id));
   stream.addEventListener('room',event=>{room=JSON.parse(event.data);lan.onRoom?.(room);});
   for(const type of ['state','control','score'])stream.addEventListener(type,event=>lan['on'+type[0].toUpperCase()+type.slice(1)]?.(JSON.parse(event.data)));
   stream.addEventListener('notice',event=>lan.onError?.(JSON.parse(event.data).message));
   stream.onerror=()=>{stream.close();stream=null;id=room=null;lan.onDisconnect?.();lan.onBrowse?.('연결이 끊겼어요. 방을 선택해 다시 입장해 주세요.');};
  },
  async leave(){const previous=id;stream?.close();stream=null;id=room=null;if(previous)await post('/lan/leave',{id:previous}).catch(()=>{});lan.onDisconnect?.();lan.onBrowse?.();},
  async profile(name){return post('/lan/profile',{name});}
 };
 addEventListener('pagehide',()=>{if(id)navigator.sendBeacon('/lan/leave',new Blob([JSON.stringify({id})],{type:'application/json'}));});
})();
