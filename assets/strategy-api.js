const B=modules["./board.ts"], R=modules["./rooms.ts"], P=modules["./plan.ts"], L=modules["./look.ts"];
const rooms=R.roomsOf();
function simulate(own,enemy){
 const indexes=own.map((s,i)=>s?i:-1).filter(i=>i>=0);
 const p=battle(own.filter(Boolean),enemy);
 return {order:p.from.map(i=>i==null?-1:indexes[i]),win:p.chance.win,lost:p.chance.lost,first:p.first[0]?.at,played:p.played};
}
function scanTemple(width,height,marks){
 return L.readConsole({width,height,data:pixels},L.refsOf(marks));
}
function rush(s){
 const board=s.board.map((k,i)=>s.unclear.includes(i)?"reward":k);
 const open=s.lit.length&&s.hand.some(c=>rooms[c.k].free)?s.lit:null;
 const v=B.read(rooms,board,B.moreOf(rooms,board,s.tier,s.exits),s.exits,open);
 const steps=P.plan(v,s.hand.map((c,n)=>({...c,n})),"rush",()=>null);
 const aims=P.aims(v).map(a=>({...a,gap:B.gap(v,a.cell),connected:v.inside.has(a.cell)}));
 return {steps,aims};
}
