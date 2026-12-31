// A+ 轮设计预览。两个样本只在当前页面持有草稿，没有网络访问与持久化。
(() => {
  const $ = selector => document.querySelector(selector)
  const icon = id => '<svg class="icon" aria-hidden="true"><use href="#i-'+id+'"/></svg>'
  const pad = n => String(n).padStart(2,'0')
  const pos = (x,y) => 'left:'+x/9.6+'%;top:'+y/7.2+'%'
  const clock = minutes => {
    const m = 540 + Math.round(minutes)
    return pad(Math.floor(m/60))+':'+pad(m%60)
  }
  const checked = on => on ? 'checked' : ''
  const pressed = on => 'aria-pressed="'+on+'"'
  const action = (name, label, id='', extra='') =>
    '<button data-act="'+name+'" data-id="'+id+'" '+extra+'>'+label+'</button>'
  const narrow = matchMedia('(max-width:670px)')
  const map = $('.map'), panel = $('aside'), fold = $('.compare')
  const {lake, bench, terrain, strategies, cell, group} = Samples
  const defaults = data => ({
    data, chosen:data.points.slice(0,5).map(p=>p.id), required:new Set(), limit:data.limit,
    selected:data.selected, order:data.order, zoom:1, focus:8, heat:true, grid:data===bench,
    local:false, localZoom:1, view:'smooth', palette:'lake', patches:{}, split:false, splitAt:50, lines:false,
    opacity:72, retried:false, corrected:new Set(), mode:data===lake?'terrain':'budget',
    detail:true, open:data===bench, panel:false
  })
  let west = defaults(lake), sample = defaults(bench), state = west
  let replay = null
  const budget = () => state.data===bench
  const analysis = () => ['terrain','select'].includes(state.mode)
  const routing = () => ['route','budget'].includes(state.mode)
  const facilities = id => lake.points.filter(p => group(p)===id)
  const getPoint = id => state.data.points.find(p=>p.id===id)
  const kind = p => budget() ? '格 '+pad(p.id) : p.id
  const dots = (...items) => items.filter(Boolean).map(t=>'<span>'+t+'</span>').join('')
  const notice = text => '<span class="warning">'+text+'</span>'
  function observation(id) {
    const item = {...terrain[id-1]}
    if (item.issue==='缺图' && west.retried) Object.assign(item,{shore:3,nearby:1,issue:null})
    if (item.issue) return item
    item.before = item.shore*6 + item.nearby*4
    if (west.corrected.has(id)) item.nearby = 0
    item.score = item.shore*6 + item.nearby*4
    return item
  }
  const observations = () => terrain.map(t=>observation(t.id))
  function plans() {
    if (!state.cache) state.cache = Samples.prepare(state.data,state.chosen,state.required)
    const results = state.cache.compare(state.limit)
    const active = results[state.order]
    return {...results, current:active?.missing.length ? null : active, levels:state.cache.levels}
  }
  function changeMode(mode) {
    if (mode==='budget') {
      sample.open=true
      state = sample
    } else {
      state = west
      if (mode==='return') mode = state.mode
      state.mode = mode
      state.open = false
      if (mode==='route' && !state.chosen.includes(state.selected)) state.selected = state.chosen[0]
    }
    state.panel = false
    $('#layer-menu').hidden = true
    render()
  }
  const geo = [
    [344,337,'宝 石 山'],[425,343,'北山街',-26],[385,427,'孤 山'],[668,369,'杭 州 市'],
    [451,505,'西   湖'],[335,528,'苏  堤',72],[454,398,'白  堤',-54],[238,311,'黄 龙'],
    [204,471,'曲院风荷'],[234,531,'杨 公 堤',76],[626,302,'武林路',86],
    [582,499,'湖滨公园',-50],[288,489,'里 西 湖'],[692,485,'湖 滨 路',79]
  ]
  // 选区固定不动，局部查看只更换观察窗口。子格数据随西湖草稿保留。
  const showingHeat = () => state.mode==='terrain' && replay===null
  function boundsForView() {
    if (!showingHeat() || !state.local) return state.data.bounds
    const {x,y,w,h}=cell(lake.bounds,state.focus)
    return [x,y,w,h]
  }
  function positionSplit() {
    const field=$('#field'), swipe=$('#swipe')
    const on=showingHeat() && state.split && state.heat
    swipe.hidden=!on
    field.style.clipPath=on?'inset(0 0 0 '+state.splitAt+'%)':''
    if (!on) return
    const src=field.getBoundingClientRect(), area=map.getBoundingClientRect()
    const left=src.left-area.left
    swipe.style.left=(left+src.width*state.splitAt/100)+'px'
    swipe.style.top=(src.top-area.top)+'px'
    swipe.style.height=src.height+'px'
    $('#divider').setAttribute('aria-valuenow',Math.round(state.splitAt))
  }
  function setSplit(percent) {
    state.splitAt=Math.max(0,Math.min(100,percent))
    positionSplit()
  }
  const divider=$('#divider')
  $('#swipe').addEventListener('pointerdown',e=>divider.setPointerCapture(e.pointerId))
  divider.addEventListener('pointermove',e=>{
    if (!divider.hasPointerCapture(e.pointerId)) return
    const rect=$('#field').getBoundingClientRect()
    setSplit(100*(e.clientX-rect.left)/rect.width)
  })
  divider.addEventListener('keydown',e=>{
    const values={ArrowLeft:state.splitAt-3,ArrowRight:state.splitAt+3,Home:0,End:100}
    if (Object.hasOwn(values,e.key)) { e.preventDefault(); setSplit(values[e.key]) }
  })

  function legendForHeat() {
    const ramp=HeatField.ramps[state.palette].join(',')
    return '<div class="heat-label"><strong>待核查分</strong><small>'+
      ({smooth:'趋势示意',blocks:'原始分值',contours:'每 20 分一线'})[state.view]+'</small></div>'+
      '<div class="gradient-key"><i style="background:linear-gradient(90deg,'+ramp+')"></i>'+
      '<div><span>0</span><span>20</span><span>40</span><span>60</span><span>80</span><span>100</span></div></div>'+
      (state.local?'':'<i class="hatch"></i>无分')
  }
  function heatTools() {
    const enabled=showingHeat(), local=enabled && state.local
    const area=$('#area')
    map.classList.toggle('closeup',local)
    map.classList.toggle('heat-screen',enabled)
    $('#heat-modes').hidden=$('#split').hidden=!enabled
    $('#locator').hidden=!local
    $('#field').hidden=!enabled || !state.heat
    $('#inspection').hidden=!local
    area.dataset.act=local?'overview':'select'
    if (!enabled) return
    if (local) {
      area.innerHTML=icon('back')+'返回全局'
      $('#measure').innerHTML='格 '+pad(state.focus)+' · '+observation(state.focus).name
      const locator=$('.locator-grid i')
      locator.style.left=((state.focus-1)%5)*20+'%'
      locator.style.top=Math.floor((state.focus-1)/5)*100/3+'%'
    }
    for (const btn of document.querySelectorAll('#heat-modes button')) {
      btn.setAttribute('aria-pressed',String(state.view===btn.dataset.id && state.heat))
    }
    $('#split').setAttribute('aria-pressed',String(state.split && state.heat))
    $('#layer-menu').innerHTML=
      '<label><input type="checkbox" id="heat" '+checked(state.heat)+'>显示待核查分</label>'+
      '<label><input type="checkbox" id="show-lines" '+checked(state.lines)+'>显示网格及分值</label>'+
      '<label>透明度<input type="range" id="opacity" min="10" max="95" value="'+(100-state.opacity)+'"></label>'+
      '<div class="palettes"><small>连续色带</small>'+
      Object.entries(HeatField.ramps).map(([key,stops])=>action('palette',
        '<i style="background:linear-gradient(90deg,'+stops.join(',')+')"></i>'+(key==='lake'?'湖蓝渐变':'经典绿黄红'),
        key,pressed(state.palette===key))).join('')+'</div>'
    $('.legend').innerHTML=state.heat?legendForHeat():'仅看底图 · 选区与数据保留'
  }
  function drawSurface(grid) {
    const field=$('#field'), overlay=$('#inspection')
    const [x,y,w,h]=boundsForView()
    const frame=pos(x,y)+';width:'+w/9.6+'%;height:'+h/7.2+'%'
    field.style.cssText=frame+';opacity:'+state.opacity/100
    const rows=observations()
    if (state.heat) HeatField.paint(field,rows,state)
    const segmented=(state.view==='blocks' && state.heat) || state.lines
    grid.hidden=state.local
    if (state.local) {
      const p=state.patches[state.focus], t=observation(state.focus)
      overlay.style.cssText=frame+';--size:'+(p?.n||1)
      overlay.className=segmented?'segmented':''
      const missing='<div class="no-data">'+t.issue+' · 无有效分值</div>'
      const label=state.heat?'<div class="parent-mark">格 '+pad(t.id)+'　<b>'+t.score+'</b> 分</div>':''
      const pins=facilities(t.id).map(f=>{
        const u=(f.x-x)*100/w,v=(f.y-y)*100/h
        return '<span class="site '+(u<50?'west':'east')+'" style="left:'+u+'%;top:'+v+'%"><i></i><span>'+f.id+'</span></span>'
      }).join('')
      const children=p?p.values.map((v,i)=>action('subcell',
        '<span>'+v+'</span>',i,'class="child" '+pressed(p.selected===i)+
        ' aria-label="子格 '+pad(i+1)+'，'+v+' 分"')).join(''):''
      overlay.innerHTML=(t.issue?missing:p?children:label)+pins
      overlay.classList.toggle('no-heat',!state.heat)
      return
    }
    overlay.innerHTML=''
    grid.className='thermal'+(segmented?' segmented':'')+(state.heat?'':' no-heat')
    grid.innerHTML=rows.map(t=>{
      const p=state.patches[t.id]
      const title='格 '+pad(t.id)+' · '+t.name+' · '+(t.issue || t.score+' 分')
      const chip=t.issue?'<span class="issue-key">'+t.issue+'</span>':
        '<span class="sample-value"><em>'+pad(t.id)+'</em><b>'+t.score+'</b></span>'
      const attrs='class="'+(t.issue?'gap':t.score>=80?'peak':'valid')+(p?' has-detail':'')+'" '+
        pressed(t.id===state.focus)+' aria-label="'+title+'" title="'+title+'，双击放大"'
      return action('cell',chip+(p?'<span class="refined">'+p.n+'×'+p.n+' 细分</span>':''),t.id,attrs)
    }).join('')
  }

  function magnify(id) {
    state.focus=id
    state.local=true
    state.open=false
    state.localZoom=1
    state.panel=false
  }
  function refine(n) {
    if (observation(state.focus).issue) return
    const next=HeatField.subdivide(state.focus,n)
    if (!next) return
    if (!state.local) magnify(state.focus)
    if (state.patches[state.focus]?.n!==n) state.patches[state.focus]=next
    state.heat=true
    state.open=false
  }
  function detailTools(t) {
    const p=state.patches[t.id]
    const zoomToggle=state.local ? action('overview',icon('back')+'返回全局') : action('zoom-cell',icon('zoom')+'放大查看',t.id)
    const analyze=t.issue?'':action('refine',icon('focus')+(p?'查看细分':'精细分析'),p?.n||4,'class="emphasis"')
    if (!state.local) return '<div class="zoom-actions">'+zoomToggle+analyze+'</div>'+
      (p?'<div class="patch-note">已合入 '+p.n+'×'+p.n+' 子格 · 最高 '+Math.max(...p.values)+' 分'+action('coarse','恢复父格','','class="link"')+'</div>':'')
    if (t.issue) return ''
    return (p?'':'<div class="section-title">局部精细分析'+tag('模拟')+'</div>')+
      '<div class="resolutions">'+[2,4].map(n=>action('refine',n+' × '+n+'<small>'+n*n+' 格</small>',n,pressed(p?.n===n))).join('')+'</div>'+
      (p?'':'<p class="hint">当前沿用原格分值。选取细分尺度后，显示预置子格样例。</p>')
  }
  function childResults(t,p) {
    const i=p.selected, peak=Math.max(...p.values), min=Math.min(...p.values)
    const [x,y,w,h]=boundsForView()
    const meters=(a,b)=>Math.round(Samples.distance(Samples.point('a','',x,y),Samples.point('b','',x+a,y+b))*1000)
    const wM=meters(w/p.n,0), hM=meters(0,h/p.n)
    const key=pad(t.id)+'-'+pad(i+1)
    return '<div class="child-score"><div><small>子格 '+key+'</small><p class="score">'+p.values[i]+' <small>/ 100</small></p></div>'+
      '<div class="child-facts"><span>父格原分 <b>'+t.score+'</b></span><span>范围 <b>'+min+' – '+peak+'</b></span></div></div>'+
      detailTools(t)+'<div class="section-title">子格分值'+action('subcell','定位最高分',p.values.indexOf(peak),'class="link"')+'</div>'+
      '<div class="matrix" style="--size:'+p.n+'">'+p.values.map((v,j)=>action('subcell',v,j,pressed(j===i)+
        ' style="--sample:'+HeatField.swatch(state.palette,v)+'" aria-label="子格 '+pad(j+1)+'，'+v+' 分"')).join('')+'</div>'+
      '<p class="hint">每格约 '+wM+' × '+hM+' 米 · 返回全局后保留</p>'
  }

  function fit() {
    const [x,y,w,h] = boundsForView()
    const local = showingHeat() && state.local
    const zoom = local ? state.localZoom : state.zoom
    const W=map.clientWidth, H=map.clientHeight
    const padX = W<650 ? 34 : Math.min(172,W*.16)
    const padY = showingHeat() ? (W<730?197:157) : H<425 ? 102 : 145
    const k = Math.max(.38,W/960,Math.min((W-padX)/w,(H-padY)/h))*zoom
    const frame = $('.canvas')
    frame.style.width = 960*k+'px'
    const left = W/2-(x+w/2)*k
    frame.style.left = (960*k>=W ? Math.min(0,Math.max(W-960*k,left)) : left)+'px'
    frame.style.top = (H/2-(y+h/2)*k+(H>450?6:0))+'px'
    const metres = local?100:budget()?200:500
    const width = metres*k/(1000*Samples.distance(Samples.point('a','',x,y),Samples.point('b','',x+1,y)))
    $('.scale').textContent = metres+' m'
    $('.scale').style.setProperty('--measure',width+'px')
    $('[data-act="in"]').disabled = zoom>=1.8
    $('[data-act="out"]').disabled = zoom<=.85
    positionSplit()
  }
  function drawGrid() {
    const grid = $('#grid')
    const [x,y,w,h] = state.data.bounds
    grid.style.cssText = pos(x,y)+';width:'+w/9.6+'%;height:'+h/7.2+'%;--alpha:'+state.opacity+'%'
    grid.hidden = !analysis() && !state.grid
    grid.className = analysis() ? 'review' : 'base-grid'
    if (showingHeat()) { drawSurface(grid); return }
    if (grid.hidden) return
    grid.innerHTML = observations().map(t => {
      const n = '<small>'+pad(t.id)+'</small>'
      if (!analysis()) return '<div>'+n+'</div>'
      const list=facilities(t.id), num=list.filter(p=>state.chosen.includes(p.id)).length
      const mark = list.length ? '<span class="pin-count '+(num?'chosen':'')+'">'+icon(num?'check':'pin')+(num&&num!==list.length?num+'/':'')+list.length+'</span>' : ''
      const value = t.issue || t.score
      const tone = t.score>=80?4:t.score>=60?3:t.score>=40?2:t.score>=20?1:0
      const color = !state.heat || state.mode==='select' ? 'blank' : t.issue?'unknown':'tone'+tone
      if (replay!==null && t.id>replay) return '<button disabled class="blank">'+n+'<strong>等待</strong></button>'
      const score = color==='blank' ? '' : '<strong>'+value+'</strong>'+mark
      return action('cell',n+score,t.id,'class="'+color+'" '+pressed(t.id===state.focus)+
        ' aria-label="格 '+t.id+'，'+t.name+'，'+(color==='blank'?'查看格子':value+(t.issue?'':' 分'))+'"')
    }).join('')
  }
  function drawPoints(plan) {
    const track = $('.track')
    const stops = $('#points')
    const {start,points} = state.data
    const path = plan?.path || []
    const line = [start,...path,start]
    const xy = line.map(p=>p.x+','+p.y).join(' ')
    track.innerHTML = path.length ?
      '<polyline points="'+xy+'" stroke="#052932" stroke-width="6"/><polyline points="'+xy+'" stroke="#56efdb" stroke-width="3" stroke-dasharray="9 6"/>' : ''
    if (analysis()) { stops.innerHTML=''; return }
    const origin = '<div class="marker m0" style="'+pos(start.x,start.y)+'"><b>'+icon('flag')+'</b><span>'+start.name+'</span></div>'
    stops.innerHTML = (routing()?origin:'') + points.map(p=>{
      const chosen = state.chosen.includes(p.id)
      if (!chosen && routing()) return ''
      const index = path.indexOf(p)
      const waiting = routing() && index<0
      const number = routing() ? (index<0 ? icon('clock') : index+1) : chosen ? icon('check') : icon('plus')
      const label = budget() ? kind(p) : p.name
      const cls = (budget()?'bench-point':'m'+(lake.points.indexOf(p)+1))+
        (waiting?' waiting':'')+(state.required.has(p.id)?' required':'')+(!chosen?' unchosen':'')
      return action('point','<b>'+number+'</b><span>'+label+'</span>',p.id,
        'style="'+pos(p.x,p.y)+'" class="marker '+cls+'" '+pressed(state.selected===p.id)+' aria-label="'+label+'"')
    }).join('')
  }
  function drawMap(plan) {
    const terrainMode = analysis()
    document.body.dataset.mode = state.mode
    $('#labels').innerHTML = budget() ? '' : geo.map(([x,y,title,a=0]) =>
      '<span class="geo" style="'+pos(x,y)+';--a:'+a+'deg">'+title+'</span>').join('')
    const area = $('#area')
    area.innerHTML = icon('pin') + (budget()?'杭州 · 格心样例':'杭州 · 西湖景区')
    area.disabled = budget()
    $('#measure').innerHTML = icon('grid')+'3 行 × 5 列'
    const layer = $('#layer-menu')
    layer.innerHTML = terrainMode ?
      '<label><input type="checkbox" id="heat" '+checked(state.heat)+'>待核查分</label><label>透明度<input type="range" id="opacity" min="20" max="95" value="'+(100-state.opacity)+'"></label>' :
      '<label><input type="checkbox" id="show-grid" '+checked(state.grid)+'>显示网格</label>'
    $('#layers').setAttribute('aria-expanded',String(!layer.hidden))
    $('.legend').innerHTML = terrainMode ?
      (state.mode==='select' || !state.heat ? '网格编号 · 西北起，逐行向东' :
      '待核查分 <span class="ramp"><i></i><i></i><i></i><i></i><i></i></span><span>0 – 100</span><i class="hatch"></i>无分') :
      state.mode==='assets' ? '实心已选 · 空心待选' :
      (plan || !state.chosen.length ? '<span class="routekey"></span>直连估时 <span class="clockkey">'+icon('clock')+'</span>顺延' : notice('必查超时 · 暂无可行路线'))
    heatTools()
    drawGrid()
    drawPoints(plan)
    fit()
  }
  const closePanel = '<button class="close-panel" data-act="drawer" aria-label="收起右栏">'+icon('close')+'</button>'
  function heading(label, right='', count='') {
    return '<div class="rowtitle"><h2>'+label+(count!==''?'<small>'+count+'</small>':'')+'</h2>'+right+closePanel+'</div>'
  }
  const footer = html => '<div class="footer">'+html+'</div>'
  const primary = (act,label) => action(act,label+icon('arrow'),'','class="primary"')
  const tag = label => '<small class="tag">'+label+'</small>'
  const selectedCount = () => '草稿已选 '+west.chosen.length+' 处'+(west.required.size?' · 必查 '+west.required.size+' 处':'')
  function pick(p) {
    const locked = west.required.has(p.id)
    return '<label class="pick"><input type="checkbox" data-pick="'+p.id+'" '+checked(west.chosen.includes(p.id))+
      (locked?' disabled':'')+'><span><strong>'+p.name+'</strong><small>'+p.id+
      (state.mode==='assets'?' · 格 '+pad(group(p)):' · 停留 1 分钟')+'</small></span>'+(locked?tag('必查'):icon('check'))+'</label>'
  }
  function evidence(t) {
    const box=cell(lake.bounds,t.id)
    const markers=facilities(t.id).map(p=>'<circle cx="'+p.x+'" cy="'+p.y+'" r="4" fill="#57e7d6" stroke="#071323" stroke-width="2"/>').join('')
    const crop = t.issue==='缺图' ? '<div class="crop hatch">影像缺失</div>' :
      '<svg class="crop" viewBox="'+[box.x,box.y,box.w,box.h].join(' ')+'" role="img" aria-label="本格示意底图及设施位置"><image href="westlake.webp" width="960" height="720"/>'+markers+'</svg>'
    const quality = t.issue || (west.corrected.has(t.id)?'人工修订':t.id===12?'已补算':'判读有效')
    const value = t.issue ? '—' : t.score
    const head = '<div class="evidence">'+crop+'<div><small>待核查分</small><p class="score">'+value+
      ' <small>/ 100</small></p><div class="quality '+(t.issue?'warning':'')+'">'+icon(t.issue?'help':'check')+quality+'</div></div></div>'
    if (t.issue) return head + '<p class="reason">'+(t.issue==='缺图' ?
      '该格缺少影像，补算只更新这一格。'+action('retry','模拟补算 12 号格','','class="link"') :
      '局部地物边界不清，示例判读已拒绝评分。保留该格，等待人工复核。')+'</p>'
    const bar = (label,v,max) => '<div class="factor"><span>'+label+'</span><i><b style="width:'+v*10+'%"></b></i><strong>'+v*max/10+'<small> / '+max+'</small></strong></div>'
    const changed=west.corrected.has(t.id)
    return head+'<div class="section-title">评分依据'+(t.before!==t.score?'<small>原 '+t.before+' 分</small>':'')+
      (terrain[t.id-1].nearby?action('correct',changed?'撤销修订':'邻近改为 0',t.id,'class="link" title="切换设施邻近因子为未见相关地物"'):'')+'</div>'+
      bar('水陆交界',t.shore,60)+bar('设施邻近',t.nearby,40)+
      '<p class="hint">'+(changed?'已将设施邻近改为 0。已选设施保留。':'单期底图示意，分值仅用于安排核查顺序。')+'</p>'
  }
  function renderReview() {
    const t = observation(state.focus)
    const same = facilities(t.id)
    const p=showingHeat() && state.local && state.patches[t.id]
    const info=p?childResults(t,p) : evidence(t)+(showingHeat()?detailTools(t):'')
    panel.innerHTML = heading('格 '+pad(t.id)+' · '+t.name,tag('第 '+(Math.floor((t.id-1)/5)+1)+' 行 '+((t.id-1)%5+1)+' 列'))+
      '<div class="trip"><span>'+icon('layers')+(p?'模拟细分 · '+p.values.length+' 格':'岸线设施初查')+'</span>'+
      (p?action('coarse','恢复父格','','class="link"'):'<span>模拟判读</span>')+'</div>'+
      '<div class="stops review-body">'+info+'<div class="section-title same">同格设施 · '+same.length+
      action('assets','全部设施','','class="link"')+'</div>'+
      (same.map(pick).join('') || '<p class="hint">本格无登记设施。可选格 08 查看两处设施。</p>'+action('cell','查看格 08',8,'class="link"'))+
      '</div>'+footer('<div class="draft">'+selectedCount()+'</div>'+primary('route','带入巡查编排'))
  }
  function renderAssets() {
    panel.innerHTML = heading('设施库',action('terrain','查看地形','','class="link"'),lake.points.length)+
      '<div class="trip"><span>按编号选取</span><span>每处 1 分钟</span></div>'+
      '<div class="stops review-body">'+lake.points.map(pick).join('')+
      '<p class="hint">勾选立即更新本页草稿。移除必查点前，请在编排中先解除必查。</p></div>'+
      footer('<div class="draft">'+selectedCount()+'</div>'+primary('route','查看巡查编排'))
  }
  function renderSelection() {
    panel.innerHTML = heading('固定选区',tag('西湖样例'))+
      '<div class="trip"><span>'+icon('grid')+'岸线设施初查</span><span>单期</span></div>'+
      '<div class="stops review-body"><dl class="facts"><dt>网格</dt><dd>3 行 × 5 列</dd><dt>格子总数</dt><dd>15 格</dd>'+
      '<dt>单格约</dt><dd>844 × 1,011 米</dd><dt>编号</dt><dd>西北起，逐行向东</dd><dt>图源</dt><dd>本地制图底图</dd>'+
      '<dt>采集日期</dt><dd>未知</dd><dt>模型请求</dt><dd>0 次</dd></dl>'+
      '<p class="hint">预览使用固定边界。可点地图格子查看记录，或回放分块判读过程。回放会保留已选设施和修订。</p></div>'+
      footer(primary('play','固定选区并回放'))
  }
  function reviewFold() {
    const rows=observations(), retry=!west.retried
    const total=rows.filter(t=>!t.issue).length
    const ready = replay===null ? 15 : replay
    const done = rows.slice(0,ready)
    $('.brief').innerHTML = state.mode==='select' ? '<strong>'+icon('area')+'西湖北线</strong>'+dots('3 行 × 5 列','本地样例') :
      '<strong>'+icon('grid')+(ready===15?'判读完成':'回放 '+ready+'/15')+'</strong>'+
      dots('有效 <b>'+done.filter(t=>!t.issue).length+'/15</b>', '拒判 '+done.filter(t=>t.issue==='拒判').length, retry?notice('缺图 '+done.filter(t=>t.issue==='缺图').length):'缺图 0')
    if (showingHeat()) {
      const p=state.patches[state.focus]
      if (state.local) {
        $('.brief').innerHTML='<strong>'+icon('focus')+'局部查看</strong>'+dots('格 '+pad(state.focus),
          p?p.n+' × '+p.n+' 模拟细分':'原始范围',p?'最高 '+Math.max(...p.values)+' 分':'未新增判读')
      } else if (Object.keys(state.patches).length) {
        $('.brief').innerHTML+=dots('已细分 '+Object.keys(state.patches).length+' 格')
      }
    }
    $('.expanded').innerHTML = '<strong>判读进度 '+ready+'/15</strong><span class="params">有效 '+done.filter(t=>!t.issue).length+' 格 · 拒判与缺图不计分</span>'
    $('.toggle span').textContent = '查看进度'
    $('.fold').innerHTML = '<div class="progress">'+rows.map((t,i)=>action('cell',pad(t.id)+'<small>'+(i>=ready?'等待':t.issue || '有效')+'</small>',t.id,
      (i>=ready?'disabled ':'')+'class="'+(t.issue?'issue':'')+'" '+pressed(west.focus===t.id))).join('')+'</div>'+
      '<div class="progress-foot"><span>固定样例 · '+(ready===15?'有效 '+total+' 格':'模拟处理中')+'</span>'+
      (ready<15?action('finish','跳到结果','','class="link"'):action('play','重新回放','','class="link"')+
        (retry?action('retry','仅补算缺图格','','class="link"'):'已补算格 12'))+'</div>'
  }
  function listFold() {
    $('.brief').innerHTML='<strong>'+icon('pin')+'设施清单</strong>'+dots('已选 '+state.chosen.length+' / 7','必查 '+state.required.size)
    $('.expanded').innerHTML='<strong>本次已选设施</strong>'
    $('.toggle span').textContent='查看清单'
    $('.fold').innerHTML='<div class="progress-foot">'+(state.chosen.join(' · ') || '暂未选点')+'</div>'
  }
  function routePanel(result) {
    const {current,levels} = result
    const count=state.chosen.length
    const selected=getPoint(state.selected)
    const { start }=state.data
    const stop = (p,i,waiting=false) =>
      action('point','<b>'+(waiting?icon('clock'):i+1)+'</b><span class="stop-name"><strong>'+
        p.name+'</strong><small>'+(budget()?'第 '+(Math.floor((p.id-1)/5)+1)+' 行 '+((p.id-1)%5+1)+' 列':p.id+' · 格 '+pad(group(p)))+
        (state.required.has(p.id)?' · 必查':'')+'</small></span><span>'+(waiting?(current?'顺延':'待调整'):clock(current.arrivals[i]))+'</span>',p.id,
        'class="stop '+(waiting?'deferred':'')+'" '+pressed(state.selected===p.id))
    const top = heading(budget()?'格心巡查':'巡查设施',budget()?tag('独立算例'):action('assets','调整设施','','class="link"'),count)
    const conflict = !current
    let rows=''
    if (!count) rows='<div class="empty">尚未选择设施'+primary('assets','选择设施')+'</div>'
    else if (conflict) rows='<p class="conflict">必查点往返至少需 '+levels[0].minutes.toFixed(2)+' 分钟。'+
      action('minutes','调至 '+Math.ceil(levels[0].minutes)+' 分钟',Math.ceil(levels[0].minutes),'class="link"')+'</p>'
    else if (current.path.length) rows=current.path.map((p,i)=>stop(p,i)).join('')+
      '<div class="arrival">'+icon('route')+'预计 '+clock(current.minutes)+' 返回'+start.name+'</div>'
    else rows='<p class="conflict">当前时限内无法到访并按时返回。</p>'
    rows+=(current?.deferred || state.chosen.map(getPoint)).map(p=>stop(p,0,true)).join('')
    let detail=''
    if (selected && count) {
      const locked=state.required.has(selected.id)
      const [lat,lng]=selected.center
      const reason=current?.deferred.includes(selected)?'<p class="warning reason">当前策略下顺延，可设为必查后重新试算。</p>':''
      detail='<details class="detail" '+(state.detail?'open':'')+'><summary><span>'+(budget()?'格心详情':'设施详情')+
        '</span><small class="compact-name">'+selected.name+'</small>'+icon('up').replace('class="icon"','class="icon caret"')+'</summary>'+
        '<div class="detail-body"><div class="facility"><strong>'+selected.name+'</strong>'+
        action('require',icon('lock')+(locked?'解除必查':'设为必查'),selected.id,'class="lock" '+pressed(locked))+'</div>'+
        '<p class="coords">'+icon('pin')+lat.toFixed(5)+'° N　'+lng.toFixed(5)+'° E</p>'+
        '<p class="instructions">'+selected.note+'</p>'+reason+'</div></details>'
    }
    panel.innerHTML=top+'<div class="trip"><span>'+icon('flag')+start.name+'</span><span>09:00 出发</span></div>'+
      '<div class="stops route-stops">'+rows+'</div>'+detail
    const row=panel.querySelector('.stop[aria-pressed=true]')
    if (row) row.scrollIntoView({block:'nearest'})
  }
  function routeFold(r,keepRange=false) {
    const count=state.chosen.length
    const {current,levels,best}=r
    const min=levels[0], more=levels.find(it=>it.minutes>state.limit)
    const active = current ? strategies[state.order] : '必查超时'
    const minutes = current ? current.minutes.toFixed(budget()?2:1)+' min' : '至少 '+min.minutes.toFixed(2)+' min'
    $('.brief').innerHTML='<strong>'+icon('route')+active+'</strong>'+
      (count?dots(current?'覆盖 <b>'+current.path.length+'/'+count+'</b>':'时限 '+state.limit+' min',minutes,
        current?.deferred.length?notice('顺延 '+current.deferred.length+' 处'):''):dots('未选设施'))
    $('.expanded').innerHTML='<strong>策略对比</strong><span class="params">'+state.data.speed+
      ' km/h　·　每处 1 分钟　·　含返程　·　必查 '+state.required.size+' 处</span>'
    $('.toggle span').textContent='预算试算'
    const strategyRow=key=>{
      const t=r[key], valid=t && !t.missing.length
      const bars = state.chosen.map((_,i)=>'<i class="'+(i<t?.path.length?'baron':'')+'"></i>').join('')
      const diagnosis = !t?'超预算':t.missing.length?'漏必查 '+t.missing.length:t.deferred.length+' 处'
      const seq = t?.path.map(p=>p.id).join(' → ') || '无到访'
      return action('order','<strong><span class="indicator"></span>'+strategies[key]+'</strong>'+
        '<span class="coverage"><span class="bar">'+bars+'</span><b>'+(t?t.path.length+' <small>/ '+count+'</small>':'—')+
        '</b></span><span>'+(t?t.length.toFixed(3)+' km':'—')+'</span><span>'+(t?t.minutes.toFixed(2)+' 分钟':'—')+
        '</span><span class="'+(!valid?'warning':'')+'">'+diagnosis+'</span>',key,
        'class="row data '+(valid && key===state.order?'checked':'')+'" '+pressed(!!valid && key===state.order)+
        ' title="'+seq+'" '+(valid?'':'disabled'))
    }
    const thresholds = [budget()?58:52,...levels.filter(t=>t.path.length>0).map(t=>Math.ceil(t.minutes))]
    const presets = [...new Set(thresholds)].sort((a,b)=>a-b).filter(m=>m>=(budget()?58:40))
    const max=Math.max(80,Math.ceil(levels.at(-1).minutes))
    const intro = !count ? '请先选点' : !best ? '必查至少需 '+min.minutes.toFixed(2)+' 分钟' :
      more ? '调至 '+Math.ceil(more.minutes)+' 分可查 '+more.path.length+' 处' : '时限内可查全部 '+count+' 处'
    const prior = state.prior && state.prior.limit===state.limit
      ? '<span class="delta">'+state.prior.desc+'　'+state.prior.coverage+' → '+(current?current.path.length+'/'+count:'超时')+'</span>' : ''
    const input = '<input id="limit" type="range" aria-label="巡查时限（分钟）" min="10" max="'+max+'" value="'+state.limit+'">'
    const body='<div class="table"><div class="row titles"><span>策略</span><span>覆盖</span><span>距离</span><span>总用时</span><span>顺延</span></div>'+
      Object.keys(strategies).map(strategyRow).join('')+'</div><div class="footnote">'+prior+'<span>'+intro+'</span>'+
      '<small>直连估算 · 同点集才比较用时</small></div>'
    if (keepRange) {
      $('.budget label b').textContent=state.limit
      for (const btn of document.querySelectorAll('.presets button')) btn.setAttribute('aria-pressed',String(Number(btn.dataset.id)===state.limit))
      $('.results').innerHTML=body
      return
    }
    $('.fold').innerHTML='<div class="budget"><label for="limit">时限 <b>'+state.limit+'</b> 分钟</label>'+input+
      '<div class="presets">'+presets.map(m=>action('minutes',m,m,pressed(m===state.limit)+' aria-label="'+m+' 分钟"')).join('')+'</div></div>'+
      '<div class="results">'+body+'</div>'
  }
  function render() {
    const r=routing()?plans():null
    $('#task').textContent=state.data.label
    $('#switch-case').dataset.act=budget()?'return':'budget'
    $('#switch-case').innerHTML=budget()?icon('reset')+'返回西湖':icon('timer')+'杭州算例'
    for (const button of document.querySelectorAll('nav button,.modes button')) {
      const a=button.dataset.act
      const active=button.closest('nav') ? (a==='home'?['terrain','route'].includes(state.mode):state.mode===a)
        : (a==='terrain'?analysis():!analysis())
      button.setAttribute('aria-pressed',String(active))
    }
    fold.open=state.open
    panel.classList.toggle('show',state.panel)
    $('.mobile-panel').textContent=(budget()?'杭州算例 · ':'离线示例 · ')+(analysis()?'格 '+pad(state.focus):'查看清单')
    if (routing()) {
      state.lastRoute=r.current?.path.map(p=>p.id).join(',') ?? 'conflict'
      routePanel(r)
      routeFold(r)
    }
    else if (state.mode==='assets') { renderAssets(); listFold() }
    else { state.mode==='select'?renderSelection():renderReview(); reviewFold() }
    drawMap(r?.current)
  }
  function play() {
    if (replay!==null) return
    west.mode='terrain'
    west.local=false
    west.heat=true
    west.open=true
    west.panel=false
    replay=0
    render()
    const timer=setInterval(()=>{
      if (state!==west || state.mode!=='terrain' || replay===null || replay>=14) {
        clearInterval(timer)
        replay=null
        if (state===west && analysis()) render()
        return
      }
      replay++
      drawGrid()
      reviewFold()
    },140)
  }
  function setLimit(value, keepRange=false) {
    state.limit=Number(value)
    state.open=true
    state.prior=null
    const r=plans()
    const routeKey=r.current?.path.map(p=>p.id).join(',') ?? 'conflict'
    if (routeKey!==state.lastRoute || !r.current) {
      routePanel(r)
      drawMap(r.current)
    }
    state.lastRoute=routeKey
    routeFold(r,keepRange)
  }
  function clicked(act,id) {
    const frame=$('.canvas')
    const prev=frame.getBoundingClientRect()
    const wasLocal=state.local
    switch (act) {
      case 'zoom-cell': magnify(Number(id)); break
      case 'overview': state.local=false; state.panel=false; state.open=false; break
      case 'refine': refine(Number(id)); break
      case 'subcell': {
        const p=state.patches[state.focus]
        const scroll=$('.stops').scrollTop
        p.selected=Number(id)
        renderReview()
        $('.stops').scrollTop=scroll
        drawGrid()
        positionSplit()
        return
      }
      case 'coarse': delete state.patches[state.focus]; break
      case 'view': state.view=id; state.heat=true; break
      case 'palette': state.palette=id; break
      case 'split': state.heat=true; state.split=!state.split; break
      case 'home': changeMode(budget()?'return':state.mode==='assets'?'route':'terrain'); return
      case 'return': changeMode('return'); return
      case 'terrain': case 'route': case 'assets': case 'budget': case 'select':
        changeMode(act); return
      case 'drawer': state.panel=!state.panel; panel.classList.toggle('show',state.panel); return
      case 'help': $('#help').showModal(); return
      case 'close': $('#help').close(); return
      case 'reset':
        if (budget()) state=sample=defaults(bench)
        else state=west=defaults(lake)
        replay=null
        break
      case 'in': case 'out': case 'fit': {
        const z=showingHeat() && state.local?'localZoom':'zoom'
        state[z]=act==='fit'?1:Math.max(.85,Math.min(1.8,state[z]+(act==='in' ? .2 : -.2)))
        fit(); return
      }
      case 'layers':
        $('#layer-menu').hidden=!$('#layer-menu').hidden
        $('#layers').setAttribute('aria-expanded',String(!$('#layer-menu').hidden))
        return
      case 'cell':
        west.focus=Number(id)
        state.mode='terrain'
        state.panel=true
        break
      case 'correct':
        if (west.corrected.has(Number(id))) west.corrected.delete(Number(id))
        else west.corrected.add(Number(id))
        renderReview()
        drawGrid()
        positionSplit()
        return
      case 'retry':
        west.retried=true
        west.focus=12
        west.mode='terrain'
        break
      case 'play': play(); return
      case 'finish': replay=null; break
      case 'point':
        state.selected=id
        state.detail=true
        state.panel=true
        break
      case 'require': {
        const prev=plans().current
        const locked=state.required.has(id)
        state.prior={limit:state.limit,desc:(locked?'解除':'锁定')+kind(getPoint(id)),
          coverage:prev?prev.path.length+'/'+state.chosen.length:'超时'}
        if (locked) state.required.delete(id)
        else state.required.add(id)
        state.cache=null
        state.open=true
        state.order='best'
        if (narrow.matches) state.panel=false
        break
      }
      case 'order': state.order=id; state.prior=null; break
      case 'minutes': state.open=true; fold.open=true; setLimit(id); return
    }
    render()
    if (showingHeat() && wasLocal!==state.local && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      const next=frame.getBoundingClientRect()
      frame.animate([
        {transform:'translate('+(prev.left-next.left)+'px,'+(prev.top-next.top)+'px) scale('+prev.width/next.width+')'},
        {transform:'none'}
      ], {duration:350,easing:'cubic-bezier(.18,.78,.23,1)'})
    }
  }
  let lastHit=null
  document.addEventListener('click',event=>{
    const btn=event.target.closest('[data-act]')
    if (!event.target.closest('#layer-menu,.mapright') && !$('#layer-menu').hidden) {
      $('#layer-menu').hidden=true
      $('#layers').setAttribute('aria-expanded','false')
    }
    if (!btn) return
    const {act,id}=btn.dataset
    const mapHit=act==='cell' && btn.closest('#grid') && showingHeat() && event.detail>0
    const double=mapHit && lastHit?.id===id && event.timeStamp-lastHit.time<420
    lastHit=mapHit && !double?{id,time:event.timeStamp}:null
    clicked(double?'zoom-cell':act,id)
    if (event.detail===0 && !btn.isConnected) {
      document.querySelector('[data-act="'+act+'"][data-id="'+id+'"]')?.focus({preventScroll:true})
    }
  })
  document.addEventListener('input',event=>{
    const el=event.target
    if (el.id==='limit') setLimit(el.value,true)
    if (el.id==='opacity') {
      state.opacity=100-el.value
      $('#field').style.opacity=state.opacity/100
      $('#grid').style.setProperty('--alpha',state.opacity+'%')
    }
  })
  document.addEventListener('change',event=>{
    const el=event.target, id=el.dataset.pick
    if (['heat','show-grid','show-lines'].includes(el.id)) {
      state[{'heat':'heat','show-grid':'grid','show-lines':'lines'}[el.id]]=el.checked
      if (!state.heat) state.split=false
      drawMap(routing()?plans().current:null)
    }
    if (!id || west.required.has(id)) return
    west.chosen=west.chosen.filter(key=>key!==id)
    if (el.checked) {
      west.chosen.push(id)
      west.selected=id
    } else if (west.selected===id) west.selected=west.chosen.at(-1)
    west.cache=null
    west.prior=null
    const scroll=$('.stops').scrollTop
    render()
    $('.stops').scrollTop=scroll
    $('[data-pick="'+id+'"]')?.focus({preventScroll:true})
  })
  fold.addEventListener('toggle',()=>{state.open=fold.open})
  panel.addEventListener('toggle',event=>{
    if (event.target.matches('.detail')) state.detail=event.target.open
  },true)
  document.addEventListener('keydown',event=>{
    if (event.key!=='Escape' || $('#help').open) return
    if (!$('#layer-menu').hidden) clicked('layers')
    else if (narrow.matches && state.panel) clicked('drawer')
    else if (fold.open) fold.open=false
    else if (showingHeat() && state.split) clicked('split')
    else if (showingHeat() && state.local) clicked('overview')
    else if ($('.detail')) $('.detail').open=false
  })
  new ResizeObserver(fit).observe(map)
  const openFromLink=()=>{
    const key=location.hash.slice(1)
    if (key==='locked') {
      sample=defaults(bench)
      changeMode('budget')
      clicked('require','15')
      return
    }
    if (['focus','fine','merged','compare','blocks','contours'].includes(key)) {
      state=west
      state.mode='terrain'
      state.focus=8
      state.view=['blocks','contours'].includes(key)?key:'smooth'
      state.heat=true
      state.split=key==='compare'
      state.local=['focus','fine','compare'].includes(key)
      if (['fine','compare','merged'].includes(key)) {
        state.patches[8]=HeatField.subdivide(8,4)
      }
      if (key==='focus') delete state.patches[8]
    }
    changeMode(['route','budget','assets','select'].includes(key)?key:'terrain')
  }
  window.addEventListener('hashchange',openFromLink)
  openFromLink()
})()
