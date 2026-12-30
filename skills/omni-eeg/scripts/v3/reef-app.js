const scene = (() => {
  const $=q=>document.querySelector(q), canvas=$('canvas'), c=canvas.getContext('2d');
  $('#chapter').textContent='PELAGIC   /   01';
  $('h1').textContent='深海拾光';
  $('#caption').textContent='已收集  /  共 8 枚';
  $('#hint').textContent='点击水面或按 ↑ ↓ 调整深度。信号节律越强，拾光范围越大。';
  const restart=document.createElement('button');
  restart.textContent='重新出航'; $('nav').append(restart);
  let score, depth, target, time, phase, radius, active=false,terminated=false;
  const TAU=Math.PI*2;
  function init() { score=0; depth=target=350; time=phase=0; radius=36; }
  restart.onclick=()=>{if(!terminated)init()}; init();
  canvas.onpointerdown=e=>{ if(terminated)return; target=Math.max(175,Math.min(508,690*e.clientY/innerHeight)); };
  window.addEventListener('keydown',e=>{
    if (!terminated && (e.key==='ArrowUp'||e.key==='ArrowDown')) target=Math.max(175,Math.min(508,target+(e.key==='ArrowUp'?-75:75)));
  });
  function ellipse(x,y,w,h,color){
    c.fillStyle=color;c.beginPath();c.ellipse(x,y,w,h,0,0,TAU);c.fill();
  }
  function line(x,y,X,Y,color,width){
    c.strokeStyle=color;c.lineWidth=width;c.beginPath();c.moveTo(x,y);c.lineTo(X,Y);c.stroke();
  }
  function paint(){
    c.clearRect(0,0,1200,690);
    const angle=Math.sin(time*.45)*70;
    for(let i=0;i<7;i++){
      const x=i*210-110+angle;
      c.fillStyle='rgba(183,248,237,.038)';c.beginPath();c.moveTo(x,0);c.lineTo(x+65,0);c.lineTo(x-180,600);c.lineTo(x-350,600);c.fill();
    }
    for(let i=0;i<96;i++){
      const x=(i*173-time*(9+i%12)%1300+1300)%1300;
      ellipse(x,70+(i*137)%470+7*Math.sin(i+time),1+i%3,1+i%3,'#cfffdc66');
    }
    for(let i=0;i<12;i++){
      const x=(1200+i*58-time*24%2160+2160)%2160,y=170+Math.sin(i*2+time)*34;
      ellipse(x,y,13,4,'#132b4566');line(x+8,y,x+19,y+5,'#132b4566',4);
    }
    for(let i=0;i<3;i++){
      c.fillStyle=['#194962','#10334d','#0a263f'][i];
      c.beginPath();c.moveTo(0,710);
      for(let x=0;x<1230;x+=12)c.lineTo(x,566+41*i+24*Math.sin((x+time*19)/97+i)+11*Math.sin(x/29+i));
      c.lineTo(1230,710);c.fill();
    }
    for(let i=0;i<56;i++){
      const x=i*24-28, y=627+19*Math.sin(i), h=25+(i*39)%80, sway=Math.sin(i+time)*10;
      c.lineCap='round';line(x,y,x+sway,y-h,'#147477',5);
      for(let n=1;n<5;n++)line(x+sway*n/5,y-h*n/5,x+sway*n/5+(n%2?14:-14),y-h*n/5-13,'#239291',5);
    }
    const orbX=1220-phase*1070,orbY=315+120*Math.sin(2.3*(score+1)+time*.8);
    if(score<8){
      c.shadowColor='#ffd776';c.shadowBlur=28;
      ellipse(orbX,orbY,24,24,'#ffe68535');ellipse(orbX,orbY,14,14,'#ffd981');ellipse(orbX-3,orbY-3,5,5,'#ffffdd');
      c.shadowBlur=0;
    }
    const y=depth;
    ellipse(252,y,radius,radius,'#93f3dd22');
    c.strokeStyle='#abffe288';c.lineWidth=2;c.beginPath();c.arc(252,y,radius,0,TAU);c.stroke();
    for(let i=1;i<7;i++)ellipse(183-i*15,y-4+Math.sin(i+time*3)*9,8-i,8-i,'#baffff88');
    line(214,y,182,y,'#ff8d58',12);line(181,y-15,181,y+15,'#f8bc78',8);
    line(243,y-13,242,y-41,'#ffbc68',8);line(242,y-41,256,y-41,'#ffe0a5',7);
    ellipse(249,y,54,30,'#f97d53');ellipse(252,y-6,50,22,'#ffbd69');
    ellipse(271,y-4,18,18,'#fff2c1');ellipse(271,y-4,13,13,'#165374');ellipse(275,y-9,5,4,'#c6fbf1');
    $('#readout').textContent=String(score).padStart(2,'0');
    if(!active||score===8){
      c.fillStyle='#fff9e6';c.textAlign='center';c.font='600 28px sans-serif';
      c.fillText(score===8?'八枚光珠已归舱':'等待信号',655,332);
    }
  }
  function tick(){
    if(active&&score<8)depth+=(target-depth)*.12;
    paint();requestAnimationFrame(tick);
  }
  tick();
  return {
    update([strength],dt){
      if(terminated)return;active=true;if(score===8)return;
      time+=dt;phase+=dt/3.6;radius=55+strength*65;
      const d=Math.hypot(1220-phase*1070-252,315+120*Math.sin(2.3*(score+1)+time*.8)-depth);
      if(d<radius+12){score++;phase=0;}
      else if(phase>1.15)phase=0;
    },
    stop(){active=false;radius=36;},
    terminate(){terminated=true;active=false;init();restart.disabled=true;$('#hint').textContent='本局已结束，请重新选择设备并授权。';paint();}
  };
})();
