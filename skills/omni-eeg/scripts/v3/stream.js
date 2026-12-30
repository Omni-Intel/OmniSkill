// The guest only receives events. It cannot request a grant or switch devices.
(() => {
  const history = weights.names.map(() => []);
  const status = document.querySelector('#status');
  let epoch, cursor, hz, last, timer;
  function reset(reason = '授权已结束') {
    clearTimeout(timer);
    history.forEach(x => { x.length = 0; });
    epoch = cursor = hz = last = undefined;
    scene.stop();
    status.textContent = '虚拟设备 · ' + reason;
  }
  window.addEventListener('omni:stop', () => reset());
  window.addEventListener('omni:frame', event => {
    const f = event.detail;
    try {
      if (f.source !== 'virtual' || f.quality !== 'valid' || f.unit !== 'uV' ||
          f.reference !== 'device' || !Number.isInteger(f.hz) || f.hz < weights.minHz ||
          f.hz > 10000 || !f.epoch || !Number.isSafeInteger(f.cursor) ||
          !Number.isFinite(f.timestamp) || Math.abs(Date.now()/1000 - f.timestamp) > 1 ||
          !Array.isArray(f.names) || f.names.length !== history.length ||
          weights.names.some((n,i) => n !== f.names[i])) throw 0;
      const size = f.samples[f.names[0]].length;
      if (!Number.isInteger(size) || size < 1 || size > f.hz || f.cursor < size ||
          f.names.some(n => !Array.isArray(f.samples[n]) || f.samples[n].length !== size ||
            !f.samples[n].every(Number.isFinite))) throw 0;
      if (epoch === f.epoch && f.cursor <= cursor) throw 0;
      if (epoch !== f.epoch || hz !== f.hz || f.cursor !== cursor + size) reset('正在建立窗口');
      epoch = f.epoch; cursor = f.cursor; hz = f.hz;
      clearTimeout(timer);
      timer = setTimeout(() => reset('信号中断'), 850);
      f.names.forEach((n,i) => {
        const list = history[i];
        list.push(...f.samples[n]);
        if (list.length > hz) list.splice(0,list.length-hz);
      });
      if (history[0].length !== hz) return;
      const output = predict(history,hz);
      if (!output.every(Number.isFinite)) throw 0;
      scene.update(output,last === undefined ? 0 : size/hz);
      last = cursor;
      status.textContent = '虚拟信号 · ' + hz + ' Hz · ' + history.length + ' 通道 · 仅演示';
    } catch { reset('信号无效，等待新窗口'); }
  });
})();
