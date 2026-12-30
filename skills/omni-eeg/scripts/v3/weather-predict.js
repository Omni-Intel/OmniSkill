function predict(channels,hz) {
  const rms=channels.map(xs=>{
    const mean=xs.reduce((s,x)=>s+x,0)/hz;
    const energy=xs.reduce((s,x)=>s+(x-mean)**2,0)/hz;
    if(energy<1e-8)throw new Error('flat');
    return Math.sqrt(energy);
  });
  return weights.mix.map((row,i)=>{
    const z=row.reduce((s,w,k)=>s+w*rms[k],0)/row.reduce((s,w)=>s+Math.abs(w),0);
    return Math.tanh(weights.gains[i]*z);
  });
}
