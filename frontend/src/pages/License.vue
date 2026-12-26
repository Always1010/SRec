<script setup lang="ts">
import gpl from '../../../LICENSE?raw'
import vue from '../../../licenses/Vue.txt?raw'
import lucide from '../../../licenses/Lucide.txt?raw'
import runtime from '../../../licenses/dotnet-runtime.txt?raw'

const licenses = [
  ['GNU General Public License v3', gpl],
  ['Vue', vue],
  ['Lucide / Feather', lucide],
  ['.NET Runtime', runtime],
]
</script>

<template>
  <section class="panel stack">
    <h1>开源许可与版权声明</h1>
    <p>LiveStudy © 2026 LiveStudy contributors。你可以按照 GPL 第 3 版修改和再分发本软件。本软件不提供任何担保。</p>
    <p>本项目基于
      <a class="link" href="https://github.com/BililiveRecorder/BililiveRecorder/tree/v2.20.0" target="_blank" rel="noreferrer">BililiveRecorder v2.20.0</a>
      开发 B 站录制功能。© 2018–2026 Genteure。LiveStudy 于 2026-12-26 修改了构建、管理界面与直播状态查询。
    </p>
    <details v-for="[title, text] in licenses" :key="title">
      <summary>{{ title }}</summary>
      <pre>{{ text }}</pre>
    </details>
    <a class="link" href="#/settings">返回设置</a>
  </section>
</template>

<style scoped>
summary { cursor: pointer; color: var(--accent) }
pre { white-space: pre-wrap; overflow-wrap: anywhere; font-size: 13px }
</style>
