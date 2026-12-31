// Editable artwork. The host owns device selection and session state.
const scene = (() => {
  const $ = id => document.querySelector(id);
  const canvas = $('canvas'), c = canvas.getContext('2d');
  const trigger = weights.mode === 'trigger', tau = Math.PI * 2;
  let strength = 0, active = false, terminated = false, phase = 0, score = 0, x = 600, y = 338, wait = 0;
  $('h1').textContent = document.title;
  $('#chapter').textContent = 'RIPPLES   /   01';
  $('#caption').textContent = trigger ? '收集光点  /  共六枚' : '光环强度';
  $('#hint').textContent = trigger ? '光环亮起时，点击画面收集一枚光点。' : '点击移动光源，观察信号振幅怎样改变光环。';
  // A result belongs to a round. Only the host can close the input session.
  const replay = document.createElement('button');
  replay.textContent = '再来一局';
  replay.hidden = true;
  if (trigger) $('nav').append(replay);
  function restart() {
    if (terminated || !active || score !== 6) return;
    score = wait = phase = 0;
    $('#hint').textContent = '光环亮起时，点击画面收集一枚光点。';
    draw();
  }
  replay.onclick = restart;
  function circle(x, y, r, color) {
    c.fillStyle = color;
    c.beginPath(); c.arc(x, y, r, 0, tau); c.fill();
  }
  function lit() { return active && strength >= weights.threshold && wait === 0; }
  function draw() {
    c.clearRect(0, 0, 1200, 690);
    const radius = 90 + strength * 115;
    for (let i = 0; i < 80; i++) {
      circle((i * 307) % 1199, (i * 401) % 683, 1 + i % 3 / 2, '#d0fff74d');
    }
    const light = c.createRadialGradient(x, y, 0, x, y, 300);
    light.addColorStop(0, lit() ? '#ffd483bd' : '#80ebd765');
    light.addColorStop(1, '#8ddccc00');
    c.fillStyle = light; c.fillRect(x - 300, y - 300, 600, 600);
    for (let i = 0; i < 12; i++) {
      c.beginPath();
      for (let j = 0; j <= 160; j++) {
        const a = j / 160 * tau;
        const r = radius * (.5 + i / 20) + Math.sin(5*a + phase + i*.22) * 13;
        c.lineTo(x + r*Math.cos(a), y + r*Math.sin(a));
      }
      c.closePath(); c.strokeStyle = lit() ? '#ffdf997d' : '#ccfff555'; c.stroke();
    }
    for (let i = 0; i < score; i++) circle(500 + 40*i, 602, 7, '#ffdc81');
    circle(x, y, lit() ? 21 : 11, lit() ? '#fff0b6' : '#e7fff5');
    $('#readout').textContent = trigger ? String(score).padStart(2, '0') :
      active ? Math.round(strength * 100) + '%' : '—';
    replay.hidden = !trigger || score !== 6 || terminated;
    replay.disabled = !active;
    if (trigger && score === 6) $('#hint').textContent = '已收集六枚光点。点击画面重新开始。';
  }
  canvas.onpointerdown = e => {
    if (!active || terminated) return;
    if (!trigger) {
      const rect = canvas.getBoundingClientRect();
      x = (e.clientX - rect.left)*1200/rect.width;
      y = (e.clientY - rect.top)*690/rect.height;
    } else if (score === 6) {
      return restart();
    } else if (lit()) { score++; wait = .65; }
    draw();
  };
  draw();
  return {
    update([value], dt) {
      if (terminated) return; active = true; strength = value; phase += dt * 2; wait = Math.max(0, wait - dt); draw();
    },
    stop() { active = false; strength = 0; draw(); },
    terminate() { terminated=true; active=false; strength=phase=score=wait=0; x=600; y=338; $('#hint').textContent='本局已结束，请重新选择设备。'; draw(); }
  };
})();
