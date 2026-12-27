// SPDX-License-Identifier: GPL-3.0-or-later
// Synthetic control for the pose equations in tests/facial.py at v0.17.0.
// Run with node tests/facial_probe.mjs > docs/facial_probe.svg
// The rectangular mask is a control, not a reconstruction of a facial patch.
function probe(mouth, t, support, n = 8) {
  const dx = 2/n, dz = 1/n
  const pad = n/2, size = 2*(n+pad)+1
  const points = [], edges = [], areas = []
  const range = Array.from({length:size}, (_,i) => i-(n+pad))
  for (const j of range) for (const i of range) {
    const x = Math.max(-1, Math.min(1, i/n))
    const z = Math.max(-1, Math.min(1, j/n))
    // Same vertical excursion as the reference test, patch height = 2.
    const delta = mouth ? 0.32*x*x*Math.exp(-2*z*z)
                        : -0.56*z*Math.exp(-2*(x*x+z*z))
    const gap = Math.max(0, Math.abs(i)-n, Math.abs(j)-n)
    const weight = gap===0 ? 1 : support ? Math.max(0, 1-gap/pad) : 0
    points.push([i*dx, j*dz+t*weight*delta])
  }
  const lengths = []
  let extreme = 0
  function edge(a,b,rest) {
    const p=points[a], q=points[b]
    const ratio=Math.hypot(q[0]-p[0],q[1]-p[1])/rest
    const bad=ratio<0.5 || ratio>1.5
    if (bad) extreme++
    edges.push({p,q,bad})
    lengths.push(ratio)
  }
  for (let j=0;j<size;j++) for (let i=0;i<size;i++) {
    const k=j*size+i
    if (i+1<size) edge(k,k+1,dx)
    if (j+1<size) edge(k,k+size,dz)
    if (i+1<size && j+1<size) {
      // X is unchanged. These two signed ratios are also the two
      // distinct corner Jacobians; their mean is the face area ratio.
      const a=(points[k+size][1]-points[k][1])/dz
      const b=(points[k+1+size][1]-points[k+1][1])/dz
      areas.push([a,b])
    }
  }
  return {edges, points, min:Math.min(...lengths), max:Math.max(...lengths),
          minArea:Math.min(...areas.map(([a,b])=>(a+b)/2)),
          folds:areas.filter(([a,b])=>a<=0 || b<=0).length, extreme}
}

function check(ok) {
  if (!ok) throw new Error('Unexpected strain or movement of a fixed vertex')
}
for (const n of [4,8,12,16]) for (const mouth of [true,false]) {
  const rest=probe(mouth,0,false,n)
  const count=3*n+1
  check(rest.edges.length===2*count*(count-1))
  for (const t of [0,0.5,1]) {
    const hard=probe(mouth,t,false,n), fade=probe(mouth,t,true,n)
    for (const [k,[x,z]] of rest.points.entries()) {
      if (Math.abs(x)<=2+1e-10 && Math.abs(z)<=1+1e-10)
        check(hard.points[k][1]===fade.points[k][1])
      if (Math.abs(x)>=3-1e-10 || Math.abs(z)>=1.5-1e-10)
        check(fade.points[k][1]===z)
    }
    check(!hard.folds && !fade.folds && hard.minArea>0.25 && fade.minArea>0.25)
    check(fade.extreme<=hard.extreme)
    if (t===0) check(!hard.extreme && !fade.extreme)
    if (!mouth) {
      const expected=1-0.56*t*Math.exp(-2/(n*n))
      check(Math.abs(fade.min-expected)<1e-10)
    }
    if (mouth) check(!fade.extreme)
    if (n===8 && t===1) {
      check(hard.extreme===(mouth ? 10 : 16))
      check(fade.extreme===(mouth ? 0 : 6))
    }
  }
}

const svg=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1160 902" width="1160" height="902">',
  '<title>Prova sintetica della deformazione al bordo, posa completa</title>',
  '<rect width="1160" height="902" fill="#101b29"/>']
function label(x,y,str,size=20,color='#edf6ff') {
  svg.push('<text x="'+x+'" y="'+y+'" font-family="sans-serif" font-size="'+size+'" fill="'+color+'">'+str+'</text>')
}
label(44,52,'Quanto conta il bordo della posa?',34)
label(44,90,'Griglia sintetica di 24 × 24 quad   /   stessa posa interna   /   1.200 spigoli per prova',21,'#b2c8d9')
for (const fade of [false,true]) {
  const left=fade ? 606 : 44
  label(left,146,fade ? 'B   Raccordo su quattro file' : 'A   Raccordo netto',24,'#5ce5c4')
  for (const mouth of [false,true]) {
    const top=mouth ? 540 : 196
    const sample=probe(mouth,1,fade)
    const point=([x,z])=>[(left+248+x*81).toFixed(1),(top+132-z*81).toFixed(1)].join(' ')
    const grid=[]
    for (let i=0;i<25;i++) for(const step of [1,25]) {
      const start=step===1 ? 25*i : i
      const line=Array.from({length:25},(_,j)=>point(sample.points[start+j*step]))
      grid.push('M'+line.join('L'))
    }
    svg.push('<path d="'+grid.join('')+'" stroke="#94b9cc" stroke-width="1.2" fill="none"/>')
    const hot=sample.edges.filter(e=>e.bad).map(e=>'M'+point(e.p)+'L'+point(e.q)).join('')
    if(hot) svg.push('<path d="'+hot+'" stroke="#ff805b" stroke-width="3.8" fill="none"/>')
    const fmt=x=>x.toFixed(3).replace('.',',')
    label(left,top-6,(mouth?'Sorriso':'Palpebra')+'   /   '+sample.extreme+' spigoli fuori soglia',21)
    label(left,top+286,'Lunghezza relativa   '+fmt(sample.min)+' – '+fmt(sample.max),19,'#b2c8d9')
  }
}
label(44,876,'In arancio gli spigoli sotto il 50% o sopra il 150% della lunghezza a riposo. Soglie di prova.',20,'#ff9978')
svg.push('</svg>')
console.log(svg.join('\n'))
