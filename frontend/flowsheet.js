'use strict';
function drawFlowsheet(data,animate){
 const p=data.plant,c=data.input,dual=c.topology!=='single',lines=p?.lines||[],r=p?.regenerator;
 if(!p){$('flowsheet').innerHTML='<p style="padding:16px">Нет подтверждённого расчётного режима для схемы.</p>';return;}
 let svg=`<svg viewBox="0 0 1120 630" xmlns="http://www.w3.org/2000/svg" role="group" aria-label="Технологическая схема осушки"><defs><pattern id="mesh" width="20" height="20" patternUnits="userSpaceOnUse"><path d="M20 0H0V20" fill="none" stroke="var(--grid)" stroke-width=".6"/></pattern>${['wet','dry','lean','water','off'].map(k=>`<marker id="ar-${k}" viewBox="0 0 10 8" markerWidth="7" markerHeight="7" refX="9" refY="4" orient="auto"><path d="M0 0L10 4L0 8Z" fill="var(--${k==='off'?'muted':k})"/></marker>`).join('')}</defs><rect width="1120" height="630" fill="url(#mesh)"/><text x="24" y="28" class="minor">ГАЗОВЫЙ КОНТУР</text><text x="24" y="380" class="minor">КОНТУР РЕГЕНЕРАЦИИ ДЭГ</text><path d="M18 357H1102" stroke="var(--border)" stroke-dasharray="6 5"/>`;
 const pipe=(d,k,arrow=true)=>{if((k==='lean'&&r.lean_flow_kg_h===0)||(k==='water'&&r.water_kg_h===0))k='off';svg+=`<path class="pipe ${k}" d="${d}" ${arrow?`marker-end="url(#ar-${k})"`:''}/>${animate&&k!=='off'?`<path class="moving" d="${d}"/>`:''}`};
 const group=(id,label,body,cls='')=>{svg+=`<g class="hit ${cls}" role="button" tabindex="0" data-device="${id}" aria-label="${esc(label)}"><title>${esc(label)}</title>${body}</g>`};
 const text=(x,y,s,cls='',anchor='start')=>`<text x="${x}" y="${y}" class="${cls}" text-anchor="${anchor}">${esc(s)}</text>`;
 const box=(id,x,y,w,title,rows)=>group(id,title,`<rect class="label-bg" x="${x}" y="${y}" width="${w}" height="${28+rows.length*17}" rx="6"/>${text(x+9,y+19,title,'tag')}${rows.map((s,i)=>text(x+9,y+38+i*17,s,'minor')).join('')}`);
 const equip=(id,x,y,w,h,tag,name,kind='rect',extra='',cls='concept')=>{let b=kind==='vessel'?`<rect class="equip" x="${x}" y="${y}" width="${w}" height="${h}" rx="${w/2}"/>`:kind==='circle'?`<circle class="equip" cx="${x+w/2}" cy="${y+h/2}" r="${w/2}"/>`:`<rect class="equip" x="${x}" y="${y}" width="${w}" height="${h}" rx="8"/>`;group(id,`${tag} ${name}`,b+extra+text(x+w/2,y+h+16,tag,'tag','middle')+text(x+w/2,y+h+30,name,'minor','middle'),cls)};
 const positions=dual?[350,585]:[445];
 const feedY=225;
 pipe('M20 225H116','wet');pipe('M174 225H240','wet',false);
 equip('S',116,182,58,86,'С-101*','Сепаратор','vessel','<path d="M120 244H170" stroke="var(--wet)" stroke-width="2"/>');
 box('feed',20,43,196,'G-01 / Входной газ',[`Q: ${fmt(c.q,2)} млн ст. м³/сут`,`P: ${fmt(c.pressure,2)} МПа абс.`,`T: ${fmt(c.gas_temp,1)} °C`,`ТТР: ${val(p?.inlet_point_c,'°C')}`,`W: ${val(p?.inlet_w,'г/м³',3)}`]);
 // Gas manifold and rich/lean headers. Gas inlet approaches each column from left.
 const dot=(x,y,k)=>svg+=`<circle cx="${x}" cy="${y}" r="3.2" fill="var(--${k})" stroke="var(--panel)" stroke-width="1"/>`;
 const plugY=(x,y)=>svg+=`<path d="M${x-5} ${y}H${x+5}" stroke="var(--muted)" stroke-width="2.4" opacity=".65" fill="none"/>`;
 const plugX=(x,y)=>svg+=`<path d="M${x} ${y-5}V${y+5}" stroke="var(--muted)" stroke-width="2.4" opacity=".65" fill="none"/>`;
 const hseg=(xa,xb,y,k)=>{
  if(k!=='off'){pipe(`M${xa} ${y}H${xb}`,k,false);return;}
  const a=Math.min(xa,xb)+6,b=Math.max(xa,xb)-6;
  if(b>a){pipe(`M${a} ${y}H${b}`,'off',false);plugX(a,y);plugX(b,y);}
 };
 positions.forEach((x,i)=>{
  const l=lines[i],active=l?l.active:(c.topology==='reserve_a'?i===0:c.topology==='reserve_b'?i===1:true),a=l?.absorber,tag=i?'А-102':'А-101',w=76;
  if(i===0){
   if(active)pipe(`M240 ${feedY}H${x}`,'wet');
   else{pipe(`M246 ${feedY}H${x}`,'off');plugX(246,feedY);}
  }else{
   if(active)pipe(`M240 ${feedY}V310H${x-25}V${feedY}H${x}`,'wet');
   else{pipe(`M240 ${feedY+6}V310H${x-25}V${feedY}H${x}`,'off');plugY(240,feedY+6);}
  }
  if(active){
   pipe(`M${x+38} 112V72`,'dry',false);dot(x+38,72,'dry');
  }else{
   pipe(`M${x+38} 112V78`,'off',false);plugY(x+38,78);
  }
  if(active&&l?.lean_flow_kg_h!==0){
   pipe(`M${x+38} 280V337`,'lean',false);dot(x+38,337,'lean');
  }else{
   pipe(`M${x+38} 280V331`,'off',false);plugY(x+38,331);
  }
  // Lean branches routed through a dedicated return header, above the inlet.
  if(active&&l?.lean_flow_kg_h!==0){
   pipe(`M${x+100} 95V133H${x+w}`,'lean');dot(x+100,95,'lean');
  }else{
   pipe(`M${x+100} 101V133H${x+w}`,'off');plugY(x+100,101);
  }
  let body=`<rect class="equip" x="${x}" y="112" width="76" height="168" rx="34"/>`;
  for(let y=149;y<258;y+=22)body+=`<path d="M${x+10} ${y}H${x+66}" stroke="var(--muted)" stroke-width="1.3" stroke-dasharray="9 3"/>`;
  if(active)body+=`<path d="M${x+24} 250V145" stroke="var(--wet)" stroke-width="2" marker-end="url(#ar-wet)"/>`;if(active&&l?.lean_flow_kg_h>0)body+=`<path d="M${x+51} 145V250" stroke="var(--lean)" stroke-width="2" marker-end="url(#ar-lean)"/>`;
  body+=text(x+38,293,tag,'tag','middle')+text(x+38,307,active?'Абсорбер':'Отключён','minor','middle');group(`A${i+1}`,tag,body,`${!active?'inactive':''} ${l?.load_pct>100?'over':''}`);
  box(`gas${i+1}`,x-100,3,150,`${tag} / Газ`,[active?`Q: ${fmt(l?.gas_flow_std_m3_day/1e6,2)} млн м³/сут`:'Нет потока',`ТТР: ${val(a?.outlet_point_c,'°C')}`]);
  box(`deg${i+1}`,x+82,166,130,`${tag} / Режим`,[`ДЭГ: ${val(l?.lean_flow_kg_h/1000,'т/ч')}`,`C нас.: ${val(a?.rich_pct,'%')}`,`Нагрузка: ${val(l?.load_pct,'%',1)}`]);
 });
 if(dual&&lines[0]?.active&&lines[1]?.active)dot(240,feedY,'wet');
 if(dual)hseg(positions[0]+38,positions[1]+38,72,lines[0]?.active===false?'off':'dry');pipe(`M${positions.at(-1)+38} 72H1100`,'dry');box('out',866,3,230,'G-04 / Осушенный газ',[`ТТР: ${val(p?.outlet_point_c,'°C')}`,`W: ${val(p?.outlet_w,'г/м³',3)}`]);
 if(dual)hseg(positions[0]+38,positions[1]+38,337,lines[0]?.lean_flow_kg_h===0?'off':'lean');pipe(`M${positions.at(-1)+38} 337H745`,r?.rich_flow_kg_h===0?'off':'lean');
 if(dual)hseg(positions[1]+100,positions[0]+100,95,lines[0]?.lean_flow_kg_h===0?'off':'lean');pipe(`M1010 95H${positions.at(-1)+100}`,r?.lean_flow_kg_h===0?'off':'lean',false);
 // Rich stream to pressure reduction, flash and filter, then two independent exchanger ports.
 pipe('M745 337V414H697','lean');
 group('V','К-101 редуцирование',`<path class="equip" d="M670 403L695 425V403L670 425Z"/>${text(682,442,'К-101*','tag','middle')}`,'concept');
 pipe('M670 414H621','lean');equip('D',565,384,56,60,'Д-101*','Дегазатор','vessel');pipe('M565 414H509','lean');equip('F',459,394,50,40,'Ф-101*','Фильтр','rect','<path d="M469 405L499 423M469 423L499 405" stroke="var(--muted)"/>');pipe('M459 414H396','lean');
 // Heat exchanger T-101 has separate hot/cold lines, no physical mixing.
 group('T','Т-101 рекуператор',`<rect class="equip" x="304" y="392" width="92" height="145" rx="9"/><path d="M396 414H304M304 515H396" stroke="var(--lean)" stroke-width="3" marker-end="url(#ar-lean)"/><path d="M326 438L374 488M374 438L326 488" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="3 4"/>${text(350,466,'Т-101','tag','middle')}${text(350,553,'Рекуператор','minor','middle')}`);
 pipe('M304 414H233','lean');equip('R',112,397,121,96,'Р-101','Регенератор','rect',`<path d="M124 470Q135 449 146 470T168 470T190 470T212 470" stroke="var(--lean)" stroke-width="2" fill="none"/>${text(172,422,val(r?.net_heat_kw,'кВт',1),'tag','middle')}${text(172,437,'оценка тепла','minor','middle')}`,'');
 pipe('M140 397V391H24','water');box('water',20,298,187,'W-01 / Вода',[val(p?.water_kg_h,'кг/ч')]);
 pipe('M233 479H241V515H253','lean');equip('B',253,491,42,48,'Е-101*','Сборник','vessel');pipe('M295 515H304','lean');pipe('M396 515H475','lean');
 equip('P',475,498,34,34,'Н-101*','Насос','circle','<path d="M487 507L500 515L487 523Z" fill="var(--muted)"/>');pipe('M509 515H575','lean');equip('C',575,495,40,40,'Х-101*','Охладитель','circle','<path d="M585 523L590 507L598 523L605 507" stroke="var(--wet)" stroke-width="1.5" fill="none"/>');pipe('M615 515H1010V95','lean',true);
 box('rich',766,369,226,'L-01 / Насыщенный ДЭГ',[`L: ${val(r?.rich_flow_kg_h,'кг/ч')}`,`C: ${val(r?.rich_pct,'%')}`]);box('lean',766,535,226,'L-02 / Тощий ДЭГ',[`L: ${val(r?.lean_flow_kg_h,'кг/ч')}`,`C: ${val(r?.lean_pct,'%')}`,`T контакта: ${val(c.contact_temp,'°C',1)}`]);
 svg+='</svg>';$('flowsheet').innerHTML=svg;for(const e of $('flowsheet').querySelectorAll('[data-device]')){const show=()=>renderDetail(e.dataset.device);e.addEventListener('click',show);e.addEventListener('keydown',v=>{if(v.key==='Enter'||v.key===' '){v.preventDefault();show()}})}
}
