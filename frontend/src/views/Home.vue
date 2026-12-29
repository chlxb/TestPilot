<script setup lang="ts">
import { ArrowRight, Right } from '@element-plus/icons-vue'
import FlightArt from '../components/FlightArt.vue'
import { shortcuts, resources } from '../router/navigation'
</script>

<template>
  <section class="hero">
    <FlightArt />
    <div>
      <h1>工作台</h1>
      <p>选择测试方式，或查看测试资产与任务。</p>
    </div>
  </section>
  <h2>测试执行</h2>
  <div class="cards">
    <RouterLink v-for="page in shortcuts" :key="page.name" :to="page.path" class="card">
      <span class="tile"><el-icon><component :is="page.icon" /></el-icon></span>
      <strong>{{ page.title }}</strong>
      <p>{{ page.description }}</p>
      <div class="foot">{{ page.name === 'explore' ? '开始探索' : '暂未开放' }} <el-icon><Right /></el-icon></div>
    </RouterLink>
  </div>
  <h2>常用入口</h2>
  <div class="resources">
    <RouterLink v-for="page in resources" :key="page.name" :to="page.path">
      <el-icon><component :is="page.icon" /></el-icon>
      <span>{{ page.title }}<small>{{ page.description }}</small></span>
      <el-icon><ArrowRight /></el-icon>
    </RouterLink>
  </div>
</template>

<style scoped>
.hero {
  position: relative;
  overflow: hidden;
  padding: 40px 36px;
  border-radius: 18px;
  background: linear-gradient(110deg,#edf4ff,#dceaff 65%,#c9dfff);
}
.hero svg { position: absolute; right: 0; top: 0; height: 100%; max-width: 50%; }
.hero div { position: relative; }
.hero p { color: #486082; margin: 10px 0 0; }
h2 { margin: 32px 0 16px; font-size: 18px; }
.cards, .resources { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 18px; }
.card, .resources {
  background: white;
  border: 1px solid #e2e8f3;
  border-radius: 14px;
  box-shadow: 0 3px 8px #152e5605;
}
.card { display: flex; flex-direction: column; padding: 24px; transition: border-color .2s; }
.card:hover { border-color: #82acff; }
.tile {
  width: 46px;
  height: 46px;
  display: grid;
  place-items: center;
  border-radius: 13px;
  background: #e9f1ff;
  color: #285ce5;
  font-size: 25px;
}
.card:nth-child(2) .tile { background: #e0f8f3; color: #008577; }
.card:nth-child(3) .tile { background: #f1ecff; color: #774fce; }
strong { margin-top: 18px; font-size: 18px; }
.card p { margin: 8px 0 22px; color: #596981; line-height: 1.7; }
.foot { margin-top: auto; display: flex; justify-content: space-between; color: #67788d; font-size: 13px; }
.foot i { font-size: 19px; }
.resources { grid-template-columns: repeat(2,minmax(0,1fr)); gap: 0; padding: 6px 12px; }
.resources a { display: flex; align-items: center; gap: 16px; padding: 18px; border-radius: 10px; font-weight: 600; }
.resources a:hover { background: #f6f9ff; }
.resources i { font-size: 22px; color: #4a6ab0; }
.resources i:last-child { margin-left: auto; font-size: 15px; }
small { display: block; color: #64748b; margin-top: 5px; font-size: 13px; font-weight: 400; }
@media(max-width: 960px) {
  .card { padding: 16px; }
  .hero { padding: 28px 22px; }
  .hero p { max-width: 54%; }
}
@media(max-width: 700px) {
  .cards, .resources { grid-template-columns: 1fr; }
  .hero svg { right: -18px; max-width: 56%; }
  .card { display: grid; grid-template-columns: auto 1fr auto; gap: 8px 12px; align-items: center; }
  .tile { grid-row: span 2; }
  strong, .card p, .foot { margin: 0; }
  .card p { grid-column: 2 / -1; font-size: 13px; }
  .foot { grid-area: 1 / 3; }
  .foot i { display: none; }
  .resources a { padding: 14px 8px; }
}
</style>
