// Four hand-authored spatial projections. No mental-state interpretation.
const weights={
  names:['FP1','FP2','C3','C4','P3','P4','O1','O2','F3','F4','FZ','CZ','PZ','T7','T8','OZ'],
  minHz:1250,
  mix:[
    [3,3,0,0,0,0,0,0,2,2,2,1,0,0,0,0],
    [0,0,3,3,1,1,0,0,0,0,0,3,0,1,1,0],
    [0,0,0,0,2,2,2,2,0,0,0,0,1,0,0,3],
    [1,-1,2,-2,1,-1,1,-1,1,-1,0,0,0,3,-3,0]
  ],
  gains:[.06,.08,.1,.2]
};
