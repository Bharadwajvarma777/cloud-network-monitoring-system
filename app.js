const $=id=>document.getElementById(id);let token='',busy=false,timer=null;
const formatTime=v=>v?new Date(v).toLocaleString():'—';
const fmt=v=>v===null||v===undefined?'—':Number(v).toFixed(2);
const tr=(body,values)=>{const row=document.createElement('tr');values.forEach(value=>{const cell=document.createElement('td');if(value instanceof Node)cell.append(value);else cell.textContent=value;row.append(cell)});body.append(row)};
const badge=s=>{let b=document.createElement('span');b.className='status '+s;b.textContent=s;return b};
async function request(url,data){const opts=data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-Monitor-Token':token},body:JSON.stringify(data)};const r=await fetch(url,opts);const j=await r.json();if(!r.ok)throw Error(j.error||'Request failed');return j}
async function refresh(){const s=await request('/api/state');token=s.token;const d=s.devices;$('total').textContent=d.length;['Online','Offline','Unknown'].forEach(k=>$(k.toLowerCase()).textContent=d.filter(x=>x.status===k).length);$('devices').replaceChildren();$('history').replaceChildren();
d.forEach(x=>{let remove=document.createElement('button');remove.textContent='Remove';remove.onclick=async()=>{if(confirm('Remove this endpoint and its history?'))try{await request('/api/remove',{id:x.id});await refresh()}catch(e){message(e.message)}};tr($('devices'),[x.name,x.host,x.method+(x.port?':'+x.port:''),badge(x.status),fmt(x.latency),formatTime(x.checked_at),remove])});s.history.forEach(x=>tr($('history'),[formatTime(x.checked_at),x.name,badge(x.status),fmt(x.latency),x.detail]));if(!d.length)tr($('devices'),['No endpoints yet']);if(!s.history.length)tr($('history'),['Run checks to collect results']);}
function message(m){$('message').textContent=m}
async function run(){if(busy)return;busy=true;$('check').disabled=true;message('Checking endpoints…');try{await request('/api/check',{});await refresh();message('Checks completed. Results saved locally.')}catch(e){message(e.message)}finally{busy=false;$('check').disabled=false}}
$('check').onclick=run;$('auto').onchange=()=>{clearInterval(timer);if($('auto').checked){run();timer=setInterval(run,30000)}};
$('method').onchange=()=>{$('port').disabled=$('method').value==='ICMP';$('port').required=!$('port').disabled};
$('add').onsubmit=async e=>{e.preventDefault();try{await request('/api/devices',{name:$('name').value,host:$('host').value,method:$('method').value,port:$('port').value});$('name').value='';$('host').value='';await refresh();message('Endpoint added. Run checks to collect its status.')}catch(e){message(e.message)}};
refresh().catch(e=>message(e.message));
