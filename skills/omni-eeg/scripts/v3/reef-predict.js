function predict(channels,hz) {
  const shares = channels.map(data => {
    const mean = data.reduce((a,x) => a+x,0)/hz;
    let band=0, total=0;
    for (let k=2;k<=22;k++) {
      const c=2*Math.cos(2*Math.PI*k/hz);
      let a=0,b=0;
      for (const v of data) [a,b]=[v-mean+c*a-b,a];
      const energy=Math.max(0,a*a+b*b-c*a*b);
      if (k>=8 && k<=12) band+=energy;
      total+=energy;
    }
    if (total<1e-6) throw new Error('flat');
    return band/total;
  });
  const z=shares.reduce((y,x,i) => y+x*weights.slope[i],weights.bias);
  return [1/(1+Math.exp(-z))];
}
