const h=React.createElement, {useState,useEffect}=React;
const invoke=window.__TAURI__.core.invoke;
const paths={
  appraisal:'M16 10a6 6 0 1 1-12 0 6 6 0 1 1 12 0 M15 15l6 6',
  welcome:'M12 3a9 9 0 1 1-.01 0 M12 11v6 M12 7v1',
  theme:'M12 3a9 9 0 1 1-.01 0 M12 3v18 M8 5v14 M5 8v8',
  labels:'M3 4h9l9 9-8 8-10-10z M8 8v1',
  deals:'M3 8h17l-5-5 M21 16H4l5 5',
  modules:'M4 6h16M4 18h16M7 3v6M17 15v6',
  hotkeys:'M2 5h20v14H2z M6 9h1m4 0h1m4 0h1M7 15h10',
  tray:'M4 18h16M12 3v11l-5-5m5 5 5-5',
  pause:'M8 5v14M16 5v14', nextmap:'M5 12h14M12 5l7 7-7 7',
  clipboard:'M8 5H5v16h14V5h-3M8 3h8v5H8z M9 13h6 M9 17h4',
  trade:'M14 4h6v6M20 4l-9 9M9 5H4v15h15v-5',
  panels:'M3 4h18v16H3z M9 4v16 M3 9h6',
  classic:'M3 4h18v16H3z M9 4v16 M3 9h6',
  market:'M3 18l6-7 4 3 8-10 M15 4h6v6',
  settings:'M3 6h7m4 0h7M3 18h11m4 0h3M3 12h2m4 0h12 M10 4h4v4h-4z M14 16h4v4h-4z M5 10h4v4H5z',
  diagnostics:'M2 12h5l3-8 4 16 3-8h5',
  maps:'M2 5l7-2 6 3 7-2v15l-7 2-6-3-7 2z M9 3v15 M15 6v15',
  army:'M4 3l4 1 12 13-3 3L4 7z M14 19l5-5 M4 20l5-5 M4 14l6 6 M14 8l4-4 3-1-1 4-4 4',
  temple:'M2 9l10-6 10 6z M5 12v6 M12 12v6 M19 12v6 M3 21h18',
  compact:'M3 3h18v18H3z M11 12h7v6h-7z',
  connect:'M9 15l6-6 M8 10l-3 3a4 4 0 0 0 6 6l3-3 M16 14l3-3a4 4 0 0 0-6-6l-3 3',
  refresh:'M20 6v6h-6 M20 12a8 8 0 1 0-2 6',
  home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z'
};
function icon(id){return h('svg',{viewBox:'0 0 24 24',width:19,height:19,fill:'none',stroke:'currentColor',strokeWidth:1.6,strokeLinecap:'round',strokeLinejoin:'round'},h('path',{d:paths[id]}))}
const box=(cls,...children)=>h('div',{className:cls},...children);
function App(){
 const [s,set]=useState(null), [base,choose]=useState(0),[qty,type]=useState('1'),[error,fail]=useState(false);
 const [later,defer]=useState(null);
 const t=(ru,en)=>s?.lang==='en'?en:ru;
 const send=name=>invoke('action',{name}).catch(()=>fail(true));
 useEffect(()=>{
   let first=true, timer, last;
   const update=async()=>{
    try{
     const data=await invoke('snapshot'), json=JSON.stringify(data);
     if(last!==json){last=json;set(data)}
     fail(false);
     if(first){await invoke('ready');first=false}
    }catch{fail(true)}
    timer=setTimeout(update,document.hidden?2000:450);
   };
   const keys=e=>{if(e.ctrlKey&&e.code==='KeyK'){e.preventDefault();send('commands')}};
   addEventListener('keydown',keys);update();
   return ()=>{clearTimeout(timer);removeEventListener('keydown',keys)}
 },[]);
 if(!s)return null;
 const mini=s.mini;
 document.documentElement.lang=s.lang;
 document.body.style.zoom=mini?1:s.scale;document.body.style.setProperty('--scale',mini?1:s.scale);
 document.body.className=s.motion?'':'still';
 ['bg','side','panel','ink','accent','soft','violet','mint'].forEach((k,i)=>document.body.style.setProperty('--'+k,s.colors[i]));
 function button(id,text,cls='',end=null,disabled=false){
  return h('button',{className:cls+(s.page===id?' active':''),disabled,onClick:()=>send(mini&&id==='compact'?'expand':id)},icon(id),text,end)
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
 const nav=h('aside',null,box('brand',h('img',{src:'orb.png',alt:''}),box('', 'Orb Price',h('br'),'Vision')),
 button('home',t('Обзор','Overview')),button('market',t('Рынок','Market')),button('appraisal',t('Оценка','Appraisal')),
 button('labels',t('Ценники','Price labels')),button('deals',t('Обмен','Exchange')),button('maps',t('Моды карт','Map mods')),
 button('army',t('Армия','Army')),button('temple',t('Храм Атзири','Atziri’s Temple')),
 box('divider'),button('modules',t('Модули','Modules')),button('theme',t('Тема','Theme')),button('settings',t('Настройки','Settings')),
 button('diagnostics',t('Диагностика','Diagnostics')),button('welcome',t('Первый запуск','First steps')),
 box('spacer'),button('hotkeys',t('Горячие клавиши','Hotkeys')),button('tray',t('В трей','To tray')),
 h('button',{className:s.update?'version available':'version',onClick:()=>send('version')},s.update?t('Доступна ','Available ')+s.update:'v3.4.1   ·   Windows x64'));
 if(s.page!=='home'||s.commands)return nav;
 return box('shell',nav,
 h('main',null,box('between',h('h1',null,t('Обзор','Overview')),button('compact',t('Компактный HUD','Compact HUD'),'quiet')),
 box('sub statusline',h('span',{className:s.game?'connected':''},s.game?t('●  Игра найдена','●  Game found'):t('○  Игра не найдена','○  Game not found')),h('span',null,s.league),h('span',null,s.items.toLocaleString(s.lang),t(' предметов',' items'))),
 s.update&&later!==s.update&&h('section',{role:'status',className:'release'},icon('refresh'),h('strong',null,t('Новая версия ','New release ')+s.update),h('button',{onClick:()=>send('version')},t('Открыть GitHub','Open GitHub')),h('button',{onClick:()=>defer(s.update)},t('Позже','Later'))),
 error&&box('warning',t('Связь с приложением потеряна','Connection lost')),
 box('panel',box('between',h('h2',null,t('Курс обмена','Exchange rates')),h('span',{className:'age'+(s.notice?' feedback':''),role:'status'},'poe.ninja   ·   ',s.busy?t('Обновление…','Refreshing…'):s.notice||s.age)),
 box('orbs',...orbs),
 box('between price-actions',h('label',null,h('input',{value:qty,inputMode:'decimal',maxLength:10,onChange:e=>{if(/^\d*[.,]?\d*$/.test(e.target.value))type(e.target.value)}}),names[unit]),
 box('price-buttons',button('connect',t('Подключиться к poe.ninja','Connect to poe.ninja'),'quiet',null,s.busy),
 button('refresh',t('Обновить цены','Refresh prices'),'primary',null,s.busy||!s.online)))),
 box('quick',button('clipboard',t('Предмет из буфера','Price clipboard')),button('exchange',t('Обмен','Exchange')),button('trade',t('Торговля','Trade')),button('panels',t('Окна и HUD','Windows & HUD'))),
 box('stats',box('stat',box('',h('small',null,t('Сессия','Session')),h('strong',null,s.session[0])),button('pause',s.paused?t('Продолжить','Resume'):t('Пауза','Pause'),'',null,!s.running)),box('stat',box('',h('small',null,t('Карта','Map')),h('strong',null,s.session[1])),button('nextmap',t('Следующая','Next map'),'',null,!s.game))),
 box('between sectionTitle',h('h2',null,t('Игровые панели','Game panels')),button('modules',t('Автоопределение','Auto-detect'),'quiet')),
 box('tools',...['army','temple'].map((id,i)=>button(id,box('tooltext',h('strong',null,i?t('Храм Атзири','Atziri’s Temple'):t('Армия','Army')),h('small',{className:s.detect[i]?'connected':''},s.detect[i]?t('●  Автоопределение','●  Auto-detect'):t('Ручной скан','Manual scan'))),'tool',key(i+2)))),
 box('shortcuts',key(0),t('Оценка предмета','Price check'),key(1),t('Сканирование наград','Scan rewards'))))
}
ReactDOM.createRoot(document.getElementById('root')).render(h(App));
