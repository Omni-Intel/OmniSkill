// Editable amplitude control. Each input is one ordered second of microvolts.
// These coefficients are hand-set and make no inference about mental state.
function predict(channels, hz) {
  const amplitudes = channels.map(row => {
    const mean = row.reduce((a, b) => a + b, 0) / hz;
    const rms = Math.sqrt(row.reduce((sum, x) => sum + (x - mean) ** 2, 0) / hz);
    if (!Number.isFinite(rms) || rms < 1e-6) throw new Error('Missing variation');
    return rms;
  });
  const value = amplitudes.reduce((a, b) => a + b, 0) / amplitudes.length;
  return [value / (weights.scale + value)];
}
