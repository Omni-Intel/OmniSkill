const scene=(()=>{
  const $=q=>document.querySelector(q), c=$('canvas').getContext('2d');
  $('#chapter').textContent='ATMOSPHERE   /   02';
  $('h1').textContent='山间气候';
  $('#caption').textContent='空间投影  ·  纹理强度';
  $('#hint').textContent='点击天空移动光源。切换色调，观察十六路信号绘成的山脊。';
  let t=0,active=false,terminated=false,x=800,y=229,palette=0,v=[0,0,0,0];
  const colors=[['#ffd796','#df8493','#673d81','#17244e'],['#a2ffe2','#66c8d8','#38568c','#102a42']];
  const buttons=['晚霞','极光'].map((name,i)=>{
    const b=document.createElement('button');b.textContent=name;
    b.onclick=()=>{if(terminated)return;palette=i;buttons.forEach((btn,j)=>btn.setAttribute('aria-pressed',i===j));};
    $('nav').append(b);return b;
  });
  buttons[0].click();
  $('canvas').onpointerdown=e=>{if(terminated)return;x=1200*e.clientX/innerWidth;y=Math.max(120,Math.min(400,690*e.clientY/innerHeight));};
  function paint(){
    const [light,mist,far,near]=colors[palette];
    c.clearRect(0,0,1200,690);
    if(palette){c.fillStyle='#054b67a0';c.fillRect(0,0,1200,690);}
    let g=c.createRadialGradient(x,y,22,x,y,280+120*v[1]);
    g.addColorStop(0,light+'bc');g.addColorStop(1,light+'00');c.fillStyle=g;c.fillRect(0,0,1200,690);
    c.fillStyle=light;c.beginPath();c.arc(x,y,49+v[0]*55,0,Math.PI*2);c.fill();
    for(let i=0;i<84;i++){
      c.fillStyle=light+'99';c.fillRect((i*289)%1198,40+i*131%260,1+i%3,1+i%3);
    }
    for(let layer=0;layer<18;layer++){
      const p=layer/17;
      const height=293+p*315;
      c.beginPath();c.moveTo(0,710);
      for(let u=-3;u<=1205;u+=4){
        const a=u/146+t*.12+v[3]*1.5+p*5;
        c.lineTo(u,height+(27+37*v[0])*Math.sin(a)+
          (12+16*v[1])*Math.sin(a*2.5+p*3+t*.09)+
          (7+11*v[2])*Math.cos(a*5.2+layer*.31)+5*Math.sin(14*a));
      }
      c.lineTo(1205,710);c.closePath();
      g=c.createLinearGradient(0,height-70,0,690);
      g.addColorStop(0,layer<6?mist+'55':far+'99');g.addColorStop(1,near);
      c.fillStyle=g;c.fill();c.strokeStyle=light+(layer%3===0?'bb':'55');c.lineWidth=1.5;c.stroke();
    }
    $('#readout').textContent=active?Math.round(100*(v[0]+v[1]+v[2])/3)+'%':'—';
    requestAnimationFrame(paint);
  }
  paint();
  return {
    update(out,dt){if(terminated)return;active=true;t+=dt;v=v.map((n,i)=>n+.18*(out[i]-n));},
    stop(){active=false;v=[0,0,0,0];t=0;},
    terminate(){terminated=true;active=false;x=800;y=229;t=0;v=[0,0,0,0];palette=0;buttons.forEach(b=>b.disabled=true);$('#hint').textContent='本局已结束，请重新选择设备并授权。';}
  };
})();
