<template>
  <section class="patrol-help">
    <h3>第一次巡查怎么开始？</h3>
    <p>登录后打开<router-link to="/dashboard/map-analysis">巡查编排</router-link>，固定选区、指定起点，再选设施或放置临时点。基础巡查不需要模型密钥。需要地形依据时，从地形分析的已保存版本带入核查事项。</p>
    <h3>三种任务怎么选？</h3>
    <p>例行全访覆盖全部点，限时巡查在往返预算内选点，到期复查只排到期和必查点。核对时间、停留和顺延名单后冻结。路程按直连估算，现场请另核对通行条件。</p>
    <h3>发现异常后如何复查？</h3>
    <p>冻结后点开一站，按事项填写结果、备注和复查日期。到期后在<router-link to="/dashboard/history?tab=queue">今日队列</router-link>选择快照并生成草稿。多项共用一次到访，解决时按异常编号分别记录处理依据。保存冲突时对照服务器内容，再决定是否重新提交。</p>
    <h3>地图或服务不可用怎么办？</h3>
    <p>外部底图不可用时，可在<router-link to="/dashboard/history?tab=runs">巡查任务</router-link>打开已存快照。若本地服务也不可用，登录和保存需要等服务恢复。离开前保留未提交文字，已下载的 HTML 报告可直接查看。</p>
  </section>
</template>

<style scoped>
.patrol-help { line-height: 1.8; color: #294052; }
h3 { margin: 16px 0 4px; font-size: 1rem; }
a { color: #006758; text-decoration: underline; }
</style>
