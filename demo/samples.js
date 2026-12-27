// 离线固定数据。底图使用 960 × 720 的逻辑坐标，原点为西北角。
const Samples = (() => {
  const rad = Math.PI / 180
  const lat = y => Math.atan(Math.sinh(Math.PI * (1 - 2 * (6744.5 + y / 240) / 16384))) / rad
  const lng = x => (13658 + x / 240) / 16384 * 360 - 180
  const point = (id, name, x, y, note) => ({ id, name, x, y, note, center: [lat(y), lng(x)] })
  function distance(a, b) {
    const [x, y] = a.center, [u, v] = b.center
    const h = Math.sin((u-x) * rad / 2) ** 2 +
      Math.cos(x*rad) * Math.cos(u*rad) * Math.sin((v-y)*rad / 2) ** 2
    return 12742.0176 * Math.asin(Math.sqrt(Math.min(1, h))) // 千米
  }
  const lake = {
    label: '西湖北线巡查', speed: 10, limit: 52, order: 'nearest', selected: 'F-018',
    bounds: [183,270,480,345], start: point('start','岳庙广场',254,414),
    points: [
      point('F-023','湖滨码头',600,437,'检查平台防滑条和系缆桩，记录松动部位。'),
      point('F-042','郭庄北门',253,580,'复查入口指示牌与照明，记录遮挡或损坏情况。'),
      point('F-012','西泠桥照明',355,395,'核对桥面两侧灯具，记录灯罩破损和照明缺失的位置。'),
      point('F-018','断桥东侧护栏',489,329,'检查护栏连接处是否松动，记录锈蚀位置并拍照留档。'),
      point('F-031','三潭印月码头',414,576,'检查浮桥连接件和救生圈，登记需要更换的设施。'),
      point('F-026','平湖秋月护栏',402,429,'核对临水侧护栏接缝、底座和连接螺栓。'),
      point('F-027','白堤西口标牌',448,406,'核对入口标牌的可见性，记录遮挡和倾斜情况。')
    ]
  }
  // 与 frontend/tests/inspectionPlan.test.mjs 的杭州快照同一边界和格心。
  const project = (lon, latitude) => [
    ((lon+180)/360 * 16384 - 13658) * 240,
    ((1-Math.asinh(Math.tan(latitude*rad))/Math.PI)/2 * 16384 - 6744.5) * 240
  ]
  const [w,n] = project(120.12086391448976,30.278211153110348)
  const [e,s] = project(120.14313697814943,30.26777788528339)
  function center(id) {
    const row = Math.floor((id-1)/5), col = (id-1)%5
    return point(String(id), id+' 号格心', w+(col+.5)*(e-w)/5,n+(row+.5)*(s-n)/3,
      '第 '+(row+1)+' 行 · 第 '+(col+1)+' 列，按格心停留 1 分钟。')
  }
  const bench = {
    label: '杭州格心算例', speed: 4, limit: 58, order: 'best', selected: '15',
    bounds: [w,n,e-w,s-n], start: center(1), points: [15,3,2,6,7].map(center)
  }
  function cell(bounds, id) {
    const [x,y,width,height] = bounds
    return { x:x+(id-1)%5*width/5, y:y+Math.floor((id-1)/5)*height/3, w:width/5, h:height/3 }
  }
  function group(p) {
    const [x,y,w,h] = lake.bounds
    return 1 + Math.floor((p.x-x)*5/w) + Math.floor((p.y-y)*3/h)*5
  }
  // 单期初查模板，两个输入均为预置的 0–10 档，贡献上限各为 60 和 40。
  const terrain = [
    ['西北山麓',1,1], ['北山西段',3,2], ['宝石山',2,3], ['断桥北侧',9,8], ['武林路',0,0],
    ['曲院风荷',null,null,'拒判'], ['西泠桥',7,5], ['孤山东侧',8,6], ['白堤东段',5,3], ['湖滨',8,8],
    ['郭庄北门',4,6], ['西里湖',null,null,'缺图'], ['三潭印月',7,8], ['湖心东侧',null,null,'拒判'], ['南山路',2,4]
  ].map(([name, shore, nearby, issue], i) => ({ id:i+1, name, shore, nearby, issue }))
  const strategies = { entered:'录入顺序', nearest:'就近巡查', best:'限时覆盖' }

  // 仅供这两份小样本试算。对每个覆盖数保留满足全部必查的最快往返。
  function prepare(data, chosen, required) {
    const stops = chosen.map(id => data.points.find(p => p.id === id))
    const {start,speed} = data
    const cost = (km, count) => km*60/speed + count
    const from = [start,...stops]
    const km = Object.fromEntries(from.map(p => [p.id,Object.fromEntries(from.map(q => [q.id,distance(p,q)]))]))
    const leg = (a,b) => km[a.id][b.id]
    function trip(path) {
      let prev = start, length = 0
      const arrivals = path.map((p,i) => {
        length += leg(prev,p)
        prev = p
        return cost(length,i)
      })
      length += leg(prev,start)
      const deferred = stops.filter(p => !path.includes(p))
      return {path, arrivals, deferred, missing:deferred.filter(p => required.has(p.id)),
        length, minutes:cost(length,path.length)}
    }
    function greedy(order, limit) {
      let prev = start, length = 0
      const path = [], rest = [...stops]
      while (rest.length) {
        let idx = 0
        if (order === 'nearest') {
          for (let i=1; i<rest.length; i++) if (leg(prev,rest[i]) < leg(prev,rest[idx])) idx=i
        }
        const p = rest.splice(idx,1)[0]
        const next = length + leg(prev,p)
        if (cost(next+leg(p,start),path.length+1) > limit) continue
        path.push(p)
        prev = p
        length = next
      }
      return trip(path)
    }
    const levels = []
    function enumerate(path, prev, remaining, length, need) {
      const count = path.length
      if (need===0) {
        const minutes = cost(length+leg(prev,start),count)
        if (!levels[count] || minutes < levels[count].minutes - 1e-9) levels[count] = trip(path)
      }
      for (const p of remaining) {
        enumerate([...path,p],p,remaining.filter(q => q!==p),length+leg(prev,p),need-Number(required.has(p.id)))
      }
    }
    enumerate([],start,stops,0,required.size)
    const feasible = levels.filter(Boolean)
    return {
      levels:feasible,
      compare(limit) {
        return {
          entered:greedy('entered',limit), nearest:greedy('nearest',limit),
          best:feasible.findLast(t => t.minutes<=limit)
        }
      }
    }
  }
  return { lake, bench, terrain, cell, group, prepare, strategies, point, distance }
})()
