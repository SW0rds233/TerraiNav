// 独立的离线子格样例。各行按西北起逐行向东排列，数值不从父格插值反推。
// 格 12 只有在模拟补图后才允许细分。格 06、14 拒判，始终不参与计算。
const HeatField = (() => {
  const fine = {
    1:  [ 2, 4, 8,11,  6,10,16,20, 12,16,18,14,  7, 4, 6,10],
    2:  [ 6,12,24,32, 14,27,41,52, 22,43,56,34, 16,24,27,12],
    3:  [15,28,18,10, 34,46,36,16, 26,31,52,34, 11,17,28,19],
    4:  [42,62,76,82, 60,85,94,88, 68,92,98,73, 52,74,66,47],
    5:  [ 0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0,  0, 0, 0, 0],
    7:  [38,60,84,73, 49,72,80,56, 43,57,62,39, 28,44,32,18],
    8:  [32,54,82,91, 66,94,76,57, 46,70,43,23, 22,34,24,14],
    9:  [34,54,56,47, 26,46,72,68, 18,22,48,32, 13,16,27,22],
    10: [46,75,80,62, 71,93,96,76, 83,87,77,45, 60,54,36,24],
    11: [20,36,45,25, 34,58,72,31, 48,81,62,26, 42,65,39,20],
    12: [ 6,11, 8,12, 12,20,14, 7, 16,27,23,19, 21,31,26,15],
    13: [18,27,45,54, 38,68,91,66, 49,85,88,50, 34,48,54,31],
    15: [ 9,15,21,36, 17,28,39,48, 27,41,55,44, 12,23,31,26]
  }
  function subdivide(id,n) {
    const cells=fine[id]
    if (!cells || ![2,4].includes(n)) return null
    // 两个分辨率共用一份示例数据，避免切换尺度时热点无故跳动。
    const values=n===4 ? cells : [0,2,8,10].map(k=>
      Math.round((cells[k]+cells[k+1]+cells[k+4]+cells[k+5])/4))
    return {n,values,selected:values.indexOf(Math.max(...values))}
  }

  const ramps={
    lake:['#1b64cb','#10b9cc','#26d4a1','#f4d454','#ff863e','#f2344c'],
    classic:['#00ff00','#ffff00','#ff0000']
  }
  const tables={}
  for (const [key,stops] of Object.entries(ramps)) {
    const colors=stops.map(hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)))
    tables[key]=Array.from({length:1001},(_,i)=>{
      const pos=i*(colors.length-1)/1000
      const j=Math.min(Math.floor(pos),colors.length-2)
      return colors[j].map((v,k)=>Math.round(v+(colors[j+1][k]-v)*(pos-j)))
    })
  }
  const swatch=(key,v)=>'rgb('+tables[key][v*10].join(' ')+')'
  const clamp=(x,a,b)=>Math.max(a,Math.min(b,x))
  const ease=t=>t*t*(3-2*t)

  // 普通格的采样位置在中心，细分后采用面向相邻区域的最外一排子格心。
  const offset=p=>p ? (1-1/p.n)*.5 : 0
  const between=(t,a,b)=>ease(clamp((t-a)/(1-a-b),0,1))
  function detail(p,x,y) {
    return blend(p.values,p.n,p.n,x*p.n,y*p.n)
  }
  // 格心为样点。缺值用 NaN 保留，禁止仅通过对角线跨越空洞。
  function blend(values,cols,rows,x,y,patches=null) {
    const sx=clamp(x-.5,0,cols-1), sy=clamp(y-.5,0,rows-1)
    const i=Math.floor(sx), j=Math.floor(sy)
    const a=j*cols+i, b=i<cols-1?a+1:a
    const c=j<rows-1?a+cols:a, d=c+b-a
    let A=values[a], B=values[b], C=values[c], D=values[d]
    let u=ease(sx-i), w=u, v=ease(sy-j)
    if (patches) {
      const pa=patches[a+1], pb=patches[b+1], pc=patches[c+1], pd=patches[d+1]
      if (pa || pb || pc || pd) {
        // 同一个函数供全局与放大图采样，避免在细分区域边界重新混入父格分。
        const dx=x-i, dy=y-j, xx=dx-(b-a), yy=dy-(c-a)/cols
        if (pa) A=detail(pa,dx,dy)
        if (pb) B=detail(pb,xx,dy)
        if (pc) C=detail(pc,dx,yy)
        if (pd) D=detail(pd,xx,yy)
        const oa=offset(pa), ob=offset(pb), oc=offset(pc), od=offset(pd)
        u=between(sx-i,oa,ob)
        w=between(sx-i,oc,od)
        v=between(sy-j,oa*(1-u)+ob*u,oc*(1-w)+od*w)
      }
    }
    if (Number.isFinite(A+B+C+D)) return (A*(1-u)+B*u)*(1-v)+(C*(1-w)+D*w)*v
    if (!Number.isFinite(A) && !Number.isFinite(D)) return sx-i>=.5?B:C
    if (!Number.isFinite(B) && !Number.isFinite(C)) return sx-i>=.5?D:A
    const wa=Number.isFinite(A)?(1-u)*(1-v):0, wb=Number.isFinite(B)?u*(1-v):0
    const wc=Number.isFinite(C)?(1-w)*v:0, wd=Number.isFinite(D)?w*v:0
    return ((A||0)*wa+(B||0)*wb+(C||0)*wc+(D||0)*wd)/(wa+wb+wc+wd)
  }
  function sample(base,patches,x,y,blocks) {
    const col=Math.floor(x), row=Math.floor(y), i=row*5+col
    if (!Number.isFinite(base[i])) return NaN
    if (!blocks) return blend(base,5,3,x,y,patches)
    const p=patches?.[i+1]
    if (!p) return base[i]
    return p.values[Math.floor((y-row)*p.n)*p.n+Math.floor((x-col)*p.n)]
  }

  // 从同一标量场提取等值线，跳过无数据像元，避免跨缺图格闭合。
  function contours(ctx,values,w,h) {
    ctx.beginPath()
    const step=2
    for(let y=0;y<h-step;y+=step) {
      for(let x=0;x<w-step;x+=step) {
        const i=y*w+x
        const a=values[i], b=values[i+step], c=values[i+step*w+step], d=values[i+step*w]
        if (!Number.isFinite(a+b+c+d)) continue
        const low=Math.min(a,b,c,d), high=Math.max(a,b,c,d)
        const level=(Math.floor(low/20)+1)*20
        if (high<level || level>=100) continue
        const hits=[]
        if ((a<level)!==(b<level)) hits.push([x+step*(level-a)/(b-a),y])
        if ((b<level)!==(c<level)) hits.push([x+step,y+step*(level-b)/(c-b)])
        if ((c<level)!==(d<level)) hits.push([x+step*(level-d)/(c-d),y+step])
        if ((d<level)!==(a<level)) hits.push([x,y+step*(level-a)/(d-a)])
        if (hits.length===4 && ((a+b+c+d)/4<level)!==(a<level)) hits.push(hits.shift())
        for (let k=0;k<hits.length;k+=2) {
          ctx.moveTo(...hits[k])
          ctx.lineTo(...hits[k+1])
        }
      }
    }
    ctx.lineCap='round'
    ctx.lineWidth=3.6
    ctx.strokeStyle='rgba(9,26,38,.65)'
    ctx.stroke()
    ctx.lineWidth=1.8
    ctx.strokeStyle='#fffce2'
    ctx.stroke()
  }
  function paint(canvas,observations,lens) {
    const {local,focus,patches,palette,view}=lens
    const base=observations.map(t=>t.issue?NaN:t.score)
    const key=[local?focus:0,palette,view,base.join(','),...Object.keys(patches).map(id=>id+':'+patches[id].n)].join('|')
    if (canvas.dataset.key===key) return
    const sources=Object.keys(patches).length?patches:null
    const w=canvas.width=local?600:1200, h=canvas.height=local?720:864
    const ctx=canvas.getContext('2d')
    const image=ctx.createImageData(w,h), pixels=image.data, table=tables[palette]
    const lines=view==='contours'?new Float32Array(w*h):null
    const cols=local?1:5, rows=local?1:3
    const left=local?(focus-1)%5:0, top=local?Math.floor((focus-1)/5):0
    for(let j=0;j<h;j++) {
      const y=top+(j+.5)*rows/h
      for(let i=0;i<w;i++) {
        const value=sample(base,sources,left+(i+.5)*cols/w,y,view==='blocks')
        const at=j*w+i
        if (lines) lines[at]=value
        if (!Number.isFinite(value)) continue
        const rgb=table[Math.round(value*10)]
        pixels[4*at]=rgb[0]
        pixels[4*at+1]=rgb[1]
        pixels[4*at+2]=rgb[2]
        pixels[4*at+3]=lines?152:Math.round(160+value*.95)
      }
    }
    ctx.putImageData(image,0,0)
    if (lines) contours(ctx,lines,w,h)
    canvas.dataset.key=key
  }
  return {paint,subdivide,swatch,ramps}
})()
