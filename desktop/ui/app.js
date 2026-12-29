const h=React.createElement, {useState,useEffect}=React;
const invoke=window.__TAURI__.core.invoke;
const paths={
  classic:'M3 4h18v16H3z M9 4v16 M3 9h6',
  market:'M3 18l6-7 4 3 8-10 M15 4h6v6',
  settings:'M3 6h7m4 0h7M3 18h11m4 0h3M3 12h2m4 0h12 M10 4h4v4h-4z M14 16h4v4h-4z M5 10h4v4H5z',
  diagnostics:'M2 12h5l3-8 4 16 3-8h5',
  maps:'M2 5l7-2 6 3 7-2v15l-7 2-6-3-7 2z M9 3v15 M15 6v15',
  army:'M4 3l4 1 12 13-3 3L4 7z M14 19l5-5 M4 20l5-5 M4 14l6 6 M14 8l4-4 3-1-1 4-4 4',
  temple:'M2 9l10-6 10 6z M5 12v6 M12 12v6 M19 12v6 M3 21h18',
  compact:'M3 3h18v18H3z M11 12h7v6h-7z',
  refresh:'M20 6v6h-6 M20 12a8 8 0 1 0-2 6',
  home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z'
};
function icon(id){return h('svg',{viewBox:'0 0 24 24',width:19,height:19,fill:'none',stroke:'currentColor',strokeWidth:1.6,strokeLinecap:'round',strokeLinejoin:'round'},h('path',{d:paths[id]}))}
const box=(cls,...children)=>h('div',{className:cls},...children);
function App(){
 const [s,set]=useState(null), [mini,mode]=useState(false),[base,choose]=useState(0),[qty,type]=useState('1'),[error,fail]=useState(false);
 const t=(ru,en)=>s?.lang==='en'?en:ru;
 async function resize(enabled){try{await invoke('compact',{enabled});mode(enabled)}catch{fail(true)}}
 useEffect(()=>{
   let first=true;
   const update=async()=>{try{const data=await invoke('snapshot');set(data);fail(false);if(first){first=false;await resize(false)}}catch{fail(true)}};
   update();const id=setInterval(update,1000);return ()=>clearInterval(id)
 },[]);
 if(!s)return null;
 function button(id,text,cls='',end=null,disabled=false){
  return h('button',{className:cls,disabled,onClick:()=>id==='compact'?resize(!mini):invoke('action',{name:id}).catch(()=>fail(true))},icon(id),text,end)
 }
 const names=[t('Божественная сфера','Divine Orb'),t('Сфера хаоса','Chaos Orb'),t('Сфера возвышения','Exalted Orb')];
 const unit=s.rates[base]?base:0;
 const num=Number(qty.replace(',','.'));
 const orbs=names.map((name,i)=>{
   const value=num*s.rates[i]/s.rates[unit];
   return h('button',{key:name,className:'orb '+(unit===i?'selected':''),onClick:()=>choose(i),title:name},
    h('img',{src:['divine','chaos','exalted'][i]+'-orb.webp',alt:''}),
    box('number',value>0&&Number.isFinite(value)?value.toLocaleString(s.lang,{maximumSignificantDigits:6}):'—',!mini&&h('small',null,name)))
 });
 if(mini)return box('mini',box('between',h('strong',null,qty+' × '+names[unit]),button('compact',t('Развернуть','Expand'))),box('orbs',...orbs));
 const key=i=>h('kbd',null,s.keys[i]);
 return box('shell',
 h('aside',null,box('brand',h('img',{src:'icon.ico',alt:''}),box('', 'Orb Price',h('br'),'Vision')),
 box('active',icon('home'),t('Обзор','Overview')),button('market',t('Рынок','Market')),button('maps',t('Моды карт','Map mods')),
 h('small',null,t('ПЛАНИРОВАНИЕ','PLANNING')),button('army',t('Армия','Army')),button('temple',t('Храм Атзири','Atziri’s Temple')),
 box('spacer'),button('diagnostics',t('Диагностика','Diagnostics')),button('settings',t('Настройки','Settings')),button('classic',t('Классический вид','Classic view')),h('footer',null,'2.9.0   /   PREVIEW')),
 h('main',null,box('between',h('h1',null,t('Обзор','Overview')),button('compact',t('Компактный HUD','Compact HUD'),'quiet')),
 box('sub',h('span',null,s.league),'   /   ',s.items.toLocaleString(s.lang),t(' предметов',' items')),
 error&&box('warning',t('Связь с приложением потеряна','Connection lost')),
 box('panel',box('between',h('h2',null,t('Курс обмена','Exchange rates')),box('age','poe.ninja   ·   ',s.busy?t('Обновление…','Refreshing…'):s.age)),
 box('orbs',...orbs),
 box('between',h('label',null,h('input',{value:qty,inputMode:'decimal',maxLength:10,onChange:e=>{if(/^\d*[.,]?\d*$/.test(e.target.value))type(e.target.value)}}),names[unit]),
 button('refresh',t('Обновить цены','Refresh prices'),'primary',null,s.busy||!s.online))),
 h('h2',null,t('Инструменты','Tools')),
 box('tools',button('army',t('Расстановка армии','Army placement'),'tool',key(2)),button('temple',t('Маршрут Храма','Temple route'),'tool',key(3))),
 box('shortcuts',key(0),t('Оценка предмета','Price check'),key(1),t('Сканирование наград','Scan rewards'))))
}
ReactDOM.createRoot(document.getElementById('root')).render(h(App));